# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWebdooHealth(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.page = cls.env['website.page'].create({
            'name': 'Health', 'url': '/health-test', 'type': 'qweb', 'key': 'test.health',
            'website_id': cls.website.id, 'website_published': True,
            'arch': '<t t-name="test.health"><div><h2>No h1</h2><img src="/web/image/1"/>'
                    '<iframe src="https://maps.example.com/embed"/></div></t>',
        })

    def _issues(self, url=None):
        issues = self.env['webdoo.health']._run(self.website)
        return [i for i in issues if url is None or i.get('url') == url]

    def test_page_checks(self):
        titles = {i['category']: i for i in self._issues('/health-test')}
        self.assertIn('seo', titles)
        self.assertIn('accessibility', titles)
        self.assertIn('maps.example.com', titles['independence']['detail'])

    def test_fixing_clears_issues(self):
        self.page.write({'website_meta_description': 'A page to test the health check'})
        self.page.view_id.arch = ('<t t-name="test.health"><div><h1>Title</h1>'
                                  '<img src="/web/image/1" alt="A photo"/></div></t>')
        self.assertFalse(self._issues('/health-test'))

    def test_default_admin_password(self):
        admin = self.env.ref('base.user_admin')
        # auth_password_policy (kept by Webdoo) refuses short passwords
        self.env['ir.config_parameter'].sudo().set_int('auth_password_policy.minlength', 0)
        admin.password = 'admin'
        self.assertTrue(any(i['category'] == 'security' for i in self._issues()))
        admin.password = 'a-long-and-unique-passphrase'
        self.assertFalse(any(i['category'] == 'security' for i in self._issues()))

    def test_form_and_summary(self):
        check = self.env['webdoo.health'].create({'website_id': self.website.id})
        self.assertTrue(check.line_ids)
        self.assertLessEqual(check.score, 100)
        summary = self.env['webdoo.health']._summary(self.website)
        self.assertEqual(summary['errors'], check.error_count)
        fix = check.line_ids.filtered('url')[:1].action_fix()
        self.assertEqual(fix['type'], 'ir.actions.act_url')

    def test_mcp_tool(self):
        from odoo.addons.webdoo_mcp.tools import TOOLS
        result = TOOLS['website_health_check'].func(self.env, website_id=self.website.id)
        self.assertEqual(result['website'], self.website.name)
        self.assertTrue(result['issues'])
