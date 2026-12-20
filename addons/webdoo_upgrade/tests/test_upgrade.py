# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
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
from odoo.addons.webdoo_upgrade.wizard import webdoo_upgrade_plan
from odoo.addons.webdoo_upgrade.wizard.webdoo_backup_restore import inspect_backup


def make_backup(series='20.0', corrupt=False, extra=None):
    filestore = io.BytesIO()
    with tarfile.open(fileobj=filestore, mode='w:gz') as tar:
        info = tarfile.TarInfo('filestore/ab/abcdef')
        info.size = 4
        tar.addfile(info, io.BytesIO(b'file'))
    files = {'db.dump': b'DUMP', 'filestore.tar.gz': filestore.getvalue()}
    manifest = {'format': 'webdoo-backup', 'schemaVersion': 1, 'id': 'x', 'instance': 'other', 'series': series,
                'files': {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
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
        job = self.env['webdoo.orchestrator.job'].browse(action['res_id'])
        self._wait(job)
        self.assertEqual(job.state, 'done', job.error)
        self.assertIn(('run_odoo', ('-d', 'webdoo', '-u', 'all'), '20.0', True), self.driver.calls)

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
