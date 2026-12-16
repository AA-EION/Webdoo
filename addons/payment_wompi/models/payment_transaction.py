# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models
from odoo.tools import urls

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_wompi import const
from odoo.addons.payment_wompi.controllers.main import WompiController

_logger = get_payment_logger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        if self.provider_code != 'wompi':
            return super()._get_specific_rendering_values(processing_values)
        provider = self.provider_id
        provider._wompi_check_keys()
        amount_in_cents = payment_utils.to_minor_currency_units(self.amount, self.currency_id, 2)
        currency = self.currency_id.name
        url_params = {
            'public-key': provider.wompi_public_key,
            'currency': currency,
            'amount-in-cents': amount_in_cents,
            'reference': self.reference,
            'signature:integrity': provider._wompi_integrity_signature(self.reference, amount_in_cents, currency),
            'redirect-url': urls.urljoin(provider.get_base_url(), WompiController._return_url),
        }
        if self.partner_email:
            url_params['customer-data:email'] = self.partner_email
        if self.partner_name:
            url_params['customer-data:full-name'] = self.partner_name
        if self.partner_lang:
            url_params['default-language'] = 'es' if self.partner_lang.startswith('es') else 'en'
        return {'api_url': const.CHECKOUT_URL, 'url_params': url_params}

    @api.model
    def _extract_reference(self, provider_code, payment_data):
        if provider_code != 'wompi':
            return super()._extract_reference(provider_code, payment_data)
        return payment_data.get('reference')

    def _apply_updates(self, payment_data):
        if self.provider_code != 'wompi':
            return super()._apply_updates(payment_data)
        self.provider_reference = payment_data.get('id') or self.provider_reference
        method_type = payment_data.get('payment_method_type')
        if method_type:
            payment_method = self.provider_id._get_pm_from_code(method_type, mapping=const.PAYMENT_METHODS_MAPPING)
            self.payment_method_id = payment_method[:1] or self.payment_method_id
        status = payment_data.get('status')
        if status in const.STATUS_MAPPING['pending']:
            self._set_pending()
        elif status in const.STATUS_MAPPING['done']:
            self._set_done()
        elif status in const.STATUS_MAPPING['cancel']:
            self._set_canceled()
        elif status in const.STATUS_MAPPING['declined']:
            self._set_error(self.env._("Your payment was declined by Wompi. Please try again."))
        elif status in const.STATUS_MAPPING['error']:
            self._set_error(self.env._("Wompi reported an error: %s",
                                       payment_data.get('status_message') or status))
        else:
            _logger.warning("Received unknown Wompi status (%s) for transaction %s.", status, self.reference)
            self._set_error(self.env._("Unknown Wompi status: %s.", status))

    def _extract_amount_data(self, payment_data):
        if self.provider_code != 'wompi':
            return super()._extract_amount_data(payment_data)
        cents = payment_data.get('amount_in_cents')
        if cents is None:
            return {}
        return {
            'amount': payment_utils.to_major_currency_units(int(cents), self.currency_id, 2),
            'currency_code': payment_data.get('currency'),
            'precision_digits': 2,
        }
