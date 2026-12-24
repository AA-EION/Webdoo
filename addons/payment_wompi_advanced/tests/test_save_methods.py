# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.exceptions import UserError
from odoo.tests import mute_logger, tagged

from odoo.addons.payment_wompi_advanced.tests.common import CONTRACTS, WompiCase

FORM = {'accept_terms': 'on', 'accept_personal_data': 'on', 'terms_token': 'terms.jwt', 'personal_data_token': 'data.jwt'}
SOURCE = {'id': 555, 'status': 'AVAILABLE', 'public_data': {'last_four': '4242', 'exp_month': '08', 'exp_year': '28'}}


@tagged('post_install', '-at_install')
class TestWompiSaveMethods(WompiCase):

    def _saving(self, code='card', operation='validation', **values):
        return self._create_transaction('redirect', **{
            'payment_method_id': self.methods[code].id, 'operation': operation, 'tokenize': True,
            'amount': 0 if operation == 'validation' else self.amount, **values})

    def test_page_of_ours_only_when_saving(self):
        tx = self._saving()
        self.assertTrue(tx._get_specific_rendering_values(None)['api_url'].startswith('/payment/wompi/save/'))
        tx = self._create_transaction('redirect', reference='normal')
        self.assertEqual(tx._get_specific_rendering_values(None)['api_url'], 'https://checkout.wompi.co/p/')

    def test_page_needs_its_own_link(self):
        first, second = self._saving(), self._saving(reference='other')
        link = first._wompi_save_url()
        page = self.url_open(link)
        self.assertEqual(page.status_code, 200)
        self.assertIn('https://wompi.com/t.pdf', page.text)
        self.assertIn('https://wompi.com/d.pdf', page.text)
        self.assertEqual(page.headers['Cache-Control'], 'no-store')
        for wrong in (link.replace(f'/{first.id}/', f'/{second.id}/'), link[:-1] + ('a' if link[-1] != 'a' else 'b')):
            self.assertEqual(self.url_open(wrong).status_code, 404)

    def test_save_card(self):
        tx = self._saving()
        self.fake.on('POST', 'payment_sources', SOURCE, status=201)
        response = self.url_open(tx._wompi_save_url(), data={
            **FORM, 'csrf_token': self.csrf_token(), 'any_name': 'tok_test_1234_abcde'}, allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        sent = self.fake.sent('POST', 'payment_sources')[0]
        self.assertEqual((sent['type'], sent['token']), ('CARD', 'tok_test_1234_abcde'))
        self.assertEqual((sent['acceptance_token'], sent['accept_personal_auth']), ('terms.jwt', 'data.jwt'))
        self.assertEqual(tx.state, 'done')
        token = tx.token_id
        self.assertEqual((token.provider_ref, token.payment_details, token.wompi_expiry), ('555', '4242', '08/28'))
        self.assertEqual(token.partner_id, self.partner)
        self.assertTrue(tx.wompi_contracts_date)
        self.assertFalse(tx.wompi_token)

    def test_contracts_are_needed(self):
        tx = self._saving()
        response = self.url_open(tx._wompi_save_url(), data={
            'csrf_token': self.csrf_token(), 'terms_token': 'x', 'personal_data_token': 'y',
            'any_name': 'tok_test_1234_abcde'}, allow_redirects=False)
        self.assertIn('problem=contracts', response.headers['Location'])
        self.assertFalse(tx.wompi_token)
        self.assertFalse(self.fake.sent('POST', 'payment_sources'))

    def test_card_token_must_look_like_one(self):
        tx = self._saving()
        for token in (None, '4242424242424242', 'tok_prod_1234_abcde'):
            with self.subTest(token=token), self.assertRaises(UserError):
                tx._wompi_start_saving(CONTRACTS, token=token)

    def test_pay_and_save(self):
        tx = self._saving(operation='online_redirect')
        self.fake.on('POST', 'payment_sources', SOURCE, status=201)
        self.fake.on('POST', 'transactions', {'id': 'pay-7', 'status': 'PENDING'}, status=201)
        tx._wompi_start_saving(CONTRACTS, token='tok_test_1234_abcde')
        self.assertEqual((tx.state, tx.provider_reference), ('pending', 'pay-7'))
        sent = self.fake.sent('POST', 'transactions')[0]
        self.assertEqual((sent['payment_source_id'], sent['reference']), (555, tx.reference))
        self.assertNotIn('recurrent', sent)
        tx._wompi_advance()
        self.assertEqual(len(self.fake.sent('POST', 'transactions')), 1)
        tx._record(self._payment_data(tx, wompi_id='pay-7'))
        self._run_processing()
        self.assertEqual(tx.state, 'done')
        self.assertEqual(self.env['payment.token'].search_count([('provider_ref', '=', '555')]), 1)

    def test_card_that_the_bank_checks(self):
        tx = self._saving()
        self.fake.on('POST', 'payment_sources', {'id': 555, 'status': 'PENDING', 'extra': {'three_ds_auth': {
            'current_step': 'CHALLENGE', 'current_step_status': 'PENDING', 'three_ds_method_data': '&lt;b&gt;Bank'}}},
            status=201)
        tx._wompi_start_saving(CONTRACTS, token='tok_test_1234_abcde')
        self.assertEqual((tx.state, tx.wompi_next_step['type']), ('draft', 'three_ds'))
        self.fake.on('GET', 'payment_sources/555', SOURCE)
        tx._wompi_advance()
        self.assertEqual(tx.state, 'done')
        self.assertEqual(len(self.fake.sent('POST', 'payment_sources')), 1)

    def test_save_nequi_with_its_notice(self):
        tx = self._saving('nequi')
        self.fake.on('POST', 'tokens/nequi', {'id': 'nequi_test_1', 'status': 'PENDING'}, status=201)
        self.fake.on('GET', 'tokens/nequi/nequi_test_1', {'id': 'nequi_test_1', 'status': 'PENDING'})
        with self.assertRaises(UserError):
            tx._wompi_start_saving(CONTRACTS, phone='123')
        tx._wompi_start_saving(CONTRACTS, phone='+57 399 111 1111')
        self.assertEqual(self.fake.sent('POST', 'tokens/nequi'), [{'phone_number': '3991111111'}])
        self.assertEqual(tx.state, 'draft')
        self.fake.on('GET', 'tokens/nequi/nequi_test_1', {'id': 'nequi_test_1', 'status': 'APPROVED'})
        self.fake.on('POST', 'payment_sources', {
            'id': 556, 'status': 'AVAILABLE', 'public_data': {'phone_number': '3991111111'}}, status=201)
        response = self._send_notice(self._notice(
            'nequi_token.updated', 'nequi_token', {'id': 'nequi_test_1', 'status': 'APPROVED'},
            ['nequi_token.id', 'nequi_token.status']))
        self.assertEqual(response.status_code, 200)
        self.assertEqual((tx.state, tx.token_id.payment_details), ('done', '1111'))

    def test_nequi_refused_by_the_customer(self):
        tx = self._saving('nequi')
        self.fake.on('POST', 'tokens/nequi', {'id': 'nequi_test_1', 'status': 'PENDING'}, status=201)
        self.fake.on('GET', 'tokens/nequi/nequi_test_1', {'id': 'nequi_test_1', 'status': 'DECLINED'})
        tx._wompi_start_saving(CONTRACTS, phone='3992222222')
        tx._wompi_advance()
        self.assertEqual((tx.state, tx.wompi_error_code), ('error', 'declined'))
        self.assertFalse(tx.token_id)

    def test_save_bancolombia(self):
        tx = self._saving('bancolombia')
        self.fake.on('POST', 'tokens/bancolombia_transfer', {
            'id': 'ban_1', 'status': 'PENDING', 'authorization_url': 'https://bank.example.com/ok'}, status=201)
        self.fake.on('GET', 'tokens/bancolombia_transfer/ban_1', {'id': 'ban_1', 'status': 'PENDING'})
        response = self.url_open(
            tx._wompi_save_url(), data={**FORM, 'csrf_token': self.csrf_token()}, allow_redirects=False)
        self.assertEqual(response.headers['Location'], 'https://bank.example.com/ok')
        sent = self.fake.sent('POST', 'tokens/bancolombia_transfer')[0]
        self.assertTrue(sent['redirect_url'].endswith(tx._wompi_save_url()))
        self.fake.on('GET', 'tokens/bancolombia_transfer/ban_1', {'id': 'ban_1', 'status': 'APPROVED'})
        self.fake.on('POST', 'payment_sources', {'id': 557, 'status': 'AVAILABLE'}, status=201)
        tx._wompi_advance()
        self.assertEqual(tx.state, 'done')

    def _daviplata(self):
        tx = self._saving('daviplata')
        base = 'https://sandbox.wompi.co/v1/daviplata'
        self.fake.on('POST', 'tokens/daviplata', {'id': 'dav_1', 'status': 'PENDING', 'url_services': {
            'token': 't1', 'code_otp_send': f'{base}/send', 'code_otp_validate': f'{base}/validate'}}, status=201)
        self.fake.on('GET', 'tokens/daviplata/dav_1', {'id': 'dav_1', 'status': 'PENDING'})
        self.fake.on('POST', 'daviplata/send', body={'data': {'access_token': 't2'}})
        tx._wompi_start_saving(CONTRACTS, phone='3991111111', document_type='CC', document='1099888777')
        return tx

    def test_save_daviplata(self):
        tx = self._daviplata()
        self.assertEqual((tx.wompi_next_step['type'], tx.wompi_next_step['token']), ('code', 't2'))
        self.fake.on('POST', 'daviplata/validate', body={
            'data': {'status': 'PENDING', 'faultstring': "Clave errada", 'access_token': 't3'}})
        tx._wompi_validate_code('111111')
        self.assertEqual(self.fake.calls[-1]['headers']['Authorization'], 'Bearer t2')
        self.assertTrue(tx.wompi_next_step['wrong'])
        self.fake.on('POST', 'daviplata/validate', body={'data': {'status': 'APPROVED'}})
        self.fake.on('GET', 'tokens/daviplata/dav_1', {'id': 'dav_1', 'status': 'APPROVED'})
        self.fake.on('POST', 'payment_sources', {'id': 558, 'status': 'AVAILABLE'}, status=201)
        page = self.url_open(tx._wompi_save_url() + '/code', data={
            'csrf_token': self.csrf_token(), 'code': '574829'}, allow_redirects=False)
        self.assertEqual(page.status_code, 303)
        self.assertEqual((tx.state, tx.token_id.provider_ref), ('done', '558'))

    def test_daviplata_too_many_wrong_codes(self):
        tx = self._daviplata()
        self.fake.on('POST', 'daviplata/validate', status=500, body={'data': {'status': 'DECLINED'}})
        tx._wompi_validate_code('111111')
        self.assertEqual(tx.state, 'error')

    @mute_logger('odoo.addons.payment_wompi_advanced.models.payment_transaction')
    def test_daviplata_addresses_must_be_of_wompi(self):
        tx = self._daviplata()
        for url in ('https://wompi.co.evil.com/x', 'http://api.wompi.co/x', 'https://evilwompi.co/x'):
            self._update_transaction(tx, wompi_next_step={**tx.wompi_next_step, 'code_otp_validate': url})
            calls = len(self.fake.calls)
            with self.subTest(url=url), self.assertRaises(UserError):
                tx._wompi_validate_code('123456')
            self.assertEqual(len(self.fake.calls), calls)

    def test_status_route_never_shows_secrets(self):
        tx = self._daviplata()
        access_token = tx._wompi_save_url().rsplit('/', 1)[1]
        answer = self.make_jsonrpc_request('/payment/wompi/save/status', {'tx_id': tx.id, 'access_token': access_token})
        self.assertEqual(answer, {'waiting': True})

    def test_no_answer_while_saving_waits(self):
        tx = self._saving()
        self.fake.no_answer('POST', 'payment_sources')
        tx._wompi_start_saving(CONTRACTS, token='tok_test_1234_abcde')
        self.assertEqual(tx.state, 'draft')
        self.fake.on('POST', 'payment_sources', SOURCE, status=201)
        tx._wompi_advance()
        self.assertEqual(tx.state, 'done')

    def test_removing_disconnects_at_wompi(self):
        self.fake.on('PUT', 'payment_sources/777/void', {'id': 777, 'status': 'VOIDED'})
        self._saved_method('daviplata').active = False
        self.assertEqual(self.fake.calls[-1]['method'], 'PUT')
        calls = len(self.fake.calls)
        self._saved_method('card').active = False
        self.assertEqual(len(self.fake.calls), calls)
        self.fake.no_answer('PUT', 'payment_sources/777/void')
        token = self._saved_method('bancolombia')
        with mute_logger('odoo.addons.payment_wompi_advanced.models.payment_token'):
            token.active = False
        self.assertFalse(token.active)
