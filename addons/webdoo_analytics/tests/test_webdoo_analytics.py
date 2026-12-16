# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged

CHROME = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'


@tagged('post_install', '-at_install')
class TestWebdooAnalytics(HttpCase):

    def setUp(self):
        super().setUp()
        self.website = self.env['website'].search([], limit=1)
        self.Hit = self.env['webdoo.analytics.hit']

    def _hit(self, path='/', ua=CHROME, **data):
        res = self.opener.post(f'{self.base_url()}/webdoo/analytics/hit',
                               data=dict({'p': path, 'w': '390'}, **data), headers={'User-Agent': ua}, timeout=10)
        self.assertEqual(res.status_code, 204)

    def test_hits_without_cookies(self):
        self._hit('/', r='https://www.example.org/search?q=1', s='')
        self._hit('/contactus', s='newsletter', m='email', c='december')
        self._hit('/', ua='Googlebot/2.1 (+http://www.google.com/bot.html)')
        res = self.opener.post(f'{self.base_url()}/webdoo/analytics/hit', data={'p': '/', 'w': '390'},
                               headers={'User-Agent': CHROME}, timeout=10)
        self.assertNotIn('Set-Cookie', {k.title() for k in res.headers})
        hits = self.Hit.search([])
        self.assertEqual(len(hits), 3, "bots are not counted")
        self.assertEqual(set(hits.mapped('device')), {'mobile'})
        self.assertIn('www.example.org', hits.mapped('source'))
        self.assertIn('december', hits.mapped('campaign'))
        self.assertEqual(len(set(hits.mapped('visitor'))), 1, "same browser, same day: one visitor")
        self.assertNotIn('127.0.0.1', ''.join(hits.mapped('visitor')))

    def test_staff_is_not_counted(self):
        self.authenticate('admin', 'admin')
        self._hit('/')
        self.assertFalse(self.Hit.search([]))

    def test_salt_changes_every_day(self):
        today = fields.Date.today()
        salt_today = self.Hit._daily_salt(today)
        self.assertEqual(salt_today, self.Hit._daily_salt(today))
        self.assertNotEqual(salt_today, self.Hit._daily_salt(today + timedelta(days=1)))

    def test_stats(self):
        for path in ('/', '/', '/shop'):
            self.Hit._record(self.website, path, 'https://news.example.com/a', '1400', '10.0.0.1', CHROME)
        self.Hit._record(self.website, '/', '', '1400', '10.0.0.2', CHROME)
        stats = self.Hit._stats(self.website, 7)
        self.assertEqual(stats['views'], 4)
        self.assertEqual(stats['visitors'], 2)
        self.assertEqual(stats['top_pages'][0], {'name': '/', 'views': 3})
        self.assertEqual(stats['sources'][0]['name'], 'news.example.com')
        self.assertEqual(len(stats['series']), 7)
        data = self.env['webdoo.dashboard'].get_data()
        self.assertEqual(data['traffic']['views'], 4)
