# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools import file_open

from odoo.addons.payment_wompi_advanced.errors import (
    WompiNoAnswer,
    WompiRefused,
    WompiStopped,
)
from odoo.addons.payment_wompi_advanced.tests.common import WompiCase
from odoo.addons.webdoo_mcp.tools import TOOLS


@tagged('post_install', '-at_install')
class TestWompiPaymentLink(WompiCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.seller = new_test_user(cls.env, 'wompi_seller', groups='payment_wompi_link.group_payment_links')
        cls.internal = new_test_user(cls.env, 'wompi_nobody', groups='base.group_user')

    def setUp(self):
        super().setUp()
        self.fake.on('POST', 'payment_links', {'id': 'lnk1'}, status=201)

    def _link(self, create=True, **values):
        link = self.env['wompi.payment.link'].with_user(self.seller).create({
            'name': "Workshop", 'description': "Workshop in March", 'amount': 119000, 'provider_id': self.wompi.id, **values})
        if create:
            link.action_create_link()
        return link

    def _notify(self, link, status='APPROVED', wompi_id='lp-1', asked=None, **values):
        data = {'id': wompi_id, 'reference': 'lnk1_x', 'status': status, 'amount_in_cents': 11900000, 'currency': 'COP',
                'payment_method_type': 'NEQUI', 'payment_link_id': 'lnk1', 'customer_email': 'buyer@example.com',
                'customer_data': {'full_name': "A Buyer", 'phone_number': '3991111111', 'customer_references': [
                    {'label': "Order", 'value': "55"}]}, **values}
        self.fake.on('GET', f'transactions/{wompi_id}', {**data, **(asked or {})})
        self.assertEqual(self._send_notice(self._notice('transaction.updated', 'transaction', data, [
            'transaction.id', 'transaction.status', 'transaction.amount_in_cents'])).status_code, 200)

    def test_create(self):
        link = self._link(vat=19, question_1="Order", question_1_required=True, collect_document=True,
                          expires_at=fields.Datetime.to_datetime('2099-01-02 03:04:05'))
        self.assertEqual((link.state, link.url), ('open', 'https://checkout.wompi.co/l/lnk1'))
        self.assertEqual(self.fake.sent('POST', 'payment_links'), [{
            'name': "Workshop", 'description': "Workshop in March", 'single_use': True, 'collect_shipping': False,
            'collect_customer_legal_id': True, 'currency': 'COP', 'amount_in_cents': 11900000,
            'expires_at': '2099-01-02T03:04:05.000Z', 'taxes': [{'type': 'VAT', 'amount_in_cents': 1900000}],
            'customer_data': {'customer_references': [{'label': "Order", 'is_required': True}]}}])
        with self.assertRaises(UserError):
            link.amount = 5
        with self.assertRaises(UserError):
            link.action_create_link()
        with self.assertRaises(UserError):
            link.unlink()

    def test_open_amount(self):
        self._link(amount=0, open_amount=True, vat=19)
        sent = self.fake.sent('POST', 'payment_links')[0]
        self.assertIsNone(sent['amount_in_cents'])
        self.assertEqual(sent['taxes'], [{'type': 'VAT', 'percentage': 19}])

    def test_wrong_values(self):
        for values in ({'amount': 0}, {'vat': 101}, {'redirect_url': 'javascript:x'}, {'image_url': 'http://x.co/a.png'}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                self._link(create=False, **values)
        with self.assertRaises(UserError):
            self._link(expires_at=fields.Datetime.now() - timedelta(days=1))
        self.assertFalse(self.fake.calls)

    def test_wompi_does_not_create_it(self):
        link = self._link(create=False)
        self.fake.no_answer('POST', 'payment_links')
        with self.assertRaises(WompiNoAnswer):
            link.action_create_link()
        self.fake.refuse('POST', 'payment_links')
        with self.assertRaises(WompiRefused):
            link.action_create_link()
        self.assertEqual(link.state, 'draft')

    def test_payment(self):
        link = self._link()
        self._notify(link, status='PENDING')
        self.assertEqual((link.payment_ids.state, link.state), ('pending', 'open'))
        self._notify(link)
        self._notify(link)
        payment = link.payment_ids
        self.assertEqual((len(payment), payment.state, payment.amount), (1, 'paid', 119000))
        self.assertEqual((payment.customer_name, payment.answers), ("A Buyer", "Order: 55"))
        self.assertEqual((link.state, link.paid_amount), ('closed', 119000))
        self._notify(link, status='DECLINED')
        self.assertEqual(payment.state, 'paid', "an old notice does not undo it")
        self._notify(link, status='VOIDED')
        self.assertEqual((payment.state, link.paid_amount), ('voided', 0))

    def test_payment_that_wompi_says_is_of_another_link(self):
        link = self._link()
        self._notify(link, asked={'payment_link_id': 'other'})
        self.assertFalse(link.payment_ids)

    def test_many_payments(self):
        link = self._link(single_use=False)
        self._notify(link)
        self._notify(link, wompi_id='lp-2')
        self.assertEqual((link.state, link.paid_amount), ('open', 238000))

    def test_close(self):
        link = self._link()
        self.fake.on('PATCH', 'payment_links/lnk1', {'id': 'lnk1', 'active': False})
        link.action_close_link()
        self.assertEqual(self.fake.sent('PATCH', 'payment_links/lnk1'), [{'active': False}])
        self.assertEqual(link.state, 'closed')

    def test_test_copy(self):
        link = self._link()
        draft = self._link(create=False)
        self.env['ir.config_parameter'].sudo().set_bool('database.is_neutralized', True)
        with self.assertRaises(WompiStopped):
            draft.action_create_link()
        self.env.flush_all()
        with file_open('payment_wompi_link/data/neutralize.sql') as script:
            self.env.cr.execute(script.read())
        self.env.invalidate_all()
        self.assertEqual((link.state, link.url), ('closed', False))

    def test_only_with_the_permission(self):
        link = self._link()
        with self.assertRaises(AccessError):
            link.with_user(self.internal).read(['name'])
        with self.assertRaises(AccessError):
            link.with_user(self.internal).action_close_link()
        with self.assertRaises(AccessError):
            self.env['wompi.link.payment'].with_user(self.seller).create({'link_id': link.id, 'wompi_ref': 'x'})

    def _call(self, user, name, **values):
        return TOOLS[name].func(self.env(user=user, su=False), **values)

    def test_tools(self):
        self.fake.on('PATCH', 'payment_links/lnk1', {'id': 'lnk1'})
        created = self._call(self.seller, 'wompi_create_payment_link', title="A", description="B", amount=119000,
                             single_use=False)
        self.assertEqual(created['url'], 'https://checkout.wompi.co/l/lnk1')
        link = self.env['wompi.payment.link'].browse(created['id'])
        self._notify(link)
        self.assertEqual(self._call(self.seller, 'wompi_list_link_payments', id=link.id)['payments'][0]['state'], 'paid')
        self.assertIn(link.id, [row['id'] for row in self._call(self.seller, 'wompi_list_payment_links')['links']])
        self.assertEqual(self._call(self.seller, 'wompi_close_payment_link', id=link.id)['state'], 'closed')
        for name, values in (
            ('wompi_create_payment_link', {'title': "A", 'description': "B"}), ('wompi_list_payment_links', {}),
            ('wompi_list_link_payments', {'id': link.id}), ('wompi_close_payment_link', {'id': link.id}),
        ):
            with self.subTest(tool=name), self.assertRaises(AccessError):
                self._call(self.internal, name, **values)
