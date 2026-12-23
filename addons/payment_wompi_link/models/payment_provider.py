# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    def _wompi_handle_event(self, name, data):
        payment = data.get('transaction')
        if name == 'transaction.updated' and isinstance(payment, dict) and payment.get('payment_link_id'):
            link = self.env['wompi.payment.link'].sudo().search([
                ('provider_id', '=', self.id), ('wompi_ref', '=', str(payment['payment_link_id'])),
            ], limit=1)
            if link:
                # Wompi does not sign which link was paid: ask it, and trust the notice only if it cannot answer.
                link._wompi_record_payment(self._wompi_fetch_transaction(payment.get('id')) or payment)
                return None
        return super()._wompi_handle_event(name, data)
