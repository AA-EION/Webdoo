# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import hmac
import json
import time
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from odoo.addons.webdoo_forms.controllers import form as form_ctrl


@tagged('post_install', '-at_install')
class TestWebdooForms(HttpCase):

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.object(form_ctrl, 'CHECK_IN_TESTS', True))
        form_ctrl._hits.clear()
        self.env.company.email = 'owner@example.com'
        self.website = self.env['website'].search([], limit=1)
        self.Sub = self.env['webdoo.form.submission']
        self.Sub.with_context(active_test=False).search([]).unlink()  # start from an empty inbox

    def _post(self, **extra):
        values = {
            'email_to': 'owner@example.com',
            'email_from': 'visitor@example.org',
            'subject': 'Quote',
            'body_html': 'I want a website',
            'webdoo_ts': str(int((time.time() - 10) * 1000)),
        }
        values['website_form_signature'] = self.env['website']._get_website_form_signature('mail.mail', values)
        values.update(extra)
        res = self.url_open('/website/form/mail.mail', data=values)
        self.assertEqual(res.status_code, 200)
        return json.loads(res.content)

    def test_submission_is_stored(self):
        result = self._post()
        self.assertTrue(result['id'])
        sub = self.Sub.search([], limit=1)
        self.assertEqual(sub.email, 'visitor@example.org')
        self.assertEqual(sub.name, 'Quote')
        labels = {a['name'] for a in sub.data}
        self.assertIn('body_html', labels)
        self.assertNotIn('website_form_signature', labels)
        self.assertNotIn('webdoo_ts', labels)
        self.assertFalse(sub.is_read)
        summary = self.Sub._summary(self.website)
        self.assertEqual(summary['unread'], 1)

    def test_honeypot_and_speed(self):
        self.assertEqual(self._post(webdoo_hp='http://spam')['id'], 0)
        too_fast = self._post(webdoo_ts=str(int(time.time() * 1000)))
        self.assertFalse(too_fast['id'] if 'id' in too_fast else None)
        self.assertIn('error', too_fast)
        self.assertFalse(self.Sub.search([]))
        self.assertFalse(self.env['mail.mail'].search([('subject', '=', 'Quote')]))

    def test_rate_limit(self):
        with patch.object(form_ctrl, 'RATE_MAX', 2):
            self._post()
            self._post()
            self.assertIn('error', self._post())
        self.assertEqual(self.Sub.search_count([]), 2)

    def test_owner_email_for_other_models(self):
        sub = self.Sub._record_submission(self.website, '/contactus', 'res.partner', 0,
                                 [{'name': 'email', 'label': 'Email', 'value': 'a@b.com'}])
        mail = self.env['mail.mail'].search([('model', '=', sub._name), ('res_id', '=', sub.id)])
        self.assertEqual(mail.email_to, 'owner@example.com')
        self.assertEqual(mail.reply_to, 'a@b.com')

    def test_webhook_signed_and_retried(self):
        Param = self.env['ir.config_parameter'].sudo()
        Param.set_str('webdoo_forms.webhook_url', 'https://hooks.example.com/forms')
        Param.set_str('webdoo_forms.webhook_secret', 's3cret')
        sub = self.Sub._record_submission(self.website, '/', 'mail.mail', 0, [{'name': 'x', 'label': 'X', 'value': '1'}])
        self.assertEqual(sub.webhook_state, 'pending')
        calls = []

        class Resp:
            def raise_for_status(self):
                pass

        def fake_post(url, data, headers, timeout):
            calls.append((url, data, headers))
            return Resp()
        with patch('odoo.addons.webdoo_forms.models.webdoo_form_submission.requests.post', fake_post):
            sub._send_webhook()
        self.assertEqual(sub.webhook_state, 'sent')
        url, body, headers = calls[0]
        expected = 'sha256=' + hmac.new(b's3cret', body, hashlib.sha256).hexdigest()
        self.assertEqual(headers['X-Webdoo-Signature'], expected)
        self.assertEqual(json.loads(body)['answers'][0]['value'], '1')

        import requests
        sub.write({'webhook_state': 'pending', 'webhook_attempts': 4})

        def failing(*a, **k):
            raise requests.ConnectionError('down')
        with patch('odoo.addons.webdoo_forms.models.webdoo_form_submission.requests.post', failing):
            sub._send_webhook()
        self.assertEqual(sub.webhook_state, 'failed')
        self.assertIn('down', sub.webhook_error)

    def test_visitor_form_wakes_the_webhook_cron(self):
        """The public user cannot send the webhook itself: the cron does it at once."""
        self.env['ir.config_parameter'].sudo().set_str('webdoo_forms.webhook_url', 'https://hooks.example.com/forms')
        cron = self.env.ref('webdoo_forms.ir_cron_retry_form_webhooks')
        triggers = self.env['ir.cron.trigger'].sudo()
        triggers.search([('cron_id', '=', cron.id)]).unlink()
        self._post()
        self.assertEqual(self.Sub.search([], limit=1).webhook_state, 'pending')
        self.assertTrue(triggers.search_count([('cron_id', '=', cron.id)]))

    def test_rate_limit_forgets_old_visitors(self):
        now = time.monotonic()
        with form_ctrl._hits_lock:
            for number in range(10001):
                form_ctrl._hits[f'old-{number}'].append(now - form_ctrl.RATE_WINDOW - 1)
        form_ctrl._rate_limited('new')
        self.assertEqual(list(form_ctrl._hits), ['new'])
