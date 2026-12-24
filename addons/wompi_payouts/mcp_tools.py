# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields
from odoo.exceptions import UserError

from odoo.addons.webdoo_mcp.tools import mcp_tool, register_gate_models

# The generic record tools need the same permission as the tools of this module.
register_gate_models('money', 'wompi.payout', 'wompi.payout.line', 'wompi.payout.connection')
REFERENCE = {'type': 'string', 'minLength': 1, 'description': "Reference of the payout (PAY-...)"}
PAYMENT = {'type': 'object', 'required': ['name', 'email', 'amount'], 'properties': {
    'name': {'type': 'string'}, 'email': {'type': 'string'},
    'amount': {'type': 'number', 'exclusiveMinimum': 0, 'description': "Colombian pesos"},
    'key': {'type': 'string', 'description': "Bre-B key. With it, bank, account and document are not needed"},
    'key_type': {'type': 'string', 'enum': ['ALPHANUMERIC', 'MAIL', 'PHONE', 'IDENTIFICATION', 'ESTABLISHMENT_CODE']},
    'bank_id': {'type': 'integer', 'description': "From wompi_list_payout_accounts"},
    'account_type': {'type': 'string', 'enum': ['AHORROS', 'CORRIENTE']}, 'account_number': {'type': 'string'},
    'document_type': {'type': 'string', 'enum': ['CC', 'NIT', 'CE', 'TI', 'PP']}, 'document': {'type': 'string'},
    'person_type': {'type': 'string', 'enum': ['NATURAL', 'JURIDICA']}, 'note': {'type': 'string'}}}


def _payout(env, reference):
    payout = env['wompi.payout'].search([('name', '=', reference)])
    if not payout:
        raise UserError(env._("No payout has the reference %s.", reference))
    return payout


def _connection(env):
    connection = env['wompi.payout.connection'].search([('company_id', '=', env.company.id)], limit=1)
    if not connection:
        raise UserError(env._("Payouts are not connected."))
    return connection


def _hide(text):
    return f'…{text[-4:]}' if text else None


def _summary(payout, lines=False):
    answer = {
        'reference': payout.name, 'purpose': payout.purpose, 'state': payout.state, 'problem': payout.problem or None,
        'total': payout.total, 'payments': len(payout.line_ids), 'file': payout.file_name or None,
        'from': payout.source_id.name, 'live': payout.is_live, 'scheduled_at': str(payout.scheduled_at or '') or None,
        'requested_by': payout.requested_by.name or None, 'approved_by': payout.approved_by.name or None,
    }
    if lines:
        answer['lines'] = [{
            'name': line.name, 'amount': line.amount, 'bank': line.bank_id.name or line.key_bank or None,
            'account': _hide(line.account_number), 'key': _hide(line.key), 'key_check': line.key_check or None,
            'key_holder': line.key_holder or None, 'state': line.state or None, 'problem': line.problem or None,
        } for line in payout.line_ids]
    return answer


@mcp_tool('wompi_list_payouts', readonly=True, title="Payouts to third parties",
          description="Payouts, newest first. With reference, one payout with each of its payments.",
          schema={'type': 'object', 'properties': {
              'reference': REFERENCE,
              'state': {'type': 'string', 'enum': ['draft', 'to_approve', 'approved', 'sending', 'sent', 'paid', 'partial',
                                                   'rejected', 'cancelled']},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}})
def wompi_list_payouts(env, reference=None, state=None, limit=50):
    if reference:
        return {'payouts': [_summary(_payout(env, reference), lines=True)]}
    return {'payouts': [
        _summary(payout) for payout in env['wompi.payout'].search([('state', '=', state)] if state else [], limit=limit)]}


@mcp_tool('wompi_list_payout_accounts', readonly=True, title="Accounts and banks for payouts",
          description="Accounts that can pay, with the balance last seen, the daily limits, and the banks that can be paid.",
          schema={'type': 'object', 'properties': {'search_bank': {'type': 'string'}}})
