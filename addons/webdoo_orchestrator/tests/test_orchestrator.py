# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Webdoo gestionado: los paquetes van al orquestador real (en un hilo), firmados."""
import os
import shutil
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.webdoo_modules.tests.common import make_zip

ORCHESTRATOR = Path(__file__).resolve().parents[3] / 'orchestrator'
SECRET = 'k' * 48


def _fake_runner(installed):
    def runner(argv, env=None, timeout=None, input_data=None):
        if argv[0] == 'pg_dump':
            Path(argv[-1].split('=', 1)[1]).write_bytes(b'DUMP')
        if argv[0] == 'psql':
            sql = argv[-1]
            if 'to_regclass' in sql:
                return b'f\n'
            return installed.encode()
        return b''
    return runner


@tagged('post_install', '-at_install')
class TestManagedInstance(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sys.path.insert(0, str(ORCHESTRATOR))
        from webdoo_orchestrator.api import make_handler  # noqa: PLC0415
        from webdoo_orchestrator.config import Config  # noqa: PLC0415
        from webdoo_orchestrator.drivers.base import Driver  # noqa: PLC0415
        from webdoo_orchestrator.engine import Engine  # noqa: PLC0415

        class Driverless(Driver):
            def stop_web(self):
                pass

            def start_web(self):
                pass

            def run_odoo(self, args, series=None, upgrade=False, timeout=None):
                return ''

            def has_series(self, series, upgrade=False):
                return False

        cls.tmp = Path(tempfile.mkdtemp())
        config = Config(instance='acme', state_dir=str(cls.tmp / 'state'), modules_dir=str(cls.tmp / 'modules'),
                        pydeps_dir=str(cls.tmp / 'pydeps'), outbox_dir=str(cls.tmp / 'outbox'),
                        filestore_dir=str(cls.tmp / 'filestore'), backups_dir=str(cls.tmp / 'backups'))
        cls.engine = Engine(config, Driverless(config), runner=_fake_runner('base|20.0.1.3\n'))
        cls.engine.smoke = lambda timeout=0: True
        cls.engine.ensure_initialized()
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(cls.engine, SECRET))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        env = {
            'WEBDOO_RUNTIME': 'docker', 'WEBDOO_INSTANCE': 'acme', 'WEBDOO_OUTBOX': str(cls.tmp / 'outbox'),
            'WEBDOO_ORCHESTRATOR_URL': f'http://127.0.0.1:{cls.server.server_address[1]}',
            'WEBDOO_ORCHESTRATOR_TOKEN': SECRET,
        }
        cls.env_patch = patch.dict(os.environ, env)
        cls.env_patch.start()

    @classmethod
    def tearDownClass(cls):
        cls.env_patch.stop()
        cls.server.shutdown()
        sys.path.remove(str(ORCHESTRATOR))
        shutil.rmtree(cls.tmp, ignore_errors=True)
        super().tearDownClass()

    def _wait(self, job):
        for _i in range(50):
            job._refresh()
            if job.state != 'running':
                return
            time.sleep(0.1)

    def test_apply_goes_through_the_orchestrator(self):
        package = self.env['webdoo.module.package']._store(make_zip('webdoo_test_managed'), 'upload')
        action = package.action_apply()
        job = self.env['webdoo.orchestrator.job'].browse(action['res_id'])
        self.assertEqual(package.state, 'scheduled')
        self.assertTrue((self.tmp / 'outbox' / f'{package.sha256}.zip').exists())
        self._wait(job)
        self.assertEqual(job.state, 'done', job.error)
        self.assertEqual(package.state, 'applied')
        self.assertTrue((self.tmp / 'modules' / 'current' / 'webdoo_test_managed' / '__manifest__.py').exists())

    def test_status_backup_and_bad_secret(self):
        status = self.env['webdoo.orchestrator.status'].create({})
        self.assertEqual(status.series, '20.0')
        action = status.action_backup()
        job = self.env['webdoo.orchestrator.job'].browse(action['res_id'])
        self._wait(job)
        self.assertEqual(job.state, 'done', job.error)
        with patch.dict(os.environ, {'WEBDOO_ORCHESTRATOR_TOKEN': 'x' * 48}):
            from odoo.exceptions import UserError  # noqa: PLC0415
            with self.assertRaisesRegex(UserError, 'refused'):
                self.env['webdoo.orchestrator']._request('GET', '/v1/status')
