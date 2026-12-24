# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Driver de instalación directa (systemd).

Estructura de una instancia (la crea ``deploy/install.sh``)::

    /opt/webdoo/<instancia>/
        releases/<versión>/        código de Webdoo de cada versión (20.0.4), con su venv
                                   (``releases/<serie>`` en instalaciones de desarrollo)
        upgrade/<serie>/           OpenUpgrade de la serie (opcional)
        current -> releases/<versión>

El servicio ``webdoo@<instancia>.service`` corre ``current/odoo-bin`` como el
usuario de la instancia. Este driver solo para y arranca esa unidad, corre
``odoo-bin`` como ese usuario y mueve el enlace ``current``.
"""
import hashlib
import os
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from .. import guards
from ..storage import run
from .base import Driver

# With sbin: ``runuser`` lives there.
PATH = '/usr/sbin:/usr/bin:/sbin:/bin'


class SystemdDriver(Driver):

    def __init__(self, config, runner=run):
        super().__init__(config)
        self.runner = runner
        self.root = Path(config.systemd.root)
        unit = config.systemd.unit
        if unit != f'webdoo@{config.instance}.service':
            raise guards.GuardError(f'unit must be webdoo@{config.instance}.service')

    def stop_web(self):
        self.runner(['systemctl', 'stop', self.config.systemd.unit], timeout=180)

    def start_web(self):
        self.runner(['systemctl', 'start', self.config.systemd.unit], timeout=180)

    def _release(self, series, upgrade=False):
        if upgrade or not guards.versions.is_version(series):
            guards.check_series(series)
        if upgrade:
            folder = self.config.systemd.upgrade_roots.get(series) or str(self.root / 'upgrade' / series)
            return Path(folder)
        return guards.inside(self.root / 'releases', series)

    def has_series(self, series, upgrade=False):
        return (self._release(series, upgrade) / 'odoo-bin').exists()

    def _addons(self, release):
        paths = [release / 'addons', release / 'odoo' / 'addons', Path(self.config.modules_dir) / 'current']
        if (release / 'openupgrade_framework').is_dir():
            paths.insert(0, release)
        return [str(path) for path in paths]

    def run_odoo(self, args, series=None, upgrade=False, timeout=6 * 3600, version=None, release=None,
                 command=None):
        if version and not upgrade:
            series = version
        release = self._release(series, upgrade) if (series or upgrade) else (self.root / 'current')
        argv = ['runuser', '-u', self.config.systemd.user, '--',
                str(release / 'venv' / 'bin' / 'python'), str(release / 'odoo-bin'),
                *([command] if command else []),
                '-c', self.config.systemd.odoo_config,
                # The configuration names ``current``, which is still the old version here.
                '--addons-path', ','.join(self._addons(release)), *args]
        if upgrade:
            argv += ['--upgrade-path', str(release / 'openupgrade_scripts' / 'scripts'),
                     '--load', 'base,web,openupgrade_framework']
        if not command:
            argv += ['--stop-after-init', '--no-http']
        env = {
            'PATH': PATH,
            'PYTHONPATH': str(Path(self.config.pydeps_dir) / 'current'),
            'WEBDOO_RUNTIME': 'local', 'WEBDOO_INSTANCE': self.config.instance, 'WEBDOO_JOB': '1',
        }
        out = self.runner(argv, env=env, timeout=timeout).decode(errors='replace')
        if 'Traceback' in out or ' CRITICAL ' in out:
            raise RuntimeError(f'odoo-bin reported errors:\n{out[-4000:]}')
        return out

    def switch_series(self, series):
        target = self._release(series)
        if not (target / 'odoo-bin').exists():
            raise guards.GuardError(f'release {series} is not installed in {self.root / "releases"}')
        tmp = self.root / f'.current-{os.getpid()}'
        if tmp.is_symlink():
            tmp.unlink()
        os.symlink(os.path.relpath(target, self.root), tmp)
        os.replace(tmp, self.root / 'current')

    # -- versiones (20.0.N) ------------------------------------------------
    def has_version(self, version, release=None):
        return (self._release(guards.check_version(version)) / 'odoo-bin').exists()

    def switch_version(self, version, release=None):
        self.switch_series(guards.check_version(version))

    def web_image(self):
        return os.path.basename(os.readlink(self.root / 'current'))

    def prepare_version(self, version, release=None):
        """Baja el código fuente del release (sha256 de ``release.json``) y arma su venv."""
        target = self._release(guards.check_version(version))
        if (target / 'odoo-bin').exists():
            return str(target)
        source = (release or {}).get('source') or {}
        url, sha = source.get('url') or '', guards.check_sha(source.get('sha256'))
        if not url.startswith('https://'):
            raise guards.GuardError(f'release {version} has no source tarball to download')
        work = Path(tempfile.mkdtemp(prefix=f'.webdoo-{version}-', dir=self.root / 'releases'))
        try:
            tarball = work / 'source.tar.gz'
            digest = hashlib.sha256()
            with urllib.request.urlopen(url, timeout=120) as response, open(tarball, 'wb') as out:  # noqa: S310
                for chunk in iter(lambda: response.read(1 << 20), b''):
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != sha:
                raise guards.GuardError(f'the source of {version} does not match its sha256')
            code = work / 'code'
            code.mkdir()
            with tarfile.open(tarball) as tar:
                tar.extractall(code, filter='data')
            entries = list(code.iterdir())
            if len(entries) == 1 and entries[0].is_dir():   # webdoo-20.0.4/...
                code = entries[0]
            if (code / 'WEBDOO_VERSION').read_text().strip() != version:
                raise guards.GuardError(f'the source tarball is not Webdoo {version}')
            python = shutil.which('python3') or '/usr/bin/python3'
            env = {'PATH': PATH, 'HOME': str(work)}
            self.runner([python, '-m', 'venv', str(code / 'venv')], env=env, timeout=600)
            pip = str(code / 'venv' / 'bin' / 'pip')
            self.runner([pip, 'install', '--no-cache-dir', '--upgrade', 'pip', 'wheel'], env=env, timeout=1800)
            self.runner([pip, 'install', '--no-cache-dir', '-r', str(code / 'requirements.txt')], env=env, timeout=3600)
            self.runner([str(code / 'venv' / 'bin' / 'python'), str(code / 'odoo' / 'tools' / 'webdoo_themes.py'),
                         'fetch', str(code)], env=env, timeout=1800)
            os.replace(code, target)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return str(target)

    def self_update(self, wait=90):
        """En la instalación nativa el orquestador viaja con cada versión de Webdoo."""
        return False

    def cleanup_self(self):
        return None

    def cleanup_versions(self, keep):
        oldest = min(map(guards.versions.key, keep))
        for path in (self.root / 'releases').iterdir():
            if guards.versions.is_version(path.name) and guards.versions.key(path.name) < oldest:
                shutil.rmtree(path, ignore_errors=True)

    def restart_self(self):
        # Su unidad corre ``current/orchestrator``: al reiniciarse toma el código de la versión nueva.
        self.runner(['systemctl', '--no-block', 'restart', f'webdoo-orchestrator@{self.config.instance}.service'],
                    timeout=60)
