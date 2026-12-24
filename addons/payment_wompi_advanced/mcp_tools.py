# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.exceptions import UserError

from odoo.addons.payment import utils as payment_utils
from odoo.addons.webdoo_mcp.tools import mcp_tool, register_gate_models

# The generic record tools need the same permission as the tools of this module.
register_gate_models('money', 'wompi.manual.refund')
REFERENCE = {'type': 'string', 'minLength': 1, 'maxLength': 255, 'description': "Reference of the payment"}


def _provider(env, provider_id=None):
    domain = [('code', '=', 'wompi')] + ([('id', '=', provider_id)] if provider_id else [])
    provider = env['payment.provider'].search(domain, limit=1)
    if not provider:
        raise UserError(env._("There is no active Wompi provider."))
    return provider


def _payment(env, reference):
    tx = env['payment.transaction'].search([('reference', '=', reference), ('provider_code', '=', 'wompi')], limit=1)
    if not tx:
        raise UserError(env._("No Wompi payment has the reference %s.", reference))
    payment_utils.check_rights_on_recordset(tx)
    return tx.sudo()


def _summary(tx):
    return {
        'id': tx.id, 'reference': tx.reference, 'operation': tx.operation, 'amount': tx.amount,
        'currency': tx.currency_id.name, 'state': tx.state, 'message': tx.state_message or '',
        'problem': tx.wompi_error_code or None, 'wompi_id': tx.provider_reference or None,
        'payment_method': tx.payment_method_id.code, 'customer': tx.partner_id.display_name,
        'last_check': str(tx.wompi_last_check or ''),
    }


@mcp_tool('wompi_test_connection', readonly=True, title="Test the connection with Wompi",
          description="Tries the keys of the Wompi provider without moving money. Keys are set with "
                      "payments_set_provider and never shown.",
          schema={'type': 'object', 'properties': {'provider_id': {'type': 'integer'}}})
def wompi_test_connection(env, provider_id=None):
    provider = _provider(env, provider_id)
    provider.check_access('write')
    return provider._wompi_test_connection()


@mcp_tool('wompi_set_options', gates=('secrets',), title="Wompi options",
          description="Minutes until Wompi's payment page expires (0: never), whether customers can save payment "
                      "methods, whether cards are only reserved and captured by hand later, and whether refunds are "
                      "asked to Wompi's API. Turn the last one on only if Wompi confirmed it for this account.",
          schema={'type': 'object', 'properties': {
              'provider_id': {'type': 'integer'}, 'checkout_minutes': {'type': 'integer', 'minimum': 0},
              'save_methods': {'type': 'boolean'}, 'capture_manually': {'type': 'boolean'},
              'refund_api': {'type': 'boolean'}}})
def wompi_set_options(env, provider_id=None, checkout_minutes=None, save_methods=None, capture_manually=None,
                      refund_api=None):
    provider = _provider(env, provider_id)
    values = {'wompi_checkout_minutes': checkout_minutes, 'allow_tokenization': save_methods,
              'capture_manually': capture_manually, 'wompi_refund_api': refund_api}
    provider.write({name: value for name, value in values.items() if value is not None})
    return {'checkout_minutes': provider.wompi_checkout_minutes, 'save_methods': provider.allow_tokenization,
            'capture_manually': provider.capture_manually, 'refund_api': provider.wompi_refund_api}


@mcp_tool('wompi_list_payments', readonly=True, title="Payments with Wompi",
          description="Payments and refunds, newest first. With needs_attention, only the ones a person has to look "
                      "at: no answer from Wompi, refunds to do in its panel, or payments that never arrived.",
          schema={'type': 'object', 'properties': {
              'state': {'type': 'string', 'enum': ['draft', 'pending', 'authorized', 'done', 'cancel', 'error']},
              'needs_attention': {'type': 'boolean'}, 'reference': {'type': 'string'},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}})
def wompi_list_payments(env, state=None, needs_attention=False, reference=None, limit=50):
    domain = [('provider_code', '=', 'wompi')]
    if state:
        domain.append(('state', '=', state))
    if needs_attention:
        domain.append(('wompi_error_code', 'in', ('no_answer', 'refund_unavailable', 'never_arrived')))
    if reference:
        domain.append(('reference', 'ilike', reference))
    txs = env['payment.transaction'].search(domain, limit=limit)
    txs.check_access('write')
    return {'payments': [_summary(tx) for tx in txs.sudo()]}


