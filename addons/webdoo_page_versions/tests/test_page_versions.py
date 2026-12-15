# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPageVersions(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.page = cls.env['website.page'].create({
            'name': 'Versioned', 'url': '/versioned', 'type': 'qweb', 'key': 'test.versioned',
            'website_id': cls.website.id,
            'arch': '<t t-name="test.versioned"><div class="oe_structure"><p>One</p></div></t>',
        })
        cls.Version = cls.env['website.page.version']

    def _age_versions(self):
        self.env.flush_all()
        self.env.cr.execute("UPDATE website_page_version SET create_date = create_date - interval '1 hour'")
        self.Version.invalidate_model(['create_date'])

    def _edit(self, text):
        self.page.view_id.with_context(website_id=self.website.id).write(
            {'arch': f'<t t-name="test.versioned"><div class="oe_structure"><p>{text}</p></div></t>'})

    def test_edit_keeps_previous_state_once_per_session(self):
        self._edit('Two')
        self._edit('Three')
        versions = self.Version.search([('view_key', '=', 'test.versioned')])
        self.assertEqual(len(versions), 1, "one version per editing session")
        self.assertIn('One', versions.arch['en_US'])
        self.assertEqual(versions.page_url, '/versioned')
        self.assertIn('Three', versions.comparison)

    def test_new_session_and_restore(self):
        self._edit('Two')
        first = self.Version.search([('view_key', '=', 'test.versioned')])
        self._age_versions()
        self._edit('Three')
        self.assertEqual(self.Version.search_count([('view_key', '=', 'test.versioned')]), 2)
        first.action_restore()
        self.assertIn('One', self.page.view_id.arch)
        # restoring kept what it replaced
        before_restore = self.Version.search([('view_key', '=', 'test.versioned'), ('reason', '=', 'restore')])
        self.assertIn('Three', before_restore.arch['en_US'])

    def test_translations_are_kept(self):
        self.env['res.lang']._activate_lang('es_ES')
        view = self.page.view_id
        view.update_field_translations('arch_db', {'es_ES': {'One': 'Uno'}})
        self._age_versions()
        self._edit('Two')
        version = self.Version.search([('view_key', '=', 'test.versioned')], limit=1)
        self.assertIn('Uno', version.arch['es_ES'])
        version.action_restore()
        self.assertIn('Uno', view.with_context(lang='es_ES').arch)

    def test_retention(self):
        with patch.object(type(self.Version), '_keep', lambda self: 2):
            for i in range(4):
                self.Version._snapshot(self.page.view_id, self.website, reason='manual')
        self.assertEqual(self.Version.search_count([('view_key', '=', 'test.versioned')]), 2)

    def test_module_updates_do_not_make_versions(self):
        self.page.view_id.with_context(install_mode=True, website_id=self.website.id).write(
            {'arch': '<t t-name="test.versioned"><p>Update</p></t>'})
        self.assertFalse(self.Version.search([('view_key', '=', 'test.versioned')]))

    def test_mcp_tools(self):
        from odoo.addons.webdoo_mcp.tools import TOOLS
        self._edit('Two')
        listed = TOOLS['website_list_page_versions'].func(self.env, page_id=self.page.id)
        self.assertEqual(len(listed['versions']), 1)
        TOOLS['website_restore_page_version'].func(self.env, version_id=listed['versions'][0]['id'])
        self.assertIn('One', self.page.view_id.arch)
