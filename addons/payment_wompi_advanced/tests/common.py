# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import json
import re
from unittest.mock import patch

import requests

from odoo.tests import tagged

from odoo.addons.payment.tests.common import PaymentCommon
from odoo.addons.payment.tests.http_common import PaymentHttpCommon

EVENTS_SECRET = 'test_events_secret'
CONTRACTS = {'terms': {'token': 'terms.jwt', 'url': 'https://wompi.com/t.pdf'},
             'personal_data': {'token': 'data.jwt', 'url': 'https://wompi.com/d.pdf'}}
MERCHANT = {'name': "Test merchant", 'accepted_payment_methods': ['CARD', 'PSE'],
            'presigned_acceptance': {'acceptance_token': 'terms.jwt', 'permalink': 'https://wompi.com/t.pdf'},
            'presigned_personal_data_auth': {'acceptance_token': 'data.jwt', 'permalink': 'https://wompi.com/d.pdf'}}


class FakeWompi:
    """Answers instead of Wompi, and fails on any request that the test did not expect."""

    def __init__(self):
        self.answers = []
        self.calls = []

    def on(self, method, path, data=None, status=200, body=None, error=None):
        """Answer a request. The last answer given to a path wins, and it is repeated."""
        self.answers.insert(0, (method, re.compile(path + r'\Z'), status, body or {'data': data}, error))

    def refuse(self, method, path, messages=None, status=422):
        self.on(method, path, status=status, body={
            'error': {'type': 'INPUT_VALIDATION_ERROR', 'messages': messages or {}}})

    def no_answer(self, method, path):
        self.on(method, path, error=requests.ReadTimeout())

    def request(self, method, url, json=None, params=None, headers=None, **_kwargs):
        path = re.sub(r'^https://[^/]+/(v1/)?', '', url)
        self.calls.append({'method': method, 'path': path, 'json': json, 'params': params, 'headers': headers})
        for wanted, pattern, status, body, error in self.answers:
            if wanted == method and pattern.match(path):
                if error:
                    raise error
                return self._response(status, body)
        raise AssertionError(f"Unexpected request to Wompi: {method} {path}")

    def post(self, url, **kwargs):
        return self.request('POST', url, **kwargs)

    @staticmethod
    def _response(status, body):
        response = requests.Response()
        response.status_code = status
        response._content = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        return response

    def sent(self, method, path):
        """What was sent to a path, in order."""
        return [call['json'] for call in self.calls if call['method'] == method and call['path'] == path]


@tagged('post_install', '-at_install')
class WompiCase(PaymentHttpCommon, PaymentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.config_parameter'].sudo().set_bool('database.is_neutralized', False)
        cls.currency = cls.env.ref('base.COP')
        cls.currency.active = True
        cls.wompi = cls.provider = cls._prepare_provider('wompi', update_values={
            'active': True, 'is_live': False, 'wompi_public_key': 'pub_test_abc', 'wompi_private_key': 'prv_test_abc',
            'wompi_integrity_secret': 'test_integrity_xyz', 'wompi_events_secret': EVENTS_SECRET,
            'wompi_refund_api': False, 'wompi_checkout_minutes': 0,
        })
        cls.amount = 150000.0
        cls.partner.email = 'customer@example.com'
        methods = cls.wompi.with_context(active_test=False).payment_method_ids
        cls.methods = {method.code: method for method in methods}
        cls.payment_method_id = cls.methods['card'].id

    def setUp(self):
        super().setUp()
        self._disable_process_patcher()
        self._disable_post_process_patcher()
        self.authenticate(None, None)  # a visitor's session, for the forms
        self.fake = FakeWompi()
        self.fake.on('GET', 'merchants/info', MERCHANT)
        module = 'odoo.addons.payment_wompi_advanced.models.payment_provider.requests'
        for name in ('request', 'post'):
            patcher = patch(f'{module}.{name}', getattr(self.fake, name))
            patcher.start()
            self.addCleanup(patcher.stop)

    def _payment_data(self, tx, status='APPROVED', wompi_id='pay-1', method='CARD', **values):
        return {'id': wompi_id, 'reference': tx.reference, 'status': status, 'currency': 'COP',
                'amount_in_cents': round(tx.amount * 100), 'payment_method_type': method,
                'created_at': '2026-12-23T10:00:00.000Z', **values}

    def _paid(self, flow='redirect', wompi_id='pay-1', **values):
        """A payment that Wompi approved."""
        tx = self._create_transaction(flow, **values)
        tx._record(self._payment_data(tx, wompi_id=wompi_id))
        self._run_processing()
        self.assertEqual(tx.state, 'done')
        return tx

    def _saved_method(self, code='card', **values):
        kind = {'card': 'CARD', 'nequi': 'NEQUI', 'bancolombia': 'BANCOLOMBIA_TRANSFER', 'daviplata': 'DAVIPLATA'}
        return self._create_token(**{
            'payment_method_id': self.methods[code].id, 'provider_ref': '777', 'wompi_type': kind[code],
            'wompi_email': 'saved@example.com', **values})

    def _notice(self, name, key, data, properties, secret=EVENTS_SECRET):
        timestamp = 1530291411
        values = ''.join(str(data[prop.split('.')[1]]) for prop in properties)
        checksum = hashlib.sha256(f'{values}{timestamp}{secret}'.encode()).hexdigest()
        return {'event': name, 'data': {key: data}, 'environment': 'test', 'timestamp': timestamp,
                'signature': {'properties': properties, 'checksum': checksum}}

    def _send_notice(self, notice):
        return self.url_open(
            self._build_url('/payment/wompi/webhook'), data=json.dumps(notice),
            headers={'Content-Type': 'application/json'})

    def _payment_notice(self, tx, **values):
        return self._notice('transaction.updated', 'transaction', self._payment_data(tx, **values),
                            ['transaction.id', 'transaction.status', 'transaction.amount_in_cents'])
