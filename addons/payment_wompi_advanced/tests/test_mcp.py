# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.payment_wompi_advanced.tests.common import WompiCase
from odoo.addons.webdoo_mcp.tools import TOOLS

NAMES = [name for name in TOOLS if name.startswith('wompi_')]


@tagged('post_install', '-at_install')
class TestWompiMcp(WompiCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = new_test_user(cls.env, 'wompi_admin', groups='base.group_system')
        cls.internal = new_test_user(cls.env, 'wompi_internal', groups='base.group_user')

    def _call(self, user, name, **values):
        return TOOLS[name].func(self.env(user=user, su=False), **values)

    def test_refund(self):
        tx = self._paid()
        # Another module can ask for a permission of its own to refund, and has its own tests for it.
        if any('_refund' in vars(cls) and not cls.__module__.startswith('odoo.addons.payment') for cls in type(tx).__mro__
               if cls.__module__.startswith('odoo.addons.')):
            self.skipTest("another module decides who can refund")
        self.assertEqual(self._call(self.admin, 'wompi_refund_payment', reference=tx.reference),
                         {'way': 'void', 'left_to_refund': tx.amount})
        self.assertFalse(tx.child_transaction_ids)
        self.fake.on('POST', 'transactions/pay-1/void', {'transaction': {'id': 'pay-1', 'status': 'VOIDED'}}, status=201)
        answer = self._call(self.admin, 'wompi_refund_payment', reference=tx.reference, confirm=True)
        self.assertEqual(answer['refund']['state'], 'done')

    def test_by_hand(self):
        self.wompi.wompi_refund_api = True
        tx = self._paid()
        self.assertEqual(self._call(self.admin, 'wompi_record_refund', reference=tx.reference, amount=1000)
                         ['refund']['amount'], -1000)
        self.fake.no_answer('POST', 'refunds')
        refund = tx._refund(amount_to_refund=2000)
        found = self._call(self.admin, 'wompi_list_payments', needs_attention=True)['payments']
        self.assertIn(refund.reference, [payment['reference'] for payment in found])
        self.assertEqual(self._call(self.admin, 'wompi_settle_refund', reference=refund.reference, returned=True)
                         ['refund']['state'], 'done')

    def test_capture_and_release(self):
        tx = self._create_transaction('redirect')
        with self.assertRaises(UserError):
            self._call(self.admin, 'wompi_capture_payment', reference=tx.reference)
        self._update_transaction(tx, wompi_preauth_ref='901')
        tx.with_context(payment_safe_write=True)._set_authorized()
        self.assertEqual(self._call(self.admin, 'wompi_capture_payment', reference=tx.reference, release=True)
                         ['payment']['state'], 'cancel')

    def test_reading_tools(self):
        tx = self._paid()
        token = self._saved_method()
        self.fake.on('GET', 'transactions', [self._payment_data(tx)])
        self.fake.on('GET', 'pse/financial_institutions', [
            {'financial_institution_code': '1', 'financial_institution_name': "Bank"}])
        self.assertTrue(self._call(self.admin, 'wompi_test_connection')['private_key'])
        self.assertEqual(self._call(self.admin, 'wompi_check_payment', reference=tx.reference)['result'], 'found')
        self.assertEqual(self._call(self.admin, 'wompi_list_banks')['banks'], [{'code': '1', 'name': "Bank"}])
        methods = self._call(self.admin, 'wompi_list_saved_methods')['methods']
        self.assertIn(token.id, [method['id'] for method in methods])
        self.assertNotIn('777', str(methods))
        self._call(self.admin, 'wompi_remove_saved_method', id=token.id)
        self.assertFalse(token.active)

    def test_options(self):
        answer = self._call(self.admin, 'wompi_set_options', checkout_minutes=45, save_methods=True, refund_api=True)
        self.assertEqual(answer, {
            'checkout_minutes': 45, 'save_methods': True, 'capture_manually': False, 'refund_api': True})

    def test_nothing_shows_secrets(self):
        self.fake.on('GET', 'transactions', [])
        answers = str([self._call(self.admin, 'wompi_test_connection'), self._call(self.admin, 'wompi_set_options')])
        for secret in ('prv_test_abc', 'test_integrity_xyz', 'test_events_secret'):
            self.assertNotIn(secret, answers)

    def test_other_users_get_nothing(self):
        tx = self._paid()
        token = self._saved_method()
        arguments = {
            'wompi_check_payment': {'reference': tx.reference}, 'wompi_refund_payment': {'reference': tx.reference, 'confirm': True},
            'wompi_record_refund': {'reference': tx.reference, 'amount': 1},
            'wompi_settle_refund': {'reference': tx.reference, 'returned': True},
            'wompi_capture_payment': {'reference': tx.reference}, 'wompi_remove_saved_method': {'id': token.id},
            'wompi_set_options': {'refund_api': True},
        }
        for name in NAMES:
            with self.subTest(tool=name):
                if name == 'wompi_list_saved_methods':
                    self.assertNotIn(token.id, [
                        method['id'] for method in self._call(self.internal, name)['methods']])
                    continue
                with self.assertRaises((AccessError, UserError)):
                    self._call(self.internal, name, **arguments.get(name, {}))
        self.assertFalse(tx.child_transaction_ids)
        self.assertTrue(token.active)
        self.assertFalse(self.fake.calls)
