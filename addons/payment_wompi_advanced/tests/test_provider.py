# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools import file_open

from odoo.addons.payment_wompi_advanced.errors import (
    WompiNoAnswer,
    WompiRefused,
    WompiStopped,
)
from odoo.addons.payment_wompi_advanced.tests.common import WompiCase


@tagged('post_install', '-at_install')
class TestWompiProvider(WompiCase):

    def test_features_need_the_private_key(self):
        self.assertTrue(self.wompi.support_tokenization)
        self.assertEqual(self.wompi.support_refund, 'full_only')
        self.assertEqual(self.methods['card'].support_refund, 'full_only')
        self.assertEqual(self.methods['pse'].support_refund, 'none')
        self.assertFalse(self.methods['pse'].support_tokenization)
        self.wompi.wompi_refund_api = True
        self.assertEqual(self.methods['pse'].support_refund, 'partial')
        self.wompi.wompi_private_key = False
        self.assertFalse(self.wompi.support_tokenization)
        self.assertEqual(self.wompi.support_refund, 'none')
        self.assertFalse(self.methods['card'].support_tokenization)

    def test_without_private_key_the_page_works_as_before(self):
        self.wompi.wompi_private_key = False
        params = self._create_transaction('redirect')._get_specific_rendering_values(None)['url_params']
        self.assertEqual(params['amount-in-cents'], 15000000)
        self.assertNotIn('expiration-time', params)

    def test_private_key_is_only_for_administrators(self):
        user = new_test_user(self.env, 'wompi_internal_user', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.wompi.with_user(user).read(['wompi_private_key'])

    def test_answers_are_told_apart(self):
        self.fake.on('GET', 'ok', {'a': 1})
        self.assertEqual(self.wompi._wompi_request('GET', 'ok'), {'a': 1})
        self.assertEqual(self.fake.calls[-1]['headers']['Authorization'], 'Bearer prv_test_abc')
        self.fake.refuse('GET', 'refused', {'reference': ['ya ha sido usada']})
        with self.assertRaises(WompiRefused) as refused:
            self.wompi._wompi_request('GET', 'refused')
        self.assertEqual(refused.exception.code, 'refused')
        self.assertIn('reference', refused.exception.details)
        self.fake.no_answer('GET', 'timeout')
        self.fake.on('GET', 'html', status=502, body='<html>Bad gateway</html>')
        self.fake.on('GET', 'busy', status=429, body={'error': {}})
        self.fake.on('GET', 'empty', status=200, body={'nothing': 1})
        for path in ('timeout', 'html', 'busy', 'empty'):
            with self.subTest(path), self.assertRaises(WompiNoAnswer):
                self.wompi._wompi_request('GET', path)

    def test_key_of_the_other_mode_is_not_used(self):
        self.wompi.wompi_private_key = 'prv_prod_abc'
        with self.assertRaises(WompiStopped):
            self.wompi._wompi_request('GET', 'ok')
        self.assertFalse(self.fake.calls)

    def test_nothing_moves_in_a_test_copy(self):
        self.env['ir.config_parameter'].sudo().set_bool('database.is_neutralized', True)
        with self.assertRaises(WompiStopped):
            self.wompi._wompi_check_can_move_money()
        tx = self._create_transaction('token', token_id=self._saved_method().id)
        tx._charge_with_token()
        self.assertEqual(tx.state, 'error')
        self.assertFalse(self.fake.calls)

    def test_find_by_reference(self):
        find = self.wompi._wompi_find_payment
        self.fake.on('GET', 'transactions', [])
        self.assertEqual(find('R1')['result'], 'not_found')
        self.fake.on('GET', 'transactions', [
            {'id': 'a', 'reference': 'R1', 'status': 'APPROVED', 'created_at': '1'},
            {'id': 'b', 'reference': 'R1', 'status': 'DECLINED', 'created_at': '2'}])
        found = find('R1')
        self.assertEqual((found['result'], found['status'], found['transaction']['id']), ('found', 'APPROVED', 'a'))
        self.assertEqual(self.fake.calls[-1]['params'], {'reference': 'R1'})
        self.assertEqual(find('R2')['result'], 'unknown', "rows of another reference say nothing about this one")
        self.fake.no_answer('GET', 'transactions')
        self.assertEqual(find('R1')['result'], 'unknown')
        self.fake.refuse('GET', 'transactions', status=401)
        self.assertEqual(find('R1')['result'], 'unknown', "a wrong key is not a missing payment")
        self.wompi.wompi_private_key = False
        self.assertEqual(find('R1')['result'], 'unknown')

    def test_find_several_references(self):
        answers = {'A': 'not_found', 'B': 'found', 'C': 'unknown'}
        self.patch(self.registry['payment.provider'], '_wompi_find_payment',
                   lambda _provider, reference: {'result': answers[reference], 'status': None, 'transaction': None})
        self.assertEqual(self.wompi._wompi_find_payments(['A'])['result'], 'not_found')
        self.assertEqual(self.wompi._wompi_find_payments(['A', 'B'])['result'], 'found')
        self.assertEqual(self.wompi._wompi_find_payments(['A', 'B', 'C'])['result'], 'unknown')

    def test_connection(self):
        self.fake.on('GET', 'transactions', [])
        answer = self.wompi._wompi_test_connection()
        self.assertFalse(answer['problems'])
        self.assertEqual(answer['merchant'], "Test merchant")
        self.fake.refuse('GET', 'transactions', status=401)
        self.assertFalse(self.wompi._wompi_test_connection()['private_key'])
        self.assertEqual(self.wompi.action_wompi_test_connection()['params']['type'], 'danger')

    def test_neutralize(self):
        token = self._saved_method()
        tx = self._create_transaction('redirect', wompi_token='tok_test_secret')
        self.env.flush_all()
        with file_open('payment_wompi_advanced/data/neutralize.sql') as script:
            self.env.cr.execute(script.read())
        self.env.invalidate_all()
        self.assertFalse(self.wompi.wompi_private_key)
        self.assertFalse(token.active)
        self.assertNotEqual(token.provider_ref, '777')
        self.assertFalse(tx.wompi_token)

    def test_expiry_and_taxes_on_the_page(self):
        self.wompi.wompi_checkout_minutes = 30
        tx = self._create_transaction('redirect', wompi_taxes={'VAT': 19000})
        params = tx._get_specific_rendering_values(None)['url_params']
        self.assertTrue(params['expiration-time'].endswith('.000Z'))
        self.assertEqual(params['signature:integrity'], self.wompi._wompi_integrity_signature(
            tx.reference, 15000000, 'COP', params['expiration-time']))
        self.assertEqual(params['tax-in-cents:vat'], 1900000)
