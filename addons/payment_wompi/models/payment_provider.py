# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib

import requests

from odoo import fields, models
from odoo.exceptions import ValidationError

from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_wompi import const

_logger = get_payment_logger(__name__)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(selection_add=[('wompi', "Wompi")], ondelete={'wompi': 'set default'})
    wompi_public_key = fields.Char(
        string="Wompi Public Key", help="pub_test_… or pub_prod_…",
        required_if_provider='wompi', copy=False)
    wompi_integrity_secret = fields.Char(
        string="Wompi Integrity Secret", help="test_integrity_… or prod_integrity_…",
        required_if_provider='wompi', copy=False, groups='base.group_system')
    wompi_events_secret = fields.Char(
        string="Wompi Events Secret", help="test_events_… or prod_events_…",
        required_if_provider='wompi', copy=False, groups='base.group_system')

    def _get_supported_currencies(self):
        supported_currencies = super()._get_supported_currencies()
        if self.code == 'wompi':
            supported_currencies = supported_currencies.filtered(
                lambda c: c.name in const.SUPPORTED_CURRENCIES)
        return supported_currencies

    def _get_default_payment_method_codes(self):
        self.ensure_one()
        if self.code != 'wompi':
            return super()._get_default_payment_method_codes()
        return const.DEFAULT_PAYMENT_METHOD_CODES

    # === BUSINESS METHODS === #

    def _wompi_check_keys(self):
        """Las llaves de prueba solo sirven en modo prueba, y las de producción en producción."""
        self.ensure_one()
        public = self.wompi_public_key or ''
        if self.is_live and not public.startswith('pub_prod_'):
            raise ValidationError(self.env._("Wompi: use the production public key (pub_prod_…) in live mode."))
        if not self.is_live and not public.startswith('pub_test_'):
            raise ValidationError(self.env._("Wompi: use the sandbox public key (pub_test_…) in test mode."))

    def _wompi_api_url(self):
        self.ensure_one()
        return const.API_URLS['live' if self.is_live else 'test']

    def _wompi_integrity_signature(self, reference, amount_in_cents, currency, expiration_time=None):
        """SHA-256 de <referencia><monto en centavos><moneda>[<expiración>]<secreto de integridad>."""
        self.ensure_one()
        payload = f'{reference}{amount_in_cents}{currency}{expiration_time or ""}{self.wompi_integrity_secret}'
        return hashlib.sha256(payload.encode()).hexdigest()

    def _wompi_event_checksum(self, event):
        """Checksum de un evento: valores de signature.properties + timestamp + secreto de eventos."""
        self.ensure_one()
        signature = event.get('signature') or {}
        data = event.get('data') or {}
        values = []
        for path in signature.get('properties') or []:
            value = data
            for key in str(path).split('.'):
                value = value.get(key) if isinstance(value, dict) else None
            values.append('' if value is None else str(value))
        timestamp = event.get('timestamp', signature.get('timestamp'))
        payload = ''.join(values) + str(timestamp) + (self.wompi_events_secret or '')
        return hashlib.sha256(payload.encode()).hexdigest()

    def _wompi_fetch_transaction(self, transaction_id):
        """Consulta una transacción en el API de Wompi (fuente de verdad del estado)."""
        self.ensure_one()
        url = f'{self._wompi_api_url()}/transactions/{transaction_id}'
        try:
            response = requests.get(url, timeout=15)
            response.raise_for_status()
        except requests.RequestException as e:
            _logger.warning("Wompi: could not fetch transaction %s: %s", transaction_id, e)
            return None
        return (response.json() or {}).get('data')
