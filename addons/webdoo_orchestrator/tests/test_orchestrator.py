# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Webdoo gestionado: los paquetes van al orquestador real (en un hilo), firmados."""
import os
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.webdoo_modules.tests.common import make_zip

from .common import ManagedInstanceCase


@tagged('post_install', '-at_install')
class TestManagedInstance(ManagedInstanceCase):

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
            with self.assertRaisesRegex(UserError, 'refused'):
                self.env['webdoo.orchestrator']._request('GET', '/v1/status')

    def test_backup_list_and_one_click_restore(self):
        Backup = self.env['webdoo.backup']
        job = self.env['webdoo.orchestrator.job'].browse(Backup.action_backup_now()['res_id'])
        self._wait(job)
        self.assertEqual(job.state, 'done', job.error)
        Backup.action_refresh_backups()
        backups = Backup.search([])
        backup = backups.filtered(lambda b: b.label == 'manual')[:1]
        self.assertTrue(backup)
        self.assertTrue(backup.created)
        self.assertEqual(backup.kind, 'By hand')
        self.assertEqual(Backup._summary()['count'], len(backups))
        restore = self.env['webdoo.orchestrator.job'].browse(backup.action_restore()['res_id'])
        self.assertEqual(restore.kind, 'rollback')
        self._wait(restore)
        self.assertEqual(restore.state, 'done', restore.error)
        # a backup that is gone from the orchestrator leaves the list
        Backup._sync([])
        self.assertFalse(Backup.search([]))
