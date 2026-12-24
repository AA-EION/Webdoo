# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import html
import logging
import re
from datetime import timedelta
from urllib.parse import quote

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import urls

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment_wompi_advanced import const
from odoo.addons.payment_wompi_advanced.errors import (
    WompiNoAnswer,
    WompiRefundUnavailable,
    WompiRefused,
    WompiStopped,
)

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    # Set by whoever creates the transaction
    wompi_expiration = fields.Datetime(
        string="Wompi Payment Page Expires", copy=False,
        help="Until when the customer can start paying on Wompi's page. Empty: the time set in the provider.")
    wompi_taxes = fields.Json(
        string="Wompi Taxes", copy=False,
        help="Taxes included in the amount, in currency units: {'VAT': 19000, 'CONSUMPTION': 0}.")
    wompi_installments = fields.Integer(string="Installments", default=1)
    wompi_capture_later = fields.Boolean(
        string="Reserve Only", copy=False, help="Reserve the amount on the card now and capture it later.")
    # Result
    wompi_error_code = fields.Selection(
        string="Wompi Problem", readonly=True, copy=False, selection=[
            ('declined', "Declined"),
            ('refused', "Refused by Wompi"),
            ('no_answer', "Wompi did not answer"),
            ('stopped', "Not sent"),
            ('refund_unavailable', "Return the money in Wompi's panel"),
            ('never_arrived', "Never reached Wompi"),
            ('error', "Other error"),
        ])
    wompi_last_check = fields.Datetime(string="Last Asked to Wompi", readonly=True, copy=False)
    wompi_next_step = fields.Json(string="Wompi Next Step", readonly=True, copy=False, groups='base.group_system')
    # While a payment method is being saved
    wompi_contracts = fields.Json(readonly=True, copy=False, groups='base.group_system')
    wompi_contracts_date = fields.Datetime(string="Wompi Contracts Accepted", readonly=True, copy=False)
    wompi_token = fields.Char(readonly=True, copy=False, index='btree_not_null', groups='base.group_system')
    wompi_source_ref = fields.Char(string="Wompi Payment Source", readonly=True, copy=False)
    wompi_preauth_ref = fields.Char(string="Wompi Reserve", readonly=True, copy=False)

    # === PAYMENT PAGE === #

    def _get_specific_rendering_values(self, processing_values):
        if self.provider_code != 'wompi':
            return super()._get_specific_rendering_values(processing_values)
        if self._wompi_uses_own_page():
            self.provider_id._wompi_check_can_move_money()
            return {'api_url': self._wompi_save_url(), 'http_method': 'get', 'url_params': {}}
        values = super()._get_specific_rendering_values(processing_values)
        params = values['url_params']
        provider = self.provider_id
        expiration = self.wompi_expiration
        if not expiration and provider.wompi_checkout_minutes:
            expiration = fields.Datetime.now() + timedelta(minutes=provider.wompi_checkout_minutes)
            self.with_context(payment_safe_write=True).wompi_expiration = expiration
        if expiration:
            if expiration <= fields.Datetime.now():
                raise ValidationError(self.env._("The time to pay is over. Start the payment again."))
            params['expiration-time'] = provider._wompi_format_date(expiration)
            params['signature:integrity'] = provider._wompi_integrity_signature(
                self.reference, params['amount-in-cents'], params['currency'], params['expiration-time'])
        for tax in self._wompi_tax_values():
            params[f"tax-in-cents:{tax['type'].lower()}"] = tax['amount_in_cents']
        if phone := self._wompi_colombian_phone(self.partner_phone):
            params['customer-data:phone-number'] = phone
            params['customer-data:phone-number-prefix'] = '+57'
        params.update(self._wompi_checkout_extra())
        return values

    def _wompi_checkout_extra(self):
        """More fields of Wompi's payment page, by their documented names, such as shipping-address:city,
        customer-data:legal-id or collect-shipping. For other modules to extend."""
        return {}

    def _wompi_uses_own_page(self):
        """Saving a method, or reserving an amount, cannot be done on Wompi's payment page."""
        self.ensure_one()
        return self.operation == 'validation' or (
            self.operation == 'online_redirect' and (self.tokenize or self._wompi_reserves_only()))

    def _wompi_reserves_only(self):
        return self.wompi_capture_later or self.provider_id.capture_manually

    def _wompi_save_url(self):
        self.ensure_one()
        token = payment_utils.generate_access_token('wompi_save', self.id, self.reference, env=self.env)
        return f'/payment/wompi/save/{self.id}/{token}'

    @api.model
    def _wompi_colombian_phone(self, phone):
        digits = re.sub(r'\D', '', phone or '')
        if len(digits) == 12 and digits.startswith('57'):
            digits = digits[2:]
        return digits if len(digits) == 10 else ''

    def _wompi_tax_values(self):
        result = []
        for name, amount in (self.wompi_taxes or {}).items():
            if name not in const.TAXES:
                raise ValidationError(self.env._("Wompi does not know the tax %s.", name))
            if amount:
                result.append({'type': name, 'amount_in_cents': self._wompi_cents(amount)})
        if sum(tax['amount_in_cents'] for tax in result) > self._wompi_cents(self.amount):
            raise ValidationError(self.env._("The taxes are more than the amount."))
        return result

    def _wompi_cents(self, amount):
        return payment_utils.to_minor_currency_units(amount, self.currency_id, 2)

    # === CHARGING === #

    def _send_payment_request(self):
        """Charge a saved method."""
        if self.provider_code != 'wompi':
            return super()._send_payment_request()
        self.provider_id._wompi_check_can_move_money()
        if self.token_id.provider_id != self.provider_id or not self.token_id.active:
            raise WompiStopped(self.env._("This payment method can no longer be used."))
        self._wompi_charge_source(self.token_id.provider_ref, self.token_id.sudo().wompi_email, self.token_id.wompi_type)
        return None

    def _wompi_charge_source(self, source_ref, email, source_type):
        if self._wompi_reserves_only():
            if source_type != 'CARD':
                raise WompiStopped(self.env._("Only cards can reserve an amount."))
            return self._wompi_reserve({'payment_source_id': int(source_ref)}, email, self.provider_id._wompi_contracts())
        payload = self._wompi_payment_payload(email)
        payload['payment_source_id'] = int(source_ref)
        if source_type == 'CARD':
            payload['payment_method'] = {'installments': max(self.wompi_installments, 1)}
        if self.operation == 'offline':
            payload['recurrent'] = True
        self._wompi_send_payment(payload)
        return None

    def _wompi_payment_payload(self, email):
        email = email or self.partner_email
        if not email:
            raise WompiStopped(self.env._("Wompi needs the customer's email."))
        cents = self._wompi_cents(self.amount)
        currency = self.currency_id.name
        payload = {
            'amount_in_cents': cents,
            'currency': currency,
            'customer_email': email,
            'reference': self.reference,
            'signature': self.provider_id._wompi_integrity_signature(self.reference, cents, currency),
        }
        if taxes := self._wompi_tax_values():
            payload['taxes'] = taxes
        return payload

    def _wompi_send_payment(self, payload, key='private'):
        """Send a payment. Its reference is the only protection against charging twice, so it is never changed here.

        Without an answer the transaction stays pending, and the search by reference finds out what happened.
        """
        self.provider_id._wompi_check_can_move_money()
        tx = self.with_context(payment_safe_write=True)  # sending it again only finds the same reference
        try:
            data = tx.provider_id._wompi_request('POST', 'transactions', payload, key=key)
        except WompiNoAnswer as error:
            return tx._wompi_wait_for_answer(error)
        except WompiRefused as error:
            # A reference already used: this payment was sent before.
            if 'reference' not in error.details:
                tx.wompi_error_code = 'refused'
                raise
            found = tx.provider_id._wompi_find_payment(tx.reference)
            if found['result'] == 'not_found':
                tx.wompi_error_code = 'refused'
                raise
            if found['result'] == 'unknown':
                return tx._wompi_wait_for_answer(error)
            data = found['transaction']
        if not isinstance(data, dict) or not data.get('id'):
            return tx._wompi_wait_for_answer("no id")
        tx._set_pending()
        tx.write({
            'provider_reference': str(data['id']), 'wompi_error_code': False,
            'wompi_next_step': tx._wompi_extract_next_step(data),
        })
        tx._record(data)
        return None

    def _wompi_wait_for_answer(self, error):
        self._set_pending(state_message=self.env._("Wompi has not answered yet. It is checked automatically."))
        self.wompi_error_code = 'no_answer'
        _logger.warning("Wompi: transaction %s waits for an answer: %s", self.reference, error)
        self._try_post_process()

    def _wompi_start_payment(self, method_type, details, contracts, customer=None, three_ds=False, **extra):
        """Start a payment from the server with one of Wompi's methods, without its payment page.

        :param str method_type: Wompi's name of the method, such as 'PSE' or 'NEQUI'.
        :param dict details: The fields of `payment_method` in Wompi's API, without its type.
        :param dict contracts: What `payment.provider._wompi_contracts` gave and the customer accepted.
        :param dict customer: Wompi's `customer_data` (full_name, phone_number, legal_id, browser_info...).
        :param bool three_ds: Ask for the card's extra verification.
        :param extra: Other fields of the request: redirect_url, ip, session_id, shipping_address...
        :return: The next step for the customer; see `_wompi_get_next_step`.
        """
        self.ensure_one()
        if method_type not in const.REQUIRED_DETAILS:
            raise ValidationError(self.env._("Wompi does not know the payment method %s.", method_type))
        if const.CARD_DATA & {str(key).lower() for key in details}:
            raise ValidationError(self.env._("Card data must go from the browser to Wompi, never through this site."))
        if missing := [name for name in const.REQUIRED_DETAILS[method_type] if details.get(name) in (None, '')]:
            raise ValidationError(self.env._("Missing details for the payment: %s", ', '.join(missing)))
        if self.state != 'draft':
            raise ValidationError(self.env._("This payment has already started."))
        payload = {
            **extra,
            **self._wompi_payment_payload(None),
            'acceptance_token': contracts['terms']['token'],
            'accept_personal_auth': contracts['personal_data']['token'],
            'payment_method': {**details, 'type': method_type},
            'redirect_url': extra.get('redirect_url') or self._wompi_return_url(),
        }
        if customer:
            payload['customer_data'] = customer
        if three_ds:
            payload['is_three_ds'] = True
        if self.wompi_expiration:
            payload['expiration_time'] = self.provider_id._wompi_format_date(self.wompi_expiration)
            payload['signature'] = self.provider_id._wompi_integrity_signature(
                self.reference, payload['amount_in_cents'], payload['currency'], payload['expiration_time'])
        self._wompi_send_payment(payload, key='public')
        return self._wompi_get_next_step()

    def _wompi_return_url(self):
        return urls.urljoin(self.provider_id.get_base_url(), '/payment/wompi/return')

    # === NEXT STEP OF THE CUSTOMER === #

    def _wompi_get_next_step(self, refresh=False):
        """What the customer has to do now.

        :return: a dict with a ``type``: 'redirect' (``url``), 'qr' (``image``, base64), 'cash' (``agreement`` and
            ``payment_code``), 'three_ds' (``step`` and ``html``, for a sandboxed iframe) or 'wait'.
        """
        self.ensure_one()
        tx = self.sudo()
        if refresh and tx.provider_reference and tx.state == 'pending' and (
            data := tx.provider_id._wompi_fetch_transaction(tx.provider_reference)
        ):
            tx.with_context(payment_safe_write=True).wompi_next_step = tx._wompi_extract_next_step(data)
            if data.get('status') != 'PENDING':
                tx._record(data)
        return tx.wompi_next_step or {'type': 'wait'}

    @api.model
    def _wompi_extract_next_step(self, data):
        method = data.get('payment_method')
        extra = (method.get('extra') if isinstance(method, dict) else None) or data.get('extra')
        if not isinstance(extra, dict):
            return {'type': 'wait'}
        three_ds = extra.get('three_ds_auth')
        if isinstance(three_ds, dict):
            # Payments put the step one level deeper than payment sources.
            three_ds = three_ds.get('three_ds_auth') if isinstance(three_ds.get('three_ds_auth'), dict) else three_ds
            if three_ds.get('three_ds_method_data') and three_ds.get('current_step_status') == 'PENDING':
                return {'type': 'three_ds', 'step': three_ds.get('current_step') or 'CHALLENGE',
                        'html': html.unescape(three_ds['three_ds_method_data'])}
        url = extra.get('async_payment_url') or extra.get('url')
        if isinstance(url, str) and url.startswith('https://'):
            return {'type': 'redirect', 'url': url}
        if extra.get('qr_image'):
            return {'type': 'qr', 'image': extra['qr_image']}
        if extra.get('payment_intention_identifier'):
            return {'type': 'cash', 'agreement': extra.get('business_agreement_code'),
                    'payment_code': extra['payment_intention_identifier']}
        return {'type': 'wait'}

    # === RESERVE AND CAPTURE === #

    def _wompi_reserve(self, source, email, contracts):
        """Reserve the amount on a card. There is nothing to find it by if Wompi does not answer, but nothing is
        charged either: the bank releases the amount by itself."""
        tx = self.with_context(payment_safe_write=True)
        tx.provider_id._wompi_check_can_move_money()
        try:
            data = tx.provider_id._wompi_request('POST', 'payment_sources', {
                'type': 'CARD',
                'customer_email': email or tx.partner_email,
                'financial_operation': 'PREAUTHORIZATION',
                'acceptance_token': contracts['terms']['token'],
                'accept_personal_auth': contracts['personal_data']['token'],
                'data': {'amount_in_cents': tx._wompi_cents(tx.amount), 'currency': tx.currency_id.name},
                **source,
            })
        except WompiNoAnswer:
            data = None
        if not isinstance(data, dict) or not data.get('id'):
            tx.wompi_error_code = 'no_answer'
            raise WompiRefused(self.env._("Wompi did not answer. Nothing was charged."))
        tx.wompi_preauth_ref = str(data['id'])
        tx._set_pending()
        tx._wompi_apply_reserve(data)

    def _wompi_apply_reserve(self, data):
        status = data.get('status')
        self.wompi_next_step = self._wompi_extract_next_step(data)
        if status == 'AVAILABLE':
            reserved = (data.get('public_data') or {}).get('amount_in_cents')
            if reserved is not None and int(reserved) != self._wompi_cents(self.amount):
                self._set_error(self.env._("Wompi reserved another amount."))
            else:
                self.provider_reference = self.wompi_preauth_ref
                self._set_authorized()
        elif status in ('DECLINED', 'ERROR', 'VOIDED'):
            self.wompi_error_code = 'declined'
            self._set_error(self.env._("The bank did not reserve the amount."))

    def _send_capture_request(self):
        if self.provider_code != 'wompi':
            return super()._send_capture_request()
        source_tx = self.source_transaction_id
        payload = self._wompi_payment_payload(source_tx.token_id.sudo().wompi_email)
        payload.update({
            'public_key': self.provider_id.wompi_public_key,
            'payment_source_id': int(source_tx.wompi_preauth_ref or 0),
            'payment_method': {'installments': max(source_tx.wompi_installments, 1)},
        })
        self._wompi_send_payment(payload)
        return None

    def _send_void_request(self):
        """Give up a reserve. Wompi has no request for it: it is closed here and the bank releases the amount."""
        if self.provider_code != 'wompi':
            return super()._send_void_request()
        if self.source_transaction_id.state != 'authorized':
            raise WompiStopped(self.env._("This payment is already charged. Refund it instead."))
        self.with_context(payment_safe_write=True)._set_canceled(
            state_message=self.env._("It will not be captured. The bank releases the amount by itself, in some days."))
        self._try_post_process()
        return None

    # === REFUNDS === #

    def _wompi_refundable_amount(self, but=None):
        """What is left to return, counting refunds that are still open."""
        refunds = self.child_transaction_ids.filtered(
            lambda tx: tx.operation == 'refund' and tx.state in ('draft', 'pending', 'done')) - (but or self.browse())
        return self.currency_id.round(self.amount + sum(refunds.mapped('amount')))

    def _wompi_refund_way(self, amount=None, but=None):
        """How this amount can be returned, without asking Wompi: 'void', 'api' or 'manual' (in Wompi's panel).

        A void is only for the whole amount of a recent card payment, and Wompi can still refuse it.
        """
        self.ensure_one()
        tx = self.sudo()
        amount = abs(amount or tx.amount)
        provider = tx.provider_id
        try:
            provider._wompi_check_can_move_money()
        except WompiStopped:
            return 'manual'
        left = tx._wompi_refundable_amount(but=but)
        if tx.state != 'done' or not tx.provider_reference or tx.currency_id.compare_amounts(amount, left) > 0:
            return 'manual'
        method = tx.payment_method_id
        paid_at = tx.last_state_change or tx.create_date
        if (
            (method.primary_payment_method_id or method).code == 'card'
            and tx.currency_id.compare_amounts(amount, tx.amount) == 0
            and paid_at > fields.Datetime.now() - timedelta(hours=const.VOID_HOURS)
        ):
            return 'void'
        return 'api' if provider.wompi_refund_api else 'manual'

    def _can_refund_online(self, amount=None):
        """Whether the refund can be asked to the provider, without asking it."""
        self.ensure_one()
        if self.provider_code == 'wompi':
            return self._wompi_refund_way(amount) != 'manual'
        support = {self.sudo().provider_id.support_refund, self.sudo().payment_method_id.support_refund}
        if 'none' in support or self.state != 'done':
            return False
        whole = amount is None or self.currency_id.compare_amounts(abs(amount), self.amount) == 0
        return whole or 'full_only' not in support

    def _refund(self, amount_to_refund=None):
        if self.provider_code == 'wompi':
            self.lock_for_update()  # two refunds at once must see each other
            amount = amount_to_refund or self.amount
            if amount <= 0 or self.currency_id.compare_amounts(amount, self._wompi_refundable_amount()) > 0:
                raise ValidationError(self.env._("This is more than what is left to refund."))
        return super()._refund(amount_to_refund=amount_to_refund)

    def _send_refund_request(self):
        if self.provider_code != 'wompi':
            return super()._send_refund_request()
        source_tx = self.source_transaction_id
        tx = self.with_context(payment_safe_write=True)
        way = source_tx._wompi_refund_way(self.amount, but=self)
        reason = None
        try:
            tx.provider_id._wompi_check_can_move_money()
            if way == 'void':
                try:
                    return tx._wompi_void_payment()
                except WompiRefused as error:
                    if not tx.provider_id.wompi_refund_api:
                        raise
                    reason = str(error)
                    way = 'api'
            if way == 'api':
                return tx._wompi_refund_by_api()
        except WompiNoAnswer as error:
            # The money may be on its way: it is never asked twice.
            return tx._wompi_wait_for_answer(error)
        except WompiStopped:
            tx.wompi_error_code = 'stopped'
            raise
        except WompiRefused as error:
            reason = str(error)
        tx.wompi_error_code = 'refund_unavailable'
        raise WompiRefundUnavailable('\n'.join(filter(None, [
            self.env._("Wompi does not return this payment by itself. Do it in Wompi's panel and record it here."),
            reason])))

    def _wompi_void_payment(self):
        source_tx = self.source_transaction_id
        data = self.provider_id._wompi_request(
            'POST', f"transactions/{quote(source_tx.provider_reference, safe='')}/void")
        data = data if isinstance(data, dict) else {}
        payment = data.get('transaction') if isinstance(data.get('transaction'), dict) else data
        if data.get('status') in ('ERROR', 'DECLINED') or payment.get('status') in ('ERROR', 'DECLINED'):
            raise WompiRefused(str(data.get('status_message') or payment.get('status_message') or ''))
        self._set_pending()
        self.provider_reference = source_tx.provider_reference
        if payment.get('status') == 'VOIDED':
            self._wompi_refund_done()
        # Otherwise its notice, or the next check, tells the end.

    def _wompi_refund_by_api(self):
        data = self.provider_id._wompi_request('POST', 'refunds', {
            'transaction_id': self.source_transaction_id.provider_reference,
            'amount_in_cents': self._wompi_cents(abs(self.amount)),
            'reference': self.reference,
        })
        status = data.get('status') if isinstance(data, dict) else None
        if status in ('DECLINED', 'ERROR', 'CANCELLED'):
            raise WompiRefused(str(data.get('status_message') or status))
        self._set_pending()
        self.provider_reference = str(data.get('id') or '') if isinstance(data, dict) else False
        if status == 'APPROVED':
            self._wompi_refund_done()

    def _wompi_refund_done(self, message=None):
        refund = self.with_context(payment_safe_write=True)
        refund._set_done(state_message=message)
        refund.wompi_error_code = False
        refund._try_post_process()

    def _wompi_register_reversal(self, data):
        """Wompi voided a payment that was approved: here, or in its panel. The payment stays as it was and the
        money that went back is a refund, as in the accounts."""
        self.ensure_one()
        refunds = self.child_transaction_ids.filtered(lambda tx: tx.operation == 'refund')
        waiting = refunds.filtered(
            lambda tx: tx.state in ('draft', 'pending') and tx.amount == -self.amount)[:1]
        if waiting:
            return waiting._wompi_refund_done()
        left = self.currency_id.round(self.amount + sum(refunds.filtered(lambda tx: tx.state == 'done').mapped('amount')))
        if self.currency_id.compare_amounts(left, 0) <= 0:
            return None
        refund = self._create_child_transaction(left, is_refund=True, provider_reference=str(data.get('id') or ''))
        refund._wompi_refund_done(message=self.env._("Voided at Wompi."))
        self._wompi_on_reversal(refund)
        return refund

    def _wompi_on_reversal(self, refund):
        """A payment was reversed without being asked from here. For other modules to extend."""

    def _wompi_record_refund(self, amount, note=None):
        """Record money that was already returned in Wompi's panel. Nothing is sent to Wompi."""
        self.ensure_one()
        self.lock_for_update()
        if self.provider_code != 'wompi' or self.state != 'done' or self.operation == 'refund':
            raise ValidationError(self.env._("Only a confirmed payment with Wompi can have refunds."))
        if amount <= 0 or self.currency_id.compare_amounts(amount, self._wompi_refundable_amount()) > 0:
            raise ValidationError(self.env._("This is more than what is left to refund."))
        refund = self._create_child_transaction(amount, is_refund=True)
        refund._wompi_refund_done(message=note or self.env._("Returned in Wompi's panel."))
        return refund

    def _wompi_settle_refund(self, returned):
        """Close a refund that Wompi never answered, after looking in its panel."""
        self.ensure_one()
        if self.provider_code != 'wompi' or self.operation != 'refund' or self.state != 'pending':
            raise ValidationError(self.env._("Only a refund that is waiting can be closed."))
        if returned:
            return self._wompi_refund_done()
        refund = self.with_context(payment_safe_write=True)
        refund.wompi_error_code = 'refund_unavailable'
        refund._set_error(self.env._("The money was not returned."))
        refund._try_post_process()
        return None

    # === WHAT WOMPI SAYS === #

    def _process(self, payment_data):
        if self.provider_code == 'wompi' and self.state == 'done':
            return self._apply_updates(payment_data)  # its amount was already checked
        return super()._process(payment_data)

    def _apply_updates(self, payment_data):
        if self.provider_code != 'wompi':
            return super()._apply_updates(payment_data)
        status = payment_data.get('status')
        if self.state == 'done':
            # The payment is settled. Only its own void changes something; a late notice of another try does not.
            if status == 'VOIDED' and str(payment_data.get('id')) == self.provider_reference:
                self._wompi_register_reversal(payment_data)
            return None
        if self.state == 'cancel':
            return None
        result = super()._apply_updates(payment_data)
        self.wompi_error_code = {'DECLINED': 'declined', 'ERROR': 'error'}.get(status, False)
        self.wompi_next_step = self._wompi_extract_next_step(payment_data) if status == 'PENDING' else False
        return result

    # === SAVING A PAYMENT METHOD === #

    def _wompi_start_saving(self, contracts, token=None, phone=None, document_type=None, document=None):
        """Start saving the method of this transaction, with what the customer gave on our page."""
        self.ensure_one()
        tx = self.with_context(payment_safe_write=True)
        provider = tx.provider_id
        provider._wompi_check_can_move_money()
        code = tx.payment_method_id.code
        if tx.state != 'draft' or code not in const.SAVED_METHODS or not tx._wompi_uses_own_page():
            raise UserError(self.env._("This payment has already started or cannot save the method."))
        if not tx.partner_email:
            raise UserError(self.env._("Wompi needs your email. Add it to your account and try again."))
        resource = const.SAVED_METHODS[code][1]
        step = {'type': 'wait'}
        if code == 'card':
            if not re.fullmatch(rf"tok_{'prod' if provider.is_live else 'test'}_\w{{5,200}}", token or ''):
                raise UserError(self.env._("Wompi did not send the card. Try again."))
        else:
            if code in ('nequi', 'daviplata') and not (phone := self._wompi_colombian_phone(phone)):
                raise UserError(self.env._("Write a Colombian mobile number of 10 digits."))
            if code == 'nequi':
                payload = {'phone_number': phone}
            elif code == 'daviplata':
                if not document_type or not re.fullmatch(r'\w{4,20}', document or ''):
                    raise UserError(self.env._("Write your document number, without dots or spaces."))
                payload = {'type_document': document_type, 'number_document': document, 'product_number': phone}
            else:
                payload = {'redirect_url': urls.urljoin(provider.get_base_url(), tx._wompi_save_url()),
                           'type_auth': 'TOKEN'}
            data = provider._wompi_request('POST', f'tokens/{resource}', payload, key='public')
            if not isinstance(data, dict) or not data.get('id'):
                raise WompiNoAnswer(self.env._("Wompi did not give a valid answer."))
            token = str(data['id'])
            if str(data.get('authorization_url') or '').startswith('https://'):
                step = {'type': 'redirect', 'url': data['authorization_url']}
            elif isinstance(data.get('url_services'), dict):
                step = {'type': 'code', **{k: data['url_services'].get(k)
                                           for k in ('token', 'code_otp_send', 'code_otp_validate')}}
        tx.write({
            'wompi_contracts': contracts, 'wompi_contracts_date': fields.Datetime.now(),
            'wompi_token': token, 'wompi_next_step': step,
        })
        if step['type'] == 'code':
            tx._wompi_send_code()
        elif code == 'card':
            tx._wompi_advance()

    def _wompi_send_code(self):
        """Ask DaviPlata to send its code to the customer's phone."""
        tx = self.with_context(payment_safe_write=True)
        step = tx.wompi_next_step or {}
        if step.get('type') != 'code':
            raise UserError(self.env._("This payment is not waiting for a code."))
        answer = tx.provider_id._wompi_one_time_request(step['code_otp_send'], step['token'])
        self._wompi_next_code_step(step, answer)

    def _wompi_validate_code(self, code):
        tx = self.with_context(payment_safe_write=True)
        step = tx.wompi_next_step or {}
        if step.get('type') != 'code' or not re.fullmatch(r'\d{4,8}', code or ''):
            raise UserError(self.env._("Write the code that DaviPlata sent you."))
        answer = tx.provider_id._wompi_one_time_request(step['code_otp_validate'], step['token'], {'code': code})
        status = self._wompi_search_key(answer, 'status')
        if status == 'APPROVED':
            tx.wompi_next_step = {'type': 'wait'}
            tx._wompi_advance()
        elif status == 'DECLINED':
            tx._wompi_saving_failed()
        else:
            self._wompi_next_code_step({**step, 'wrong': True}, answer)

    def _wompi_next_code_step(self, step, answer):
        token = self._wompi_search_key(answer, 'access_token')
        self.with_context(payment_safe_write=True).wompi_next_step = {**step, 'token': token or step['token']}

    @api.model
    def _wompi_search_key(self, answer, key):
        """The first text under a key, at any depth: DaviPlata's answers nest it differently in each call."""
        queue = [answer]
        while queue:
            item = queue.pop(0)
            if isinstance(item, dict):
                if isinstance(item.get(key), str):
                    return item[key]
                queue.extend(item.values())
            elif isinstance(item, list):
                queue.extend(item)
        return None

    def _wompi_advance(self):
        """Take a payment that is saving a method, or reserving an amount, as far as it can go now.

        It is called by the customer's page, by Wompi's notices and by the scheduled check, so it locks the
        transaction: whoever comes second finds nothing to do.
        """
        for tx in self.with_context(payment_safe_write=True):
            if not tx.try_lock_for_update():
                continue
            tx.invalidate_recordset()
            state = tx.state
            if state not in ('draft', 'pending') or not (tx.wompi_token or tx.wompi_preauth_ref):
                continue
            tx.wompi_last_check = fields.Datetime.now()
            try:
                tx._wompi_advance_step()
            except (WompiNoAnswer, WompiStopped) as error:
                _logger.info("Wompi: transaction %s waits: %s", tx.reference, error)
                if tx.state == state and not (tx.wompi_token or tx.wompi_preauth_ref):
                    tx._set_error(str(error))  # the method is saved but it could not be charged
            except WompiRefused as error:
                tx.wompi_error_code = tx.wompi_error_code or 'refused'
                tx._set_error(str(error))
            if tx.state != state:
                tx._try_post_process()

    def _wompi_advance_step(self):
        provider = self.provider_id
        provider._wompi_check_can_move_money()
        if self.wompi_preauth_ref:
            return self._wompi_apply_reserve(
                provider._wompi_request('GET', f'payment_sources/{int(self.wompi_preauth_ref)}'))
        if self.provider_reference or self.wompi_error_code == 'no_answer':
            return None  # already charged: the search by reference follows it
        source_type, resource = const.SAVED_METHODS[self.payment_method_id.code]
        if source_type == 'CARD' and self._wompi_reserves_only() and not self.tokenize and self.operation != 'validation':
            return self._wompi_reserve({'token': self.wompi_token}, None, self.wompi_contracts)
        if not self.wompi_source_ref:
            if source_type != 'CARD':
                token = provider._wompi_request('GET', f"tokens/{resource}/{quote(self.wompi_token, safe='')}", key='public')
                status = token.get('status') if isinstance(token, dict) else None
                if status in ('DECLINED', 'ERROR', 'VOIDED'):
                    return self._wompi_saving_failed()
                if status not in ('APPROVED', 'AVAILABLE'):
                    return None
            payload = {
                'type': source_type, 'token': self.wompi_token, 'customer_email': self.partner_email,
                'acceptance_token': self.wompi_contracts['terms']['token'],
                'accept_personal_auth': self.wompi_contracts['personal_data']['token'],
            }
            if source_type == 'BANCOLOMBIA_TRANSFER':
                payload['payment_description'] = (self.company_id.name or '')[:64]
            source = provider._wompi_request('POST', 'payment_sources', payload)
            if not isinstance(source, dict) or not source.get('id'):
                raise WompiNoAnswer(self.env._("Wompi did not give a valid answer."))
            self.wompi_source_ref = str(source['id'])
        else:
            source = provider._wompi_request('GET', f'payment_sources/{int(self.wompi_source_ref)}')
        status = source.get('status')
        self.wompi_next_step = self._wompi_extract_next_step(source)
        if status in ('DECLINED', 'ERROR', 'VOIDED'):
            return self._wompi_saving_failed()
        if status == 'AVAILABLE':
            self._wompi_saved(source, source_type)
        return None

    def _wompi_saving_failed(self):
        self.write({'wompi_error_code': 'declined', 'wompi_next_step': False})
        self._set_error(self.env._("The payment method was not accepted. Try again or use another one."))
        self._try_post_process()

    def _wompi_saved(self, source, source_type):
        """Wompi has the method: keep our reference to it and, if there was something to pay, charge it."""
        if not self.token_id:
            public = source.get('public_data') if isinstance(source.get('public_data'), dict) else {}
            number = re.sub(r'\D', '', str(public.get('last_four') or public.get('phone_number') or ''))
            expiry = f"{public['exp_month']}/{public['exp_year']}" if public.get('exp_year') else False
            token = self.env['payment.token'].create({
                'provider_id': self.provider_id.id,
                'payment_method_id': self.payment_method_id.id,
                'partner_id': self.partner_id.id,
                'provider_ref': self.wompi_source_ref,
                'payment_details': number[-4:] or False,
                'wompi_type': source_type,
                'wompi_email': self.partner_email,
                'wompi_expiry': expiry,
            })
            self.write({'token_id': token.id, 'tokenize': False})
        self.write({'wompi_token': False, 'wompi_contracts': False, 'wompi_next_step': False})
        if self.operation == 'validation':
            self._set_done()
        else:
            self._wompi_charge_source(self.wompi_source_ref, self.partner_email, source_type)

    # === LOST PAYMENTS === #

    def _wompi_check(self):
        """Ask Wompi how this payment is and record what it says.

        :return: 'found', 'not_found' or 'unknown'.
        """
        self.ensure_one()
        tx = self.sudo().with_context(payment_safe_write=True)
        if tx.operation == 'refund':
            return tx._wompi_check_refund()
        if tx.wompi_token or (tx.wompi_preauth_ref and tx.state == 'pending'):
            tx._wompi_advance()
            return 'found' if tx.state not in ('draft', 'pending') else 'unknown'
        found = tx.provider_id._wompi_find_payment(tx.reference)
        tx.wompi_last_check = fields.Datetime.now()
        if found['result'] == 'found':
            if tx._wompi_is_news(found['transaction']):
                tx._record(found['transaction'])
        elif (
            found['result'] == 'not_found' and tx.state == 'pending' and not tx.provider_reference
            and tx.last_state_change < fields.Datetime.now() - timedelta(hours=const.FINAL_HOURS)
        ):
            tx.wompi_error_code = 'never_arrived'
            tx._set_error(self.env._("The payment never reached Wompi. Nothing was charged."))
            tx._try_post_process()
        return found['result']

    def _wompi_is_news(self, data):
        state = next((state for state, names in (
            ('pending', ('PENDING',)), ('done', ('APPROVED',)), ('error', ('DECLINED', 'ERROR')),
        ) if data.get('status') in names), None)
        return state != self.state or str(data.get('id')) != self.provider_reference

    def _wompi_check_refund(self):
        """A void can be followed through its payment. Wompi has no way to ask for a refund made by its API."""
        source_tx = self.source_transaction_id
        self.wompi_last_check = fields.Datetime.now()
        data = source_tx.provider_id._wompi_fetch_transaction(source_tx.provider_reference)
        if not data:
            return 'unknown'
        if data.get('status') == 'VOIDED':
            source_tx._record(data)
            return 'found'
        asked_as_void = self.provider_reference == source_tx.provider_reference
        if asked_as_void and self.create_date < fields.Datetime.now() - timedelta(hours=const.FINAL_HOURS):
            self.wompi_error_code = 'refund_unavailable'
            self._set_error(self.env._("Wompi did not void the payment. Return the money in its panel."))
            self._try_post_process()
        return 'not_found'

    @api.model
    def _cron_wompi_check(self, limit=200):
        """Look for payments without a final answer: their notice may have been lost."""
        now = fields.Datetime.now()
        IrCron = self.env['ir.cron']
        txs = self.search([
            ('provider_code', '=', 'wompi'),
            ('create_date', '>=', now - timedelta(days=const.CHECK_PENDING_DAYS)),
            ('create_date', '<=', now - timedelta(minutes=10)),
            '|', ('state', '=', 'pending'),
            # On Wompi's page the customer can try again after a refusal, with the same reference.
            '&', ('create_date', '>=', now - timedelta(days=const.CHECK_DRAFT_DAYS)),
            '|', ('state', '=', 'draft'),
            '&', ('state', '=', 'error'), ('operation', '=', 'online_redirect'),
            '|', ('wompi_last_check', '=', False), ('wompi_last_check', '<=', now - timedelta(minutes=25)),
        ], order='wompi_last_check ASC NULLS FIRST, id', limit=limit)
        IrCron._commit_progress(remaining=len(txs))
        for tx in txs:
            try:
                if tx.try_lock_for_update():
                    tx._wompi_check()
            except Exception:
                IrCron._rollback_progress()
                _logger.exception("Wompi: could not check transaction %s", tx.id)
            if not IrCron._commit_progress(processed=1):
                break

    # === BUTTONS === #

    def action_wompi_check(self):
        payment_utils.check_rights_on_recordset(self)
        self.ensure_one()
        if self.provider_code != 'wompi':
            raise UserError(self.env._("This payment is not with Wompi."))
        result = self._wompi_check()
        messages = {
            'found': self.env._("Wompi answered. The payment is updated in a moment."),
            'not_found': self.env._("Wompi has nothing new for this payment."),
            'unknown': self.env._("Wompi could not tell. Check its keys, or try again later."),
        }
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': {'found': 'success', 'not_found': 'info', 'unknown': 'warning'}[result],
                       'message': messages[result], 'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def action_wompi_refund_returned(self):
        payment_utils.check_rights_on_recordset(self)
        self.sudo()._wompi_settle_refund(True)

    def action_wompi_refund_not_returned(self):
        payment_utils.check_rights_on_recordset(self)
        self.sudo()._wompi_settle_refund(False)
