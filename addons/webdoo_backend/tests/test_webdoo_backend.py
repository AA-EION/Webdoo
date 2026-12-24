# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWebdooBackend(TransactionCase):

    def test_dashboard_data(self):
        data = self.env['webdoo.dashboard'].get_data()
        self.assertTrue(data['website']['id'])
        for key in ('pages', 'traffic', 'ai'):
            self.assertIn(key, data)
        self.assertGreaterEqual(data['pages']['total'], data['pages']['published'])

    def test_dashboard_is_first_menu(self):
        menu = self.env.ref('webdoo_backend.menu_webdoo_dashboard')
        first = self.env['ir.ui.menu'].search([('parent_id', '=', False)], limit=1)
        self.assertEqual(first, menu)
        self.assertFalse(self.env.ref('mail.menu_root_discuss').active)

    def test_no_chat_or_channels(self):
        Channel = self.env['discuss.channel']
        partner = self.env['res.partner'].create({'name': 'Visitor'})
        with self.assertRaises(UserError):
            Channel._get_or_create_chat(partners_to=partner.ids)
        with self.assertRaises(UserError):
            Channel._create_channel(name='general', group_id=False)
        with self.assertRaises(UserError):
            Channel._create_group(partners_to=partner.ids)

    def test_settings_without_absent_apps(self):
        # Settings must not offer to install apps that are not in the apps
        # list (ticking them did nothing), but keep those that are.
        arch = self.env['res.config.settings'].get_view(view_type='form')['arch']
        self.assertNotIn('module_website_livechat', arch)
        self.assertNotIn('module_auth_ldap', arch)
        self.assertIn('module_web_unsplash', arch)

    def test_settings_of_a_new_app(self):
        # Upgrading a module and changing the theme also update the apps list.
        Settings = self.env['res.config.settings']
        Module = self.env['ir.module.module']
        self.assertNotIn('module_website_livechat', Settings.get_view(view_type='form')['arch'])
        Module.create({'name': 'website_livechat', 'state': 'uninstalled'})
        Module.update_list()
        self.assertIn('module_website_livechat', Settings.get_view(view_type='form')['arch'])

    def test_no_call_home(self):
        self.assertFalse(self.env.ref('mail.ir_cron_module_update_notification').active)
        with patch('requests.post') as post:
            self.assertTrue(self.env['publisher_warranty.contract'].update_notification(cron_mode=False))
        post.assert_not_called()

    def test_chatter_still_works(self):
        partner = self.env['res.partner'].create({'name': 'Customer'})
        msg = partner.message_post(body='Note', message_type='comment', subtype_xmlid='mail.mt_note')
        self.assertIn(msg, partner.message_ids)


class TestCompressedTranslations(TransactionCase):

    def test_unpack_and_pot(self):
        import lzma
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from odoo.tools import config, webdoo_i18n
        from odoo.tools.misc import file_path

        plain = Path(file_path('website/i18n/es.po'))
        with tempfile.TemporaryDirectory() as tmp:
            packed = Path(tmp, 'es.po.xz')
            packed.write_bytes(lzma.compress(plain.read_bytes()))
            with patch.dict(config.options, {'data_dir': tmp}):
                out = webdoo_i18n.unpack(str(packed), 'website/i18n/es.po')
                self.assertEqual(Path(out).read_bytes(), plain.read_bytes())
                # a second call reuses the copy
                self.assertEqual(webdoo_i18n.unpack(str(packed), 'website/i18n/es.po'), out)
                # the decompressed copy can be opened like a module file
                self.assertEqual(file_path(out), out)
                self.assertTrue(webdoo_i18n.module_pot(out).endswith('website/i18n/website.pot'))
