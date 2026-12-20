# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import json
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.payment.tests.common import PaymentCommon
from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.payment_wompi.controllers.main import WompiController

EVENTS_SECRET = 'test_events_secret'


@tagged('post_install', '-at_install')
class TestWompi(PaymentHttpCommon, PaymentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.currency = cls.env.ref('base.COP')
        cls.currency.active = True
        cls.wompi = cls._prepare_provider('wompi', update_values={
            'wompi_public_key': 'pub_test_abc', 'wompi_integrity_secret': 'test_integrity_xyz',
            'wompi_events_secret': EVENTS_SECRET,
        })
        cls.provider = cls.wompi
        cls.amount = 150000.0

    def _event(self, tx, status='APPROVED', amount_in_cents=15000000):
        transaction = {'id': '1234-1610641025-49201', 'amount_in_cents': amount_in_cents,
                       'reference': tx.reference, 'currency': 'COP', 'payment_method_type': 'PSE',
                       'status': status}
        timestamp = 1530291411
        checksum = hashlib.sha256(
            f"{transaction['id']}{status}{amount_in_cents}{timestamp}{EVENTS_SECRET}".encode()).hexdigest()
        return {'event': 'transaction.updated', 'data': {'transaction': transaction},
                'environment': 'test', 'timestamp': timestamp, 'sent_at': '2018-07-20T16:45:05.000Z',
                'signature': {'properties': ['transaction.id', 'transaction.status', 'transaction.amount_in_cents'],
                              'checksum': checksum}}

    def test_integrity_signature_matches_docs_formula(self):
        expected = hashlib.sha256(b'sk8-438k4-xmxm392-sn2m2490000000COPtest_integrity_xyz').hexdigest()
        self.assertEqual(self.wompi._wompi_integrity_signature('sk8-438k4-xmxm392-sn2m', 2490000000, 'COP'), expected)

    def test_rendering_values(self):
        tx = self._create_transaction('redirect')
        values = tx._get_specific_rendering_values(None)
        self.assertEqual(values['api_url'], 'https://checkout.wompi.co/p/')
        params = values['url_params']
        self.assertEqual(params['amount-in-cents'], 15000000)
        self.assertEqual(params['currency'], 'COP')
        self.assertEqual(params['signature:integrity'],
                         self.wompi._wompi_integrity_signature(tx.reference, 15000000, 'COP'))
        self.assertTrue(params['redirect-url'].endswith('/payment/wompi/return'))

    def test_keys_must_match_mode(self):
        self.wompi.is_live = True
        tx = self._create_transaction('redirect')
        with self.assertRaises(ValidationError):
            tx._get_specific_rendering_values(None)

    def test_webhook_approves_payment(self):
        self._disable_process_patcher()
        tx = self._create_transaction('redirect')
        event = self._event(tx)
        url = self._build_url(WompiController._webhook_url)
        response = self.url_open(url, data=json.dumps(event), headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 200)
        self._run_processing()
        self.assertEqual(tx.state, 'done')
        self.assertEqual(tx.provider_reference, '1234-1610641025-49201')
        self.assertEqual(tx.payment_method_id.code, 'pse')

    def test_webhook_rejects_bad_checksum_and_amount(self):
        self._disable_process_patcher()
        tx = self._create_transaction('redirect')
        event = self._event(tx)
        event['data']['transaction']['amount_in_cents'] = 100  # alterado tras la firma
        url = self._build_url(WompiController._webhook_url)
        response = self.url_open(url, data=json.dumps(event), headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 403)
        # Bien firmado pero por otro monto: el pago queda en error.
        signed_wrong_amount = self._event(tx, amount_in_cents=100)
        tx.with_context(payment_safe_write=True)._process(signed_wrong_amount['data']['transaction'])
        self.assertEqual(tx.state, 'error')

    def test_return_asks_the_api(self):
        self._disable_process_patcher()
        tx = self._create_transaction('redirect')
        data = self._event(tx, status='DECLINED')['data']['transaction']
        with patch('odoo.addons.payment_wompi.models.payment_provider.PaymentProvider._wompi_fetch_transaction',
                   return_value=data):
            self.url_open(self._build_url(WompiController._return_url) + '?id=1234-1610641025-49201')
        self._run_processing()
        self.assertEqual(tx.state, 'error')
