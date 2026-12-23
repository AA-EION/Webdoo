# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import mute_logger, tagged

from odoo.addons.payment_wompi_advanced.tests.common import WompiCase

LOGGER = 'odoo.addons.payment_wompi_advanced.controllers.main'


@tagged('post_install', '-at_install')
class TestWompiNotices(WompiCase):

    def test_signed_notice(self):
        tx = self._create_transaction('redirect')
        self.assertEqual(self._send_notice(self._payment_notice(tx)).status_code, 200)
        self._run_processing()
        self.assertEqual(tx.state, 'done')

    def test_upper_case_checksum(self):
        tx = self._create_transaction('redirect')
        notice = self._payment_notice(tx)
        notice['signature']['checksum'] = notice['signature']['checksum'].upper()
        self.assertEqual(self._send_notice(notice).status_code, 200)

    @mute_logger(LOGGER)
    def test_wrong_notices_are_refused(self):
        tx = self._create_transaction('redirect')
        changed = self._payment_notice(tx)
        changed['data']['transaction']['status'] = 'VOIDED'
        unsigned = self._payment_notice(tx)
        del unsigned['signature']
        nothing_signed = self._payment_notice(tx)
        nothing_signed['signature']['properties'] = []
        other_key = self._notice('transaction.updated', 'transaction', self._payment_data(tx), ['transaction.id'], 'x')
        for notice in (changed, unsigned, nothing_signed, other_key):
            self.assertEqual(self._send_notice(notice).status_code, 403)
        for body in ('[]', 'null', 'x', '3'):
            response = self.url_open(self._build_url('/payment/wompi/webhook'), data=body,
                                     headers={'Content-Type': 'application/json'})
            self.assertEqual(response.status_code, 400)
        self.assertFalse(self.env['payment.data'].search_count([('transaction_id', '=', tx.id)]))

    @mute_logger(LOGGER)
    def test_signature_must_cover_what_is_used(self):
        """Signed fields are listed in the notice itself: a notice whose signature leaves out the status or the
        payment cannot be trusted."""
        tx = self._create_transaction('redirect')
        notice = self._notice('transaction.updated', 'transaction', self._payment_data(tx), ['transaction.id'])
        self.assertEqual(self._send_notice(notice).status_code, 403)

    @mute_logger('odoo.addons.payment_wompi_advanced.models.payment_provider')
    def test_payment_of_another_order_is_not_reused(self):
        """Wompi does not sign the reference: a real notice sent again with another one must not pay it."""
        self._paid(reference='paid')
        other = self._create_transaction('redirect', reference='other')
        self._send_notice(self._payment_notice(other))
        self._run_processing()
        self.assertEqual(other.state, 'draft')

    def test_unknown_notice_is_accepted(self):
        notice = self._notice('something.new', 'thing', {'id': '1'}, ['thing.id'])
        self.assertEqual(self._send_notice(notice).status_code, 200)

    def test_notice_of_another_provider(self):
        other = self.wompi.copy({'wompi_events_secret': 'test_events_other', 'name': "Other"})
        tx = self._create_transaction('redirect')
        notice = self._notice('transaction.updated', 'transaction', self._payment_data(tx),
                              ['transaction.id', 'transaction.status', 'transaction.amount_in_cents'], 'test_events_other')
        self.assertEqual(other.wompi_events_secret, 'test_events_other')
        self.assertEqual(self._send_notice(notice).status_code, 200)
        self._run_processing()
        self.assertEqual(tx.state, 'draft')
