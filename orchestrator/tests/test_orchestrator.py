# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Pruebas del orquestador sin Docker ni Postgres reales.

    cd orchestrator && python -m unittest discover -s tests
"""
import hashlib
import io
import json
import shutil
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from webdoo_orchestrator import autotune, guards  # noqa: E402
from webdoo_orchestrator.api import make_handler  # noqa: E402
from webdoo_orchestrator.config import Config, Postgres, Systemd  # noqa: E402
from webdoo_orchestrator.drivers.base import Driver  # noqa: E402
from webdoo_orchestrator.drivers.docker import DockerDriver  # noqa: E402
from webdoo_orchestrator.drivers.systemd import SystemdDriver  # noqa: E402
from webdoo_orchestrator.engine import Engine  # noqa: E402
from webdoo_orchestrator.shared import signing  # noqa: E402
from webdoo_orchestrator.storage import Generations  # noqa: E402

SECRET = 's' * 40


def make_zip(module, version='20.0.1.0.0', python=(), versions=None):
    buffer = io.BytesIO()
    manifest = {'name': module, 'version': version, 'depends': ['website'], 'installable': True,
                'external_dependencies': {'python': list(python)}}
    if versions:
        manifest['webdoo'] = {'versions': versions}
    with zipfile.ZipFile(buffer, 'w') as z:
        z.writestr(f'{module}/__manifest__.py', repr(manifest))
        z.writestr(f'{module}/__init__.py', '')
    return buffer.getvalue()


class FakeDriver(Driver):
    def __init__(self, config, fail_on=None):
        super().__init__(config)
        self.calls = []
        self.fail_on = fail_on
        self.series_available = {'20.0', '21.0', '22.0'}

    def _do(self, name, *args):
        self.calls.append((name, *args))
        if self.fail_on == name:
            raise RuntimeError(f'{name} failed')

    def stop_web(self):
        self._do('stop')

    def start_web(self):
        self._do('start')

    def run_odoo(self, args, series=None, upgrade=False, timeout=None, version=None, release=None,
                 command=None):
        if command:
            self._do(command, tuple(args))
        else:
            self._do('run_odoo', tuple(args), series or version, upgrade)
        return ''

    def has_series(self, series, upgrade=False):
        return series in self.series_available

    def switch_series(self, series):
        self._do('switch', series)

    # versiones
    web = 'ghcr.io/aa-eion/webdoo:20.0.1'

    def image_for(self, version, release=None):
        return f'ghcr.io/aa-eion/webdoo:{version}'

    def has_version(self, version, release=None):
        return True

    def prepare_version(self, version, release=None):
        self._do('prepare', version)

    def switch_version(self, version, release=None):
        self._do('switch_version', version)
        self.web = self.image_for(version)

    def web_image(self):
        return self.web

    def cleanup_jobs(self):
        self._do('cleanup_jobs')


class FakeRunner:
    """pg_dump / pg_restore / psql / pip simulados."""

    def __init__(self):
        self.calls = []
        self.installed = 'base|20.0.1.3\nwebsite|20.0.1.1\n'

    def __call__(self, argv, env=None, timeout=None, input_data=None):
        self.calls.append(argv)
        if argv[0] == 'pg_dump':
            Path(argv[-1].split('=', 1)[1]).write_bytes(b'DUMP')
        if argv[0] == 'psql':
            sql = argv[-1]
            if 'to_regclass' in sql:
                return b't\n'
            if 'webdoo.instance' in sql:
                return b'acme\n'
            return self.installed.encode()
        return b''


class _Log(list):
    """Calls of the driver and the runner in one common order."""

    def __init__(self, order, kind):
        super().__init__()
        self.order, self.kind = order, kind

    def append(self, call):
        super().append(call)
        self.order.append((self.kind, call))


class OrchestratorCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.config = Config(
            instance='acme', state_dir=str(self.tmp / 'state'), modules_dir=str(self.tmp / 'modules'),
            pydeps_dir=str(self.tmp / 'pydeps'), outbox_dir=str(self.tmp / 'outbox'),
            filestore_dir=str(self.tmp / 'filestore'), backups_dir=str(self.tmp / 'backups'),
            postgres=Postgres(database='webdoo'),
        )
        (self.tmp / 'outbox').mkdir()
        (self.tmp / 'filestore' / 'webdoo').mkdir(parents=True)
        (self.tmp / 'filestore' / 'webdoo' / 'a.bin').write_bytes(b'attachment')
        self.runner = FakeRunner()

    def engine(self, fail_on=None):
        self.driver = FakeDriver(self.config, fail_on)
        engine = Engine(self.config, self.driver, runner=self.runner, background=False)
        engine.smoke = lambda timeout=0: True
        engine._installed = lambda: True
        return engine

    def stage(self, module, **kw):
        from webdoo_orchestrator.shared import package  # noqa: PLC0415
        data = make_zip(module, **kw)
        sha = package.sha256_of(data)
        (self.tmp / 'outbox' / f'{sha}.zip').write_bytes(data)
        return sha


class TestGuards(unittest.TestCase):
    def test_names_and_paths(self):
        self.assertEqual(guards.check_instance('acme-1'), 'acme-1')
        for bad in ('Acme', '../x', 'a', 'acme_1'):
            with self.assertRaises(guards.GuardError):
                guards.check_instance(bad)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(guards.GuardError):
                guards.inside(tmp, '../etc/passwd')
        self.assertEqual(guards.volume_name('acme-1', 'modules'), 'webdoo_acme_1_modules')
        with self.assertRaises(guards.GuardError):
            guards.check_volume('acme', 'postgres_data')
        with self.assertRaises(guards.GuardError):
            guards.check_labels('acme', {'webdoo.instance': 'other'})

    def test_server_postgres_is_refused(self):
        for host in ('localhost', '127.0.0.1', '/var/run/postgresql', '172.17.0.1', ''):
            with self.assertRaises(guards.GuardError, msg=host):
                guards.check_external_postgres(host, 5432)
        self.assertEqual(guards.check_external_postgres('db', 5432, allowed_hosts=('db',)), 'db')
        self.assertEqual(guards.check_external_postgres('10.20.30.40', 5432), '10.20.30.40')


class TestCompatibility(unittest.TestCase):
    def test_specs(self):
        from webdoo_orchestrator.shared import package, versions  # noqa: PLC0415
        self.assertTrue(versions.matches('>=20.0.3,<20.0.9', '20.0.5', '20.0'))
        self.assertFalse(versions.matches('>=20.0.3,!=20.0.5', '20.0.5'))
        self.assertFalse(versions.matches('>=20.0.3', '21.0.1', '20.0'))  # another series never matches
        self.assertTrue(versions.matches('>=20.0.3,<21.0', '20.0.40'))
        self.assertEqual(versions.check_spec('>20.0.4', '20.0'), '20.0.5')
        for bad in ('', '20.0.1', '<20.0.5', '>=20.0.5,<20.0.2', '>=20.0.x', '~20.0.1'):
            with self.assertRaises(ValueError, msg=bad):
                versions.check_spec(bad, '20.0')
        self.assertEqual(package.compat_problems('', '20.0'), [])
        self.assertTrue(package.compat_problems('', '20.0', required=True))
        self.assertEqual(package.compat_problems('>=20.0.2', '20.0', '20.0.2'), [])
        self.assertTrue(package.compat_problems('>=20.0.2', '20.0', '20.0.1'))


class TestImageGuards(unittest.TestCase):
    def test_only_webdoo_images(self):
        repos = ('ghcr.io/aa-eion/webdoo', 'ghcr.io/aa-eion/webdoo-orchestrator')
        guards.check_image('ghcr.io/aa-eion/webdoo:20.0.3', repos)
        guards.check_image('ghcr.io/aa-eion/webdoo:20.0.3@sha256:' + 'a' * 64, repos)
        guards.check_image('ghcr.io/aa-eion/webdoo-orchestrator:latest', repos)
        for ref in ('docker.io/library/alpine:3', 'ghcr.io/aa-eion/webdoo-evil:1', 'ghcr.io/aa-eion/webdoo',
                    'ghcr.io/aa-eion/webdoo@sha256:abc', 'ghcr.io/aa-eion/webdoo:../x'):
            with self.assertRaises(guards.GuardError, msg=ref):
                guards.check_image(ref, repos)

    def test_versions(self):
        self.assertEqual(guards.series_of('20.0.12'), '20.0')
        for bad in ('20.0', 'latest', '20.0.1.2', 'v20.0.1'):
            with self.assertRaises(guards.GuardError):
                guards.check_version(bad)


class TestAutotune(unittest.TestCase):
    def test_small_and_large_machines(self):
        small = autotune.compute(autotune.Resources(cpus=1, memory_mb=1024))
        self.assertEqual(small.workers, 0, 'threaded mode on 1 GB')
        big = autotune.compute(autotune.Resources(cpus=8, memory_mb=32768))
        self.assertEqual(big.workers, 17)
        self.assertGreater(big.pg_shared_buffers_mb, 1000)
        self.assertGreaterEqual(big.pg_max_connections, big.db_maxconn)
        external = autotune.compute(autotune.Resources(cpus=8, memory_mb=32768), bundled_postgres=False)
        self.assertEqual(external.pg_shared_buffers_mb, 0)
        self.assertGreaterEqual(external.limit_memory_soft, big.limit_memory_soft)
        self.assertIn('workers = 17', autotune.odoo_options(big))
        self.assertIn('shared_buffers', autotune.postgres_options(big))
        detected = autotune.detect()
        self.assertGreater(detected.memory_mb, 0)


class TestEngine(OrchestratorCase):
    def test_plan_rejects_tampering_and_wrong_series(self):
        engine = self.engine()
        sha = self.stage('my_module')
        plan = engine.plan([{'sha256': sha}])
        self.assertEqual(plan['packages'][0]['module'], 'my_module')
        with self.assertRaises(guards.GuardError):
            engine.plan([{'sha256': '0' * 64}])
        other = self.stage('old_module', version='19.0.1.0.0')
        with self.assertRaises(Exception):
            engine.plan([{'sha256': other}])
        (self.tmp / 'outbox' / f'{sha}.zip').write_bytes(make_zip('my_module', '20.0.1.0.1'))
        with self.assertRaises(guards.GuardError):
            engine.plan([{'sha256': sha}])

    def test_apply_installs_updates_and_keeps_backup(self):
        engine = self.engine()
        Generations(self.config.modules_dir).activate(Generations(self.config.modules_dir).create().name)
        plan = engine.plan([{'sha256': self.stage('my_module', python=['six'])}, {'sha256': self.stage('website_extra')}])
        self.runner.installed += 'website_extra|20.0.0.9.0\n'
        job = engine.apply(plan['id'])
        self.assertEqual(job['state'], 'done', job['error'])
        self.assertEqual(job['result']['installed'], ['my_module'])
        self.assertEqual(job['result']['updated'], ['website_extra'])
        run = [c for c in self.driver.calls if c[0] == 'run_odoo'][0]
        self.assertEqual(run[1], ('-d', 'webdoo', '-u', 'website_extra', '-i', 'my_module'))
        current = Path(self.config.modules_dir) / 'current'
        self.assertTrue((current / 'my_module' / '__manifest__.py').exists())
        self.assertTrue(any(c[0].endswith('python3') or 'pip' in c for c in self.runner.calls))
        self.assertEqual(len(engine.backups.list()), 1)

    def test_scheduled_backup(self):
        engine = self.engine()
        Generations(self.config.modules_dir).activate(Generations(self.config.modules_dir).create().name)
        job = engine.scheduled_backup()
        self.assertEqual(job['state'], 'done', job['error'])
        backups = engine.backups.list()
        self.assertEqual([b['label'] for b in backups], ['scheduled'])
        # el último respaldo es reciente: nada que hacer
        self.assertIsNone(engine.scheduled_backup())
        # un día después, otro
        self.assertIsNotNone(engine.scheduled_backup(now=backups[0]['created'] + 25 * 3600))
        self.config.backup_every_hours = 0
        self.assertIsNone(engine.scheduled_backup(now=backups[0]['created'] + 99 * 3600))

    def test_first_scheduled_backup_waits_for_the_site(self):
        engine = self.engine()
        engine._installed = lambda: False
        self.assertIsNone(engine.scheduled_backup())
        self.assertFalse(engine.backups.list())

    def test_python_requirements_cannot_be_pip_options(self):
        engine = self.engine()
        for bad in ('--index-url=https://evil.example', 'git+https://evil.example/x', 'x @ https://evil.example/x'):
            with self.subTest(requirement=bad), self.assertRaisesRegex(ValueError, 'Python requirement'):
                engine.plan([{'sha256': self.stage('demo', python=(bad,))}])
        plan = engine.plan([{'sha256': self.stage('demo', python=('requests>=2',))}])
        self.assertEqual(engine.apply(plan['id'])['state'], 'done')
        pip = next(c for c in self.runner.calls if 'pip' in c)
        self.assertEqual(pip[-2:], ['--', 'requests>=2'])

    def test_an_interrupted_change_is_undone_at_the_next_start(self):
        engine = self.engine()
        engine.ensure_initialized()
        engine.driver._do = lambda name, *args: (_ for _ in ()).throw(KeyboardInterrupt) if name == 'run_odoo' else None
        plan = engine.plan([{'sha256': self.stage('demo')}])
        before = engine._generations()
        with self.assertRaises(KeyboardInterrupt):
            engine.apply(plan['id'])
        self.assertNotEqual(engine._generations(), before)
        restarted = self.engine()
        job = restarted.recover()
        self.assertEqual(job['state'], 'done', job['error'])
        self.assertEqual(restarted._generations(), before)
        self.assertEqual(self.driver.calls[0], ('cleanup_jobs',))
        self.assertEqual(self.driver.calls[-1], ('start',))
        self.assertIn('pg_restore', [c[0] for c in self.runner.calls])
        self.assertIsNone(self.engine().recover())

    def test_one_job_at_a_time_among_processes(self):
        """The command line and the server are different processes over the same state."""
        command_line, server = self.engine(), self.engine()
        command_line.jobs.save({'id': 'aa', 'state': 'running', 'recovery': {'backup': 'x'}})
        with command_line.jobs.running:
            self.assertTrue(server.jobs.running.locked())
            self.assertIsNone(server.recover(), 'a live job of another process is not interrupted')
            self.assertEqual(server.jobs.get('aa')['state'], 'running')
            with self.assertRaisesRegex(guards.GuardError, 'another job'):
                server.backup()
        self.assertFalse(server.jobs.running.locked())

    def test_restoring_a_backup_keeps_a_way_back(self):
        engine = self.engine()
        backup = engine.backup()['result']
        job = engine.rollback(backup['id'])
        self.assertEqual(job['state'], 'done', job['error'])
        labels = sorted(b['label'] for b in engine.backups.list())
        self.assertEqual(labels, ['before-rollback', 'manual'])
        self.assertNotIn('run_odoo', [c[0] for c in self.driver.calls])

        broken = self.engine(fail_on='start')
        job = broken.rollback(backup['id'])
        self.assertEqual(job['state'], 'failed')
        self.assertIn('rollback', [s['name'] for s in job['steps']])

    def deliver(self, **values):
        """A backup file of another installation in the outbox. Returns its hash."""
        filestore = io.BytesIO()
        with tarfile.open(fileobj=filestore, mode='w:gz') as tar:
            info = tarfile.TarInfo('filestore')
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        files = {'db.dump': b'DUMP', 'filestore.tar.gz': filestore.getvalue()}
        manifest = {'format': 'webdoo-backup', 'schemaVersion': 1, 'id': 'x', 'instance': "l'autre", 'series': '20.0',
                    'installation': 'another', 'generations': {'modules': 'gen-0001', 'pydeps': 'gen-0001'},
                    'files': {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}, **values}
        files['manifest.json'] = json.dumps(manifest).encode()
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as tar:
            for name, data in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        sha = hashlib.sha256(buffer.getvalue()).hexdigest()
        (self.tmp / 'outbox' / f'{sha}.tar').write_bytes(buffer.getvalue())
        return sha

    def test_importing_from_another_installation_asks_the_mode(self):
        engine = self.engine()
        # The same instance name on two servers is common: the name does not make it ours.
        for values in ({}, {'instance': 'acme'}, {'installation': None}, {'import': {'mode': 'move'}}):
            with self.assertRaisesRegex(guards.GuardError, 'another installation'):
                engine.import_backup(self.deliver(**values))
        with self.assertRaisesRegex(guards.GuardError, 'mode must be'):
            engine.import_backup(self.deliver(), 'other')
        self.assertEqual(engine.backups.list(), [])
        self.assertFalse(list((self.tmp / 'backups').glob('*')), 'nothing left behind')

        own = engine.status()['installation']
        self.assertEqual(engine.backup()['result']['installation'], own)
        manifest = engine.import_backup(self.deliver(installation=own))
        self.assertNotIn('import', manifest)
        self.assertEqual(self.engine().status()['installation'], own, 'it does not change')

    def _statements(self):
        return [argv[-1] for argv in self.runner.calls if argv[0] == 'psql']

    def test_a_test_copy_is_switched_off_before_it_starts(self):
        engine = self.engine()
        order = []
        self.runner.calls = _Log(order, 'sql')
        self.driver.calls = _Log(order, 'driver')
        backup = engine.import_backup(self.deliver(version='20.0.0'), 'copy')
        self.assertEqual(backup['generations'], {}, 'generations are numbered in each installation')
        job = engine.rollback(backup['id'])
        self.assertEqual(job['state'], 'done', job['error'])

        def position(kind, text):
            found = [i for i, (k, call) in enumerate(order) if k == kind and text in str(call)]
            self.assertTrue(found, f'{text!r} did not run')
            return found[0]
        steps = [position('sql', 'pg_restore'), position('sql', 'UPDATE ir_cron SET active = false'),
                 position('driver', "'run_odoo'"), position('driver', "'neutralize'"),
                 position('sql', 'autovacuum_job'), position('sql', 'webdoo.import.mode'), position('driver', "'start'")]
        self.assertEqual(steps, sorted(steps))
        answer = next(sql for sql in self._statements() if 'webdoo.import.mode' in sql)
        self.assertIn("('webdoo.import.mode', 'copy'", answer)
        self.assertIn("('webdoo.import.instance', 'l''autre'", answer)

        # Restored again from the list of backups, it is still a copy.
        self.driver.calls = []
        engine.rollback(backup['id'])
        self.assertIn(('neutralize', ('-d', 'webdoo')), self.driver.calls)

    def test_a_moved_site_keeps_its_connections(self):
        engine = self.engine()
        backup = engine.import_backup(self.deliver(), 'move')
        self.assertEqual(engine.rollback(backup['id'])['state'], 'done')
        self.assertNotIn('neutralize', [c[0] for c in self.driver.calls])
        self.assertFalse([sql for sql in self._statements() if 'ir_cron' in sql])
        self.assertTrue([sql for sql in self._statements() if "('webdoo.import.mode', 'move'" in sql])

    def test_a_copy_that_cannot_be_switched_off_does_not_start(self):
        engine = self.engine(fail_on='neutralize')
        backup = engine.import_backup(self.deliver(), 'copy')
        job = engine.rollback(backup['id'])
        self.assertEqual(job['state'], 'failed')
        self.assertIn('rollback', [s['name'] for s in job['steps']])
        self.assertEqual([c[0] for c in self.driver.calls].count('start'), 1, 'only the site that was there before')
        restores = [argv for argv in self.runner.calls if argv[0] == 'pg_restore']
        self.assertIn('before-rollback', str(restores[-1]))

    def test_failed_update_rolls_back(self):
        engine = self.engine(fail_on='run_odoo')
        modules = Generations(self.config.modules_dir)
        first = modules.create()
        modules.activate(first.name)
        plan = engine.plan([{'sha256': self.stage('my_module')}])
        job = engine.apply(plan['id'])
        self.assertEqual(job['state'], 'failed')
        self.assertEqual(modules.current_name(), first.name, 'modules switched back')
        self.assertTrue(any(c[0] == 'pg_restore' for c in self.runner.calls), 'database restored')
        self.assertEqual(self.driver.calls[-1][0], 'start')
        self.assertEqual((self.tmp / 'filestore' / 'webdoo' / 'a.bin').read_bytes(), b'attachment')

    def test_upgrade_requires_packages_for_every_extra_module(self):
        engine = self.engine()
        modules = Generations(self.config.modules_dir)
        gen = modules.create()
        modules.write_meta(gen, {'modules': {'my_module': {'version': '20.0.1.0.0'}}, 'python': []})
        modules.activate(gen.name)
        with self.assertRaisesRegex(guards.GuardError, 'my_module'):
            engine.upgrade('22.0')
        plan = engine.plan([{'sha256': self.stage('my_module', version='22.0.1.0.0')}], target_series='22.0')
        job = engine.upgrade('22.0', plan['id'])
        self.assertEqual(job['state'], 'done', job['error'])
        hops = [c[2] for c in self.driver.calls if c[0] == 'run_odoo']
        self.assertEqual(hops, ['21.0', '22.0'])
        self.assertEqual(engine.series(), '22.0')
        self.assertIn(('switch', '22.0'), self.driver.calls)

    def test_database_of_another_instance_is_refused(self):
        engine = self.engine()
        self.runner.__class__ = type('Other', (FakeRunner,), {
            '__call__': lambda s, argv, **kw: b'other\n' if 'webdoo.instance' in argv[-1] else FakeRunner.__call__(s, argv, **kw)})
        plan = engine.plan([{'sha256': self.stage('my_module')}])
        job = engine.apply(plan['id'])
        self.assertEqual(job['state'], 'failed')
        self.assertIn('belongs to instance', job['error'])
        self.assertFalse([c for c in self.driver.calls if c[0] == 'stop'])


def release(version, security=False, modules=None, min_orchestrator='1.0.0'):
    return {'format': 'webdoo-release', 'version': version, 'series': version.rsplit('.', 1)[0],
            'security': security, 'min_orchestrator': min_orchestrator,
            'modules': modules if modules is not None else {'base': '20.0.1.3', 'website': '20.0.1.2'},
            'source': {'asset': f'webdoo-{version}.tar.gz', 'sha256': 'a' * 64}}


class FakeGitHub:
    def __init__(self, infos, extra=()):
        self.infos = {i['version']: i for i in infos}
        self.extra = list(extra)

    def __call__(self, url, timeout=30):
        if url.startswith('https://api.github.com/'):
            items = [{'tag_name': f'v{v}', 'draft': False, 'prerelease': False, 'assets': [
                {'name': 'release.json', 'browser_download_url': f'https://github.com/r/{v}/release.json'},
                {'name': f'webdoo-{v}.tar.gz', 'browser_download_url': f'https://github.com/r/{v}/src.tgz'}]}
                for v in self.infos]
            return items + self.extra
        version = url.split('/')[-2]
        return self.infos[version]


class TestVersions(OrchestratorCase):
    def setUp(self):
        super().setUp()
        self.config.version = '20.0.1'

    def github(self):
        return FakeGitHub([release('20.0.2', security=True), release('20.0.3'), release('21.0.0'),
                           release('19.0.9')],
                          extra=[{'tag_name': 'v20.0.9', 'draft': True, 'assets': []},
                                 {'tag_name': 'orchestrator-v1.2.0', 'assets': []}])

    def test_check_finds_minor_security_and_major(self):
        engine = self.engine()
        result = engine.check_updates(fetch=self.github())
        self.assertEqual(result['current'], '20.0.1')
        self.assertEqual(result['latest'], '20.0.3')
        self.assertTrue(result['security'])
        self.assertEqual(result['major'], {'21.0': '21.0.0'})
        self.assertEqual([r['version'] for r in result['releases']], ['21.0.0', '20.0.3', '20.0.2'])
        self.assertEqual(engine._known_release('20.0.3')['source']['url'], 'https://github.com/r/20.0.3/src.tgz')

    def test_update_runs_only_changed_modules_and_pins(self):
        engine = self.engine()
        engine.ensure_initialized()
        self.assertEqual((self.tmp / 'modules' / 'webdoo-version').read_text().strip(), '20.0.1')
        engine.check_updates(fetch=self.github())
        job = engine.update()
        self.assertEqual(job['state'], 'done', job['error'])
        self.assertEqual(job['result']['updated'], ['website'])
        names = [c[0] for c in self.driver.calls]
        self.assertEqual(names, ['prepare', 'stop', 'run_odoo', 'switch_version', 'start'])
        self.assertIn(('run_odoo', ('-d', 'webdoo', '-u', 'website'), '20.0.3', False), self.driver.calls)
        self.assertEqual(engine.version(), '20.0.3')
        self.assertEqual((self.tmp / 'modules' / 'webdoo-version').read_text().strip(), '20.0.3')
        self.assertEqual(engine.backups.list()[0]['label'], 'before-20.0.3')

    def test_failed_update_goes_back_to_the_pinned_version(self):
        engine = self.engine(fail_on='run_odoo')
        engine.ensure_initialized()
        engine.check_updates(fetch=self.github())
        job = engine.update('20.0.2')
        self.assertEqual(job['state'], 'failed')
        self.assertEqual(engine.version(), '20.0.1')
        self.assertIn(('switch_version', '20.0.1'), self.driver.calls)

    def test_modules_declare_the_releases_they_support(self):
        engine = self.engine()
        Generations(self.config.modules_dir).activate(Generations(self.config.modules_dir).create().name)
        # The package must accept the release that runs it (20.0.1).
        too_new = self.stage('my_module', versions='>=20.0.2')
        with self.assertRaisesRegex(Exception, 'supports Webdoo >=20.0.2, this instance runs 20.0.1'):
            engine.plan([{'sha256': too_new}])
        plan = engine.plan([{'sha256': self.stage('my_module', versions='>=20.0.1,<20.0.3')}])
        self.assertEqual(plan['packages'][0]['versions'], '>=20.0.1,<20.0.3')
        job = engine.apply(plan['id'])
        self.assertEqual(job['state'], 'done', job['error'])
        engine.check_updates(fetch=self.github())
        # 20.0.3 is outside its range: no update until a compatible release is uploaded.
        with self.assertRaisesRegex(guards.GuardError, r'my_module \(>=20.0.1,<20.0.3\)'):
            engine.update('20.0.3')
        job = engine.update('20.0.2')
        self.assertEqual(job['state'], 'done', job['error'])

    def test_update_guards(self):
        engine = self.engine()
        engine.check_updates(fetch=FakeGitHub([release('20.0.2', min_orchestrator='9.0.0'), release('21.0.0')]))
        for version, message in (('21.0.0', 'another series'), ('20.0.1', 'not newer'),
                                 ('20.0.7', 'not a known release'), ('20.0.2', 'needs orchestrator')):
            with self.assertRaisesRegex(guards.GuardError, message):
                engine.update(version)
        self.config.version = ''
        with self.assertRaisesRegex(guards.GuardError, 'development build'):
            self.engine().update('20.0.2')

    def test_major_upgrade_uses_the_known_release(self):
        engine = self.engine()
        engine.check_updates(fetch=self.github())
        job = engine.upgrade('21.0')
        self.assertEqual(job['state'], 'done', job['error'])
        self.assertEqual(engine.version(), '21.0.0')
        self.assertIn(('run_odoo', ('-d', 'webdoo', '-u', 'all'), '21.0', True), self.driver.calls)
        self.assertIn(('switch_version', '21.0.0'), self.driver.calls)

    def test_automatic_updates_follow_the_policy(self):
        self.config.auto_update = 'security'
        engine = self.engine()
        engine.check_updates = lambda fetch=None: TestVersions.check(engine, self.github())
        self.assertEqual(engine.scheduled_check(now=10 ** 10)['kind'], 'update')
        self.assertEqual(engine.version(), '20.0.3')
        self.config.auto_update = 'off'
        self.config.version = '20.0.1'
        (self.tmp / 'state' / 'state.json').unlink()
        (self.tmp / 'state' / 'updates.json').unlink()
        engine = self.engine()
        engine.check_updates = lambda fetch=None: TestVersions.check(engine, self.github())
        self.assertEqual(engine.scheduled_check(now=10 ** 10)['latest'], '20.0.3')
        self.assertEqual(engine.version(), '20.0.1')

    def test_no_self_update_while_a_job_runs(self):
        engine = self.engine()
        engine.driver.self_update = lambda: self.driver.calls.append(('self_update',))
        with engine.jobs.running:
            self.assertIsNone(engine.scheduled_check())
        self.assertNotIn(('self_update',), self.driver.calls)

    def test_failed_check_waits_an_hour(self):
        engine = self.engine()

        def offline(url, timeout=30):
            raise OSError('no network')
        engine.check_updates = lambda fetch=None: Engine.check_updates(engine, fetch=offline)
        with self.assertRaises(OSError):
            engine.scheduled_check(now=10 ** 9)
        self.assertIsNone(engine.scheduled_check(now=10 ** 9 + 600))
        with self.assertRaises(OSError):
            engine.scheduled_check(now=10 ** 9 + 3700)

    @staticmethod
    def check(engine, fetch):
        return Engine.check_updates(engine, fetch=fetch)

    def test_reconcile_puts_the_web_back_on_the_pinned_version(self):
        engine = self.engine()
        self.driver.web = 'ghcr.io/aa-eion/webdoo:20.0.0'
        self.config.mode = 'docker'
        self.assertEqual(engine.reconcile(), '20.0.1')
        self.assertEqual(self.driver.web, 'ghcr.io/aa-eion/webdoo:20.0.1')
        self.assertIsNone(engine.reconcile())


class TestApi(OrchestratorCase):
    def test_signed_requests_only(self):
        from http.server import ThreadingHTTPServer  # noqa: PLC0415
        engine = self.engine()
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(engine, SECRET))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_address[1]}'

        def call(method, path, body=b'', headers=None):
            request = urllib.request.Request(base + path, data=body if method == 'POST' else None, method=method,
                                             headers=headers or {})
            try:
                with urllib.request.urlopen(request) as response:
                    return response.status, json.loads(response.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        self.assertEqual(call('GET', '/v1/health')[0], 200)
        self.assertEqual(call('GET', '/v1/status')[0], 401)
        headers = signing.sign(SECRET, 'GET', '/v1/status')
        status, data = call('GET', '/v1/status', headers=headers)
        self.assertEqual((status, data['instance']), (200, 'acme'))
        self.assertEqual(call('GET', '/v1/status', headers=headers)[0], 401, 'replayed nonce')
        body = json.dumps({'packages': [{'sha256': self.stage('my_module')}]}).encode()
        headers = signing.sign(SECRET, 'POST', '/v1/plan', body)
        self.assertEqual(call('POST', '/v1/plan', body + b' ', headers)[0], 401, 'body changed')
        headers = signing.sign(SECRET, 'POST', '/v1/plan', body)
        status, plan = call('POST', '/v1/plan', body, headers)
        self.assertEqual(status, 200)
        bad = json.dumps({'packages': [{'sha256': '../../etc'}]}).encode()
        self.assertEqual(call('POST', '/v1/plan', bad, signing.sign(SECRET, 'POST', '/v1/plan', bad))[0], 400)
        old = signing.sign(SECRET, 'GET', '/v1/status', timestamp=1)
        self.assertEqual(call('GET', '/v1/status', headers=old)[0], 401, 'stale timestamp')


class TestDockerDriver(OrchestratorCase):
    def test_job_container_is_locked_down(self):
        class API:
            def __init__(self):
                self.created = None

            def request(self, method, path, body=None, **kw):
                if path.startswith('/containers/json'):
                    return [{'Id': 'w1', 'Names': ['/webdoo-acme-web']}]
                if path == '/containers/w1/json':
                    return {'Id': 'w1', 'Config': {
                        'Image': 'webdoo:20.0', 'Env': ['A=1'], 'Entrypoint': ['/entrypoint.sh'], 'User': '1000',
                        'Labels': {'webdoo.instance': 'acme', 'webdoo.role': 'web'}},
                        'Mounts': [{'Type': 'volume', 'Name': 'webdoo_acme_modules', 'Destination': '/m', 'RW': False},
                                   {'Type': 'bind', 'Source': '/srv/s/db', 'Destination': '/run/secrets/db', 'RW': True}],
                        'NetworkSettings': {'Networks': {'egress': {}, 'internal': {}}}, 'HostConfig': {}}
                if path.startswith('/containers/create'):
                    self.created = body
                    return {'Id': 'j1'}
                if path.endswith('/wait'):
                    return {'StatusCode': 0}
                if '/logs' in path:
                    return b'ok'
                return None

        self.config.docker.web_container = 'webdoo-acme-web'
        api = API()
        driver = DockerDriver(self.config, api=api)
        driver.run_odoo(['-d', 'webdoo', '-u', 'x'])
        spec = api.created
        self.assertEqual(spec['Cmd'], ['-d', 'webdoo', '-u', 'x', '--stop-after-init', '--no-http'])
        driver.run_odoo(['-d', 'webdoo'], command='neutralize')
        self.assertEqual(api.created['Cmd'], ['neutralize', '-d', 'webdoo'])
        self.assertEqual(spec['HostConfig']['CapDrop'], ['ALL'])
        self.assertTrue(spec['HostConfig']['ReadonlyRootfs'])
        self.assertFalse(spec['HostConfig']['Privileged'])
        self.assertEqual(spec['Labels']['webdoo.role'], 'job')
        self.assertEqual(spec['HostConfig']['Mounts'][0]['Source'], 'webdoo_acme_modules')
        self.assertTrue(spec['HostConfig']['Mounts'][0]['ReadOnly'])
        self.assertNotIn('Binds', spec['HostConfig'])
        binds = [m for m in spec['HostConfig']['Mounts'] if m['Type'] == 'bind']
        self.assertEqual(binds, [{'Type': 'bind', 'Source': '/srv/s/db', 'Target': '/run/secrets/db', 'ReadOnly': True}])
        self.assertEqual(set(spec['NetworkingConfig']['EndpointsConfig']), {'egress', 'internal'},
                         'the database is on one of the networks of the web container')

    def test_new_version_brings_its_own_environment(self):
        class API:
            def request(self, method, path, body=None, **kw):
                return {'Config': {'Env': ['PATH=/old', 'WEBDOO_VERSION=20.0.1'], 'Cmd': ['odoo'],
                                   'Entrypoint': ['/entrypoint.sh'], 'Labels': {'version': '20.0.1'}}}

        driver = DockerDriver(self.config, api=API())
        spec = driver._clone_spec({
            'Image': 'sha256:old', 'HostConfig': {'Memory': 1}, 'NetworkSettings': {'Networks': {'a': {}, 'b': {}}},
            'Config': {'Env': ['PATH=/old', 'WEBDOO_VERSION=20.0.1', 'DB_HOST=db'], 'Cmd': ['odoo'],
                       'Entrypoint': ['/entrypoint.sh'], 'Labels': {'version': '20.0.1', 'webdoo.role': 'web'}},
        }, 'webdoo:20.0.2')
        self.assertEqual(spec['Env'], ['DB_HOST=db'])
        self.assertEqual(spec['Labels'], {'webdoo.role': 'web'})
        self.assertNotIn('Cmd', spec)
        self.assertEqual(set(spec['NetworkingConfig']['EndpointsConfig']), {'a', 'b'})

    def test_cleanup_removes_only_older_webdoo_images(self):
        deleted = []

        class API:
            def request(self, method, path, body=None, **kw):
                if method == 'DELETE':
                    deleted.append(path)
                    return None
                if path == '/images/json':
                    return [{'RepoTags': [f'ghcr.io/aa-eion/webdoo:{v}']} for v in ('20.0.1', '20.0.2', '20.0.3', '20.0.10')] \
                        + [{'RepoTags': ['postgres:16', 'other/webdoo:20.0.1']}, {'RepoTags': None}]
                return []

        DockerDriver(self.config, api=API()).cleanup_versions({'20.0.2', '20.0.3'})
        self.assertEqual(len(deleted), 1)
        self.assertIn('20.0.1', deleted[0])


class TestDockerPull(OrchestratorCase):
    class API:
        def __init__(self):
            self.calls = []

        def request(self, method, path, body=None, raw=False, **kw):
            self.calls.append((method, path))
            if path.startswith('/images/create'):
                return b'{"status":"Pulling"}\n{"status":"Digest: sha256:x"}\n'
            if path.startswith('/images/') and path.endswith('/json'):
                raise RuntimeError('404')
            return None

    def test_pull_is_limited_to_webdoo(self):
        api = self.API()
        driver = DockerDriver(self.config, api=api)
        digest = 'sha256:' + 'b' * 64
        ref = driver.image_for('20.0.4', {'image': f'ghcr.io/aa-eion/webdoo@{digest}'})
        self.assertEqual(ref, f'ghcr.io/aa-eion/webdoo:20.0.4@{digest}')
        driver.prepare_version('20.0.4', {'image': f'ghcr.io/aa-eion/webdoo@{digest}'})
        pulls = [p for m, p in api.calls if p.startswith('/images/create')]
        self.assertEqual(pulls, [f'/images/create?fromImage=ghcr.io%2Faa-eion%2Fwebdoo&tag=sha256%3A{"b" * 64}'])
        with self.assertRaises(guards.GuardError):
            driver.image_for('20.0.4', {'image': f'docker.io/evil/webdoo@{digest}'})
        with self.assertRaises(guards.GuardError):
            driver.pull('docker.io/library/alpine:3')
        self.config.docker.allow_pull = False
        with self.assertRaisesRegex(guards.GuardError, 'turned off'):
            driver.pull('ghcr.io/aa-eion/webdoo:20.0.4')


class TestSystemdDriver(OrchestratorCase):
    def test_an_update_runs_the_modules_of_the_new_version(self):
        root = self.tmp / 'root'
        (root / 'releases' / '20.0.2').mkdir(parents=True)
        self.config.systemd = Systemd(unit='webdoo@acme.service', user='webdoo-acme', root=str(root),
                                      odoo_config='/etc/webdoo/acme/odoo.conf')
        calls = []

        def runner(argv, env=None, timeout=0):
            calls.append((argv, env))
            return b''
        SystemdDriver(self.config, runner).run_odoo(['-u', 'website'], version='20.0.2')
        argv, env = calls[0]
        self.assertIn('/usr/sbin', env['PATH'].split(':'), 'runuser is there')
        addons = argv[argv.index('--addons-path') + 1].split(',')
        self.assertEqual(addons[:2], [f'{root}/releases/20.0.2/addons', f'{root}/releases/20.0.2/odoo/addons'])
        self.assertFalse([a for a in argv if '/current/' in a and 'modules' not in a])
        SystemdDriver(self.config, runner).run_odoo(['-d', 'webdoo'], version='20.0.2', command='neutralize')
        argv = calls[1][0]
        self.assertEqual(argv[argv.index(f'{root}/releases/20.0.2/odoo-bin') + 1], 'neutralize')
        self.assertNotIn('--no-http', argv)


if __name__ == '__main__':
    unittest.main()