def wompi_list_payout_accounts(env, search_bank=None):
    connection = _connection(env)
    banks = env['wompi.payout.bank'].search(
        [('connection_id', '=', connection.id)] + ([('name', 'ilike', search_bank)] if search_bank else []))
    return {'on': connection.enabled, 'live': connection.is_live, 'limits': connection.limits or None,
            'accounts': [{'id': source.id, 'name': source.name, 'balance': source.balance} for source in connection.source_ids],
            'banks': [{'id': bank.id, 'name': bank.name} for bank in banks]}


@mcp_tool('wompi_update_payout_accounts', title="Update accounts, balances and banks",
          description="Tests the keys and brings accounts, balances, banks and limits from Wompi. No money moves.")
def wompi_update_payout_accounts(env):
    _connection(env).action_update()
    return wompi_list_payout_accounts(env)


@mcp_tool('wompi_check_breb_key', readonly=True, title="Who has a Bre-B key",
          description="The holder (partly hidden by Wompi) and bank of a key. With the document, 'match' says if the key is "
                      "theirs; null means that Wompi cannot tell. No money moves.",
          schema={'type': 'object', 'required': ['key'], 'properties': {
              'key': {'type': 'string'}, 'key_type': PAYMENT['properties']['key_type'],
              'document_type': PAYMENT['properties']['document_type'], 'document': {'type': 'string'}}})
def wompi_check_breb_key(env, key, key_type=None, document_type=None, document=None):
    env['wompi.payout'].check_access('create')
    return _connection(env).sudo()._check_breb_key(key, key_type, document_type, document)


@mcp_tool('wompi_prepare_payout', gates=('money',), title="Prepare a payout",
          description="Writes a payout and, with request_approval, asks for its approval. No money leaves until another "
                      "person approves it. Each payment needs a Bre-B key, or bank, account and document.",
          schema={'type': 'object', 'required': ['purpose', 'payments'], 'properties': {
              'purpose': {'type': 'string', 'minLength': 1}, 'payments': {'type': 'array', 'minItems': 1, 'items': PAYMENT},
              'account_id': {'type': 'integer', 'description': "Account that pays. Default: the first one"},
              'payment_type': {'type': 'string', 'enum': ['PROVIDERS', 'PAYROLL', 'OTHER']},
              'mode': {'type': 'string', 'enum': ['AGGREGATOR_DIRECT', 'AGGREGATOR_MANAGED']},
              'scheduled_at': {'type': 'string', 'description': "UTC, as YYYY-MM-DD HH:MM:SS, from tomorrow on"},
              'repeat': {'type': 'string', 'enum': ['biweek', 'month']},
              'repeat_months': {'type': 'string', 'enum': ['3', '6', '12']},
              'request_approval': {'type': 'boolean'}}})
def wompi_prepare_payout(env, purpose, payments, account_id=None, request_approval=False, scheduled_at=None, **options):
    values = {**options, 'purpose': purpose, 'line_ids': [fields.Command.create({
        **{name: payment[name] for name in PAYMENT['properties'] if name in payment},
        'way': 'key' if payment.get('key') else 'bank'}) for payment in payments]}
    if account_id:
        values['source_id'] = account_id
    if scheduled_at:
        values['scheduled_at'] = fields.Datetime.to_datetime(scheduled_at)
    payout = env['wompi.payout'].create(values)
    if request_approval:
        payout.action_request()
    return _summary(payout, lines=True)


@mcp_tool('wompi_request_payout_approval', gates=('money',), title="Ask for the approval of a payout",
          description="Checks the Bre-B keys and sends the draft to whoever approves. It cannot change after that.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {'reference': REFERENCE}})
def wompi_request_payout_approval(env, reference):
    payout = _payout(env, reference)
    payout.action_request()
    return _summary(payout, lines=True)


@mcp_tool('wompi_approve_payout', gates=('money',), title="Approve a payout",
          description="Sends the money. It cannot be undone. Only a person with the permission, who did not prepare it. "
                      "Without confirm it only shows what would be paid.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {
              'reference': REFERENCE, 'confirm': {'type': 'boolean'}}})
