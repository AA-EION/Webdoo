# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Planes, actualizaciones, cambios de serie y vuelta atrás."""
import fcntl
import json
import logging
import os
import secrets
import shutil
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__, guards
from .shared import package as webdoo_package
from .shared import versions
from .storage import (
    Backups,
    Generations,
    Postgres,
    install_packages,
    installation_id,
    run,
)

_logger = logging.getLogger(__name__)
PLAN_TTL = 3600
CORE_MODULES = {'base', 'web'}
PIN_FILE = 'webdoo-version'          # en modules_dir: la versión que debe correr el contenedor web
IMPORT_MODES = ('move', 'copy')       # what a backup of another installation is for
MAX_RELEASES = 20                    # releases.json que se leen en una búsqueda de versiones
MAX_JSON_BYTES = 4 * 1024 * 1024


def _fetch_json(url, timeout=30):
    """GET de JSON por https (API de releases de GitHub y sus ``release.json``)."""
    if not url.startswith('https://'):
        raise guards.GuardError(f'refusing a non-https URL: {url}')
    request = urllib.request.Request(url, headers={
        'Accept': 'application/vnd.github+json, application/json, application/octet-stream',
        'User-Agent': f'webdoo-orchestrator/{__version__}'})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        data = response.read(MAX_JSON_BYTES + 1)
    if len(data) > MAX_JSON_BYTES:
        raise guards.GuardError(f'{url} is too large')
    return json.loads(data)


def _orchestrator_key(value):
    return tuple(int(x) for x in str(value).split('.')[:3] if x.isdigit())


