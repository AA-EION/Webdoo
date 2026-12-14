# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Driver de instalación directa (systemd).

Estructura de una instancia (la crea ``deploy/install.sh``)::

    /opt/webdoo/<instancia>/
        releases/<serie>/          código de Webdoo de cada serie, con su venv
        upgrade/<serie>/           OpenUpgrade de la serie (opcional)
        current -> releases/<serie>

El servicio ``webdoo@<instancia>.service`` corre ``current/odoo-bin`` como el
usuario de la instancia. Este driver solo para y arranca esa unidad, corre
``odoo-bin`` como ese usuario y mueve el enlace ``current``.
"""
import os
from pathlib import Path

from .. import guards
from ..storage import run
from .base import Driver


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
        guards.check_series(series)
        if upgrade:
            folder = self.config.systemd.upgrade_roots.get(series) or str(self.root / 'upgrade' / series)
            return Path(folder)
        return guards.inside(self.root / 'releases', series)

    def has_series(self, series, upgrade=False):
        return (self._release(series, upgrade) / 'odoo-bin').exists()

    def run_odoo(self, args, series=None, upgrade=False, timeout=6 * 3600):
        release = self._release(series, upgrade) if (series or upgrade) else (self.root / 'current')
        argv = ['runuser', '-u', self.config.systemd.user, '--',
                str(release / 'venv' / 'bin' / 'python'), str(release / 'odoo-bin'),
                '-c', self.config.systemd.odoo_config, *args]
        if upgrade:
            argv += ['--upgrade-path', str(release / 'openupgrade_scripts' / 'scripts'),
                     '--load', 'base,web,openupgrade_framework']
        argv += ['--stop-after-init', '--no-http']
        env = {
            'PATH': '/usr/bin:/bin',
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

