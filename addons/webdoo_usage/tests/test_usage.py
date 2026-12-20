# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import os
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools import webdoo_signing

SECRET = 'u' * 48


@tagged('post_install', '-at_install')
class TestWebdooUsage(TransactionCase):

    def test_measure_and_snapshot(self):
        usage = self.env['webdoo.usage']._measure()
        self.assertGreater(usage['db_mb'], 1)
        self.assertGreaterEqual(usage['pages'], 1)
        self.assertGreaterEqual(usage['internal_users'], 1)
        snap = self.env['webdoo.usage']._snapshot()
        self.assertEqual(self.env['webdoo.usage']._snapshot(), snap, 'one snapshot per day')

    def test_hard_limits(self):
        Limit = self.env['webdoo.usage.limit']
        pages = self.env['webdoo.usage']._measure_one('pages')
        Limit.create({'metric': 'pages', 'value': pages, 'hard': True})
        with self.assertRaisesRegex(UserError, 'limit'):
            self.env['website'].search([], limit=1).with_context(website_id=1).new_page('Over the limit')
        users = self.env['webdoo.usage']._measure_one('internal_users')
        Limit.create({'metric': 'internal_users', 'value': users, 'hard': True})
        with self.assertRaisesRegex(UserError, 'limit'):
            new_test_user(self.env, 'one_too_many', groups='base.group_user')
        Limit.create({'metric': 'portal_users', 'value': 1000, 'hard': False})
        new_test_user(self.env, 'portal_ok', groups='base.group_portal')
        report = self.env['webdoo.usage']._report()
        self.assertAlmostEqual(report['limits']['pages']['ratio'], 1.0)

    def test_soft_limit_warns_admins(self):
        self.env['webdoo.usage.limit'].create({'metric': 'db_mb', 'value': 1})
        before = self.env['mail.mail'].search_count([])
        self.env['webdoo.usage.limit']._notify()
        self.assertEqual(self.env['mail.mail'].search_count([]), before + 1)


@tagged('post_install', '-at_install')
class TestWebdooUsageHttp(HttpCase):

    def test_signed_endpoint(self):
        with patch.dict(os.environ, {'WEBDOO_ORCHESTRATOR_TOKEN': SECRET, 'WEBDOO_INSTANCE': 'acme'}):
            self.assertEqual(self.url_open('/webdoo/usage.json').status_code, 401)
            headers = webdoo_signing.sign(SECRET, 'GET', '/webdoo/usage.json')
            response = self.url_open('/webdoo/usage.json', headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['instance'], 'acme')
            self.assertIn('db_mb', response.json()['usage'])
