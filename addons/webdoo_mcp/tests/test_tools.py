# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import re

from odoo.exceptions import AccessDenied, AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.webdoo_mcp.tools import GATES, TOOLS, installed_tools


@tagged('post_install', '-at_install')
class TestWebdooMcpTools(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['webdoo.mcp.tool']._sync()
        cls.admin = cls.env.ref('base.user_admin')
        cls.internal = new_test_user(cls.env, 'mcp_internal', groups='base.group_user')
        cls.portal = new_test_user(cls.env, 'mcp_portal', groups='base.group_portal')

    def test_every_tool_is_well_formed(self):
        """Cobertura: cada herramienta instalada tiene nombre, descripción, esquema y gates válidos."""
        tools = installed_tools(self.env)
        self.assertGreaterEqual(len(tools), 20)
        for name, tool in tools.items():
            with self.subTest(tool=name):
                self.assertRegex(name, r'^[a-z][a-z0-9_]{2,63}$')
                self.assertTrue(tool.description)
                self.assertEqual(tool.schema.get('type'), 'object')
                self.assertLessEqual(set(tool.gates), set(GATES))
                for required in tool.schema.get('required', ()):
                    self.assertIn(required, tool.schema.get('properties', {}))
                self.assertTrue(re.fullmatch(r'[a-z0-9_]+', tool.module))
        synced = self.env['webdoo.mcp.tool'].search([]).mapped('name')
        self.assertEqual(sorted(synced), sorted(tools))

    def test_orm_tools_cover_every_model(self):
        """Las herramientas genéricas llegan a cualquier modelo que el usuario pueda leer."""
        result = TOOLS['list_models'].func(self.env)
        names = {m['model'] for m in result['models']}
        for model in ('res.partner', 'website.page', 'website.menu', 'ir.ui.view', 'webdoo.module.package'):
            self.assertIn(model, names)
        rows = TOOLS['search_read'].func(self.env, 'website.page', fields=['url'], limit=5)
        self.assertGreaterEqual(rows['total'], 1)

    def test_default_policies(self):
        Policy = self.env['webdoo.mcp.policy']
        admin_tools = Policy._allowed_tools(self.admin)
        self.assertIn('delete_records', admin_tools)
        internal_tools = Policy._allowed_tools(self.internal)
        self.assertIn('search_read', internal_tools)
        self.assertNotIn('create_record', internal_tools)
        self.assertFalse(Policy._allowed_tools(self.portal), "portal policy is off by default")

    def test_gates(self):
        Policy = self.env['webdoo.mcp.policy']
        policy = Policy.create({'name': 'Editors', 'user_ids': [(4, self.internal.id)], 'all_tools': True})
        search_read = TOOLS['search_read']
        Policy._check(self.internal, search_read, {'model': 'res.partner'})
        with self.assertRaisesRegex(AccessDenied, 'secrets'):
            Policy._check(self.internal, search_read, {'model': 'ir.config_parameter'})
        with self.assertRaisesRegex(AccessDenied, 'secrets'):
            Policy._check(self.internal, search_read, {'model': 'res.partner', 'fields': ['api_key']})
        with self.assertRaisesRegex(AccessDenied, 'irreversible'):
            Policy._check(self.internal, TOOLS['delete_records'], {'model': 'res.partner', 'ids': [1]})
        with self.assertRaisesRegex(AccessDenied, 'users'):
            Policy._check(self.internal, TOOLS['update_records'], {'model': 'res.users', 'ids': [1], 'values': {}})
        with self.assertRaisesRegex(AccessDenied, 'code'):
            Policy._check(self.internal, TOOLS['website_set_custom_code'], {'head': '<script/>'})
        policy.gate_code = True
        Policy._check(self.internal, TOOLS['website_set_custom_code'], {'head': '<script/>'})
        with self.assertRaisesRegex(AccessDenied, 'irreversible'):
            Policy._check(self.internal, TOOLS['call_method'], {'model': 'ir.module.module', 'method': 'button_immediate_uninstall'})

    def test_tools_run_as_user(self):
        """Una herramienta no salta los permisos del usuario."""
        env = self.env(user=self.internal)
        with self.assertRaises(AccessError):
            TOOLS['search_read'].func(env, 'webdoo.module.package')

    def test_website_tools(self):
        created = TOOLS['website_create_page'].func(self.env, 'MCP test page', add_menu=True)
        page = self.env['website.page'].browse(created['page_id'])
        self.assertEqual(page.url, created['url'])
        TOOLS['website_set_page_properties'].func(self.env, page.id, {'is_published': True, 'website_meta_title': 'T'})
        self.assertTrue(page.is_published)
        data = TOOLS['website_get_page'].func(self.env, page.id)
        self.assertIn('MCP test page', [m['name'] for m in data['menus']])
        listed = TOOLS['website_list_pages'].func(self.env, search='MCP test')
        self.assertEqual([p['id'] for p in listed['pages']], [page.id])
        with self.assertRaises(ValueError):
            TOOLS['website_set_page_properties'].func(self.env, page.id, {'view_id': 1})
        TOOLS['website_delete_page'].func(self.env, page.id)
        self.assertFalse(page.exists())

    def test_call_method_refuses_private_methods(self):
        with self.assertRaises(AccessError):
            TOOLS['call_method'].func(self.env, 'res.partner', '_compute_display_name', ids=[1])
