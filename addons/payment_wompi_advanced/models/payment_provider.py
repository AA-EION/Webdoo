# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hmac
import logging
from datetime import UTC
from urllib.parse import quote, urlsplit

import requests

from odoo import api, fields, models

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment_wompi_advanced import const
from odoo.addons.payment_wompi_advanced.errors import (
    WompiError,
    WompiNoAnswer,
    WompiRefused,
    WompiStopped,
)

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    wompi_private_key = fields.Char(
        string="Wompi Private Key", copy=False, groups='base.group_system',
        help="prv_test_… or prv_prod_…. Needed to check payments, save payment methods, charge them and refund.")
    wompi_refund_api = fields.Boolean(
        string="Refund through Wompi's API", copy=False,
        help="Turn it on only if Wompi confirmed that your account accepts refunds through its API. Recent card "
             "payments can be voided without it.")
    wompi_checkout_minutes = fields.Integer(
        string="Payment page expires after (minutes)", default=0,
        help="Time to start paying on Wompi's page. 0: it does not expire.")

    _wompi_checkout_minutes_positive = models.Constraint(
        'CHECK(wompi_checkout_minutes >= 0)', "The minutes cannot be negative.")

    # === FEATURES === #

    @api.depends('code', 'wompi_private_key', 'wompi_refund_api')
    def _compute_feature_support_fields(self):
        super()._compute_feature_support_fields()
        for provider in self.filtered(lambda p: p.code == 'wompi' and p.sudo().wompi_private_key):
            provider.update({
                'support_tokenization': True,
                'support_manual_capture': 'partial',
                'support_refund': 'partial' if provider.wompi_refund_api else 'full_only',
            })

    @api.model_create_multi
    def create(self, vals_list):
        providers = super().create(vals_list)
        providers.filtered(lambda p: p.code == 'wompi')._wompi_sync_methods()
        return providers

    def write(self, vals):
        result = super().write(vals)
        if {'wompi_private_key', 'wompi_refund_api'} & set(vals):
            self.filtered(lambda p: p.code == 'wompi')._wompi_sync_methods()
        return result

    def _wompi_sync_methods(self):
        """Say on each payment method what can be done with it, because the native screens read it there."""
        for provider in self:
            methods = provider.with_context(active_test=False).payment_method_ids
            has_key = bool(provider.sudo().wompi_private_key)
            for method in methods:
                card = (method.primary_payment_method_id or method).code == 'card'
                refund = 'none'
                if has_key and provider.wompi_refund_api:
                    refund = 'partial'
                elif has_key and card:
                    refund = 'full_only'
                method.write({
                    'support_tokenization': has_key and method.code in const.SAVED_METHODS,
                    'support_refund': refund,
                    'support_manual_capture': 'partial' if has_key and card else 'none',
                })

    # === REQUESTS === #

    def _wompi_check_can_move_money(self):
        """Raise if this database may not charge, refund or save payment methods.

        Every request that moves money asks here first. A module that has to stop them, for example in a copy of the
        site, extends this method and raises WompiStopped.
        """
        self.ensure_one()
        if self.env['ir.config_parameter'].sudo().get_bool('database.is_neutralized'):
            raise WompiStopped(self.env._("This is a test copy: it cannot move money with Wompi."))
        self._wompi_get_key('private')

    def _wompi_get_key(self, kind):
        self.ensure_one()
        provider = self.sudo()
        key = (provider.wompi_private_key if kind == 'private' else provider.wompi_public_key) or ''
        prefix = f"{'prv' if kind == 'private' else 'pub'}_{'prod' if provider.is_live else 'test'}_"
        if not key:
            raise WompiStopped(self.env._("Wompi: a key is missing in the payment provider."))
        if not key.startswith(prefix):
            raise WompiStopped(self.env._("Wompi: this mode needs a key that starts with %s.", prefix))
        return key

    def _wompi_request(self, method, path, payload=None, params=None, key='private', headers=None):
        """Call the API and return the ``data`` of its answer.

        :raise WompiStopped: nothing was sent.
        :raise WompiRefused: Wompi answered no.
        :raise WompiNoAnswer: no answer, or one that says nothing. It may have been done.
        """
        self.ensure_one()
        headers = dict(headers or {})
        if key:
            headers['Authorization'] = f'Bearer {self._wompi_get_key(key)}'
        # Neither the body nor the answer is logged: they carry personal data and tokens.
        try:
            response = requests.request(
                method, f'{self._wompi_api_url()}/{path}', json=payload, params=params, headers=headers,
                timeout=const.REQUEST_TIMEOUT, allow_redirects=False)
        except requests.RequestException as error:
            _logger.warning("Wompi: no answer to %s %s (%s)", method, path.split('/')[0], type(error).__name__)
            raise WompiNoAnswer(self.env._("Wompi did not answer.")) from None
        try:
            body = response.json()
        except ValueError:
            body = None
        status = response.status_code
        _logger.info("Wompi: %s %s answered %s", method, path.split('/')[0], status)
        if 200 <= status < 300 and isinstance(body, dict) and 'data' in body:
            return body['data']
        if 400 <= status < 500 and status not in (408, 429):
            error = body.get('error') if isinstance(body, dict) else None
            raise WompiRefused(
                self.env._("Wompi refused the request (%(status)s): %(reason)s",
                           status=status, reason=self._wompi_error_text(error)),
                status=status, details=error.get('messages') if isinstance(error, dict) else None)
        raise WompiNoAnswer(self.env._("Wompi did not give a valid answer (%s).", status))

    def _wompi_one_time_request(self, url, token, payload=None):
        """Call an address that Wompi gave for DaviPlata's codes, with its one-time token.

        :return: the answer as a dict, also when Wompi says no: it explains why and brings the next token.
        """
        self.ensure_one()
        parts = urlsplit(str(url))
        if parts.scheme != 'https' or parts.port or not (parts.hostname or '').endswith('.wompi.co'):
            raise WompiNoAnswer(self.env._("Wompi did not give a valid answer."))
        try:
            response = requests.post(
                url, json=payload or {}, headers={'Authorization': f'Bearer {token}'},
                timeout=const.REQUEST_TIMEOUT, allow_redirects=False)
            body = response.json()
        except (requests.RequestException, ValueError):
            raise WompiNoAnswer(self.env._("Wompi did not answer.")) from None
        return body if isinstance(body, dict) else {}

    def _wompi_error_text(self, error):
        """The reason that Wompi gives, short and without the values that were sent."""
        if not isinstance(error, dict):
            return self.env._("no reason given")
        messages = error.get('messages')
        if isinstance(messages, dict):
            text = '; '.join(
                f"{field}: {', '.join(map(str, value)) if isinstance(value, list) else value}"
                for field, value in messages.items())
        else:
            text = messages or error.get('reason') or error.get('type')
        return str(text or self.env._("no reason given"))[:300]

    # === FINDING PAYMENTS === #

    def _wompi_fetch_transaction(self, transaction_id):
        # Wompi only shows a payment to the private key.
        if not self.sudo().wompi_private_key:
            return super()._wompi_fetch_transaction(transaction_id)
        try:
            data = self._wompi_request('GET', f"transactions/{quote(str(transaction_id), safe='')}")
        except WompiError:
            return None
        return data if isinstance(data, dict) else None

    def _wompi_find_payment(self, reference):
        """Ask Wompi for the payment with a reference.

        :return: ``result`` is 'found', 'not_found' or 'unknown'; with 'found', also the ``status`` (Wompi's) and the
            ``transaction``. 'unknown' means that Wompi could not be asked: never take it as "there is none".
        :rtype: dict
        """
        self.ensure_one()
        unknown = {'result': 'unknown', 'status': None, 'transaction': None}
        try:
            rows = self._wompi_request('GET', 'transactions', params={'reference': reference})
        except WompiError:
            return unknown
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            return unknown
        matches = [row for row in rows if row.get('reference') == reference]
        if rows and not matches:
            return unknown  # it answered something else than what was asked
        if not matches:
            return {'result': 'not_found', 'status': None, 'transaction': None}
        # The customer can try again with the same reference: the attempt that got the money counts.
        order = {'APPROVED': 3, 'VOIDED': 2, 'PENDING': 1}
        best = max(matches, key=lambda row: (order.get(row.get('status'), 0), str(row.get('created_at') or '')))
        return {'result': 'found', 'status': best.get('status'), 'transaction': best}

    def _wompi_find_payments(self, references):
        """The same for several references: 'unknown' if any could not be asked, 'found' if there is any payment."""
        self.ensure_one()
        found = {reference: self._wompi_find_payment(reference) for reference in dict.fromkeys(references)}
        results = {answer['result'] for answer in found.values()}
        result = next((name for name in ('unknown', 'found') if name in results), 'not_found')
        return {'result': result, 'payments': found}

    # === MERCHANT === #

    def _wompi_merchant(self):
        """The public data of the account: its name, its payment methods and the contracts to accept."""
        self.ensure_one()
        data = self._wompi_request(
            'GET', 'merchants/info', key=None, headers={'x-merchant-public-key': self._wompi_get_key('public')})
        if not isinstance(data, dict):
            raise WompiNoAnswer(self.env._("Wompi did not give a valid answer."))
        return data

    def _wompi_contracts(self):
        """The two contracts that the customer has to accept, each with its token and its link."""
        merchant = self._wompi_merchant()
        contracts = {}
        for name, field in (('terms', 'presigned_acceptance'), ('personal_data', 'presigned_personal_data_auth')):
            contract = merchant.get(field) or {}
            link = str(contract.get('permalink') or '')
            if not contract.get('acceptance_token') or not link.startswith('https://'):
                raise WompiNoAnswer(self.env._("Wompi did not send its contracts."))
            contracts[name] = {'token': contract['acceptance_token'], 'url': link}
        return contracts

    def _wompi_banks(self):
        """The banks for PSE, as a list of dicts with their code and name."""
        rows = self._wompi_request('GET', 'pse/financial_institutions', key='public')
        return [{'code': row.get('financial_institution_code'), 'name': row.get('financial_institution_name')}
                for row in rows or [] if isinstance(row, dict)]

    def _wompi_test_connection(self):
        """Try both keys without moving anything."""
        self.ensure_one()
        answer = {'public_key': False, 'private_key': False, 'merchant': '', 'payment_methods': [], 'problems': []}
        try:
            merchant = self._wompi_merchant()
            methods = merchant.get('accepted_payment_methods') or merchant.get('payment_methods') or []
            answer.update(
                public_key=True, merchant=merchant.get('name') or '',
                payment_methods=[m if isinstance(m, str) else m.get('name') or m.get('type') for m in methods])
        except WompiError as error:
            answer['problems'].append(str(error))
        try:
            self._wompi_request('GET', 'transactions', params={'reference': 'webdoo-connection-test'})
            answer['private_key'] = True
        except WompiError as error:
            answer['problems'].append(str(error))
        for name in ('wompi_integrity_secret', 'wompi_events_secret'):
            secret = self.sudo()[name] or ''
            kind = 'integrity' if 'integrity' in name else 'events'
            prefix = f"{'prod' if self.is_live else 'test'}_{kind}_"
            if not secret.startswith(prefix):
                answer['problems'].append(self.env._("The secret that starts with %s is missing or wrong.", prefix))
        return answer

    def action_wompi_test_connection(self):
        payment_utils.check_rights_on_recordset(self)
        answer = self._wompi_test_connection()
        ok = not answer['problems']
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success' if ok else 'danger', 'sticky': not ok,
                'title': self.env._("Wompi answers") if ok else self.env._("Wompi is not ready"),
                'message': answer['merchant'] if ok else '\n'.join(answer['problems']),
            },
        }

    # === NOTICES === #

    @api.model
    def _wompi_provider_of_event(self, event):
        """The provider whose events secret signed a notice, or none. It tells nothing else about it."""
        signature = event.get('signature')
        if not isinstance(signature, dict) or not isinstance(signature.get('properties'), list):
            return self.browse()
        # The notice itself says which of its values are signed: the ones that decide a payment have to be there.
        needed = const.SIGNED_IN_PAYMENTS if event.get('event') == 'transaction.updated' else ()
        if not signature['properties'] or not event.get('timestamp') or set(needed) - set(map(str, signature['properties'])):
            return self.browse()
        received = str(signature.get('checksum') or '').lower().encode()
        for provider in self.sudo().search([('code', '=', 'wompi'), ('wompi_events_secret', '!=', False)]):
            if hmac.compare_digest(provider._wompi_event_checksum(event).encode(), received):
                return provider
        return self.browse()

    def _wompi_handle_event(self, name, data):
        """Act on a notice whose signature is right. Other modules extend it for the notices they know."""
        self.ensure_one()
        Transaction = self.env['payment.transaction'].sudo()
        if name == 'transaction.updated':
            payment = data.get('transaction')
            if isinstance(payment, dict) and payment.get('reference'):
                tx = Transaction._search_by_reference('wompi', payment)
                if tx.provider_id == self and self._wompi_belongs_to(payment, tx):
                    tx._record(payment)
        elif name in ('nequi_token.updated', 'bancolombia_transfer_token.updated'):
            token = data.get(name.split('.')[0])
            if isinstance(token, dict) and token.get('id'):
                Transaction.search([
                    ('provider_id', '=', self.id), ('wompi_token', '=', str(token['id'])),
                    ('state', 'in', ('draft', 'pending')),
                ], limit=1)._wompi_advance()

    def _wompi_belongs_to(self, payment, tx):
        """Wompi does not sign the reference in its notices: a payment that is of another order stays there."""
        other = self.env['payment.transaction'].sudo().search_count([
            ('provider_id', '=', self.id), ('provider_reference', '=', str(payment.get('id'))),
            ('operation', '!=', 'refund'), ('id', '!=', tx.id),
        ], limit=1)
        if other:
            _logger.warning("Wompi: refused a notice for %s with the payment of another order", tx.reference)
        return not other

    @api.model
    def _wompi_format_date(self, date):
        return date.replace(tzinfo=UTC).strftime('%Y-%m-%dT%H:%M:%S.000Z')
