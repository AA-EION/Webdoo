# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Planes, actualizaciones, cambios de serie y vuelta atrás."""
import json
import logging
import os
import secrets
import shutil
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

from . import guards
from .shared import package as webdoo_package
from .storage import Backups, Generations, Postgres, install_packages, run

_logger = logging.getLogger(__name__)
PLAN_TTL = 3600
CORE_MODULES = {'base', 'web'}


class JobStore:
    """Trabajos en ``state_dir/jobs``; uno a la vez, en un hilo."""

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.running = threading.Lock()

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

        def step(name):
            job['steps'].append({'name': name, 'started': int(time.time())})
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

    def ensure_initialized(self):
        """Primera ejecución: generaciones vacías para que Webdoo arranque."""
        for gens in (self.modules, self.pydeps):
            if not gens.current_name():
                gen = gens.create(copy_current=False)
                gens.write_meta(gen, {'modules': {}, 'python': []})
                gens.activate(gen.name)

    # -- estado ----------------------------------------------------------
    def _state(self):
        path = self.state_dir / 'state.json'
        return json.loads(path.read_text()) if path.exists() else {'series': self.config.series}

    def _save_state(self, state):
        path = self.state_dir / 'state.json'
        path.write_text(json.dumps(state, indent=1))

    def series(self):
        return self._state()['series']

    def status(self):
        return {
            'instance': self.config.instance, 'mode': self.config.mode, 'series': self.series(),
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
            info = webdoo_package.inspect_zip(path, series=series)
            if info.sha256 != sha:
                raise guards.GuardError(f'package {sha[:12]} does not match its sha256')
            if info.module in modules or info.module in CORE_MODULES:
                raise guards.GuardError(f'module {info.module} cannot be in this plan')
            modules.add(info.module)
            items.append({'sha256': sha, 'module': info.module, 'version': info.version, 'python': info.python})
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
            info = webdoo_package.inspect_zip(path, series=plan['series'])
            if info.sha256 != item['sha256']:
                raise guards.GuardError(f'package {item["module"]} changed since the plan')
            packages.append((path, info))
        meta = install_packages(new_modules, packages)
        new_pydeps = None
        current_python = self.pydeps.read_meta().get('python', [])
        if sorted(meta['python']) != sorted(current_python):
            new_pydeps = self.pydeps.create(copy_current=False)
            if meta['python']:
                argv = [sys.executable, '-m', 'pip', 'install', '--no-cache-dir', '--disable-pip-version-check',
                        '--no-input', '--target', str(new_pydeps)]
                if self.config.pip_only_binary:
                    argv.append('--only-binary=:all:')
                self.runner([*argv, *meta['python']], env={'PATH': os.environ.get('PATH', ''), 'HOME': '/tmp'},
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
                        return True
            except Exception as e:  # noqa: BLE001
                last = e
            time.sleep(3)
        raise RuntimeError(f'Webdoo did not become healthy: {last}')

    def _rollback(self, step, backup, generations, series=None):
        step('rollback')
        try:
            self.driver.stop_web()
        except Exception:  # noqa: BLE001
            _logger.exception('could not stop web during rollback')
        if series:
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
            backup = self.backups.create('before-apply', self.series(), previous)
            step('prepare modules')
            new_modules, new_pydeps = self._new_generations(plan)
            installed = set(self.postgres.installed_modules())
            names = [p['module'] for p in plan['packages']]
            to_update = [n for n in names if n in installed]
            to_install = [n for n in names if n not in installed]
            try:
                step('stop')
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

    def upgrade(self, target_series, plan_id=None):
        """Cambio de serie (p. ej. 20.0 -> 22.0), saltando de una en una con OpenUpgrade."""
        current = self.series()
        target = guards.check_series(target_series)
        hops = self._hops(current, target)
        if not hops:
            raise guards.GuardError(f'{target} is not newer than {current}')
        for series in hops:
            if not self.driver.has_series(series, upgrade=True) or not self.driver.has_series(series):
                raise guards.GuardError(f'series {series} (and its OpenUpgrade) is not available on this server')
        plan = self._load_plan(plan_id) if plan_id else None
        if plan and plan['series'] != target:
            raise guards.GuardError('the plan is not for the target series')
        installed_extra = set(self.modules.read_meta()['modules'])
        missing = installed_extra - {p['module'] for p in (plan or {}).get('packages', [])}
        if missing:
            raise guards.GuardError(f'upload {target} packages for: {", ".join(sorted(missing))}')

        def job(step):
            self.postgres.check_owned(self.config.instance)
            step('backup')
            previous = self._generations()
            backup = self.backups.create(f'before-{target}', current, previous)
            new_modules = new_pydeps = None
            if plan:
                step('prepare modules')
                new_modules, new_pydeps = self._new_generations(plan)
            try:
                step('stop')
                self.driver.stop_web()
                if new_modules:
                    self.modules.activate(new_modules.name)
                if new_pydeps:
                    self.pydeps.activate(new_pydeps.name)
                for series in hops:
                    step(f'openupgrade {series}')
                    self.driver.run_odoo(['-d', self.config.postgres.database, '-u', 'all'], series=series, upgrade=True)
                step('switch code')
                self.driver.switch_series(target)
                self._save_state(dict(self._state(), series=target))
                step('start')
                self.driver.start_web()
                step('smoke test')
                self.smoke()
            except Exception:
                self._rollback(step, backup, previous, series=current)
                raise
            return {'from': current, 'to': target, 'backup': backup['id']}

        return self.jobs.start('upgrade', job, {'target': target, 'plan': plan_id}, self.background)

    def backup(self, label='manual'):
        def job(step):
            step('backup')
            return self.backups.create(label, self.series(), self._generations())
        return self.jobs.start('backup', job, {'label': label}, self.background)

    def scheduled_backup(self, now=None):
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
        try:
            return self.backup('scheduled')
        except guards.GuardError:
            return None

    def rollback(self, backup_id):
        _folder, manifest = self.backups.get(backup_id)
        current = self.series()
        hops = self._hops(manifest['series'], current)
        if hops is None:
            raise guards.GuardError('this backup is from a newer series than this instance')
        for series in hops:
            if not self.driver.has_series(series, upgrade=True):
                raise guards.GuardError(f'OpenUpgrade for {series} is not available on this server')

        def job(step):
            step('stop')
            self.driver.stop_web()
            gens = (manifest.get('generations') or {}) if not hops else {}
            if gens.get('modules') and (Path(self.config.modules_dir) / gens['modules']).is_dir():
                self.modules.activate(gens['modules'])
            if gens.get('pydeps') and (Path(self.config.pydeps_dir) / gens['pydeps']).is_dir():
                self.pydeps.activate(gens['pydeps'])
            step('restore')
            self.backups.restore(backup_id)
            for series in hops:
                step(f'openupgrade {series}')
                self.driver.run_odoo(['-d', self.config.postgres.database, '-u', 'all'], series=series, upgrade=True)
            step('start')
            self.driver.start_web()
            step('smoke test')
            self.smoke()
            return {'restored': backup_id}

        return self.jobs.start('rollback', job, {'backup': backup_id}, self.background)

    def import_backup(self, sha256):
        """Copia a ``backups/`` un respaldo de Webdoo dejado en el outbox (``<sha>.tar``)."""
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
        manifest['instance'] = self.config.instance
        manifest['id'] = time.strftime('%Y%m%dT%H%M%S') + '-imported'
        (staging / 'manifest.json').write_text(json.dumps(manifest, indent=1, sort_keys=True))
        staging.rename(guards.inside(self.config.backups_dir, manifest['id']))
        return manifest
