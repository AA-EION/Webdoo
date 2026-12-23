# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from odoo.addons.payment_wompi_advanced.tests.common import WompiCase


@tagged('post_install', '-at_install')
class TestWompiRefunds(WompiCase):

    def _pse_paid(self):
        tx = self._paid()
        return self._update_transaction(tx, payment_method_id=self.methods['pse'].id)

    def test_way(self):
        tx = self._paid()
        self.assertEqual(tx._wompi_refund_way(), 'void')
        self.assertEqual(tx._wompi_refund_way(1000), 'manual', "a void is for the whole amount")
        self.assertTrue(tx._can_refund_online(tx.amount))
        self.assertFalse(tx._can_refund_online(1000))
        self.wompi.wompi_refund_api = True
        self.assertEqual(tx._wompi_refund_way(1000), 'api')
        self.assertEqual(tx._wompi_refund_way(tx.amount + 1), 'manual', "more than what was paid")
        self._update_transaction(tx, last_state_change=fields.Datetime.now() - timedelta(hours=25))
        self.assertEqual(tx._wompi_refund_way(), 'api')
        self.wompi.wompi_refund_api = False
        self.assertEqual(tx._wompi_refund_way(), 'manual')
        self.assertFalse(self.fake.calls, "Wompi is not asked")
        self.assertEqual(self._create_transaction('redirect', reference='draft')._wompi_refund_way(), 'manual')

    def test_way_without_key(self):
        tx = self._paid()
        self.wompi.wompi_private_key = False
        self.assertFalse(tx._can_refund_online())

    def test_void(self):
        tx = self._paid()
        self.fake.on('POST', 'transactions/pay-1/void', {'status': 'APPROVED', 'transaction': {
            'id': 'pay-1', 'status': 'APPROVED'}}, status=201)
        refund = tx._refund()
        self.assertEqual((refund.state, refund.amount), ('pending', -tx.amount))
        with self.assertRaises(ValidationError):
            tx._refund()
        self._send_notice(self._payment_notice(tx, status='VOIDED'))
        self._run_processing()
        self.assertEqual((refund.state, tx.state), ('done', 'done'))
        self.assertEqual(tx._wompi_refundable_amount(), 0)
        # The same notice again adds nothing
        tx._record(self._payment_data(tx, status='VOIDED'))
        self._run_processing()
        self.assertEqual(len(tx.child_transaction_ids), 1)

    def test_void_refused(self):
        tx = self._paid()
        self.fake.on('POST', 'transactions/pay-1/void', {
            'status': 'ERROR', 'status_message': "Original no Encontrado"}, status=201)
        refund = tx._refund()
        self.assertEqual((refund.state, refund.wompi_error_code), ('error', 'refund_unavailable'))
        self.assertIn("Original no Encontrado", refund.state_message)
        self.assertEqual(tx._wompi_refundable_amount(), tx.amount, "it can still be returned in the panel")

    def test_void_refused_goes_to_the_api_when_the_account_has_it(self):
        self.wompi.wompi_refund_api = True
        tx = self._paid()
        self.fake.refuse('POST', 'transactions/pay-1/void')
        self.fake.on('POST', 'refunds', {'id': 'ref-1', 'status': 'APPROVED'}, status=201)
        self.assertEqual(tx._refund().state, 'done')

    def test_void_without_answer_is_not_repeated(self):
        self.wompi.wompi_refund_api = True
        tx = self._paid()
        self.fake.no_answer('POST', 'transactions/pay-1/void')
        refund = tx._refund()
        self.assertEqual((refund.state, refund.wompi_error_code), ('pending', 'no_answer'))
        self.assertFalse(self.fake.sent('POST', 'refunds'))
        self.fake.on('GET', 'transactions/pay-1', self._payment_data(tx, status='VOIDED'))
        self.assertEqual(refund._wompi_check(), 'found')
        self._run_processing()
        self.assertEqual(refund.state, 'done')

    def test_void_that_wompi_never_did(self):
        tx = self._paid()
        self.fake.on('POST', 'transactions/pay-1/void', {'status': 'PENDING'}, status=201)
        refund = tx._refund()
        self.fake.on('GET', 'transactions/pay-1', self._payment_data(tx))
        self.assertEqual(refund._wompi_check(), 'not_found')
        self.assertEqual(refund.state, 'pending')
        self.env.flush_all()
        self.env.cr.execute("UPDATE payment_transaction SET create_date = create_date - interval '26 hours' "
                            "WHERE id = %s", (refund.id,))
        refund.invalidate_recordset()
        refund._wompi_check()
        self.assertEqual((refund.state, refund.wompi_error_code), ('error', 'refund_unavailable'))

    def test_partial_refund_by_api(self):
        self.wompi.wompi_refund_api = True
        tx = self._pse_paid()
        self.fake.on('POST', 'refunds', {'id': 'ref-1', 'status': 'APPROVED'}, status=201)
        refund = tx._refund(amount_to_refund=50000)
        self.assertEqual(self.fake.sent('POST', 'refunds'), [{
            'transaction_id': 'pay-1', 'amount_in_cents': 5000000, 'reference': refund.reference}])
        self.assertEqual((refund.state, tx._wompi_refundable_amount()), ('done', 100000))
        with self.assertRaises(ValidationError):
            tx._refund(amount_to_refund=100001)

    def test_api_refuses(self):
        self.wompi.wompi_refund_api = True
        tx = self._pse_paid()
        self.fake.refuse('POST', 'refunds')
        refund = tx._refund()
        self.assertEqual((refund.state, refund.wompi_error_code), ('error', 'refund_unavailable'))

    def test_refund_that_cannot_go_online_sends_nothing(self):
        refund = self._pse_paid()._refund()
        self.assertEqual((refund.state, refund.wompi_error_code), ('error', 'refund_unavailable'))
        self.assertFalse(self.fake.calls)

    def test_reversal_made_in_the_panel(self):
        tx = self._paid()
        told = []
        self.patch(self.registry['payment.transaction'], '_wompi_on_reversal',
                   lambda tx_, refund: told.append((tx_.id, refund.amount)))
        self._send_notice(self._payment_notice(tx, status='VOIDED'))
        self._run_processing()
        self.assertEqual(tx.state, 'done')
        self.assertEqual((tx.child_transaction_ids.state, tx.child_transaction_ids.amount), ('done', -tx.amount))
        self.assertEqual(told, [(tx.id, -tx.amount)])

    def test_record_refund_made_by_hand(self):
        tx = self._pse_paid()
        form = Form(self.env['wompi.manual.refund'].with_context(default_transaction_id=tx.id))
        self.assertEqual(form.amount, tx.amount)
        form.amount = 60000
        form.note = "Panel 123"
        wizard = form.save()
        self.assertFalse(wizard.online)
        wizard.action_record()
        refund = tx.child_transaction_ids
        self.assertEqual((refund.state, refund.amount), ('done', -60000))
        self.assertIn("Panel 123", refund.state_message)
        self.assertFalse(self.fake.calls)
        with self.assertRaises(UserError):
            tx._wompi_record_refund(90001)

    def test_refund_from_the_screen(self):
        tx = self._paid()
        wizard = self.env['wompi.manual.refund'].create({'transaction_id': tx.id})
        self.assertTrue(wizard.online)
        wizard.amount = 1000
        self.assertFalse(wizard.online)
        wizard.amount = tx.amount
        self.fake.on('POST', 'transactions/pay-1/void', {'transaction': {'id': 'pay-1', 'status': 'VOIDED'}}, status=201)
        self.assertEqual(wizard.action_refund()['params']['type'], 'success')
        self.assertEqual(tx.child_transaction_ids.state, 'done')

    def test_settle_refund_without_answer(self):
        self.wompi.wompi_refund_api = True
        tx = self._pse_paid()
        self.fake.no_answer('POST', 'refunds')
        first = tx._refund(amount_to_refund=1000)
        second = tx._refund(amount_to_refund=2000)
        first.action_wompi_refund_returned()
        second.action_wompi_refund_not_returned()
        self.assertEqual((first.state, second.state), ('done', 'error'))
        self.assertEqual(tx._wompi_refundable_amount(), 149000)
        with self.assertRaises(ValidationError):
            first._wompi_settle_refund(False)

    def test_accounting_follows_the_refund(self):
        if 'payment_id' not in self.env['payment.transaction']._fields:
            self.skipTest("account_payment is not installed")
        tx = self._paid()
        refund = tx._wompi_record_refund(tx.amount)
        self.assertTrue(refund.is_post_processed)
