# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.payment_wompi_advanced.errors import WompiNoAnswer

_logger = logging.getLogger(__name__)

STATES = {'APPROVED': 'paid', 'PENDING': 'pending', 'VOIDED': 'voided', 'DECLINED': 'declined', 'ERROR': 'declined'}
LINK_URL = 'https://checkout.wompi.co/l/'


class WompiPaymentLink(models.Model):
    _name = 'wompi.payment.link'
    _description = "Wompi payment link"
    _order = 'id DESC'

    name = fields.Char(string="Title", required=True, help="The customer reads it on Wompi's page.")
    description = fields.Char(required=True, help="What is being paid. The customer reads it on Wompi's page.")
    provider_id = fields.Many2one(
        'payment.provider', string="Payment Provider", required=True, domain=[('code', '=', 'wompi')],
        default=lambda self: self._default_provider_id(), ondelete='restrict')
    company_id = fields.Many2one(related='provider_id.company_id', store=True, index=True)
    currency_id = fields.Many2one('res.currency', compute='_compute_currency_id')
    open_amount = fields.Boolean(string="The customer writes the amount")
    amount = fields.Monetary(help="Taxes included.")
    vat = fields.Float(string="VAT (%)", help="Included in the amount. 0 if there is none.")
    consumption_tax = fields.Float(string="Consumption Tax (%)", help="Included in the amount. 0 if there is none.")
    single_use = fields.Boolean(string="Only One Payment", default=True, help="It closes after the first approved payment.")
    expires_at = fields.Datetime(string="Expires", help="Empty: it does not expire.")
    collect_shipping = fields.Boolean(string="Ask for the Delivery Address")
    collect_document = fields.Boolean(string="Ask for the Legal ID")
    question_1 = fields.Char(string="First Question", size=24, help="Something else to ask, such as an order number.")
    question_1_required = fields.Boolean(string="First Answer Required")
    question_2 = fields.Char(string="Second Question", size=24)
    question_2_required = fields.Boolean(string="Second Answer Required")
    sku = fields.Char(string="Internal Code", size=36)
    image_url = fields.Char(string="Image Address", help="A public address that starts with https://.")
    redirect_url = fields.Char(string="Return Address", help="Where the customer goes after paying. Empty: Wompi's own page.")
    state = fields.Selection(readonly=True, default='draft', required=True, copy=False, selection=[
        ('draft', "Draft"), ('open', "Open"), ('closed', "Closed")])
    wompi_ref = fields.Char(string="Wompi Link", readonly=True, copy=False, index='btree_not_null')
    url = fields.Char(string="Link", readonly=True, copy=False)
    payment_ids = fields.One2many('wompi.link.payment', 'link_id', string="Payments", readonly=True)
    paid_amount = fields.Monetary(string="Paid", compute='_compute_paid_amount')

    @api.model
    def _default_provider_id(self):
        return self.env['payment.provider'].sudo().search(
            [('code', '=', 'wompi'), ('company_id', '=', self.env.company.id)], limit=1).id

    def _compute_currency_id(self):
        self.currency_id = self.env.ref('base.COP')

    @api.depends('payment_ids.state', 'payment_ids.amount')
    def _compute_paid_amount(self):
        for link in self:
            link.paid_amount = sum(link.payment_ids.filtered(lambda payment: payment.state == 'paid').mapped('amount'))

    @api.constrains('amount', 'open_amount', 'vat', 'consumption_tax', 'image_url', 'redirect_url')
    def _check_values(self):
        for link in self:
            if not link.open_amount and link.amount <= 0:
                raise ValidationError(self.env._("Write the amount, or let the customer write it."))
            if not (0 <= link.vat <= 100 and 0 <= link.consumption_tax <= 100):
                raise ValidationError(self.env._("Taxes are a percentage between 0 and 100."))
            for url in (link.image_url, link.redirect_url):
                if url and not url.startswith('https://'):
                    raise ValidationError(self.env._("Addresses must start with https://."))

    def write(self, vals):
        fixed = set(vals) & set(self._wompi_link_fields())
        if fixed and any(link.state != 'draft' for link in self):
            raise UserError(self.env._("A link that was created cannot change. Close it and duplicate it."))
        return super().write(vals)

    @api.model
    def _wompi_link_fields(self):
        return ('name', 'description', 'provider_id', 'open_amount', 'amount', 'vat', 'consumption_tax', 'single_use',
                'expires_at', 'collect_shipping', 'collect_document', 'question_1', 'question_1_required',
                'question_2', 'question_2_required', 'sku', 'image_url', 'redirect_url')

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(link.state != 'draft' for link in self):
            raise UserError(self.env._("Only drafts can be deleted. Close the link instead."))

    # === WOMPI === #

    def _wompi_link_payload(self):
        self.ensure_one()
        payload = {
            'name': self.name, 'description': self.description, 'single_use': self.single_use,
            'collect_shipping': self.collect_shipping, 'collect_customer_legal_id': self.collect_document,
            'currency': 'COP', 'amount_in_cents': None if self.open_amount else round(self.amount * 100),
        }
        if self.expires_at:
            payload['expires_at'] = self.provider_id._wompi_format_date(self.expires_at)
        for name in ('sku', 'image_url', 'redirect_url'):
            if self[name]:
                payload[name] = self[name]
        questions = [
            {'label': self[name], 'is_required': self[f'{name}_required']}
            for name in ('question_1', 'question_2') if self[name]]
        if questions:
            payload['customer_data'] = {'customer_references': questions}
        rates = {'VAT': self.vat, 'CONSUMPTION': self.consumption_tax}
        if self.open_amount:
            taxes = [{'type': name, 'percentage': rate} for name, rate in rates.items() if rate]
        else:
            # The amount includes the taxes; Wompi wants how much of it each one is.
            base = payload['amount_in_cents'] / (1 + sum(rates.values()) / 100)
            taxes = [{'type': name, 'amount_in_cents': round(base * rate / 100)} for name, rate in rates.items() if rate]
        if taxes:
            payload['taxes'] = taxes
        return payload

    def action_create_link(self):
        """Create the link at Wompi, so that it can be shared."""
        self.ensure_one()
        self.check_access('write')
        self.lock_for_update()
        if self.state != 'draft':
            raise UserError(self.env._("This link was already created."))
        if self.expires_at and self.expires_at <= fields.Datetime.now() + timedelta(minutes=1):
            raise UserError(self.env._("The link would already be expired."))
        link = self.sudo()
        link.provider_id._wompi_check_can_move_money()
        data = link.provider_id._wompi_request('POST', 'payment_links', link._wompi_link_payload())
        if not isinstance(data, dict) or not data.get('id'):
            raise WompiNoAnswer(self.env._("Wompi did not give a valid answer."))
        link.write({'state': 'open', 'wompi_ref': str(data['id']), 'url': f"{LINK_URL}{data['id']}"})

    def action_close_link(self):
        """Nobody else can pay with the link."""
        self.ensure_one()
        self.check_access('write')
        if self.state != 'open':
            raise UserError(self.env._("Only an open link can be closed."))
        link = self.sudo()
        link.provider_id._wompi_check_can_move_money()
        link.provider_id._wompi_request('PATCH', f'payment_links/{link.wompi_ref}', {'active': False})
        link.state = 'closed'

    def _wompi_record_payment(self, data):
        """Keep what Wompi says about a payment made with this link."""
        self.ensure_one()
        state = STATES.get(data.get('status'))
        if not state or not data.get('id') or str(data.get('payment_link_id')) != self.wompi_ref:
            return self.env['wompi.link.payment']
        self.lock_for_update()  # Wompi can send the same notice twice at once
        payment = self.payment_ids.filtered(lambda known: known.wompi_ref == str(data['id']))
        if payment and (payment.state == state or (payment.state in ('paid', 'voided') and state != 'voided')):
            return payment  # an old notice that arrives late
        customer = data.get('customer_data') if isinstance(data.get('customer_data'), dict) else {}
        address = data.get('shipping_address') if isinstance(data.get('shipping_address'), dict) else {}
        questions = customer.get('customer_references')
        values = {
            'state': state,
            'reference': data.get('reference'),
            'amount': int(data.get('amount_in_cents') or 0) / 100,
            'method': data.get('payment_method_type'),
            'customer_name': customer.get('full_name'),
            'customer_email': data.get('customer_email'),
            'customer_phone': customer.get('phone_number'),
            'customer_document': ' '.join(filter(None, [
                str(customer.get('legal_id_type') or ''), str(customer.get('legal_id') or '')])),
            'answers': '\n'.join(
                f"{answer.get('label')}: {answer.get('value')}"
                for answer in (questions if isinstance(questions, list) else []) if isinstance(answer, dict)),
            'shipping_address': '\n'.join(str(value) for value in address.values() if value),
        }
        if payment:
            payment.write(values)
        else:
            payment = payment.create({**values, 'link_id': self.id, 'wompi_ref': str(data['id'])})
        if state == 'paid' and self.single_use and self.state == 'open':
            self.state = 'closed'
        self._wompi_on_link_payment(payment)
        return payment

    def _wompi_on_link_payment(self, payment):
        """A payment of the link changed. For other modules to extend."""
