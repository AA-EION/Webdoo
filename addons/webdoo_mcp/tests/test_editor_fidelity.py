# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""El MCP hace lo que el usuario hace en el editor visual, por el mismo camino, y nada más."""
from unittest.mock import patch

from odoo.exceptions import AccessDenied
from odoo.tests import TransactionCase, tagged

from odoo.addons.webdoo_mcp.tools import TOOLS


@tagged('post_install', '-at_install')
class TestEditorFidelity(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.env = cls.env(context=dict(cls.env.context, website_id=cls.website.id))
        cls.page_id = TOOLS['website_create_page'].func(
            cls.env, name='MCP fidelity', block_types=['website.s_text_image'])['page_id']
        cls.page = cls.env['website.page'].browse(cls.page_id)

    def call(self, tool, /, **kwargs):
        return TOOLS[tool].func(self.env, **kwargs)

    def test_saves_through_the_editor(self):
        """Cada cambio pasa por ir.ui.view.save, con el sitio y su idioma por defecto."""
        View = type(self.env['ir.ui.view'])
        original = View.save
        calls = []

        def spy(view, value, xpath=None):
            calls.append((view.env.context.get('website_id'), view.env.context.get('lang'),
                          view.env.context.get('delay_translations'), xpath))
            return original(view, value, xpath)

        with patch.object(View, 'save', spy):
            self.call('website_set_text', page_id=self.page_id, index=0, selector='h2', text='Saved like the editor')
        self.assertEqual(len(calls), 1)
        website_id, lang, delay, xpath = calls[0]
        self.assertEqual(website_id, self.website.id)
        self.assertEqual(lang, self.website.default_lang_id.code)
        self.assertTrue(delay)
        self.assertTrue(xpath and xpath.endswith(']'), "the area is addressed by its xpath, as data-oe-xpath")
        self.assertIn('Saved like the editor', self.page.view_id.arch)

    def test_no_free_html(self):
        self.assertNotIn('website_replace_block', TOOLS)
        self.assertNotIn('website_set_page_content', TOOLS)
        self.assertNotIn('html', TOOLS['website_insert_block'].schema['properties'])
        self.assertNotIn('sections_html', TOOLS['website_create_page'].schema['properties'])
        with self.assertRaisesRegex(ValueError, 'catalog'):
            self.call('website_insert_block', page_id=self.page_id, block_type='website.layout')

    def test_text_only_where_the_editor_lets_type(self):
        with self.assertRaisesRegex(ValueError, 'not text'):
            self.call('website_set_text', page_id=self.page_id, index=0, text='wipes the block')
        self.call('website_set_rich_text', page_id=self.page_id, index=0, selector='p',
                  html='Some <b>bold</b> and a <a href="/contactus">link</a>')
        p = self.call('website_get_block', page_id=self.page_id, index=0, selector='p')
        self.assertIn('<b>bold</b>', p['html'])
        for markup in ('<div class="row">x</div>', '<img src="/x.png"/>', '<script>1</script>',
                       '<a href="javascript:alert(1)">x</a>', '<b onclick="x()">x</b>'):
            with self.subTest(markup=markup), self.assertRaises(ValueError):
                self.call('website_set_rich_text', page_id=self.page_id, index=0, selector='p', html=markup)

    def test_protected_parts(self):
        self.call('website_set_block_options', page_id=self.page_id, index=0, selector='h2',
                  add_classes=['text-center'])
        # Una zona protegida del editor no se escribe.
        from odoo.addons.webdoo_mcp.tools.blocks import _doc  # noqa: PLC0415
        area = _doc(self.env, page_id=self.page_id)
        area.element(0, 'h2').set('class', 'o_not_editable')
        area.save()
        with self.assertRaisesRegex(ValueError, 'protected'):
            self.call('website_set_text', page_id=self.page_id, index=0, selector='h2', text='x')
        for kwargs in ({'attributes': {'data-snippet': 's_banner'}}, {'attributes': {'data-oe-model': 'x'}},
                       {'attributes': {'contenteditable': 'true'}}, {'remove_classes': ['s_text_image']},
                       {'add_classes': ['oe_structure']}, {'attributes': {'class': 'x'}}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, 'editor manages'):
                self.call('website_set_block_options', page_id=self.page_id, index=0, **kwargs)

    def test_inner_blocks_go_inside(self):
        inner = next(b for b in self.call('website_list_block_types')['blocks']
                     if b['kind'] == 'inner' and not b['forbid_sanitize'])
        with self.assertRaisesRegex(ValueError, 'inner block'):
            self.call('website_insert_block', page_id=self.page_id, block_type=inner['key'])
        with self.assertRaisesRegex(ValueError, 'section block'):
            self.call('website_insert_block', page_id=self.page_id, block_type='website.s_title', index=0)
        self.call('website_insert_block', page_id=self.page_id, block_type=inner['key'], index=0,
                  selector='div.row > div')
        block = self.call('website_get_block', page_id=self.page_id, index=0)
        self.assertIn(f'data-snippet="{inner["key"].split(".", 1)[1]}"', block['html'])

    def test_embed_code(self):
        self.assertEqual(TOOLS['website_set_embed_code'].gates, {'code'})
        self.call('website_insert_block', page_id=self.page_id, block_type='website.s_embed_code')
        index = len(self.call('website_list_blocks', page_id=self.page_id)['blocks']) - 1
        self.call('website_set_embed_code', page_id=self.page_id, index=index,
                  code='<div id="widget">hi</div><script>window.x = 1;</script>')
        arch = self.page.view_id.arch
        self.assertIn('s_embed_code_saved', arch)
        self.assertIn('window.x = 1;', arch)
        with self.assertRaisesRegex(ValueError, 'QWeb'):
            self.call('website_set_embed_code', page_id=self.page_id, index=index, code='<p t-out="1"/>')
        with self.assertRaisesRegex(ValueError, 'not an Embed Code'):
            self.call('website_set_embed_code', page_id=self.page_id, index=0, code='<p>x</p>', selector=None)

    def test_shared_area_copies_per_website(self):
        areas = {a['area']: a for a in self.call('website_list_areas')['shared_areas']}
        self.assertIn('footer', areas)
        generic = self.env['ir.ui.view'].browse(areas['footer']['view_id'])
        before = generic.arch
        self.call('website_insert_block', area='footer', block_type='website.s_title')
        if not generic.website_id:
            self.assertEqual(generic.arch, before, "the generic footer is copied for the website, not changed")
            specific = self.env['ir.ui.view'].search([('key', '=', generic.key), ('website_id', '=', self.website.id)])
            self.assertTrue(specific)
            self.assertIn('s_title', specific.arch)

    def test_record_fields(self):
        if 'blog.post' not in self.env:
            self.skipTest('website_blog is not installed')
        post = self.call('blog_save_post', blog_name='MCP blog', name='Fidelity')
        self.assertNotIn('content', TOOLS['blog_save_post'].schema['properties'])
        fields = {(f['model'], f['field']) for f in self.call('website_list_areas')['record_fields']}
        self.assertIn(('blog.post', 'content'), fields)
        target = {'model': 'blog.post', 'record_id': post['id'], 'field': 'content'}
        self.call('website_insert_block', block_type='website.s_title', **target)
        blocks = self.call('website_list_blocks', **target)['blocks']
        self.assertEqual(blocks[-1]['block_type'], 's_title')
        self.call('website_set_text', index=len(blocks) - 1, selector='h1, h2', text='Body by blocks', **target)
        self.assertIn('Body by blocks', self.env['blog.post'].browse(post['id']).content)

    def test_generic_tools_cannot_write_editor_content(self):
        view = self.page.view_id
        attempts = [
            ('update_records', {'model': 'website.page', 'ids': [self.page_id], 'values': {'arch': '<t/>'}}),
            ('update_records', {'model': 'ir.ui.view', 'ids': [view.id], 'values': {'arch_db': '<t/>'}}),
            ('create_record', {'model': 'ir.ui.view', 'values': {'name': 'x', 'type': 'qweb', 'arch': '<t/>'}}),
            ('call_method', {'model': 'ir.ui.view', 'method': 'save', 'ids': [view.id], 'args': ['<div/>', '/t']}),
            ('call_method', {'model': 'ir.ui.view', 'method': 'write', 'ids': [view.id], 'args': [{'arch': '<t/>'}]}),
            ('call_method', {'model': 'website.page', 'method': 'write', 'ids': [self.page_id],
                             'args': [{'arch': '<t/>'}]}),
        ]
        if 'blog.post' in self.env:
            post = self.call('blog_save_post', blog_name='MCP blog', name='Generic')
            attempts.append(('update_records', {'model': 'blog.post', 'ids': [post['id']],
                                                'values': {'content': '<p>raw</p>'}}))
        for tool, kwargs in attempts:
            with self.subTest(tool=tool, kwargs=kwargs), self.assertRaisesRegex(ValueError, 'editor'):
                self.call(tool, **kwargs)

    def test_call_method_positional_values_are_gated(self):
        gates = TOOLS['call_method'].required_gates(self.env, {
            'model': 'website', 'method': 'write', 'ids': [self.website.id],
            'args': [{'custom_code_head': '<script>1</script>'}]})
        self.assertIn('code', gates)

    def test_custom_blocks(self):
        saved = self.call('website_save_custom_block', page_id=self.page_id, index=0, name='MCP saved block')
        entry = next(b for b in saved['blocks'] if b['name'] == 'MCP saved block')
        self.call('website_insert_block', page_id=self.page_id, block_type=entry['key'])
        self.call('website_rename_custom_block', view_id=entry['view_id'], name='MCP renamed')
        self.call('website_delete_custom_block', view_id=entry['view_id'])
        self.assertNotIn(entry['key'], {b['key'] for b in self.call('website_list_block_types')['blocks']})


@tagged('post_install', '-at_install')
class TestPolicyGrants(TransactionCase):
    """Los permisos sensibles de una política no se suman a las herramientas de otra."""

    def test_gates_do_not_cross_policies(self):
        user = self.env['res.users'].create({
            'name': 'MCP mixed', 'login': 'mcp-mixed', 'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})
        Policy = self.env['webdoo.mcp.policy']
        Policy.search([]).active = False
        Tool = self.env['webdoo.mcp.tool']
        Policy.create({'name': 'Generic writes', 'user_ids': [(4, user.id)],
                       'tool_ids': [(6, 0, Tool.search([('name', '=', 'update_records')]).ids)]})
        Policy.create({'name': 'Code, read only', 'user_ids': [(4, user.id)], 'all_tools': True,
                       'readonly_only': True, 'gate_code': True})
        update = TOOLS['update_records']
        Policy._check(user, update, {'model': 'res.partner', 'ids': [1], 'values': {'name': 'x'}})
        with self.assertRaisesRegex(AccessDenied, 'code'):
            Policy._check(user, update, {'model': 'website', 'ids': [1], 'values': {'custom_code_head': 'x'}})
        self.assertNotIn('website_set_custom_code', Policy._allowed_tools(user))


@tagged('post_install', '-at_install')
class TestEditorDialogs(TransactionCase):
    """Opciones, video, mapa y formularios, como sus opciones y diálogos en el editor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.env = cls.env(context=dict(cls.env.context, website_id=cls.website.id))
        cls.page_id = TOOLS['website_create_page'].func(cls.env, name='MCP dialogs')['page_id']

    def call(self, tool, /, **kwargs):
        return TOOLS[tool].func(self.env, page_id=self.page_id, **kwargs)

    def insert(self, key):
        self.call('website_insert_block', block_type=key)
        return len(self.call('website_list_blocks')['blocks']) - 1

    def test_option_values(self):
        index = self.insert('website.s_text_image')
        values = TOOLS['website_list_option_values'].func(self.env)
        self.assertIn('data-scroll-background-ratio', values['data_attributes'])
        self.assertIn('--GoogleMap-height', values['styles'])
        self.call('website_set_block_options', index=index, add_classes=['o_cc', 'o_cc3', 'pt64', 'text-center'],
                  style={'border-radius': '8px', '--box-border-top-width': '1px'})
        for kwargs in ({'add_classes': ['my-own-class']}, {'attributes': {'data-made-up': '1'}},
                       {'attributes': {'srcset': 'x'}}, {'style': {'position': 'fixed'}}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, 'no option of the editor'):
                self.call('website_set_block_options', index=index, **kwargs)

    def test_video(self):
        from odoo.addons.webdoo_mcp.tools.media import video_element  # noqa: PLC0415
        _el, data = video_element('https://www.youtube.com/watch?v=jar2eqeMNjc&t=62', self.website,
                                 autoplay=True, loop=True)
        self.assertEqual(data['platform'], 'youtube')
        self.assertEqual(data['embed_url'], 'https://www.youtube.com/embed/jar2eqeMNjc?autoplay=1&enablejsapi=1'
                                            '&loop=1&mute=1&playlist=jar2eqeMNjc&rel=0&start=62')
        _el, vimeo = video_element('vimeo.com/395399735?autoplay=1#t=62', self.website)
        self.assertEqual(vimeo['embed_url'], 'https://player.vimeo.com/video/395399735?autoplay=1&muted=1&dnt=1'
                                             '&autopause=0#t=62')
        with self.assertRaises(ValueError):
            video_element('https://example.com/page', self.website)
        index = self.insert('website.s_text_image')
        self.call('website_set_video', index=index, url='https://youtu.be/xCvFZrrQq7k', hide_controls=True)
        block = self.call('website_get_block', index=index, selector='.media_iframe_video')
        self.assertIn('controls=0', block['html'])
        self.assertIn('data-platform="youtube"', block['html'])
        self.assertIn('<iframe', block['html'])

    def test_map(self):
        index = self.insert('website.s_map')
        result = self.call('website_set_map', index=index, address='Grand Place, Brussels', map_type='satellite',
                           zoom=16)
        self.assertEqual(result['src'], 'https://maps.google.com/maps?q=Grand%20Place%2C%20Brussels&t=k&z=16'
                                        '&ie=UTF8&iwloc=&output=embed')
        result = self.call('website_set_map', index=index, address='')
        self.assertEqual(result['src'], 'about:blank')

    def test_forms(self):
        index = self.insert('website.s_text_image')
        self.call('website_insert_block', block_type='website.s_website_form', index=index, selector='div.row > div')
        form = self.call('website_get_form', index=index)
        self.assertEqual(form['model'], 'mail.mail')
        labels = [f['label'] for f in form['fields']]
        self.assertIn('Your Email', labels)
        form = self.call('website_add_form_field', index=index, type='selection', label='Plan',
                         options=['Basic', 'Pro'], required=True, position=0)
        plan = form['fields'][0]
        self.assertEqual((plan['label'], plan['type'], plan['options'], plan['required']),
                         ('Plan', 'selection', ['Basic', 'Pro'], True))
        form = self.call('website_set_form_field', index=index, position=0, type='many2one', label='Your plan',
                         width='col-lg-6')
        self.assertEqual((form['fields'][0]['type'], form['fields'][0]['width']), ('many2one', 'col-lg-6'))
        html = self.call('website_get_block', index=index, selector='select')['html']
        self.assertIn('form-select s_website_form_input', html)
        form = self.call('website_set_form', index=index, success_mode='message', email_to='team@example.com',
                         mark='*', mark_fields='required')
        self.assertEqual(form['hidden_values'].get('email_to'), 'team@example.com')
        self.assertEqual(form['success_mode'], 'message')
        email = next(f for f in form['fields'] if f['label'] == 'Your Email')
        with self.assertRaisesRegex(ValueError, 'requires'):
            self.call('website_remove_form_field', index=index, position=email['position'])
        self.call('website_move_form_field', index=index, position=0, to=2)
        form = self.call('website_remove_form_field', index=index, position=2)
        self.assertNotIn('Your plan', [f['label'] for f in form['fields']])
        models = TOOLS['website_list_form_models'].func(self.env, model='mail.mail')
        self.assertIn('mail.mail', [m['model'] for m in models['actions']])
        self.assertTrue(models['fields'])
