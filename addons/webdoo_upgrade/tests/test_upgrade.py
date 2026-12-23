# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import base64
import hashlib
import io
import json
import tarfile
import zipfile
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.webdoo_modules.tests.common import make_zip
from odoo.addons.webdoo_orchestrator.tests.common import ManagedInstanceCase
from odoo.addons.webdoo_upgrade.mcp_tools import backup_restore_upload
from odoo.addons.webdoo_upgrade.wizard import webdoo_upgrade_plan
from odoo.addons.webdoo_upgrade.wizard.webdoo_backup_restore import inspect_backup


def make_backup(series='20.0', corrupt=False, extra=None, **values):
    filestore = io.BytesIO()
    with tarfile.open(fileobj=filestore, mode='w:gz') as tar:
        info = tarfile.TarInfo('filestore/ab/abcdef')
        info.size = 4
        tar.addfile(info, io.BytesIO(b'file'))
    files = {'db.dump': b'DUMP', 'filestore.tar.gz': filestore.getvalue()}
    manifest = {'format': 'webdoo-backup', 'schemaVersion': 1, 'id': 'x', 'instance': 'other', 'series': series,
                'files': {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}, **values}
    if corrupt:
        files['db.dump'] = b'TAMPERED'
    files['manifest.json'] = json.dumps(manifest).encode()
    files.update(extra or {})
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


@tagged('post_install', '-at_install')
class TestWebdooUpgrade(ManagedInstanceCase):

    def setUp(self):
        super().setUp()
        self.driver.calls.clear()

    def test_only_webdoo_backups(self):
        self.assertEqual(inspect_backup(make_backup())['series'], '20.0')
        self.assertEqual(inspect_backup(make_backup('19.0'))['series'], '19.0')
        odoo_zip = io.BytesIO()
        with zipfile.ZipFile(odoo_zip, 'w') as z:
            z.writestr('dump.sql', 'SELECT 1;')
            z.writestr('manifest.json', '{}')
        with self.assertRaisesRegex(UserError, 'Odoo backup'):
            inspect_backup(odoo_zip.getvalue())
        with self.assertRaisesRegex(UserError, 'corrupted'):
            inspect_backup(make_backup(corrupt=True))
        with self.assertRaisesRegex(UserError, 'exactly'):
            inspect_backup(make_backup(extra={'evil.sh': b'rm -rf /'}))
        with self.assertRaisesRegex(UserError, 'newer'):
            inspect_backup(make_backup('99.0'))
        with self.assertRaises(UserError):
            inspect_backup(b'not a backup')

    def test_restore_older_backup_is_migrated(self):
        wizard = self.env['webdoo.backup.restore'].create({
            'file': BinaryBytes(make_backup('19.0')), 'filename': 'site.tar', 'confirm': True})
        action = wizard.action_restore()
        self.assertEqual((action['res_model'], action['res_id']), (wizard._name, wizard.id))
        self.assertTrue(wizard.ask_mode)
        self.assertFalse(self.driver.calls, 'nothing starts before the answer')
        wizard.mode = 'move'
        action = wizard.action_restore()
        job = self.env['webdoo.orchestrator.job'].browse(action['res_id'])
        self._wait(job)
        self.assertEqual(job.state, 'done', job.error)
        self.assertIn(('run_odoo', ('-d', 'webdoo', '-u', 'all'), '20.0', True), self.driver.calls)
        self.assertNotIn('neutralize', [c[0] for c in self.driver.calls])

    def _restore(self, backup, **values):
        wizard = self.env['webdoo.backup.restore'].create({
            'file': BinaryBytes(backup), 'filename': 'site.tar', 'confirm': True, **values})
        action = wizard.action_restore()
        job = self.env['webdoo.orchestrator.job'].browse(action['res_id'])
        if action['res_model'] == job._name:
            self._wait(job)
            self.assertEqual(job.state, 'done', job.error)
        return action['res_model']

    def test_test_copy_is_switched_off(self):
        self._restore(make_backup(), mode='copy')
        self.assertEqual(self.driver.calls[-1], ('neutralize', ('-d', 'webdoo')))

    def test_own_backup_does_not_ask(self):
        installation = self.env['webdoo.orchestrator']._request('GET', '/v1/status')['installation']
        self.assertEqual(self._restore(make_backup(installation=installation)), 'webdoo.orchestrator.job')
        self.assertEqual(self._restore(make_backup(installation='another')), 'webdoo.backup.restore')
        self.assertNotIn('neutralize', [c[0] for c in self.driver.calls])

    def test_a_copy_needs_every_module(self):
        with self.assertRaisesRegex(UserError, 'x_not_here'):
            self._restore(make_backup(modules={'website': '1', 'x_not_here': '1'}), mode='copy')
        self.assertFalse(self.driver.calls)

    def test_a_copy_needs_a_recent_orchestrator(self):
        with patch.object(type(self.engine), 'status', lambda engine: {}), \
             self.assertRaisesRegex(UserError, 'Update it first'):
            self._restore(make_backup(), mode='copy')
        self.assertFalse(self.driver.calls)

    def test_mcp_asks_the_mode(self):
        backup = base64.b64encode(make_backup()).decode()
        with self.assertRaisesRegex(ValueError, "'move' or"):
            backup_restore_upload(self.env, backup, True)
        self.assertFalse(self.driver.calls)
        result = backup_restore_upload(self.env, backup, True, mode='copy')
        self._wait(self.env['webdoo.orchestrator.job'].search([('job_id', '=', result['job_id'])]))
        self.assertIn(('neutralize', ('-d', 'webdoo')), self.driver.calls)

    def test_upgrade_plan_needs_packages_for_extra_modules(self):
        self.assertFalse(webdoo_upgrade_plan.is_extra_module('website'))
        with patch.object(webdoo_upgrade_plan, 'is_extra_module', lambda name: name == 'webdoo_upgrade'):
            plan = self.env['webdoo.upgrade.plan'].create({'target_series': '21.0'})
            self.assertEqual(plan.line_ids.mapped('module'), ['webdoo_upgrade'])
            self.assertEqual(plan.line_ids.status, 'upload')
            self.assertFalse(plan.ready)
            with self.assertRaises(UserError):
                plan.action_start()
            self.assertEqual(plan.line_ids.action_upload()['context']['webdoo_target_series'], '21.0')
            self.env['webdoo.module.package']._store(
                make_zip('webdoo_upgrade', version='21.0.1.0.0'), 'upload', series='21.0')
            plan.action_refresh()
            self.assertEqual(plan.line_ids.status, 'ready')
            self.assertTrue(plan.ready)
