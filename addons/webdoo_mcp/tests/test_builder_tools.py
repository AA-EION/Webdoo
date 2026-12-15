# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import TransactionCase, tagged

from odoo.addons.webdoo_mcp.tools import TOOLS
from odoo.addons.webdoo_mcp.tools.page_html import css_to_xpath


@tagged('post_install', '-at_install')
class TestWebdooMcpBuilderTools(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.env = cls.env(context=dict(cls.env.context, website_id=cls.website.id))
        page = TOOLS['website_create_page'].func(cls.env, name='MCP blocks')
        cls.page_id = page['page_id']

    def call(self, tool, /, **kwargs):
        return TOOLS[tool].func(self.env, **kwargs)

    def test_css_selectors(self):
        self.assertEqual(css_to_xpath('h1'), './/h1')
        self.assertIn("@id='x'", css_to_xpath('section#x'))
        self.assertIn('starts-with(@data-snippet', css_to_xpath('[data-snippet^=s_]'))
        with self.assertRaises(ValueError):
            css_to_xpath('a:hover')

    def test_blocks(self):
        catalog = {b['key'] for b in self.call('website_list_block_types')['blocks']}
        self.assertIn('website.s_text_image', catalog)
        self.call('website_insert_block', page_id=self.page_id, block_type='website.s_text_image')
        self.call('website_insert_block', page_id=self.page_id, html='<section class="s_x"><h2>Two</h2></section>',
                  position=0)
        blocks = self.call('website_list_blocks', page_id=self.page_id)['blocks']
        self.assertEqual([b['block_type'] for b in blocks], ['', 's_text_image'])
        self.call('website_set_text', page_id=self.page_id, index=1, selector='h2', text='Hello')
        self.call('website_set_animation', page_id=self.page_id, index=1, selector='h2', effect='slide',
                  direction='left', trigger='scroll', duration=2)
        h2 = self.call('website_get_block', page_id=self.page_id, index=1, selector='h2')
        self.assertEqual(h2['text'], 'Hello')
        self.assertIn('o_anim_slide_in', h2['attributes']['class'])
        self.assertIn('o_animate_on_scroll', h2['attributes']['class'])
        self.call('website_set_block_options', page_id=self.page_id, index=1, add_classes=['o_cc', 'o_cc2'],
                  attributes={'data-x': '1'}, style={'min-height': '40vh'})
        block = self.call('website_get_block', page_id=self.page_id, index=1)
        self.assertIn('o_cc2', block['attributes']['class'])
        self.assertEqual(block['attributes']['data-x'], '1')
        self.call('website_move_block', page_id=self.page_id, index=1, to=0)
        self.call('website_remove_block', page_id=self.page_id, index=1)
        self.assertEqual(len(self.call('website_list_blocks', page_id=self.page_id)['blocks']), 1)

    def test_unsafe_html_is_refused(self):
        self.call('website_insert_block', page_id=self.page_id, block_type='website.s_text_image')
        for kwargs in ({'attributes': {'onclick': 'alert(1)'}}, {'attributes': {'t-att-href': 'x'}},
                       {'attributes': {'href': 'javascript:alert(1)'}, 'selector': 'a'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.call('website_set_block_options', page_id=self.page_id, index=0, **kwargs)
        for html in ('<section><script>alert(1)</script></section>', '<section><t t-out="1"/></section>',
                     '<section><img src="x" onerror="alert(1)"/></section>'):
            with self.subTest(html=html), self.assertRaises(ValueError):
                self.call('website_insert_block', page_id=self.page_id, html=html)

    def test_design(self):
        self.call('website_set_design', colors={'o-color-1': '#112233'}, values={'font': 'Inter'},
                  header_template='hamburger')
        design = self.call('website_get_design')
        self.assertEqual(design['colors']['o-color-1'], '#112233')
        self.assertEqual(design['values']['font'], 'Inter')
        self.assertEqual(design['header_template'], 'hamburger')
        with self.assertRaises(ValueError):
            self.call('website_set_design', colors={'o-color-1': 'red;}body{'})
        with self.assertRaises(ValueError):
            self.call('website_set_design', values={'font': "x'; @import 'evil"})

    def test_site_tools(self):
        redirect = self.call('website_save_redirect', url_from='/old-mcp', url_to='/new-mcp')
        self.assertEqual(redirect['redirect_type'], '301')
        self.call('website_set_robots', llms_txt='# site')
        self.assertEqual(self.call('website_get_robots')['llms_txt'], '# site')
        saved = self.call('settings_set', values={'webdoo_page_cache_minutes': 7}) \
            if 'webdoo_page_cache_minutes' in self.env['res.config.settings']._fields else None
        if saved:
            self.assertEqual(saved['saved']['webdoo_page_cache_minutes'], 7)

    def test_users_and_policies(self):
        user = self.call('users_save', name='Editor MCP', email='editor-mcp@example.com', role='editor',
                         send_invitation=False)
        self.assertEqual(user['role'], 'editor')
        self.assertEqual(self.call('users_save', user_id=user['id'], role='designer')['role'], 'designer')
        policies = self.call('mcp_save_policy', name='Editors MCP', groups=['website.group_website_restricted_editor'],
                             tools=['website_set_text'], gates=[])['policies']
        self.assertIn('Editors MCP', [p['name'] for p in policies])
