# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import json
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import file_open, mute_logger
from odoo.tools.binary import BinaryBytes

from odoo.addons.payment_wompi_advanced.tests.common import FakeWompi
from odoo.addons.webdoo_mcp.tools import TOOLS

BANK = '9183a03b-cd82-451a-a6c7-6a9ab406a477'


@tagged('post_install', '-at_install')
class TestWompiPayouts(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.config_parameter'].sudo().set_bool('database.is_neutralized', False)
        cls.env['wompi.payout.connection'].search([]).unlink()
        cls.admin = new_test_user(cls.env, 'payout_admin', groups='base.group_system')
        cls.preparer = new_test_user(cls.env, 'payout_preparer', groups='wompi_payouts.group_payout_prepare')
        cls.approver = new_test_user(cls.env, 'payout_approver', groups='wompi_payouts.group_payout_approve')
        cls.connection = cls.env['wompi.payout.connection'].create({
            'enabled': True, 'api_key': 'secret-api-key', 'user_principal_ref': 'principal-1', 'events_secret': 'events-1'})
        cls.source = cls.env['wompi.payout.source'].create({
            'name': "Main", 'connection_id': cls.connection.id, 'wompi_ref': 'acc-1', 'balance': 1000000})
        cls.bank = cls.env['wompi.payout.bank'].create({
            'name': "Bank", 'connection_id': cls.connection.id, 'wompi_ref': BANK})

    def setUp(self):
        super().setUp()
        self.fake = FakeWompi()
        patcher = patch('odoo.addons.wompi_payouts.models.wompi_payout_connection.requests.request', self.fake.request)
        patcher.start()
        self.addCleanup(patcher.stop)

    # Two lines: a bank account and a Bre-B key
    def _payout(self, user=None, **values):
        return self.env['wompi.payout'].with_user(user or self.preparer).create({
            'purpose': "Suppliers", 'source_id': self.source.id, 'line_ids': [
                fields.Command.create({
                    'name': "One", 'email': 'one@example.com', 'amount': 1500, 'bank_id': self.bank.id,
                    'account_number': '12345678', 'document': '1099888777'}),
                fields.Command.create({
                    'name': "Two", 'email': 'two@example.com', 'amount': 2500, 'way': 'key', 'key': '@TWOTWO',
                    'key_type': 'ALPHANUMERIC', 'document': '1099888778'})], **values})

    def _key(self, result='OWNERSHIP_MATCH'):
        self.fake.on('POST', 'v2/breb/keys/resolve', {
            'holderName': 'TWO***', 'financialEntity': {'name': "Bank"}, 'ownershipValidation': {'result': result}})

    def _approved(self, **values):
        self._key()
        payout = self._payout(**values)
        payout.action_request()
        payout.with_user(self.approver).action_approve()
        self.assertEqual(payout.state, 'approved')
        return payout

    def _run_cron(self):
        self.env.ref('wompi_payouts.cron_wompi_payouts').method_direct_trigger()
        self.env.invalidate_all()

    def _sent(self, **values):
        payout = self._approved(**values)
        self.fake.on('POST', 'v2/payouts', {'payoutId': 'po-1', 'transactions': 2}, status=201)
        self._run_cron()
        self.assertEqual((payout.state, payout.sudo().wompi_ref), ('sent', 'po-1'))
        return payout

    def _answer(self, payout, status, *transactions):
        self.fake.on('GET', 'payouts/po-1', {'id': 'po-1', 'reference': payout.name, 'status': status})
        self.fake.on('GET', 'v2/payouts/po-1/transactions', {'records': [
            {'reference': line.reference, 'status': line_status, 'failureReason': {'description': "Closed account"}}
            for line, line_status in zip(payout.line_ids, transactions, strict=False)]})

    # === PERMISSIONS === #

    def test_administrators_do_not_pay_by_themselves(self):
        with self.assertRaises(AccessError):
            self._payout(self.admin)
        self.assertFalse(self.admin.has_group('wompi_payouts.group_payout_prepare'))
        with self.assertRaises(AccessError):
            self.connection.with_user(self.preparer).read(['api_key'])
        with self.assertRaises(AccessError):
            self.connection.with_user(self.preparer).single_person = True

    def test_two_people(self):
        self._key()
        payout = self._payout()
        payout.action_request()
        with self.assertRaises(AccessError):
            payout.action_approve()
        own = self._payout(self.approver)
        own.action_request()
        self.assertFalse(own.can_approve)
        with self.assertRaises(AccessError):
            own.action_approve()
        # Neither by letting somebody else ask for the approval
        other = self._payout(self.approver)
        other.with_user(self.preparer).action_request()
        with self.assertRaises(AccessError):
            other.with_user(self.approver).action_approve()
        # Nor by changing an amount of a payout of somebody else
        changed = self._payout()
        changed.line_ids[0].with_user(self.approver).amount = 9
        self.env.flush_all()
        changed.action_request()
        with self.assertRaises(AccessError):
            changed.with_user(self.approver).action_approve()
        payout.with_user(self.approver).action_approve()
        self.assertEqual((payout.state, payout.approved_by), ('approved', self.approver))
        self.assertFalse(self.fake.sent('POST', 'v2/payouts'))
        self.connection.single_person = True
        own.action_approve()
        self.assertEqual(own.state, 'approved')

    def test_nobody_writes_the_state(self):
        payout = self._payout()
        for values in ({'state': 'approved'}, {'approved_by': self.approver.id}, {'wompi_ref': 'x'}, {'name': 'x'}):
            with self.subTest(values=values), self.assertRaises(AccessError):
                payout.write(values)
        with self.assertRaises(AccessError):
            self._payout(state='approved')
        with self.assertRaises(AccessError):
            payout.line_ids[1].key_check = 'match'

    def test_nothing_changes_after_asking(self):
        self._key()
        payout = self._payout()
        payout.action_request()
        for change in (
            lambda: setattr(payout, 'source_id', self.source),
            lambda: payout.line_ids[0].write({'account_number': '99999999'}),
            payout.line_ids[0].unlink,
            lambda: payout.write({'line_ids': [fields.Command.create({
                'name': "X", 'email': 'x@example.com', 'amount': 1, 'way': 'key', 'key': '@XXXXX', 'key_type': 'ALPHANUMERIC'})]}),
            lambda: self._payout().line_ids[0].write({'payout_id': payout.id}),
            payout.unlink,
        ):
            with self.assertRaises(UserError):
                change()
        payout.action_back_to_draft()
        payout.line_ids[0].account_number = '99999999'

    # === PREPARING === #

    def test_wrong_values(self):
        payout = self._payout()
        for line, values in (
            (0, {'amount': 0}), (0, {'account_number': '12-34'}), (0, {'document': False}), (1, {'key': 'no'}),
            (1, {'key_type': 'PHONE'}),
        ):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                payout.line_ids[line].write(values)
        with self.assertRaises(ValidationError):
            payout.repeat = 'month'
        payout.scheduled_at = fields.Datetime.now()
        with self.assertRaises(UserError):
            payout.action_request()

    def test_key_of_somebody_else(self):
        self._key('OWNERSHIP_MISMATCH')
        payout = self._payout()
        with self.assertRaises(UserError):
            payout.action_request()
        payout.action_check_keys()
        self.assertEqual((payout.line_ids[1].key_check, payout.line_ids[1].key_holder), ('mismatch', 'TWO***'))
        payout.line_ids[1].document = '1'
        self.assertFalse(payout.line_ids[1].key_check, "a new document has to be checked again")

    def test_key_without_known_owner(self):
        answers = iter([(422, {'code': 'EXC_049', 'message': "No"}), (200, {'data': {'holderName': 'T***'}})])
        self.patch(self.fake.__class__, 'request', lambda fake, *_args, **_kwargs: fake._response(*next(answers)))
        with patch('odoo.addons.wompi_payouts.models.wompi_payout_connection.requests.request', self.fake.request):
            self.assertIsNone(self.connection._check_breb_key('@TWOTWO', 'ALPHANUMERIC', 'CC', '1')['match'])

    # === SENDING === #

    def test_send(self):
        payout = self._sent()
        call = next(call for call in self.fake.calls if call['path'].endswith('v2/payouts'))
        self.assertTrue(call['path'].endswith('v2/payouts'))
        self.assertEqual(call['headers'], {
            'x-api-key': 'secret-api-key', 'user-principal-id': 'principal-1', 'idempotency-key': payout.name})
        first, second = payout.line_ids
        self.assertEqual(call['json'], {
            'reference': payout.name, 'accountId': 'acc-1', 'paymentType': 'PROVIDERS', 'transactions': [
                {'amount': 150000, 'name': "One", 'email': 'one@example.com', 'reference': f'{payout.name}-{first.id}',
                 'bankId': BANK, 'accountType': 'AHORROS', 'accountNumber': '12345678', 'legalIdType': 'CC',
                 'legalId': '1099888777'},
                {'amount': 250000, 'name': "Two", 'email': 'two@example.com', 'reference': f'{payout.name}-{second.id}',
                 'key': '@TWOTWO', 'legalIdType': 'CC', 'legalId': '1099888778'}]})
        self._answer(payout, 'PARTIAL_PAYMENT', 'APPROVED', 'FAILED')
        payout.action_check()
        self.assertEqual((payout.state, first.state, second.state, second.problem),
                         ('partial', 'paid', 'failed', "Closed account"))
        again = self.env['wompi.payout'].browse(payout.action_copy_not_paid()['res_id'])
        self.assertEqual((again.state, again.line_ids.mapped('name')), ('draft', ["Two"]))
        self.assertNotEqual(again.name, payout.name)

    def test_schedule_and_repeat(self):
        date = fields.Datetime.to_datetime('2099-03-05 15:00:00')
        self._sent(scheduled_at=date, repeat='month', repeat_months='6')
        sent = self.fake.calls[-1]['json']
        self.assertEqual((sent['dispersionDatetime'], sent['recurring']), ('2099-03-05T10:00', {'interval': 'month', 'months': 6}))

    def test_no_answer_is_never_sent_again(self):
        payout = self._approved()
        self.fake.no_answer('POST', 'v2/payouts')
        self._run_cron()
        self.assertEqual(payout.state, 'sending')
        with self.assertRaises(UserError):
            payout.action_back_to_draft()
        self.fake.on('GET', 'payouts', {'records': []})
        self.assertEqual(payout._check_with_wompi(), 'not_found')
        self.assertEqual(payout.state, 'sending')
        self.fake.no_answer('GET', 'payouts')
        self.assertEqual(payout._check_with_wompi(), 'unknown')
        self.fake.on('GET', 'payouts', {'records': [{'id': 'po-1', 'reference': payout.name, 'status': 'PENDING'}]})
        self.fake.on('GET', 'v2/payouts/po-1/transactions', {'records': []})
        self._make_due(payout)
        self._run_cron()
        self.assertEqual((payout.state, payout.sudo().wompi_ref), ('sent', 'po-1'))
        self.assertEqual(len(self.fake.sent('POST', 'v2/payouts')), 1)

    def _make_due(self, payout):
        payout.sudo().last_check = fields.Datetime.now() - timedelta(hours=1)

    def test_never_arrived(self):
        payout = self._approved()
        self.fake.no_answer('POST', 'v2/payouts')
        self._run_cron()
        self.fake.on('GET', 'payouts', {'records': []})
        payout.sudo().sent_date = fields.Datetime.now() - timedelta(hours=26)
        payout._check_with_wompi()
        self.assertEqual(payout.state, 'rejected')

    def test_refused_or_already_there(self):
        payout = self._approved()
        self.fake.on('POST', 'v2/payouts', status=400, body={'code': 'EXC_008', 'message': "Saldo insuficiente"})
        self._run_cron()
        self.assertEqual(payout.state, 'rejected')
        self.assertIn("Saldo insuficiente", payout.problem)
        payout = self._approved()
        self.fake.on('POST', 'v2/payouts', status=409, body={'code': 'EXC_022', 'message': "Idempotency"})
        self.fake.on('GET', 'payouts', [{'id': 'po-1', 'reference': payout.name, 'status': 'PENDING'}])
        self.fake.on('GET', 'v2/payouts/po-1/transactions', [])
        self._run_cron()
        self.assertEqual(payout.state, 'sent')

    def test_off_or_test_copy(self):
        payout = self._approved()
        self.connection.enabled = False
        self._run_cron()
        self.assertEqual(payout.state, 'approved')
        self.assertFalse(self.fake.sent('POST', 'v2/payouts'))
        waiting = self._payout()
        waiting.action_request()
        with self.assertRaises(ValidationError):
            waiting.with_user(self.approver).action_approve()
        self.env.flush_all()
        with file_open('wompi_payouts/data/neutralize.sql') as script:
            self.env.cr.execute(script.read())
        self.env.invalidate_all()
        self.assertEqual((payout.state, waiting.state), ('cancelled', 'cancelled'))
        self.assertFalse(self.connection.api_key or self.connection.events_secret or self.connection.user_principal_ref)

    def test_file(self):
        payout = self._payout(line_ids=False, file=BinaryBytes(b'data'), file_name='march.txt', file_type='PAB')
        payout.action_request()
        payout.with_user(self.approver).action_approve()
        received = {}

        def request(method, url, data=None, files=None, headers=None, **_kwargs):
            received.update(url=url, data=data, files=files, key=headers.get('idempotency-key'))
            return self.fake._response(201, {'data': {'payoutId': 'po-9'}})

        with patch('odoo.addons.wompi_payouts.models.wompi_payout_connection.requests.request', request):
            self._run_cron()
        self.assertEqual(payout.state, 'sent')
        self.assertTrue(received['url'].endswith('/v1/payouts/file'))
        self.assertEqual(received['files'], {'file': ('march.txt', b'data')})
        self.assertEqual((received['data']['fileType'], received['key']), ('PAB', payout.name))

    # === NOTICES === #

    def _notify(self, event='payout.updated', secret='events-1', **data):
        properties = [f"{name}.{key}" for name, values in data.items() for key in ('id', 'status')]
        text = ''.join(str(values[key]) for values in data.values() for key in ('id', 'status'))
        notice = {'event': event, 'data': data, 'timestamp': 1781056530000, 'signature': {
            'properties': properties, 'checksum': hashlib.sha256(f'{text}1781056530000{secret}'.encode()).hexdigest()}}
        return self.url_open('/wompi/payouts/webhook', data=json.dumps(notice),
                             headers={'Content-Type': 'application/json'}).status_code

    @mute_logger('odoo.addons.wompi_payouts.controllers.main')
    def test_notices(self):
        payout = self._sent()
        self._answer(payout, 'PENDING', 'APPROVED', 'PENDING')
        self.assertEqual(self._notify(payout={'id': 'po-1', 'status': 'TOTAL_PAYMENT'}), 200)
        self.env.invalidate_all()
        self.assertEqual(payout.state, 'sent', "what counts is what Wompi answers, not what the notice says")
        self._answer(payout, 'TOTAL_PAYMENT', 'APPROVED', 'APPROVED')
        self.assertEqual(self._notify('transaction.updated', transaction={
            'id': 't', 'status': 'APPROVED', 'payoutId': 'po-1'}), 200)
        self.env.invalidate_all()
        self.assertEqual(payout.state, 'paid')
        self.assertEqual(self._notify(secret='other', payout={'id': 'po-1', 'status': 'x'}), 403)
        for body, status in (('[]', 400), ('x', 400), ('{}', 403), ('{"signature": {"properties": []}, "data": {}}', 403)):
            self.assertEqual(self.url_open('/wompi/payouts/webhook', data=body, headers={
                'Content-Type': 'application/json'}).status_code, status)

    # === CONNECTION, REPORTS AND TOOLS === #

    def _accounts(self):
        self.fake.on('GET', 'accounts', [
            {'id': 'acc-1', 'name': "Main", 'accountNumber': '1234567890', 'balanceInCents': 500000, 'status': 'ACTIVE'},
            {'id': 'acc-2', 'name': "Other", 'balanceInCents': 0, 'status': 'ACTIVE'}])
        self.fake.on('GET', 'banks', [{'id': BANK, 'name': "Bank"}, {'id': 'b2', 'name': "Second"}])
        self.fake.on('GET', 'limits', [{'dailyLimit': 100}])

    def test_update(self):
        self._accounts()
        self.connection.with_user(self.admin).action_update()
        self.assertEqual((self.source.balance, self.source.name), (5000, "Main 7890"))
        self.assertEqual(self.connection.source_ids.mapped('wompi_ref'), ['acc-1', 'acc-2'])
        self.assertEqual(len(self.connection.bank_ids), 2)
        self.fake.on('GET', 'accounts', [{'id': 'acc-2', 'name': "Other"}])
        self.connection.action_update()
        self.assertFalse(self.source.active)
        self.assertNotIn('1234567890', str(self.connection.source_ids.mapped('name')))

    def _call(self, user, name, **values):
        self.env.flush_all()
        return TOOLS[name].func(self.env(user=user, su=False), **values)

    def test_tools(self):
        self._accounts()
        self._key()
        accounts = self._call(self.preparer, 'wompi_update_payout_accounts')
        bank = next(row['id'] for row in accounts['banks'] if row['name'] == "Second")
        self.assertTrue(self._call(self.preparer, 'wompi_check_breb_key', key='@TWOTWO', document_type='CC', document='1')['match'])
        payout = self._call(self.preparer, 'wompi_prepare_payout', purpose="A", payments=[
            {'name': "One", 'email': 'a@example.com', 'amount': 1000, 'bank_id': bank, 'account_type': 'CORRIENTE',
             'account_number': '99998888', 'document_type': 'NIT', 'document': '900123456'},
            {'name': "Two", 'email': 'b@example.com', 'amount': 1000, 'key': '3001234567', 'key_type': 'PHONE'}])
        self.assertNotIn('99998888', str(payout))
        reference = {'reference': payout['reference']}
        self.assertEqual(self._call(self.preparer, 'wompi_request_payout_approval', **reference)['state'], 'to_approve')
        self.assertEqual(self._call(self.approver, 'wompi_payout_to_draft', **reference)['state'], 'draft')
        self._call(self.preparer, 'wompi_request_payout_approval', **reference)
        with self.assertRaises(AccessError):
            self._call(self.preparer, 'wompi_approve_payout', confirm=True, **reference)
        self.assertEqual(self._call(self.approver, 'wompi_approve_payout', **reference)['state'], 'to_approve')
        self.assertEqual(self._call(self.approver, 'wompi_approve_payout', confirm=True, **reference)['state'], 'approved')
        self.fake.on('POST', 'v2/payouts', {'payoutId': 'po-1'}, status=201)
        self._run_cron()
        record = self.env['wompi.payout'].search([('name', '=', payout['reference'])])
        self._answer(record, 'REJECTED', 'REJECTED', 'REJECTED')
        self.assertEqual(self._call(self.preparer, 'wompi_check_payout', **reference)['state'], 'rejected')
        self.assertEqual(self._call(self.preparer, 'wompi_repeat_failed_payout', **reference)['payments'], 2)
        listed = self._call(self.preparer, 'wompi_list_payouts', state='rejected')['payouts']
        self.assertIn(payout['reference'], [row['reference'] for row in listed])

    def test_tools_of_administrators(self):
        self._accounts()
        self.fake.on('POST', 'accounts/balance-recharge', {'ok': True}, status=201)
        answer = self._call(self.admin, 'wompi_set_payout_connection', on=False, api_key='new-secret')
        self.assertTrue(answer['api_key_set'])
        self.assertNotIn('new-secret', str(answer))
        self.assertEqual(self.connection.api_key, 'new-secret')
        self.assertEqual(self._call(self.admin, 'wompi_add_test_balance', account_id=self.source.id)['balance'], 5000)
        self.connection.is_live = True
        with self.assertRaises(UserError):
            self._call(self.admin, 'wompi_add_test_balance', account_id=self.source.id)
        with self.assertRaises(AccessError):
            self._call(self.preparer, 'wompi_set_payout_connection', on=True)

    def test_reports(self):
        self.fake.on('GET', 'reports/payouts', {'reports': [{'_id': 'r1', 'startDate': '2026-11-01T00:00'}]})
        self.fake.on('GET', 'reports/presigned_url', {'url': 'https://files.example.com/r1.csv'})
        found = self._call(self.preparer, 'wompi_list_payout_reports')['reports']
        self.assertEqual(found, [{'report_ref': 'r1', 'name': '2026-11-01'}])
        self.assertEqual(self._call(self.preparer, 'wompi_list_payout_reports', report_ref='r1'),
                         {'url': 'https://files.example.com/r1.csv'})

    def test_tools_for_nobody_else(self):
        payout = self._payout()
        internal = new_test_user(self.env, 'payout_nobody', groups='base.group_user')
        reference = {'reference': payout.name}
        arguments = {
            'wompi_check_breb_key': {'key': '@TWOTWO'}, 'wompi_add_test_balance': {'account_id': self.source.id},
            'wompi_prepare_payout': {'purpose': "x", 'payments': [{'name': "x", 'email': 'x@example.com', 'amount': 1}]},
            'wompi_list_payouts': {}, 'wompi_list_payout_accounts': {}, 'wompi_update_payout_accounts': {},
            'wompi_list_payout_reports': {}, 'wompi_set_payout_connection': {'on': True},
            'wompi_request_payout_approval': reference, 'wompi_approve_payout': {**reference, 'confirm': True},
            'wompi_payout_to_draft': reference, 'wompi_check_payout': reference, 'wompi_repeat_failed_payout': reference,
        }
        for name, values in arguments.items():
            with self.subTest(tool=name), self.assertRaises(AccessError):
                self._call(internal, name, **values)
        self.assertFalse(self.fake.calls)

    def test_generic_tools_need_the_permission(self):
        for model, method in (('wompi.payout', 'action_approve'), ('wompi.payout.connection', 'write')):
            with self.subTest(model=model):
                self.assertIn('money', TOOLS['call_method'].dynamic_gates(self.env, {'model': model, 'method': method}))