def wompi_approve_payout(env, reference, confirm=False):
    payout = _payout(env, reference)
    if confirm:
        payout.action_approve()
    return {**_summary(payout, lines=True), 'can_approve': payout.can_approve}


@mcp_tool('wompi_payout_to_draft', gates=('money',), title="Take a payout back to draft",
          description="Only before it is sent.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {'reference': REFERENCE}})
def wompi_payout_to_draft(env, reference):
    payout = _payout(env, reference)
    payout.action_back_to_draft()
    return _summary(payout)


@mcp_tool('wompi_check_payout', title="Ask Wompi about a payout",
          description="Updates a payout that was sent, and each of its payments.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {'reference': REFERENCE}})
def wompi_check_payout(env, reference):
    payout = _payout(env, reference)
    payout.action_check()
    return _summary(payout, lines=True)


@mcp_tool('wompi_repeat_failed_payout', gates=('money',), title="Prepare again what was not paid",
          description="A new draft with the payments that Wompi could not make.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {'reference': REFERENCE}})
def wompi_repeat_failed_payout(env, reference):
    action = _payout(env, reference).action_copy_not_paid()
    return _summary(env['wompi.payout'].browse(action['res_id']), lines=True)


@mcp_tool('wompi_list_payout_reports', readonly=True, title="Payout reports",
          description="Reports made by Wompi. With report_ref, a temporary address to download one.",
          schema={'type': 'object', 'properties': {
              'periodicity': {'type': 'string', 'enum': ['daily', 'weekly', 'biweekly', 'monthly']},
              'report_type': {'type': 'string', 'enum': ['payouts', 'transactions']}, 'report_ref': {'type': 'string'}}})
def wompi_list_payout_reports(env, periodicity='monthly', report_type='payouts', report_ref=None):
    report = env['wompi.payout.report'].create({
        'connection_id': _connection(env).id, 'periodicity': periodicity, 'report_type': report_type})
    if report_ref:
        line = env['wompi.payout.report.line'].create({'report_id': report.id, 'wompi_ref': report_ref})
        return {'url': line._get_url()}
    report.action_search()
    return {'reports': [{'report_ref': line.wompi_ref, 'name': line.name} for line in report.line_ids]}


@mcp_tool('wompi_set_payout_connection', gates=('secrets', 'money'), title="Set up payouts",
          description="Keys and options of Wompi's payouts, for administrators. Keys are saved and never shown again.",
          schema={'type': 'object', 'properties': {
              'on': {'type': 'boolean'}, 'live': {'type': 'boolean'},
              'one_person_can_do_both': {'type': 'boolean'}, 'api_key': {'type': 'string'},
              'user_principal_id': {'type': 'string'}, 'events_secret': {'type': 'string'}}})
def wompi_set_payout_connection(env, on=None, live=None, one_person_can_do_both=None, api_key=None, user_principal_id=None,
                                events_secret=None):
    Connection = env['wompi.payout.connection']
    connection = Connection.search([('company_id', '=', env.company.id)], limit=1) or Connection.create({})
    values = {'enabled': on, 'is_live': live, 'single_person': one_person_can_do_both, 'api_key': api_key,
              'user_principal_ref': user_principal_id, 'events_secret': events_secret}
    connection.write({name: value for name, value in values.items() if value is not None})
    return {'on': connection.enabled, 'live': connection.is_live, 'one_person_can_do_both': connection.single_person,
            'api_key_set': bool(connection.api_key), 'user_principal_id_set': bool(connection.user_principal_ref),
            'events_secret_set': bool(connection.events_secret)}


@mcp_tool('wompi_add_test_balance', title="Add pretend money",
          description="Adds 10 million pretend pesos to an account of Wompi's test environment.",
          schema={'type': 'object', 'required': ['account_id'], 'properties': {'account_id': {'type': 'integer'}}})
def wompi_add_test_balance(env, account_id):
    source = env['wompi.payout.source'].browse(account_id).exists()
    source.action_add_test_balance()
    return {'balance': source.balance}
