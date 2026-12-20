# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import HttpCase, tagged
from odoo.tools.misc import file_path


@tagged('post_install', '-at_install')
class TestWebdoo3D(HttpCase):

    def test_bundle_is_served_and_lazy(self):
        # the three.js bundle is shipped with the module and served locally
        self.assertTrue(file_path('webdoo_3d/static/lib/webdoo_3d.min.js'))
        self.assertTrue(file_path('webdoo_3d/static/lib/THREE_LICENSE'))
        response = self.url_open('/webdoo_3d/static/lib/webdoo_3d.min.js')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'export', response.content[-400:])
        # but never part of the frontend bundle: only pages that use it load it
        frontend = self.env['ir.qweb']._get_asset_bundle('web.assets_frontend', css=False, js=True)
        sources = ' '.join(f['url'] for f in frontend.files)
        self.assertIn('webdoo_3d/static/src/interactions/webdoo_3d.js', sources)
        self.assertNotIn('webdoo_3d.min.js', sources)

    def test_hero_snippet_renders(self):
        html = str(self.env['ir.qweb']._render('webdoo_3d.s_webdoo_3d_hero'))
        self.assertIn('data-webdoo3d="glass"', html)
        self.assertIn('s_webdoo_3d_hero', html)
        snippets = str(self.env['ir.ui.view']._render_template('website.snippets'))
        self.assertIn('data-oe-snippet-key="s_webdoo_3d_hero"', snippets)
