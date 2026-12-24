# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.payment_wompi_advanced import const
from odoo.addons.payment_wompi_advanced.tests.common import CONTRACTS, WompiCase


@tagged('post_install', '-at_install')
class TestWompiCharges(WompiCase):

    def _charge(self, operation='offline', code='card', **values):
        token = self._saved_method(code)
        tx = self._create_transaction(
            'token', token_id=token.id, operation=operation, payment_method_id=token.payment_method_id.id, **values)
        tx._charge_with_token()
        return tx

    def test_charge_saved_card(self):
        self.fake.on('POST', 'transactions', {'id': 'pay-9', 'status': 'PENDING'}, status=201)
        tx = self._charge(wompi_installments=3)
        sent = self.fake.sent('POST', 'transactions')[0]
        self.assertEqual(sent['reference'], tx.reference)
        self.assertEqual(sent['payment_source_id'], 777)
        self.assertEqual(sent['payment_method'], {'installments': 3})
        self.assertTrue(sent['recurrent'])
        self.assertEqual(sent['customer_email'], 'saved@example.com')
        self.assertEqual(sent['signature'], self.wompi._wompi_integrity_signature(tx.reference, 15000000, 'COP'))
        self.assertEqual((tx.state, tx.provider_reference), ('pending', 'pay-9'))
        tx._record(self._payment_data(tx, wompi_id='pay-9'))
        self._run_processing()
        self.assertEqual(tx.state, 'done')

    def test_charge_by_the_customer_is_not_recurrent(self):
        self.fake.on('POST', 'transactions', {'id': 'pay-9', 'status': 'PENDING'}, status=201)
        self._charge(operation='online_token', code='nequi')
        sent = self.fake.sent('POST', 'transactions')[0]
        self.assertNotIn('recurrent', sent)
        self.assertNotIn('payment_method', sent)

    def test_no_answer_stays_pending_and_is_found_later(self):
        self.fake.no_answer('POST', 'transactions')
        tx = self._charge()
        self.assertEqual((tx.state, tx.wompi_error_code), ('pending', 'no_answer'))
        self.assertEqual(len(self.fake.sent('POST', 'transactions')), 1, "it is never sent again")
        # Wompi cannot be asked either: nothing changes
        self.fake.no_answer('GET', 'transactions')
        self.assertEqual(tx._wompi_check(), 'unknown')
        self.assertEqual(tx.state, 'pending')
        self.fake.on('GET', 'transactions', [self._payment_data(tx)])
        self.assertEqual(tx._wompi_check(), 'found')
        self._run_processing()
        self.assertEqual((tx.state, tx.wompi_error_code), ('done', False))

    def test_never_arrived_is_said_only_after_a_day(self):
        self.fake.no_answer('POST', 'transactions')
        tx = self._charge()
        self.fake.on('GET', 'transactions', [])
        self.assertEqual(tx._wompi_check(), 'not_found')
        self.assertEqual(tx.state, 'pending')
        self._update_transaction(tx, last_state_change=fields.Datetime.now() - timedelta(hours=26))
        tx._wompi_check()
        self.assertEqual((tx.state, tx.wompi_error_code), ('error', 'never_arrived'))

    def test_repeated_reference_takes_the_first_payment(self):
        self.fake.refuse('POST', 'transactions', {'reference': ["La referencia ya ha sido usada"]})
        reference = self.reference
        self.fake.on('GET', 'transactions', [{
            'id': 'first', 'reference': reference, 'status': 'APPROVED', 'amount_in_cents': 15000000,
            'currency': 'COP', 'payment_method_type': 'CARD'}])
        tx = self._charge()
        self._run_processing()
        self.assertEqual((tx.state, tx.provider_reference), ('done', 'first'))

    def test_refused_charge(self):
        self.fake.refuse('POST', 'transactions', {'payment_source_id': ["no existe"]})
        tx = self._charge()
        self.assertEqual((tx.state, tx.wompi_error_code), ('error', 'refused'))

    def test_declined_charge(self):
        self.fake.on('POST', 'transactions', {'id': 'pay-9', 'status': 'PENDING'}, status=201)
        tx = self._charge()
        tx._record(self._payment_data(tx, status='DECLINED', wompi_id='pay-9'))
        self._run_processing()
        self.assertEqual((tx.state, tx.wompi_error_code), ('error', 'declined'))

    def test_declined_then_approved_with_the_same_reference(self):
        tx = self._create_transaction('redirect')
        tx._record(self._payment_data(tx, status='DECLINED', wompi_id='try-1'))
        self._run_processing()
        self.assertEqual(tx.state, 'error')
        self.fake.on('GET', 'transactions', [
            self._payment_data(tx, status='DECLINED', wompi_id='try-1'), self._payment_data(tx, wompi_id='try-2')])
        self._make_old(tx)
        self._run_cron_job('payment_wompi_advanced.cron_wompi_check')
        self._run_processing()
        self.assertEqual((tx.state, tx.provider_reference, tx.wompi_error_code), ('done', 'try-2', False))
        # The notice of the first try arrives late
        tx._record(self._payment_data(tx, status='DECLINED', wompi_id='try-1'))
        self._run_processing()
        self.assertEqual((tx.state, tx.provider_reference), ('done', 'try-2'))

    def test_another_amount_is_not_a_payment(self):
        tx = self._create_transaction('redirect')
        tx._record(self._payment_data(tx, amount_in_cents=100))
        self._run_processing()
        self.assertEqual(tx.state, 'error')

    def _make_old(self, tx):
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE payment_transaction SET create_date = %s WHERE id = %s",
            (fields.Datetime.now() - timedelta(hours=1), tx.id))
        tx.invalidate_recordset()

    def test_search_leaves_known_answers_alone(self):
        tx = self._create_transaction('redirect')
        self.fake.on('GET', 'transactions', [self._payment_data(tx, status='PENDING')])
        self._make_old(tx)
        self._run_cron_job('payment_wompi_advanced.cron_wompi_check')
        self._run_processing()
        self.assertEqual(tx.state, 'pending')
        self.assertTrue(tx.wompi_last_check)
        count = self.env['payment.data'].search_count([('transaction_id', '=', tx.id)])
        tx._wompi_check()
        self.assertEqual(self.env['payment.data'].search_count([('transaction_id', '=', tx.id)]), count)

    def test_search_goes_on_after_a_failure(self):
        first = self._create_transaction('redirect', reference='first')
        second = self._create_transaction('redirect', reference='second')
        self._make_old(first)
        self._make_old(second)
        check = self.registry['payment.transaction']._wompi_check
        seen = []

        def fail_first(tx):
            seen.append(tx.reference)
            if tx == first:
                message = "broken"
                raise ValueError(message)
            return check(tx)

        self.fake.on('GET', 'transactions', [self._payment_data(second)])
        self.patch(self.registry['payment.transaction'], '_wompi_check', fail_first)
        with self.assertLogs('odoo.addons.payment_wompi_advanced.models.payment_transaction', 'ERROR'):
            self._run_cron_job('payment_wompi_advanced.cron_wompi_check')
        self.assertIn('second', seen)

    # === PAYMENTS STARTED FROM THE SERVER === #

    def _start(self, method, details, answer=None, **values):
        self.fake.on('POST', 'transactions', {'id': 'pay-5', 'status': 'PENDING', **(answer or {})}, status=201)
        tx = self._create_transaction('direct', payment_method_id=self.methods['pse'].id)
        return tx, tx._wompi_start_payment(method, details, CONTRACTS, **values)

    def test_start_pse(self):
        details = {'user_type': 0, 'user_legal_id_type': 'CC', 'user_legal_id': '1099888777',
                   'financial_institution_code': '1', 'payment_description': "Order"}
        tx, step = self._start('PSE', details, customer={'full_name': "A Customer"}, ip='10.0.0.1')
        sent = self.fake.calls[-1]
        self.assertEqual(sent['headers']['Authorization'], 'Bearer pub_test_abc')
        self.assertEqual(sent['json']['payment_method'], {**details, 'type': 'PSE'})
        self.assertEqual(sent['json']['acceptance_token'], 'terms.jwt')
        self.assertEqual(sent['json']['accept_personal_auth'], 'data.jwt')
        self.assertEqual(sent['json']['ip'], '10.0.0.1')
        self.assertEqual(step, {'type': 'wait'})
        # The bank's address arrives later
        self.fake.on('GET', 'transactions/pay-5', self._payment_data(
            tx, status='PENDING', wompi_id='pay-5',
            payment_method={'extra': {'async_payment_url': 'https://bank.example.com/x'}}))
        self.assertEqual(tx._wompi_get_next_step(refresh=True), {'type': 'redirect', 'url': 'https://bank.example.com/x'})

    def test_next_steps(self):
        extract = self.env['payment.transaction']._wompi_extract_next_step
        self.assertEqual(extract({'payment_method': {'extra': {'qr_image': 'aGk='}}}), {'type': 'qr', 'image': 'aGk='})
        self.assertEqual(
            extract({'payment_method': {'extra': {
                'business_agreement_code': '65633', 'payment_intention_identifier': '48060000000'}}}),
            {'type': 'cash', 'agreement': '65633', 'payment_code': '48060000000'})
        self.assertEqual(
            extract({'payment_method': {'extra': {'three_ds_auth': {'three_ds_auth': {
                'current_step': 'CHALLENGE', 'current_step_status': 'PENDING',
                'three_ds_method_data': '&lt;p&gt;hi&lt;/p&gt;'}}}}}),
            {'type': 'three_ds', 'step': 'CHALLENGE', 'html': '<p>hi</p>'})
        self.assertEqual(extract({'payment_method': {'extra': {'url': 'javascript:alert(1)'}}}), {'type': 'wait'})

    def test_start_refuses_card_data_and_missing_details(self):
        tx = self._create_transaction('direct')
        for method, details in (('CARD', {'number': '4242424242424242', 'installments': 1}),
                                ('CARD', {'token': 'tok_test_1', 'installments': 1, 'CVC': '123'}),
                                ('NEQUI', {}), ('CASH', {})):
            with self.subTest(method=method), self.assertRaises(ValidationError):
                tx._wompi_start_payment(method, details, CONTRACTS)
        self.assertFalse(self.fake.calls)

    def test_every_method_starts(self):

        for method, names in const.REQUIRED_DETAILS.items():
            with self.subTest(method=method):
                self.fake.on('POST', 'transactions', {'id': f'pay-{method}', 'status': 'PENDING'}, status=201)
                tx = self._create_transaction('direct', reference=f'every-{method}')
                tx._wompi_start_payment(method, dict.fromkeys(names, '1'), CONTRACTS, three_ds=method == 'CARD')
                self.assertEqual(tx.state, 'pending')
                tx._record(self._payment_data(tx, wompi_id=f'pay-{method}', method=method))
                self._run_processing()
                self.assertEqual(tx.state, 'done')
