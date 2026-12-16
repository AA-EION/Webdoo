# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.webdoo_aeo.tools.markdown import html_to_markdown
from odoo.addons.webdoo_mcp.tools import TOOLS

ARCH = """<t t-name="test.webdoo_aeo"><t t-call="website.layout"><div id="wrap">
<section><h1>Ceramic studio</h1>
<p>We make <strong>stoneware</strong> in Bogotá since 2012. See <a href="/shop">the shop</a>.</p>
<h2>How long does shipping take?</h2><p>Three to five working days in Colombia.</p>
<ul><li>Mugs</li><li>Plates</li></ul>
<table><tr><th>Size</th><th>Price</th></tr><tr><td>Small</td><td>20</td></tr></table>
<img src="/web/image/website/1/logo" alt="A blue mug"/>
<form><input name="x"/></form>
</section></div></t></t>"""


def _call(env, name, **kwargs):
    return TOOLS[name].func(env, **kwargs)


@tagged('post_install', '-at_install')
class TestWebdooAeo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.website.write({'llms_txt': False, 'webdoo_aeo_llms_auto': True, 'webdoo_aeo_markdown': True,
                           'webdoo_aeo_block_answer': False})
        cls.page = cls.env['website.page'].create({
            'name': 'Studio', 'url': '/ceramic-studio-webdoo-aeo', 'type': 'qweb', 'key': 'test.webdoo_aeo',
            'website_id': cls.website.id, 'website_published': True, 'arch': ARCH,
            'website_meta_description': 'Stoneware made by hand in Bogotá.',
        })
        cls.designer = new_test_user(cls.env, 'aeo_designer', groups='base.group_user,website.group_website_designer')

    def test_markdown(self):
        md = html_to_markdown(self.page.arch_db, 'https://example.com', title='Studio')
        self.assertIn('# Ceramic studio', md)
        self.assertIn('**stoneware**', md)
        self.assertIn('[the shop](https://example.com/shop)', md)
        self.assertIn('## How long does shipping take?', md)
        self.assertIn('- Mugs', md)
        self.assertIn('| Size | Price |', md)
        self.assertIn('![A blue mug](https://example.com/web/image/website/1/logo)', md)
        self.assertNotIn('input', md)

    def test_llms_txt(self):
        text = self.website.with_context(website_id=self.website.id)._webdoo_aeo_llms_txt()
        self.assertTrue(text.startswith(f'# {self.website.name}'))
        self.assertIn('/ceramic-studio-webdoo-aeo.md): Stoneware made by hand in Bogotá.', text)
        self.website.llms_txt = '# Written by hand'
        self.assertEqual(self.website._webdoo_aeo_llms_txt(), '# Written by hand')

    def test_robots_rules(self):
        self.website.write({'webdoo_aeo_block_training': False, 'webdoo_aeo_block_answer': False})
        self.assertEqual(self.website._webdoo_aeo_robots_rules(), '')
        self.website.webdoo_aeo_block_training = True
        rules = self.website._webdoo_aeo_robots_rules()
        self.assertIn('User-agent: GPTBot', rules)
        self.assertNotIn('OAI-SearchBot', rules)

    def test_analysis(self):
        result = self.env['webdoo.seo.analysis'].with_context(website_id=self.website.id)._analyze(self.page)
        checks = {c['key']: c for c in result['checks'] if c['group'] == 'aeo'}
        self.assertEqual(checks['aeo_answers']['status'], 'good')
        self.assertEqual(checks['aeo_markdown']['status'], 'good')

    def test_health(self):
        self.website.webdoo_aeo_block_answer = True
        issues = self.env['webdoo.health']._run(self.website)
        self.assertTrue(any(i['category'] == 'aeo' and i['level'] == 'warning' for i in issues))
        check = self.env['webdoo.health'].create({'website_id': self.website.id})
        self.assertIn('aeo', check.line_ids.mapped('category'))

    def test_mcp_as_designer(self):
        env = self.env(user=self.designer)
        self.assertIn('llms_txt', _call(env, 'aeo_preview_llms_txt'))
        crawlers = _call(env, 'aeo_list_ai_crawlers')['crawlers']
        self.assertTrue(any(c['kind'] == 'answer' for c in crawlers))
        md = _call(env, 'aeo_get_page_markdown', url=self.page.url)
        self.assertIn('Three to five working days', md['markdown'])


@tagged('post_install', '-at_install')
class TestWebdooAeoHttp(HttpCase):

    def test_routes(self):
        website = self.env['website'].search([], limit=1)
        website.write({'llms_txt': False, 'webdoo_aeo_llms_auto': True, 'webdoo_aeo_markdown': True,
                       'webdoo_aeo_block_training': False})
        self.env['website.page'].create({
            'name': 'Studio', 'url': '/ceramic-studio-webdoo-aeo-http', 'type': 'qweb', 'key': 'test.webdoo_aeo',
            'website_id': website.id, 'website_published': True, 'arch': ARCH,
        })
        md = self.url_open('/ceramic-studio-webdoo-aeo-http.md')
        self.assertEqual(md.status_code, 200)
        self.assertIn('text/markdown', md.headers['Content-Type'])
        self.assertIn('## How long does shipping take?', md.text)
        self.assertNotIn('Sign in', md.text)
        html = self.url_open('/ceramic-studio-webdoo-aeo-http').text
        self.assertIn('href="/ceramic-studio-webdoo-aeo-http.md"', html)
        llms = self.url_open('/llms.txt')
        self.assertEqual(llms.status_code, 200)
        self.assertIn('/ceramic-studio-webdoo-aeo-http.md', llms.text)
        full = self.url_open('/llms-full.txt')
        self.assertIn('Three to five working days', full.text)
        website.webdoo_aeo_block_training = True
        self.assertIn('User-agent: GPTBot', self.url_open('/robots.txt').text)
