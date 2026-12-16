# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json

from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.webdoo_mcp.tools import TOOLS
from odoo.addons.webdoo_seo.models.webdoo_seo_not_found import IGNORED_RE

ARCH = """<t t-name="test.webdoo_seo">
<t t-call="website.layout"><div id="wrap">
  <section><h1>Handmade coffee mugs</h1>
    <p>Our handmade coffee mugs are thrown on the wheel in a small studio and fired twice, so they keep coffee
       warm and last for years.</p>
    <h3>Skipped level</h3>
    <p>Read more about us <a href="/about-webdoo-seo">here</a> and <a href="/nowhere-webdoo-seo">our story</a>.</p>
    <img src="/web/image/website/1/logo" alt="Two handmade coffee mugs"/>
  </section>
  <section class="s_faq_collapse"><div class="accordion">
    <div class="accordion-item">
      <button class="accordion-button"><span>How long does shipping take?</span></button>
      <div class="accordion-collapse"><div class="accordion-body"><p>Three to five working days.</p></div></div>
    </div>
  </div></section>
</div></t></t>"""


def _call(env, name, **kwargs):
    return TOOLS[name].func(env, **kwargs)


@tagged('post_install', '-at_install')
class TestWebdooSeo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.env['webdoo.seo.not_found'].search([('url', 'like', 'webdoo-seo')]).unlink()
        cls.page = cls.env['website.page'].create({
            'name': 'Mugs', 'url': '/handmade-coffee-mugs-webdoo-seo', 'type': 'qweb', 'key': 'test.webdoo_seo',
            'website_id': cls.website.id, 'website_published': True, 'arch': ARCH,
            'website_meta_keywords': 'coffee mugs,ceramics',
        })
        cls.designer = new_test_user(cls.env, 'seo_designer', groups='base.group_user,website.group_website_designer')

    def test_analysis(self):
        result = self.env['webdoo.seo.analysis'].with_context(website_id=self.website.id)._analyze(self.page)
        self.assertEqual(result['keyphrase'], 'coffee mugs')
        checks = {c['key']: c for c in result['checks']}
        self.assertEqual(checks['keyphrase_url']['status'], 'good')
        self.assertEqual(checks['keyphrase_intro']['status'], 'good')
        self.assertEqual(checks['keyphrase_alt']['status'], 'good')
        self.assertEqual(checks['heading_order']['status'], 'improve')
        self.assertEqual(checks['link_text']['status'], 'improve')
        self.assertIn('FAQPage', result['structured_data'])
        self.assertTrue(0 <= result['score'] <= 100)

    def test_structured_data(self):
        self.website.company_id.social_github = 'https://github.com/example-webdoo-seo'
        self.website.webdoo_seo_organization_type = 'LocalBusiness'
        schemas = self.page.with_context(website_id=self.website.id)._get_jsonld_dict(is_detail_page=True)
        by_type = {s['@type']: s for s in schemas}
        self.assertIn('https://github.com/example-webdoo-seo', by_type['LocalBusiness']['sameAs'])
        self.assertIn('WebSite', by_type)
        self.assertIn('dateModified', by_type['WebPage'])
        self.assertEqual(by_type['FAQPage']['mainEntity'][0]['name'], 'How long does shipping take?')
        self.website.webdoo_seo_faq_schema = False
        schemas = self.page.with_context(website_id=self.website.id)._get_jsonld_dict(is_detail_page=True)
        self.assertNotIn('FAQPage', {s['@type'] for s in schemas})

    def test_auto_description(self):
        description = self.page._webdoo_seo_auto_description()
        self.assertTrue(description.startswith('Our handmade coffee mugs'))
        self.assertLessEqual(len(description), 155)

    def test_health(self):
        issues = self.env['webdoo.health']._run(self.website)
        broken = [i for i in issues if i.get('res_id') == self.page.id and 'nowhere-webdoo-seo' in i.get('detail', '')]
        self.assertTrue(broken)

    def test_not_found_and_redirect(self):
        NotFound = self.env['webdoo.seo.not_found']
        row = NotFound.create({'website_id': self.website.id, 'url': '/old-webdoo-seo', 'hits': 7})
        self.assertTrue(any(i['category'] == 'seo' and '/old-webdoo-seo' in i['detail']
                            for i in self.env['webdoo.health']._run(self.website)))
        result = _call(self.env(user=self.designer), 'seo_redirect_not_found', not_found_id=row.id, url_to='/')
        self.assertEqual(result['url_from'], '/old-webdoo-seo')
        self.assertFalse(row.exists())

    def test_ignored_paths(self):
        self.assertTrue(IGNORED_RE.search('/wp-login.php'))
        self.assertTrue(IGNORED_RE.search('/web/static/x.js'))
        self.assertFalse(IGNORED_RE.search('/old-products'))

    def test_indexnow_payload(self):
        self.website.write({'domain': 'https://example-webdoo-seo.com', 'webdoo_seo_indexnow': True})
        self.assertTrue(self.website.webdoo_seo_indexnow_key)
        payload = self.website._webdoo_seo_indexnow_submit(['/a'])
        self.assertEqual(payload['host'], 'example-webdoo-seo.com')
        self.assertEqual(payload['urlList'], ['https://example-webdoo-seo.com/a'])
        self.assertIn(self.website.webdoo_seo_indexnow_key, payload['keyLocation'])

    def test_mcp_as_designer(self):
        env = self.env(user=self.designer)
        result = _call(env, 'seo_analyze_page', page_id=self.page.id)
        self.assertEqual(result['record_id'], self.page.id)
        data = _call(env, 'seo_get_structured_data', url=self.page.url)
        self.assertTrue(data['schemas'])
        settings = _call(env, 'seo_get_settings')
        self.assertNotIn('webdoo_seo_indexnow_key', settings)
        self.assertIn('LocalBusiness', settings['organization_types'])


@tagged('post_install', '-at_install')
class TestWebdooSeoHttp(HttpCase):

    def test_page_jsonld_and_404(self):
        website = self.env['website'].search([], limit=1)
        self.env['website.page'].create({
            'name': 'Mugs', 'url': '/handmade-coffee-mugs-webdoo-seo-http', 'type': 'qweb',
            'key': 'test.webdoo_seo', 'website_id': website.id, 'website_published': True, 'arch': ARCH,
        })
        html = self.url_open('/handmade-coffee-mugs-webdoo-seo-http').text
        start = html.index('application/ld+json')
        payload = html[html.index('>', start) + 1:html.index('</script>', start)]
        types = {node['@type'] for node in json.loads(payload)['@graph']}
        self.assertTrue({'WebPage', 'FAQPage', 'WebSite', 'BreadcrumbList'} <= types)
        self.assertIn('name="description" content="Our handmade coffee mugs', html)
        self.assertEqual(self.url_open('/missing-webdoo-seo-http').status_code, 404)
