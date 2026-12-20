# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import re

from odoo.tests import HttpCase, tagged

TOKEN_RE = re.compile(r'csrf_token["\']?\s*[:=]\s*["\']([0-9a-f]+o\d+)')


@tagged('post_install', '-at_install')
class TestWebdooPerformance(HttpCase):

    def _get(self, path, session=None):
        res = (session or self.opener).get(f'{self.base_url()}{path}', timeout=30)
        self.assertEqual(res.status_code, 200)
        return res

    def test_public_pages_are_cached(self):
        first = self._get('/contactus')
        self.assertEqual(first.headers.get('X-Webdoo-Cache'), 'miss')
        self.authenticate(None, None)  # another visitor, with a new session
        second = self._get('/contactus')
        self.assertEqual(second.headers.get('X-Webdoo-Cache'), 'hit')
        self.assertNotIn('__webdoo_csrf_', second.text)
        tokens = TOKEN_RE.findall(first.text), TOKEN_RE.findall(second.text)
        self.assertTrue(tokens[0] and tokens[1])
        self.assertNotEqual(tokens[0][0], tokens[1][0], "each visitor gets the token of their own session")

    def test_cache_is_emptied_by_a_change(self):
        self._get('/contactus')
        self.assertEqual(self._get('/contactus').headers.get('X-Webdoo-Cache'), 'hit')
        page = self.env['website.page'].search([('url', '=', '/contactus')], limit=1)
        page.view_id.with_context(webdoo_no_version=True).arch_db = page.view_id.arch_db.replace(
            'Contact us', 'Write to us', 1)
        self.env.flush_all()
        res = self._get('/contactus')
        self.assertEqual(res.headers.get('X-Webdoo-Cache'), 'miss')

    def test_signed_in_users_and_parameters_are_not_cached(self):
        self.assertIsNone(self._get('/contactus?x=1').headers.get('X-Webdoo-Cache'))
        self.authenticate('admin', 'admin')
        self.assertIsNone(self._get('/contactus').headers.get('X-Webdoo-Cache'))

    def test_cache_can_be_turned_off(self):
        self.env['ir.config_parameter'].set_str('webdoo_performance.cache_minutes', '0')
        self.assertIsNone(self._get('/contactus').headers.get('X-Webdoo-Cache'))