@mcp_tool('wompi_check_payment', title="Ask Wompi about a payment",
          description="Asks Wompi for the payment and updates it here. 'unknown' means that Wompi could not be asked, "
                      "not that the payment does not exist.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {'reference': REFERENCE}})
def wompi_check_payment(env, reference):
    tx = _payment(env, reference)
    result = tx._wompi_check()
    return {'result': result, 'payment': _summary(tx),
            'note': "The new state shows in a moment, in wompi_list_payments." if result == 'found' else ''}


@mcp_tool('wompi_refund_payment', gates=('money',), title="Refund a payment",
          description="Returns money to the customer. Without confirm it only says how it would be done: 'void' (a "
                      "recent card payment, whole amount), 'api', or 'manual' (in Wompi's panel, and then "
                      "wompi_record_refund). With confirm it asks Wompi.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {
              'reference': REFERENCE, 'amount': {'type': 'number', 'exclusiveMinimum': 0,
                                                 'description': "Default: the whole payment"},
              'confirm': {'type': 'boolean'}}})
def wompi_refund_payment(env, reference, amount=None, confirm=False):
    tx = _payment(env, reference)
    answer = {'way': tx._wompi_refund_way(amount), 'left_to_refund': tx._wompi_refundable_amount()}
    if confirm and answer['way'] != 'manual':
        # The same as the button of the payment, with its checks
        if tx.state != 'done':
            raise UserError(env._("Only confirmed payments can be refunded."))
        answer['refund'] = _summary(tx.with_context(payment_backend_action=True)._refund(amount_to_refund=amount))
    return answer


@mcp_tool('wompi_record_refund', gates=('money',), title="Record a refund made in Wompi's panel",
          description="Records money that was already returned in Wompi's panel. Nothing is sent to Wompi.",
          schema={'type': 'object', 'required': ['reference', 'amount'], 'properties': {
              'reference': REFERENCE, 'amount': {'type': 'number', 'exclusiveMinimum': 0}, 'note': {'type': 'string'}}})
def wompi_record_refund(env, reference, amount, note=None):
    return {'refund': _summary(_payment(env, reference)._wompi_record_refund(amount, note=note))}


@mcp_tool('wompi_settle_refund', gates=('money',), title="Close a refund without an answer",
          description="For a refund that is still pending because Wompi never answered. Look in Wompi's panel first: "
                      "saying that it was not returned lets somebody return it again.",
          schema={'type': 'object', 'required': ['reference', 'returned'], 'properties': {
              'reference': REFERENCE, 'returned': {'type': 'boolean'}}})
def wompi_settle_refund(env, reference, returned):
    tx = _payment(env, reference)
    tx._wompi_settle_refund(returned)
    return {'refund': _summary(tx)}


@mcp_tool('wompi_capture_payment', gates=('money',), title="Capture or release a reserved amount",
          description="For a card payment in state 'authorized'. Captures the amount (all of it by default) or "
                      "releases it with release.",
          schema={'type': 'object', 'required': ['reference'], 'properties': {
              'reference': REFERENCE, 'amount': {'type': 'number', 'exclusiveMinimum': 0},
              'release': {'type': 'boolean'}}})
def wompi_capture_payment(env, reference, amount=None, release=False):
    tx = _payment(env, reference)
    if tx.state != 'authorized':
        raise UserError(env._("This payment has no reserved amount."))
    if amount and tx.currency_id.compare_amounts(amount, tx.amount) > 0:
        raise UserError(env._("The amount is more than what was reserved."))
    tx = tx.with_context(payment_backend_action=True)
    return {'payment': _summary(tx._void() if release else tx._capture(amount_to_capture=amount))}


@mcp_tool('wompi_list_saved_methods', readonly=True, title="Payment methods saved with Wompi",
          description="Saved cards and accounts, with their last digits. Never the reference used to charge them.",
          schema={'type': 'object', 'properties': {
              'partner_id': {'type': 'integer'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}})
def wompi_list_saved_methods(env, partner_id=None, limit=50):
    domain = [('provider_code', '=', 'wompi')] + ([('partner_id', '=', partner_id)] if partner_id else [])
    return {'methods': [{
        'id': token.id, 'customer': token.partner_id.display_name, 'name': token.display_name,
        'type': token.payment_method_id.code, 'expiry': token.wompi_expiry or None,
    } for token in env['payment.token'].search(domain, limit=limit)]}


@mcp_tool('wompi_remove_saved_method', gates=('irreversible',), title="Remove a saved payment method",
          description="The method cannot be charged again. Bancolombia and DaviPlata are disconnected at Wompi too.",
          schema={'type': 'object', 'required': ['id'], 'properties': {'id': {'type': 'integer'}}})
def wompi_remove_saved_method(env, id):  # noqa: A002
    token = env['payment.token'].search([('id', '=', id), ('provider_code', '=', 'wompi')])
    if not token:
        raise UserError(env._("There is no saved method %s.", id))
    token.active = False
    return {'removed': id}


@mcp_tool('wompi_list_banks', readonly=True, title="Banks for PSE",
          description="The banks that Wompi accepts for PSE, with their codes.")
def wompi_list_banks(env):
    provider = _provider(env)
    provider.check_access('write')
    return {'banks': provider._wompi_banks()}
