# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import tagged

from odoo.addons.payment_wompi_advanced.tests.common import WompiCase


@tagged('post_install', '-at_install')
class TestWompiReserve(WompiCase):

    def _reserved(self):
        self.fake.on('POST', 'payment_sources', {
            'id': 901, 'status': 'AVAILABLE', 'public_data': {'amount_in_cents': 15000000}}, status=201)
        tx = self._create_transaction('token', token_id=self._saved_method().id, wompi_capture_later=True)
        tx._charge_with_token()
        self.assertEqual((tx.state, tx.wompi_preauth_ref), ('authorized', '901'))
        return tx

    def test_reserve_and_capture(self):
        tx = self._reserved()
        sent = self.fake.sent('POST', 'payment_sources')[0]
        self.assertEqual(sent['financial_operation'], 'PREAUTHORIZATION')
        self.assertEqual(sent['payment_source_id'], 777)
        self.assertFalse(self.fake.sent('POST', 'transactions'), "nothing is charged yet")
        self.fake.on('POST', 'transactions', {'id': 'cap-1', 'status': 'PENDING'}, status=201)
        capture = tx._capture()
        sent = self.fake.sent('POST', 'transactions')[0]
        self.assertEqual((sent['payment_source_id'], sent['public_key']), (901, 'pub_test_abc'))
        capture._record(self._payment_data(capture, wompi_id='cap-1'))
        self._run_processing()
        self.assertEqual((capture.state, tx.state), ('done', 'done'))

    def test_capture_part(self):
        tx = self._reserved()
        self.fake.on('POST', 'transactions', {'id': 'cap-1', 'status': 'PENDING'}, status=201)
        capture = tx._capture(amount_to_capture=100000)
        self.assertEqual(self.fake.sent('POST', 'transactions')[0]['amount_in_cents'], 10000000)
        self.assertEqual(capture.amount, 100000)

    def test_release(self):
        tx = self._reserved()
        tx._void()
        self.assertEqual(tx.state, 'cancel')
        self.assertFalse(self.fake.sent('POST', 'transactions'))

    def test_reserve_declined_or_of_another_amount(self):
        for number, answer in enumerate(({'id': 901, 'status': 'DECLINED'}, {
            'id': 902, 'status': 'AVAILABLE', 'public_data': {'amount_in_cents': 1}})):
            with self.subTest(answer=answer):
                self.fake.on('POST', 'payment_sources', answer, status=201)
                tx = self._create_transaction(
                    'token', reference=f'reserve-{number}', token_id=self._saved_method().id, wompi_capture_later=True)
                tx._charge_with_token()
                self.assertEqual(tx.state, 'error')

    def test_reserve_only_with_cards(self):
        token = self._saved_method('nequi')
        tx = self._create_transaction(
            'token', token_id=token.id, payment_method_id=token.payment_method_id.id, wompi_capture_later=True)
        tx._charge_with_token()
        self.assertEqual(tx.state, 'error')
        self.assertFalse(self.fake.sent('POST', 'payment_sources'))

    def test_reserve_that_waits_for_the_bank(self):
        self.fake.on('POST', 'payment_sources', {'id': 901, 'status': 'PENDING'}, status=201)
        tx = self._create_transaction('token', token_id=self._saved_method().id, wompi_capture_later=True)
        tx._charge_with_token()
        self.assertEqual(tx.state, 'pending')
        self.fake.on('GET', 'payment_sources/901', {
            'id': 901, 'status': 'AVAILABLE', 'public_data': {'amount_in_cents': 15000000}})
        tx._wompi_check()
        self.assertEqual(tx.state, 'authorized')
