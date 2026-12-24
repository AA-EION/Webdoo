# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields

from odoo.addons.webdoo_mcp.tools import mcp_tool, register_gate_models

# The generic record tools need the same permission as the tools of this module.
register_gate_models('money', 'wompi.payment.link')


def _summary(link):
    return {
        'id': link.id, 'title': link.name, 'state': link.state, 'url': link.url or None,
        'amount': None if link.open_amount else link.amount, 'single_use': link.single_use,
        'expires_at': str(link.expires_at or '') or None, 'paid': link.paid_amount,
    }


@mcp_tool('wompi_create_payment_link', gates=('money',), title="Create a payment link",
          description="Creates a Wompi link that anyone can pay, without an order. Amounts in Colombian pesos, taxes "
                      "included; without amount the customer writes it. A link that was created cannot be edited.",
          schema={'type': 'object', 'required': ['title', 'description'], 'properties': {
              'title': {'type': 'string', 'minLength': 1}, 'description': {'type': 'string', 'minLength': 1},
              'amount': {'type': 'number', 'exclusiveMinimum': 0},
              'single_use': {'type': 'boolean', 'description': "Close after the first payment. Default: true"},
              'expires_at': {'type': 'string', 'description': "UTC, as YYYY-MM-DD HH:MM:SS"},
              'vat': {'type': 'number', 'description': "Percentage included in the amount"},
              'consumption_tax': {'type': 'number', 'description': "Percentage included in the amount"},
              'collect_shipping': {'type': 'boolean'}, 'collect_document': {'type': 'boolean'},
              'question_1': {'type': 'string', 'maxLength': 24}, 'question_1_required': {'type': 'boolean'},
              'question_2': {'type': 'string', 'maxLength': 24}, 'question_2_required': {'type': 'boolean'},
              'sku': {'type': 'string', 'maxLength': 36}, 'image_url': {'type': 'string'},
              'redirect_url': {'type': 'string'}}})
def wompi_create_payment_link(env, title, description, amount=None, expires_at=None, **options):
    link = env['wompi.payment.link'].create({
        **options, 'name': title, 'description': description, 'amount': amount or 0, 'open_amount': not amount,
        'expires_at': fields.Datetime.to_datetime(expires_at) if expires_at else False,
    })
    link.action_create_link()
    return _summary(link)


@mcp_tool('wompi_list_payment_links', readonly=True, title="Payment links",
          description="Links created here, newest first, with what was paid.",
          schema={'type': 'object', 'properties': {
              'state': {'type': 'string', 'enum': ['draft', 'open', 'closed']},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}})
def wompi_list_payment_links(env, state=None, limit=50):
    links = env['wompi.payment.link'].search([('state', '=', state)] if state else [], limit=limit)
    return {'links': [_summary(link) for link in links]}


@mcp_tool('wompi_list_link_payments', readonly=True, title="Payments of a link",
          description="Who paid a link, with their answers.",
          schema={'type': 'object', 'required': ['id'], 'properties': {'id': {'type': 'integer'}}})
def wompi_list_link_payments(env, id):  # noqa: A002
    link = env['wompi.payment.link'].browse(id).exists()
    link.check_access('read')
    return {'payments': [{
        'wompi_id': payment.wompi_ref, 'state': payment.state, 'amount': payment.amount, 'method': payment.method,
        'date': str(payment.date), 'name': payment.customer_name, 'email': payment.customer_email,
        'phone': payment.customer_phone, 'document': payment.customer_document or None,
        'answers': payment.answers or None, 'shipping_address': payment.shipping_address or None,
    } for payment in link.payment_ids]}


@mcp_tool('wompi_close_payment_link', gates=('money',), title="Close a payment link",
          description="Nobody else can pay with it. It cannot be opened again.",
          schema={'type': 'object', 'required': ['id'], 'properties': {'id': {'type': 'integer'}}})
def wompi_close_payment_link(env, id):  # noqa: A002
    link = env['wompi.payment.link'].browse(id).exists()
    link.action_close_link()
    return _summary(link)
