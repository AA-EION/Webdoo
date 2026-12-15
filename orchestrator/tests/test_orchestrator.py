# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Pruebas del orquestador sin Docker ni Postgres reales.

    cd orchestrator && python -m unittest discover -s tests
"""
import io
import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from webdoo_orchestrator import autotune, guards  # noqa: E402
from webdoo_orchestrator.api import make_handler  # noqa: E402
from webdoo_orchestrator.config import Config, Postgres  # noqa: E402
from webdoo_orchestrator.drivers.base import Driver  # noqa: E402
from webdoo_orchestrator.drivers.docker import DockerDriver  # noqa: E402
from webdoo_orchestrator.engine import Engine  # noqa: E402
from webdoo_orchestrator.shared import signing  # noqa: E402
from webdoo_orchestrator.storage import Generations  # noqa: E402

SECRET = 's' * 40


def make_zip(module, version='20.0.1.0.0', python=()):
    buffer = io.BytesIO()
    manifest = {'name': module, 'version': version, 'depends': ['website'], 'installable': True,
                'external_dependencies': {'python': list(python)}}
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

    def run_odoo(self, args, series=None, upgrade=False, timeout=None):
        self._do('run_odoo', tuple(args), series, upgrade)
        return ''

    def has_series(self, series, upgrade=False):
        return series in self.series_available

    def switch_series(self, series):
        self._do('switch', series)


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
                        'Mounts': [{'Type': 'volume', 'Name': 'webdoo_acme_modules', 'Destination': '/m', 'RW': False}],
                        'NetworkSettings': {'Networks': {'webdoo_acme': {}}}, 'HostConfig': {}}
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
        self.assertEqual(spec['HostConfig']['CapDrop'], ['ALL'])
        self.assertTrue(spec['HostConfig']['ReadonlyRootfs'])
        self.assertFalse(spec['HostConfig']['Privileged'])
        self.assertEqual(spec['Labels']['webdoo.role'], 'job')
        self.assertEqual(spec['HostConfig']['Mounts'][0]['Source'], 'webdoo_acme_modules')
        self.assertTrue(spec['HostConfig']['Mounts'][0]['ReadOnly'])
        self.assertNotIn('Binds', spec['HostConfig'])


if __name__ == '__main__':
    unittest.main()
