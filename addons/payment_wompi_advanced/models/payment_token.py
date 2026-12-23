# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging

from odoo import fields, models

from odoo.addons.payment_wompi_advanced import const
from odoo.addons.payment_wompi_advanced.errors import WompiError

_logger = logging.getLogger(__name__)


class PaymentToken(models.Model):
    _inherit = 'payment.token'

    wompi_type = fields.Char(string="Wompi Type", readonly=True)
    wompi_email = fields.Char(string="Wompi Customer Email", readonly=True, groups='base.group_system')
    wompi_expiry = fields.Char(string="Card Expiry", readonly=True, help="Month and year, as MM/YY.")

    def _handle_archiving(self):
        """Disconnect the saved method at Wompi too, where Wompi can do it."""
        result = super()._handle_archiving()
        for token in self.filtered(
            lambda t: t.provider_code == 'wompi' and t.wompi_type in const.SOURCES_WITH_VOID,
        ):
            try:
                token.provider_id._wompi_check_can_move_money()
                token.provider_id._wompi_request('PUT', f'payment_sources/{int(token.provider_ref)}/void')
            except (WompiError, ValueError) as error:
                # Archived here, it is not charged again. The customer can also disconnect it in the bank's app.
                _logger.warning("Wompi: payment method %s was not disconnected: %s", token.id, error)
        return result
