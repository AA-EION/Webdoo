# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models

from odoo.addons.payment import utils as payment_utils


class WompiManualRefund(models.TransientModel):
    _name = 'wompi.manual.refund'
    _description = "Refund a payment with Wompi"

    transaction_id = fields.Many2one('payment.transaction', string="Payment", required=True, readonly=True)
    currency_id = fields.Many2one(related='transaction_id.currency_id')
    amount = fields.Monetary(
        string="Amount", compute='_compute_amount', store=True, readonly=False)
    online = fields.Boolean(compute='_compute_online')
    note = fields.Char(string="Note", help="For example, the number that Wompi gave.")

    @api.depends('transaction_id')
    def _compute_amount(self):
        for wizard in self:
            wizard.amount = wizard.transaction_id.sudo()._wompi_refundable_amount() if wizard.transaction_id else 0

    @api.depends('transaction_id', 'amount')
    def _compute_online(self):
        for wizard in self:
            wizard.online = wizard.amount > 0 and wizard.transaction_id._can_refund_online(wizard.amount)

    def action_refund(self):
        """Ask Wompi to return the money."""
        self.ensure_one()
        payment_utils.check_rights_on_recordset(self.transaction_id)
        refund = self.transaction_id.sudo().with_context(payment_backend_action=True)._refund(
            amount_to_refund=self.amount)
        kind, message = {
            'done': ('success', self.env._("The money was returned.")),
            'pending': ('info', self.env._("Wompi is returning the money. The refund is updated automatically.")),
        }.get(refund.state, ('danger', refund.state_message or self.env._("Wompi did not return the money.")))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': kind, 'message': message, 'sticky': kind == 'danger',
                       'next': {'type': 'ir.actions.act_window_close'}},
        }

    def action_record(self):
        """Record money that was already returned in Wompi's panel."""
        self.ensure_one()
        payment_utils.check_rights_on_recordset(self.transaction_id)
        self.transaction_id.sudo()._wompi_record_refund(self.amount, note=self.note)
        return {'type': 'ir.actions.act_window_close'}
