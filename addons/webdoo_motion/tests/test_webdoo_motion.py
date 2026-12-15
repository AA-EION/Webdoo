# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import HttpCase, tagged
from odoo.tools.misc import file_path


@tagged('post_install', '-at_install')
class TestWebdooMotion(HttpCase):

    def test_generators_are_served_and_lazy(self):
        # the generators are shipped with the module and served locally
        self.assertTrue(file_path('webdoo_motion/static/lib/webdoo_motion.js'))
        response = self.url_open('/webdoo_motion/static/lib/webdoo_motion.js')
        self.assertEqual(response.status_code, 200)
        for scene in (b'code(', b'rose(', b'tribal(', b'flow(', b'truchet(', b'circuit('):
            self.assertIn(scene, response.content)
        # but never part of the frontend bundle: only pages that use it load it
        frontend = self.env['ir.qweb']._get_asset_bundle('web.assets_frontend', css=False, js=True)
        sources = ' '.join(f['url'] for f in frontend.files)
        self.assertIn('webdoo_motion/static/src/interactions/motion_background.js', sources)
        self.assertIn('webdoo_motion/static/src/interactions/motion_text.js', sources)
        self.assertNotIn('static/lib/webdoo_motion.js', sources)

    def test_snippets_render(self):
        for key, scene in (
            ('s_webdoo_motion_hero', 'code'),
            ('s_webdoo_motion_banner', 'truchet'),
            ('s_webdoo_motion_split', 'rose'),
        ):
            html = str(self.env['ir.qweb']._render('webdoo_motion.%s' % key))
            self.assertIn('data-webdoo-motion="%s"' % scene, html)
        snippets = str(self.env['ir.ui.view']._render_template('website.snippets'))
        for key in ('s_webdoo_motion_hero', 's_webdoo_motion_banner', 's_webdoo_motion_split'):
            self.assertIn('data-oe-snippet-key="%s"' % key, snippets)
