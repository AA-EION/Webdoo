# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import os
import tempfile
from unittest.mock import patch

from odoo import release
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes

from .common import make_zip


@tagged('post_install', '-at_install')
class TestWebdooPackages(TransactionCase):

    def test_upload_valid_zip_is_staged(self):
        data = make_zip(manifest_extra=", 'webdoo': {'source': 'github:acme/webdoo_demo'}")
        wizard = self.env['webdoo.module.upload'].create({'file': BinaryBytes(data), 'apply_now': False})
        wizard.action_upload()
        package = self.env['webdoo.module.package'].search([('module', '=', 'webdoo_demo')])
        self.assertEqual(package.state, 'staged')
        self.assertEqual(package.kind, 'install')
        self.assertTrue(os.path.exists(package.path()))
        source = self.env['webdoo.module.source'].search([('module', '=', 'webdoo_demo')])
        self.assertEqual((source.kind, source.location), ('github', 'acme/webdoo_demo'))
        # Subir el mismo zip otra vez no duplica.
        self.assertEqual(self.env['webdoo.module.package']._store(data, origin='upload'), package)
        path = package.path()
        package.unlink()
        self.assertFalse(os.path.exists(path))

    def test_reject_wrong_series_and_unsafe_zip(self):
        with self.assertRaisesRegex(UserError, 'this instance needs'):
            self.env['webdoo.module.package']._store(make_zip(version='1.0.1.0.0'), origin='upload')
        evil = make_zip(extra={'../evil.py': 'import os'})
        with self.assertRaisesRegex(UserError, 'unsafe path'):
            self.env['webdoo.module.package']._store(evil, origin='upload')

    def test_next_series_package_is_not_applied(self):
        series = self.env['webdoo.module.source'].next_series()
        data = make_zip(version=f'{series}.1.0.0')
        wizard = self.env['webdoo.module.upload'].with_context(webdoo_target_series=series).create(
            {'file': BinaryBytes(data)})
        self.assertFalse(wizard.apply_now)
        wizard.action_upload()
        package = self.env['webdoo.module.package'].search([('series', '=', series)])
        self.assertEqual(package.state, 'staged')

    def test_missing_dependency_blocks_apply(self):
        package = self.env['webdoo.module.package']._store(make_zip(depends=('module_that_does_not_exist',)),
                                                           origin='upload')
        with self.assertRaisesRegex(UserError, 'module_that_does_not_exist'):
            package.action_apply()

    def test_managed_instance_needs_orchestrator(self):
        package = self.env['webdoo.module.package']._store(make_zip(), origin='upload')
        # With webdoo_orchestrator installed the package goes to the outbox first:
        # use a scratch one, the default (/var/lib/webdoo) is not writable here.
        with tempfile.TemporaryDirectory() as outbox, \
                patch.dict(os.environ, {'WEBDOO_RUNTIME': 'docker', 'WEBDOO_OUTBOX': outbox}), \
                self.assertRaisesRegex(UserError, 'orchestrator'):
            package._webdoo_apply()

    def test_only_admin(self):
        user = self.env['res.users'].create({'name': 'u', 'login': 'webdoo_u', 'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})
        with self.assertRaises(UserError):
            self.env['webdoo.module.package'].with_user(user)._store(make_zip(), origin='upload')

    def test_series_helpers(self):
        Source = self.env['webdoo.module.source']
        self.assertEqual(Source.current_series(), release.serie)
        self.env['ir.config_parameter'].set_str('webdoo.next_series', '99.0')
        self.assertEqual(Source.next_series(), '99.0')