class RunningLock:
    """One job at a time among every process of the instance: ``serve`` and the command
    line (``docker exec ... update``). The system frees it if the process dies."""

    def __init__(self, path):
        self.path = path
        self.file = None

    def acquire(self, blocking=False):
        file = open(self.path, 'a')  # noqa: SIM115  open while the job runs
        try:
            fcntl.flock(file, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            file.close()
            return False
        self.file = file
        return True

    def release(self):
        file, self.file = self.file, None
        file.close()

    def locked(self):
        if self.acquire():
            self.release()
            return False
        return True

    def __enter__(self):
        self.acquire(blocking=True)
        return self

    def __exit__(self, *exc):
        self.release()


class JobStore:
    """Trabajos en ``state_dir/jobs``; uno a la vez, en un hilo."""

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.running = RunningLock(self.root / '.lock')

    def _path(self, job_id):
        return guards.inside(self.root, f'{job_id}.json')

    def save(self, job):
        tmp = self._path(job['id']).with_suffix('.tmp')
        tmp.write_text(json.dumps(job, indent=1))
        os.replace(tmp, self._path(job['id']))

    def get(self, job_id):
        if not job_id.isalnum():
            raise guards.GuardError('invalid job id')
        return json.loads(self._path(job_id).read_text())

    def list(self, limit=20):
        files = sorted(self.root.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
        return [json.loads(p.read_text()) for p in files]

    def start(self, kind, func, payload, background=True):
        if not self.running.acquire(blocking=False):
            raise guards.GuardError('another job is running')
        job = {'id': secrets.token_hex(8), 'kind': kind, 'state': 'running', 'payload': payload,
               'created': int(time.time()), 'steps': [], 'error': None, 'result': None}
        self.save(job)

        def step(name, recovery=None):
            """``recovery``: a qué volver si el orquestador muere a partir de este paso."""
            job['steps'].append({'name': name, 'started': int(time.time())})
            if recovery:
                job['recovery'] = recovery
            self.save(job)
            _logger.info('job %s: %s', job['id'], name)

        def target():
            try:
                job['result'] = func(step)
                job['state'] = 'done'
            except Exception as e:  # noqa: BLE001
                _logger.error('job %s failed: %s', job['id'], traceback.format_exc())
                job['state'] = 'failed'
                job['error'] = str(e)[-4000:]
            finally:
                job['ended'] = int(time.time())
                self.save(job)
                self.running.release()

        if background:
            threading.Thread(target=target, name=f'job-{job["id"]}', daemon=True).start()
        else:
            target()
        return job

    def interrupted(self):
        """Cierra los trabajos que quedaron a medias (reinicio del servidor o del orquestador).

        Devuelve el ``recovery`` del más nuevo que ya había parado el sitio.
        """
        if self.running.locked():   # another process is running one: it is not interrupted
            return None
        recovery = None
        for path in sorted(self.root.glob('*.json'), key=lambda p: p.stat().st_mtime):
            job = json.loads(path.read_text())
            if job['state'] == 'running':
                recovery = job.get('recovery') or recovery
                job.update(state='failed', ended=int(time.time()),
                           error='the orchestrator stopped while this job was running')
                self.save(job)
        return recovery


class Engine:

    def __init__(self, config, driver, runner=run, background=True):
        self.config = config
        self.driver = driver
        self.runner = runner
        self.background = background
        self.state_dir = Path(config.state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state_dir / 'plans').mkdir(exist_ok=True)
        self.modules = Generations(config.modules_dir)
        self.pydeps = Generations(config.pydeps_dir)
        self.postgres = Postgres(config, runner)
        self.backups = Backups(config, self.postgres, runner)
        self.jobs = JobStore(self.state_dir / 'jobs')
        self.restart_pending = False

    def ensure_initialized(self):
        """Primera ejecución: generaciones vacías para que Webdoo arranque."""
        for gens in (self.modules, self.pydeps):
            if not gens.current_name():
                gen = gens.create(copy_current=False)
                gens.write_meta(gen, {'modules': {}, 'python': []})
                gens.activate(gen.name)
        state = self._state()
        if not (self.state_dir / 'state.json').exists():
            self._save_state(state)
        if state.get('version'):
            self._write_pin(state['version'])
            if self.config.version and self.config.version != state['version']:
                _logger.warning('the deployment asks for Webdoo %s but this site runs %s: versions only '
                                'change through the orchestrator (update from Settings > Webdoo)',
                                self.config.version, state['version'])

    def recover(self):
        """Al arrancar ``serve``: si un cambio quedó a medias, vuelve al respaldo que tomó."""
        recovery = self.jobs.interrupted()
        if not recovery:
            return None
        _logger.warning('a change was interrupted: restoring backup %s', recovery['backup'])

        def job(step):
            # A job that is still writing would spoil the restored database.
            self.driver.cleanup_jobs()
            self._wait_postgres()
            self._rollback(step, {'id': recovery['backup']}, recovery['generations'],
                           series=recovery['series'], version=recovery['version'])
            return {'restored': recovery['backup']}

        return self.jobs.start('recover', job, {'backup': recovery['backup']}, self.background)

    def _wait_postgres(self, timeout=300):
        deadline = time.time() + timeout
        while True:
            try:
                return self.postgres.query('SELECT 1')
            except RuntimeError:
                if time.time() > deadline:
                    raise
                time.sleep(5)

    def _recovery(self, backup, generations):
        return {'backup': backup['id'], 'generations': generations,
                'series': self.series(), 'version': self.version()}

    def _backup(self, label, generations, protect=()):
        return self.backups.create(label, self.series(), generations, version=self.version(), protect=protect)

    # -- estado ----------------------------------------------------------
    def _state(self):
        path = self.state_dir / 'state.json'
        state = json.loads(path.read_text()) if path.exists() else {'series': self.config.series}
        if not state.get('version') and self.config.version and \
                guards.series_of(self.config.version) == state['series']:
            state['version'] = self.config.version
        return state

    def _save_state(self, state):
        path = self.state_dir / 'state.json'
        path.write_text(json.dumps(state, indent=1))

    def series(self):
        return self._state()['series']

    def version(self):
        """Versión que corre (20.0.N), o ``None`` en un build de desarrollo sin versión."""
        return self._state().get('version') or None

    def _set_version(self, version):
        state = dict(self._state(), version=version, series=guards.series_of(version))
        self._save_state(state)
        self._write_pin(version)

    def _write_pin(self, version):
        """El contenedor web solo arranca si su versión es esta (ver ``deploy/docker/entrypoint.sh``)."""
        path = Path(self.config.modules_dir) / PIN_FILE
        tmp = path.with_suffix('.tmp')
        tmp.write_text(version + '\n')
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)

    def status(self):
        return {
            'instance': self.config.instance, 'installation': installation_id(self.config),
            'mode': self.config.mode, 'series': self.series(),
            'version': self.version(), 'orchestrator': __version__, 'updates': self.updates(),
            'postgres': self.config.postgres.mode,
            'modules_generation': self.modules.current_name(),
            'pydeps_generation': self.pydeps.current_name(),
            'modules': self.modules.read_meta()['modules'],
            'jobs': [{k: j.get(k) for k in ('id', 'kind', 'state', 'created', 'ended', 'error')}
                     for j in self.jobs.list(10)],
            'backups': [{k: b.get(k) for k in ('id', 'label', 'series', 'created')} for b in self.backups.list()],
        }

    # -- planes ----------------------------------------------------------
    def plan(self, packages, target_series=None):
        """Valida paquetes del outbox. ``packages``: ``[{"sha256": …}]``."""
        series = guards.check_series(target_series or self.series())
        if not packages or len(packages) > 100:
            raise guards.GuardError('between 1 and 100 packages')
        items, modules = [], set()
        for item in packages:
            sha = guards.check_sha(item.get('sha256'))
            path = guards.inside(self.config.outbox_dir, f'{sha}.zip')
            if not path.is_file():
                raise guards.GuardError(f'package {sha[:12]} is not in the outbox')
            # Same series: the package must accept the release this site runs.
            running = self.version() if series == self.series() else None
            info = webdoo_package.inspect_zip(path, series=series, webdoo_version=running)
            if info.sha256 != sha:
                raise guards.GuardError(f'package {sha[:12]} does not match its sha256')
            if info.module in modules or info.module in CORE_MODULES:
                raise guards.GuardError(f'module {info.module} cannot be in this plan')
            modules.add(info.module)
            items.append({'sha256': sha, 'module': info.module, 'version': info.version, 'python': info.python,
                          'versions': info.versions})
        plan = {'id': secrets.token_hex(8), 'series': series, 'packages': items,
                'python': sorted({r for i in items for r in i['python']}), 'created': int(time.time())}
        (self.state_dir / 'plans' / f'{plan["id"]}.json').write_text(json.dumps(plan))
        return plan

    def _load_plan(self, plan_id):
        if not (plan_id or '').isalnum():
            raise guards.GuardError('invalid plan id')
        path = self.state_dir / 'plans' / f'{plan_id}.json'
        if not path.exists():
            raise guards.GuardError('unknown plan')
        plan = json.loads(path.read_text())
        if time.time() - plan['created'] > PLAN_TTL:
            raise guards.GuardError('the plan expired; ask for a new one')
        return plan

    # -- pasos -----------------------------------------------------------
    def _generations(self):
        return {'modules': self.modules.current_name(), 'pydeps': self.pydeps.current_name()}

    def _new_generations(self, plan):
        new_modules = self.modules.create()
        packages = []
        for item in plan['packages']:
            path = guards.inside(self.config.outbox_dir, f'{item["sha256"]}.zip')
            # Read once: what is checked is what gets extracted, even if the
            # file changes meanwhile (Webdoo can write in the outbox).
            data = path.read_bytes()
            info = webdoo_package.inspect_zip(data, series=plan['series'])
            if info.sha256 != item['sha256']:
                raise guards.GuardError(f'package {item["module"]} changed since the plan')
            packages.append((data, info))
        meta = install_packages(new_modules, packages)
        new_pydeps = None
        current_python = self.pydeps.read_meta().get('python', [])
        if sorted(meta['python']) != sorted(current_python):
            new_pydeps = self.pydeps.create(copy_current=False)
            if problems := webdoo_package.requirement_problems(meta['python']):
                raise guards.GuardError('; '.join(problems))
            if meta['python']:
                argv = [sys.executable, '-m', 'pip', 'install', '--no-cache-dir', '--disable-pip-version-check',
                        '--no-input', '--target', str(new_pydeps)]
                if self.config.pip_only_binary:
                    argv.append('--only-binary=:all:')
                self.runner([*argv, '--', *meta['python']], env={'PATH': os.environ.get('PATH', ''), 'HOME': '/tmp'},
                            timeout=1800)
            self.pydeps.write_meta(new_pydeps, {'modules': {}, 'python': meta['python']})
        return new_modules, new_pydeps

    def smoke(self, timeout=180):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(self.config.health_url, timeout=10) as response:  # noqa: S310
                    if response.status == 200:
                        break
            except Exception as e:  # noqa: BLE001
                last = e
            time.sleep(3)
        else:
            raise RuntimeError(f'Webdoo did not become healthy: {last}')
        self._check_pages()
        return True

    def _check_pages(self):
        """La salud solo dice que el proceso responde: la portada y el acceso tampoco pueden dar error."""
        base = self.config.health_url.removesuffix('/web/health')
        for path in ('/', '/web/login'):
            try:
                urllib.request.urlopen(base + path, timeout=120).close()  # noqa: S310
            except urllib.error.HTTPError as e:
                if e.code >= 500:
                    raise RuntimeError(f'{path} answers with error {e.code}') from e
            except OSError as e:
                _logger.info('could not check %s: %s', path, e)   # p. ej. redirige al dominio público

    def _rollback(self, step, backup, generations, series=None, version=None):
        step('rollback')
        try:
            self.driver.stop_web()
        except Exception:  # noqa: BLE001
            _logger.exception('could not stop web during rollback')
        if version:
            self.driver.switch_version(version)
            self._set_version(version)
        elif series:
            self.driver.switch_series(series)
            self._save_state(dict(self._state(), series=series))
        if generations.get('modules'):
            self.modules.activate(generations['modules'])
        if generations.get('pydeps'):
            self.pydeps.activate(generations['pydeps'])
        self.backups.restore(backup['id'])
        self.driver.start_web()
        self.smoke()

    @staticmethod
    def _hops(source, target):
        """Series intermedias de ``source`` a ``target`` (``None`` si retrocede)."""
        start, end = int(guards.check_series(source).split('.')[0]), int(guards.check_series(target).split('.')[0])
        if end < start:
            return None
        return [f'{major}.0' for major in range(start + 1, end + 1)]

    # -- acciones --------------------------------------------------------
    def apply(self, plan_id):
        plan = self._load_plan(plan_id)
        if plan['series'] != self.series():
            raise guards.GuardError('this plan is for another series; use upgrade')

        def job(step):
            self.postgres.check_owned(self.config.instance)
            step('backup')
            previous = self._generations()
            backup = self._backup('before-apply', previous)
            step('prepare modules')
            new_modules, new_pydeps = self._new_generations(plan)
            installed = set(self.postgres.installed_modules())
            names = [p['module'] for p in plan['packages']]
            to_update = [n for n in names if n in installed]
            to_install = [n for n in names if n not in installed]
            try:
                step('stop', self._recovery(backup, previous))
                self.driver.stop_web()
                self.modules.activate(new_modules.name)
                if new_pydeps:
                    self.pydeps.activate(new_pydeps.name)
                step('update database')
                args = ['-d', self.config.postgres.database]
                if to_update:
                    args += ['-u', ','.join(to_update)]
                if to_install:
                    args += ['-i', ','.join(to_install)]
                self.driver.run_odoo(args)
                step('start')
                self.driver.start_web()
                step('smoke test')
                self.smoke()
            except Exception:
                self._rollback(step, backup, previous)
                raise
            self.modules.prune(protect=previous.values())
            self.pydeps.prune(protect=previous.values())
            return {'installed': to_install, 'updated': to_update, 'backup': backup['id'],
                    'modules_generation': new_modules.name}

        return self.jobs.start('apply', job, {'plan': plan_id}, self.background)

    def upgrade(self, target, plan_id=None):
        """Cambio de serie (p. ej. 20.0 -> 22.0), saltando de una en una con OpenUpgrade.

        ``target`` es una serie (se usa su release más nuevo conocido) o una
        versión exacta (``21.0.2``).
        """
        current, current_version = self.series(), self.version()
        target_version = target if versions.is_version(target) else None
        target = guards.series_of(target_version) if target_version else guards.check_series(target)
        hops = self._hops(current, target)
        if not hops:
            raise guards.GuardError(f'{target} is not newer than {current}')
        if not target_version:
            target_version = (self.updates().get('major') or {}).get(target)
        release = self._known_release(target_version) if target_version else None
        for series in hops:
            if not self.driver.has_series(series, upgrade=True):
                raise guards.GuardError(f'OpenUpgrade for {series} is not available on this server')
        if not target_version and not self.driver.has_series(target):
            raise guards.GuardError(f'no Webdoo release of {target} is known yet; check for updates first')
        if release:
            self._check_orchestrator(release)
        plan = self._load_plan(plan_id) if plan_id else None
        if plan and plan['series'] != target:
            raise guards.GuardError('the plan is not for the target series')
        installed_extra = set(self.modules.read_meta()['modules'])
        missing = installed_extra - {p['module'] for p in (plan or {}).get('packages', [])}
        if missing:
            raise guards.GuardError(f'upload {target} packages for: {", ".join(sorted(missing))}')
        if plan and target_version and (blocked := self._incompatible(
                target_version, {p['module']: p for p in plan['packages']})):
            raise guards.GuardError(
                f'these modules do not support Webdoo {target_version}: {", ".join(blocked)}; '
                'upload a compatible release of each one first')

        def job(step):
            self.postgres.check_owned(self.config.instance)
            if target_version:
                step(f'download {target_version}')
                self.driver.prepare_version(target_version, release)
            step('backup')
            previous = self._generations()
            backup = self._backup(f'before-{target_version or target}', previous)
            new_modules = new_pydeps = None
            if plan:
                step('prepare modules')
                new_modules, new_pydeps = self._new_generations(plan)
            try:
                step('stop', self._recovery(backup, previous))
                self.driver.stop_web()
                if new_modules:
                    self.modules.activate(new_modules.name)
                if new_pydeps:
                    self.pydeps.activate(new_pydeps.name)
                for series in hops:
                    step(f'openupgrade {series}')
                    self.driver.run_odoo(['-d', self.config.postgres.database, '-u', 'all'], series=series, upgrade=True)
                step('switch code')
                if target_version:
                    self.driver.switch_version(target_version, release)
                    self._set_version(target_version)
                else:
                    self.driver.switch_series(target)
                    self._save_state(dict(self._state(), series=target, version=None))
                step('start')
                self.driver.start_web()
                step('smoke test')
                self.smoke()
            except Exception:
                self._rollback(step, backup, previous, series=current, version=current_version)
                raise
            if target_version:
                self._after_switch({current_version, target_version})
            return {'from': current_version or current, 'to': target_version or target, 'backup': backup['id']}

        return self.jobs.start('upgrade', job, {'target': target_version or target, 'plan': plan_id}, self.background)

    # -- versiones nuevas ------------------------------------------------
    def updates(self):
        """Lo que encontró la última búsqueda de versiones (``check_updates``)."""
        path = self.state_dir / 'updates.json'
        return json.loads(path.read_text()) if path.exists() else {}

    def _known_release(self, version):
        for item in self.updates().get('releases', []):
            if item.get('version') == version:
                return item
        raise guards.GuardError(f'Webdoo {version} is not a known release; check for updates first')

    def _check_orchestrator(self, release):
        if self.config.mode == 'systemd':
            return                     # viaja con cada versión de Webdoo (``restart_self``)
        needed = release.get('min_orchestrator') or '0'
        if _orchestrator_key(needed) > _orchestrator_key(__version__):
            raise guards.GuardError(f'Webdoo {release["version"]} needs orchestrator {needed} '
                                    f'(this one is {__version__}); it updates itself first')

    def check_updates(self, fetch=_fetch_json):
        """Busca releases nuevos en ``releases_url`` y guarda el resultado en ``updates.json``.

        * misma serie y más nuevo: update menor (``update``);
        * serie más nueva: migración mayor (``upgrade``), nunca automática.
        """
        if not self.config.releases_url:
            raise guards.GuardError('looking for releases is turned off (releases_url is empty)')
        current = self.version()
        series = self.series()
        found = []
        for item in fetch(self.config.releases_url):
            tag = item.get('tag_name') or ''
            if item.get('draft') or item.get('prerelease') or not versions.is_version(tag[1:]) or tag[0] != 'v':
                continue
            assets = {a.get('name'): a.get('browser_download_url') or '' for a in item.get('assets') or []}
            found.append((tag[1:], assets))
        found.sort(key=lambda f: versions.key(f[0]), reverse=True)

        def newer(v):
            return current is None or versions.key(v) > versions.key(current)

        releases, major = [], {}
        for version, assets in found:
            if not newer(version) or len(releases) >= MAX_RELEASES:
                continue
            v_series = versions.series_of(version)
            if v_series != series:
                if versions.key(f'{v_series}.0') > versions.key(f'{series}.0'):
                    major.setdefault(v_series, version)
                else:
                    continue
            url = assets.get('release.json')
            if not url:
                continue
            try:
                info = fetch(url)
            except Exception as e:  # noqa: BLE001
                _logger.warning('could not read release.json of %s: %s', version, e)
                continue
            if info.get('format') != 'webdoo-release' or info.get('version') != version:
                _logger.warning('ignoring release %s: its release.json does not match', version)
                continue
            source = info.get('source') or {}
            if source.get('asset') in assets:
                source['url'] = assets[source['asset']]
            info['source'] = source
            releases.append(info)
        minor = [r for r in releases if r['series'] == series]
        latest = minor[0]['version'] if minor else None
        result = {
            'checked': int(time.time()), 'current': current, 'series': series,
            'latest': latest, 'security': any(r.get('security') for r in minor),
            'major': major, 'releases': releases,
        }
        tmp = self.state_dir / 'updates.tmp'
        tmp.write_text(json.dumps(result, indent=1))
        os.replace(tmp, self.state_dir / 'updates.json')
        return result

    def _changed_modules(self, release):
        """Módulos instalados cuya versión en la base difiere de la del release.

        Así se puede saltar de 20.0.3 a 20.0.7 de una vez: ``-u`` corre los
        scripts de migración de cada versión intermedia de cada módulo.
        """
        shipped = release.get('modules') or {}
        if not shipped:
            return ['all']
        installed = self.postgres.installed_modules()
        return sorted(m for m, v in installed.items() if m in shipped and shipped[m] != v)

    def _incompatible(self, version, modules=None):
        """Extra modules (``{name: {'versions': spec}}``) that do not accept release ``version``."""
        modules = self.modules.read_meta()['modules'] if modules is None else modules
        series = guards.series_of(version)
        return sorted(
            f"{name} ({info.get('versions')})" for name, info in modules.items()
            if info.get('versions') and webdoo_package.compat_problems(info['versions'], series, version))

    def update(self, version=None):
        """Update menor dentro de la serie: 20.0.N -> 20.0.M (por defecto el más nuevo conocido)."""
        current = self.version()
        if not current:
            raise guards.GuardError('this site runs a development build without a version; '
                                    'reinstall from a release to get updates')
        version = version or self.updates().get('latest')
        if not version:
            raise guards.GuardError('no newer Webdoo release is known; check for updates first')
        guards.check_version(version)
        if guards.series_of(version) != self.series():
            raise guards.GuardError(f'{version} is another series: that is an upgrade, not an update')
        if not versions.is_minor_update(current, version):
            raise guards.GuardError(f'{version} is not newer than {current}')
        release = self._known_release(version)
        self._check_orchestrator(release)
        if blocked := self._incompatible(version):
            raise guards.GuardError(
                f'these modules do not support Webdoo {version}: {", ".join(blocked)}; '
                'upload a compatible release of each one first')

        def job(step):
            self.postgres.check_owned(self.config.instance)
            step(f'download {version}')
            self.driver.prepare_version(version, release)
            step('backup')
            previous = self._generations()
            backup = self._backup(f'before-{version}', previous)
            to_update = self._changed_modules(release)
            try:
                step('stop', self._recovery(backup, previous))
                self.driver.stop_web()
                if to_update:
                    step('update database')
                    self.driver.run_odoo(['-d', self.config.postgres.database, '-u', ','.join(to_update)],
                                         version=version, release=release)
                step('switch code')
                self.driver.switch_version(version, release)
                self._set_version(version)
                step('start')
                self.driver.start_web()
                step('smoke test')
                self.smoke()
            except Exception:
                self._rollback(step, backup, previous, version=current)
                raise
            self._after_switch({current, version})
            return {'from': current, 'to': version, 'updated': to_update, 'backup': backup['id']}

        return self.jobs.start('update', job, {'version': version}, self.background)

    def _after_switch(self, keep):
        """Limpieza tras un cambio de versión correcto; un fallo aquí no lo deshace."""
        try:
            self.driver.cleanup_versions({v for v in keep if v})
        except Exception:  # noqa: BLE001
            _logger.exception('could not remove old Webdoo versions')
        self.restart_pending = True

    def restart_if_pending(self, now=None):
        if self.restart_pending and not self.jobs.running.locked():
            self.restart_pending = False
            self.driver.restart_self()

    def cleanup_self(self, now=None):
        self.driver.cleanup_self()

    def scheduled_tasks(self, now=None):
        """Lo que corre el programador de ``serve`` cada pocos minutos."""
        now = now or time.time()
        for task in (self.cleanup_self, self.scheduled_backup, self.scheduled_check, self.reconcile,
                     self.restart_if_pending):
            try:
                task(now)
            except Exception:  # noqa: BLE001  un fallo no detiene a los demás
                _logger.exception('scheduled task %s failed', task.__name__)

    def scheduled_check(self, now=None):
        hours = self.config.check_updates_hours
        if hours <= 0 or not self.config.releases_url:
            return None
        now = now or time.time()
        updates = self.updates()
        if now - (updates.get('checked') or 0) < hours * 3600:
            return None
        if now - (updates.get('failed') or 0) < 3600:
            return None                # sin red o sin GitHub: se reintenta en una hora
        # Nunca durante un trabajo: reemplazarse lo mataría a medias.
        if not self.jobs.running.acquire(blocking=False):
            return None
        try:
            if self.driver.self_update():
                return 'replaced'      # el orquestador nuevo sigue desde aquí
        except Exception:  # noqa: BLE001  sin la imagen nueva se sigue con esta
            _logger.exception('the orchestrator could not update itself')
        finally:
            self.jobs.running.release()
        try:
            result = self.check_updates()
        except Exception:
            tmp = self.state_dir / 'updates.tmp'
            tmp.write_text(json.dumps(dict(updates, failed=int(now)), indent=1))
            os.replace(tmp, self.state_dir / 'updates.json')
            raise
        policy = self.config.auto_update
        if result.get('latest') and (policy == 'minor' or (policy == 'security' and result.get('security'))):
            try:
                return self.update(result['latest'])
            except guards.GuardError as e:
                _logger.info('automatic update skipped: %s', e)
        return result

    def reconcile(self, now=None):
        """Si el contenedor web no corre la versión fijada (p. ej. tras un ``docker compose up``
        con una versión vieja en el .env), lo vuelve a poner en ella."""
        version = self.version()
        if not version or self.config.mode != 'docker' or self.jobs.running.locked():
            return None
        release = next((r for r in self.updates().get('releases', []) if r.get('version') == version), None)
        try:
            expected = self.driver.image_for(version, release)
        except guards.GuardError:
            return None
        if self.driver.web_image() in (expected, expected.split('@')[0]):
            return None
        _logger.warning('the web container does not run Webdoo %s: putting it back', version)
        self.driver.prepare_version(version, release)
        self.driver.stop_web()
        try:
            self.driver.switch_version(version, release)
        finally:
            self.driver.start_web()
        return version

    def backup(self, label='manual'):
        def job(step):
            step('backup')
            return self._backup(label, self._generations())
        return self.jobs.start('backup', job, {'label': label}, self.background)

    def scheduled_backup(self, now=None):  # noqa: D401
        """Respaldo programado si el último tiene más de ``backup_every_hours``.

        Lo llama el bucle de ``serve`` cada pocos minutos; si otro trabajo está
        corriendo, se intenta en la siguiente vuelta.
        """
        hours = self.config.backup_every_hours
        if hours <= 0:
            return None
        now = now or time.time()
        last = max((b.get('created') or 0 for b in self.backups.list()), default=0)
        if now - last < hours * 3600:
            return None
        if not last and not self._installed():
            return None                # primer arranque: el sitio todavía se está instalando
        try:
            return self.backup('scheduled')
        except guards.GuardError:
            return None

    def _installed(self):
        try:
            with urllib.request.urlopen(self.config.health_url, timeout=10) as response:  # noqa: S310
                return response.status == 200
        except OSError:
            return False

    def rollback(self, backup_id):
        _folder, manifest = self.backups.get(backup_id)
        if manifest.get('instance') != self.config.instance:
            raise guards.GuardError('backup of another instance')
        imported = manifest.get('import') or {}
        copy = imported.get('mode') == 'copy'
        current, running = self.series(), self.version()
        hops = self._hops(manifest['series'], current)
        source = manifest.get('version')
        if hops is None or (source and running and not hops and versions.key(source) > versions.key(running)):
            raise guards.GuardError(f'this backup is from Webdoo {source or manifest["series"]}, newer than the '
                                    'one this site runs; update Webdoo first')
        for series in hops:
            if not self.driver.has_series(series, upgrade=True):
                raise guards.GuardError(f'OpenUpgrade for {series} is not available on this server')

        def job(step):
            step('backup')
            previous = self._generations()
            backup = self._backup('before-rollback', previous, protect=(backup_id,))
            try:
                step('stop', self._recovery(backup, previous))
                self.driver.stop_web()
                gens = (manifest.get('generations') or {}) if not hops else {}
                if gens.get('modules') and (Path(self.config.modules_dir) / gens['modules']).is_dir():
                    self.modules.activate(gens['modules'])
                if gens.get('pydeps') and (Path(self.config.pydeps_dir) / gens['pydeps']).is_dir():
                    self.pydeps.activate(gens['pydeps'])
                step('restore')
                self.backups.restore(backup_id)
                if copy:
                    self.postgres.stop_crons()     # until ``neutralize`` ends, whatever happens to this server
                for series in hops:
                    step(f'openupgrade {series}')
                    self.driver.run_odoo(['-d', self.config.postgres.database, '-u', 'all'], series=series,
                                         upgrade=True)
                if not hops and source != running:
                    # La base es de otro release: se pone al día con el código que corre.
                    step('update database')
                    self.driver.run_odoo(['-d', self.config.postgres.database, '-u', 'all'])
                if copy:
                    # After the updates, which can bring modules and settings of their own,
                    # and before the site or a scheduled action runs.
                    step('switch off connections')
                    self.driver.run_odoo(['-d', self.config.postgres.database], command='neutralize')
                    self.postgres.start_housekeeping()
                if imported:
                    self.postgres.set_parameters({f'webdoo.import.{key}': value for key, value in imported.items()})
                step('start')
                self.driver.start_web()
                step('smoke test')
                self.smoke()
            except Exception:
                self._rollback(step, backup, previous)
                raise
            return {'restored': backup_id, 'backup': backup['id']}

        return self.jobs.start('rollback', job, {'backup': backup_id}, self.background)

    def import_backup(self, sha256, mode=None):
        """Copia a ``backups/`` un respaldo de Webdoo dejado en el outbox (``<sha>.tar``).

        A backup of another installation needs ``mode``: ``move`` (this is the
        site from now on) or ``copy`` (a test copy: restoring it switches off
        payments and the other connections). A backup of this installation is
        restored as it is.
        """
        if mode not in (None, *IMPORT_MODES):
            raise guards.GuardError(f'mode must be one of: {", ".join(IMPORT_MODES)}')
        import tarfile  # noqa: PLC0415
        sha = guards.check_sha(sha256)
        source = guards.inside(self.config.outbox_dir, f'{sha}.tar')
        from .storage import sha256_file  # noqa: PLC0415
        if sha256_file(source) != sha:
            raise guards.GuardError('backup does not match its sha256')
        staging = Path(self.config.backups_dir) / f'.import-{sha[:12]}'
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir()
        with tarfile.open(source) as tar:
            names = set(tar.getnames())
            if not names <= {'manifest.json', 'db.dump', 'filestore.tar.gz'}:
                raise guards.GuardError('unexpected files in the backup')
            tar.extractall(staging, filter='data')
        manifest = json.loads((staging / 'manifest.json').read_text())
        if manifest.get('format') != 'webdoo-backup':
            shutil.rmtree(staging)
            raise guards.GuardError('only Webdoo backups can be imported')
        manifest.pop('import', None)           # what was answered in another installation
        own = manifest.get('installation') == installation_id(self.config)
        if not own and not mode:
            shutil.rmtree(staging)
            raise guards.GuardError('this backup comes from another installation: say whether it is a move or a '
                                    'test copy (if Webdoo did not ask, update Webdoo first)')
        backup_id = self.backups.new_id('imported')
        if not own:
            manifest['import'] = {'mode': mode, 'id': backup_id, 'date': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()),
                                  'instance': str(manifest.get('instance') or '')}
            # Generations are numbered in each installation: gen-0002 there is not gen-0002 here.
            manifest['generations'] = {}
        manifest['instance'] = self.config.instance
        manifest['id'] = backup_id
        (staging / 'manifest.json').write_text(json.dumps(manifest, indent=1, sort_keys=True))
        staging.rename(guards.inside(self.config.backups_dir, manifest['id']))
        return manifest
