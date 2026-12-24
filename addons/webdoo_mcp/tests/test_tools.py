# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import re
from unittest.mock import patch

from odoo.exceptions import AccessDenied, AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.webdoo_mcp.tools import TOOLS, Tool, installed_tools, mcp_tool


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
        gates = set(self.env['webdoo.mcp.policy']._gate_fields())
        self.assertGreaterEqual(len(tools), 20)
        for name, tool in tools.items():
            with self.subTest(tool=name):
                self.assertRegex(name, r'^[a-z][a-z0-9_]{2,63}$')
                self.assertTrue(tool.description)
                self.assertEqual(tool.schema.get('type'), 'object')
                self.assertLessEqual(set(tool.gates), gates)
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

    def _tool(self, *gates):
        return Tool(name='pay_back', description='x', schema={'type': 'object'}, func=lambda env: {},
                    module='webdoo_mcp', gates=frozenset(gates))

    def test_money_is_its_own_permission(self):
        Policy = self.env['webdoo.mcp.policy']
        self.assertFalse(self.env.ref('webdoo_mcp.policy_administrators').gate_money,
                         "nobody gets it without choosing it")
        policy = Policy.create({'name': 'Editors', 'user_ids': [(4, self.internal.id)], 'all_tools': True,
                                'gate_irreversible': True})
        refund = self._tool('money')
        with self.assertRaisesRegex(AccessDenied, 'money'):
            Policy._check(self.internal, refund, {})
        Policy._check(self.internal, TOOLS['delete_records'], {'model': 'res.partner', 'ids': [1]})
        policy.write({'gate_irreversible': False, 'gate_money': True})
        Policy._check(self.internal, refund, {})
        with self.assertRaisesRegex(AccessDenied, 'irreversible'):
            Policy._check(self.internal, TOOLS['delete_records'], {'model': 'res.partner', 'ids': [1]})
        self.assertTrue(refund.to_mcp()['annotations']['destructiveHint'])

    def test_generic_tools_do_not_go_around_money(self):
        for tool, arguments in (
            ('create_record', {'model': 'payment.transaction', 'values': {}}),
            ('update_records', {'model': 'payment.transaction', 'ids': [1], 'values': {'state': 'done'}}),
            ('call_method', {'model': 'payment.transaction', 'method': 'action_refund', 'ids': [1]}),
            ('call_method', {'model': 'payment.refund.wizard', 'method': 'create', 'args': [{}]}),
            ('call_method', {'model': 'account.payment.register', 'method': 'action_create_payments', 'ids': [1]}),
            ('call_method', {'model': 'sale.order', 'method': 'payment_action_capture', 'ids': [1]}),
            ('call_method', {'model': 'sale.order', 'method': 'payment_action_void', 'ids': [1]}),
        ):
            with self.subTest(tool=tool, arguments=arguments):
                self.assertIn('money', self._gates(tool, **arguments))
        for tool, arguments in (
            ('search_read', {'model': 'payment.transaction'}),
            ('call_method', {'model': 'sale.order', 'method': 'action_confirm', 'ids': [1]}),
            ('call_method', {'model': 'payment.provider', 'method': 'action_view_refunds', 'ids': [1]}),
        ):
            with self.subTest(tool=tool, arguments=arguments):
                self.assertNotIn('money', self._gates(tool, **arguments))

    def test_unknown_gate_is_refused(self):
        """A tool made for a permission that this Webdoo does not have stays closed."""
        Policy = self.env['webdoo.mcp.policy']
        Policy.create({'name': 'Everything', 'user_ids': [(4, self.internal.id)], 'all_tools': True,
                       **dict.fromkeys(Policy._gate_fields().values(), True)})
        tool = self._tool('teleport')
        with self.assertRaisesRegex(AccessDenied, 'teleport'):
            Policy._check(self.internal, tool, {})
        with patch.dict(TOOLS, {tool.name: tool}):
            self.assertNotIn(tool.name, Policy._allowed_tools(self.internal))
            with self.assertLogs('odoo.addons.webdoo_mcp.models.webdoo_mcp', 'WARNING') as logs:
                self.env['webdoo.mcp.tool']._sync()
        self.assertIn('teleport', logs.output[0])
        with self.assertRaises(ValueError):
            mcp_tool('bad_gate', description='x', gates=('Not a name',), module='webdoo_mcp')

    def test_nobody_hands_out_a_permission_they_lack(self):
        Policy = self.env['webdoo.mcp.policy']
        save, update = TOOLS['mcp_save_policy'], TOOLS['update_records']
        own = Policy.create({'name': 'Own', 'user_ids': [(4, self.internal.id)], 'all_tools': True, 'gate_users': True})
        rich = Policy.create({'name': 'Rich', 'gate_money': True})
        for tool, arguments in (
            (save, {'policy_id': own.id, 'gates': ['users', 'money']}),
            (save, {'name': 'New', 'gates': ['money']}),
            (save, {'policy_id': rich.id, 'users': ['mcp_internal']}),
            (update, {'model': Policy._name, 'ids': own.ids, 'values': {'gate_money': True}}),
            (update, {'model': Policy._name, 'ids': rich.ids, 'values': {'user_ids': [[4, self.internal.id]]}}),
            (TOOLS['call_method'], {'model': Policy._name, 'method': 'write', 'ids': own.ids,
                                    'args': [{'gate_money': True}]}),
            (TOOLS['call_method'], {'model': Policy._name, 'method': 'copy', 'ids': rich.ids}),
            (TOOLS['call_method'], {'model': Policy._name, 'method': 'load',
                                    'args': [['name', 'gate_money'], [['x', '1']]]}),
        ):
            with self.subTest(tool=tool.name, arguments=arguments), self.assertRaisesRegex(AccessDenied, 'money'):
                Policy._check(self.internal, tool, arguments)
        Policy._check(self.internal, save, {'policy_id': own.id, 'gates': ['users']})
        Policy._check(self.internal, save, {'policy_id': rich.id, 'gates': []})
        own.gate_money = True
        Policy._check(self.internal, save, {'policy_id': rich.id, 'users': ['mcp_internal']})

    def test_policies_explain_their_permissions(self):
        result = TOOLS['mcp_list_policies'].func(self.env)
        self.assertEqual(result['gates']['money']['title'], 'Money')
        self.assertIn('refund', result['gates']['money']['description'])
        saved = TOOLS['mcp_save_policy'].func(self.env, name='Till', gates=['money'])['policies']
        policy = next(p for p in saved if p['name'] == 'Till')
        self.assertTrue(policy['gate_money'])
        self.assertFalse(policy['gate_users'])
        with self.assertRaisesRegex(ValueError, 'teleport'):
            TOOLS['mcp_save_policy'].func(self.env, name='x', gates=['teleport'])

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

    def _gates(self, tool, **arguments):
        return TOOLS[tool].required_gates(self.env, arguments)

    def test_gates_see_every_way_to_name_a_secret(self):
        """Reading, filtering and sorting by a secret field all need ``secrets``."""
        for arguments in (
            {'domain': [['password', '=like', 'a%']]},
            {'domain': ['|', ['name', '=', 'x'], ['user_ids.password', '!=', False]]},
            {'domain': [['user_ids', 'any', [['password', '=like', 'a%']]]]},
            {'order': 'name, signup_token desc'},
            {'fields': ['name', 'signup_token']},
        ):
            with self.subTest(arguments=arguments):
                self.assertIn('secrets', self._gates('search_read', model='res.partner', **arguments))
        for args, kwargs in (
            ([['name', 'api_key']], {}),
            ([], {'fields': ['api_key']}),
            ([[['api_key', '=like', 'a%']]], {}),
            ([], {'specification': {'user_ids': {'fields': {'password': {}}}}}),
            ([], {'groupby': ['api_key:day']}),
        ):
            with self.subTest(args=args, kwargs=kwargs):
                self.assertIn('secrets', self._gates('call_method', model='res.partner', method='read',
                                                     args=args, kwargs=kwargs))
        self.assertFalse(self._gates('search_read', model='res.partner', fields=['name'], order='name desc, id',
                                     domain=[['name', 'ilike', 'my password']]))
        self.assertFalse(self._gates('call_method', model='res.partner', method='message_post',
                                     kwargs={'body': 'Reset your password, please'}))

    def test_gates_follow_nested_commands(self):
        """Changing users, code or files through another record needs the same permissions."""
        command = [0, 0, {'login': 'x', 'password': 'y'}]
        values = {'name': 'x', 'user_ids': [command]}
        self.assertLessEqual({'users', 'secrets'}, self._gates('create_record', model='res.partner', values=values))
        self.assertLessEqual({'users', 'secrets'}, self._gates(
            'call_method', model='res.partner', method='create', args=[[values]]))
        self.assertIn('users', self._gates(
            'call_method', model='res.partner', method='create', args=[{'name': 'x'}],
            kwargs={'context': {'default_user_ids': [command]}}))
        self.assertIn('users', self._gates('update_records', model='res.partner', ids=[1],
                                           values={'child_ids': [[1, 5, {'user_ids': [[4, 2]]}]]}))
        self.assertIn('irreversible', self._gates('update_records', model='res.partner', ids=[1],
                                                  values={'child_ids': [[2, 5]]}))
        self.assertIn('users', self._gates('call_method', model='res.partner', method='load',
                                           args=[['name', 'user_ids/login'], [['a', 'b']]]))
        self.assertFalse(self._gates('update_records', model='res.partner', ids=[1],
                                     values={'child_ids': [[1, 5, {'name': 'x'}]], 'category_id': [[6, 0, [1]]]}))

    def test_gates_of_the_settings_screen(self):
        self.assertIn('code', self._gates('create_record', model='res.config.settings', values={'module_x': True}))
        self.assertIn('users', self._gates('call_method', model='res.config.settings', method='create',
                                           args=[{'group_x': True}]))

    def test_nested_editor_content_is_refused(self):
        page = self.env['website.page'].search([], limit=1)
        with self.assertRaisesRegex(ValueError, 'visual editor'):
            TOOLS['update_records'].func(self.env, 'ir.ui.view', page.view_id.ids,
                                         {'page_ids': [[1, page.id, {'arch': '<p/>'}]]})
        with self.assertRaisesRegex(ValueError, 'visual editor'):
            TOOLS['call_method'].func(self.env, 'website.page', 'load', args=[['.id', 'arch'], [[str(page.id), '<p/>']]])

    def test_secrets_are_never_returned(self):
        """AGENTS.md 2.6: only whether a secret is set, also with the ``secrets`` permission."""
        Param = self.env['ir.config_parameter']
        Param.set_str('webdoo_test.api_key', 'S3CRET')
        param = Param.search([('key', '=', 'webdoo_test.api_key')])
        read = TOOLS['read_records'].func(self.env, 'ir.config_parameter', param.ids, ['key', 'value'])
        self.assertEqual(read['records'][0]['value'], '(set)')
        call = TOOLS['call_method'].func(self.env, 'ir.config_parameter', 'get_str', args=['webdoo_test.api_key'])
        self.assertEqual(call['result'], '(set)')
        read = TOOLS['call_method'].func(self.env, 'ir.config_parameter', 'read', ids=param.ids)
        self.assertNotIn('S3CRET', str(read))
