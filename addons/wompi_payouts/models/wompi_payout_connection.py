# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import hmac
import logging

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.payment_wompi_advanced.errors import (
    WompiError,
    WompiNoAnswer,
    WompiRefused,
    WompiStopped,
)

_logger = logging.getLogger(__name__)

LIVE_URL = 'https://api.payouts.wompi.co'
TEST_URL = 'https://api.sandbox.payouts.wompi.co'
TIMEOUT = 30


def rows(data, *names):
    """Wompi gives some lists as they are, and others inside a page."""
    if isinstance(data, dict):
        data = next((data[name] for name in ('records', *names) if isinstance(data.get(name), list)), [])
    return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []


class WompiPayoutConnection(models.Model):
    _name = 'wompi.payout.connection'
    _description = "Wompi payouts connection"

    name = fields.Char(required=True, default="Wompi")
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one('res.currency', compute='_compute_currency_id')
    enabled = fields.Boolean(string="Payouts On", copy=False, help="Off: nothing is sent, not even what was approved.")
    is_live = fields.Boolean(string="Live", help="Off: Wompi's test environment, where no money moves.")
    api_key = fields.Char(string="API Key", copy=False, groups='base.group_system')
    user_principal_ref = fields.Char(string="Principal User ID", copy=False, groups='base.group_system')
    events_secret = fields.Char(copy=False, groups='base.group_system', help="It checks the notices that Wompi sends.")
    single_person = fields.Boolean(
        string="One Person Can Do Both",
        help="Whoever prepares a payout can also approve it. Only for a company where nobody else can check it.")
    source_ids = fields.One2many('wompi.payout.source', 'connection_id', string="Accounts", readonly=True)
    bank_ids = fields.One2many('wompi.payout.bank', 'connection_id', string="Banks", readonly=True)
    limits = fields.Text(string="Daily Limits", readonly=True)

    _one_per_company = models.Constraint('UNIQUE(company_id)', "This company already has a connection.")

    def _compute_currency_id(self):
        self.currency_id = self.env.ref('base.COP')

    # === REQUESTS === #

    def _check_can_pay(self):
        """Raise if nothing may be sent now. Modules that have to stop payouts extend it and raise WompiStopped."""
        self.ensure_one()
        if self.env['ir.config_parameter'].sudo().get_bool('database.is_neutralized'):
            raise WompiStopped(self.env._("This is a test copy: it cannot send money."))
        if not self.enabled:
            raise WompiStopped(self.env._("Payouts are off."))

    def _wompi_request(self, method, path, payload=None, params=None, files=None, idempotency_key=None):
        """Call the payouts API and return the ``data`` of its answer. Same errors as the payments of Wompi."""
        self.ensure_one()
        connection = self.sudo()
        if not connection.api_key or not connection.user_principal_ref:
            raise WompiStopped(self.env._("Wompi's payout keys are missing."))
        headers = {'x-api-key': connection.api_key, 'user-principal-id': connection.user_principal_ref}
        if idempotency_key:
            headers['idempotency-key'] = idempotency_key
        body = {'data': payload, 'files': files} if files else {'json': payload}
        # Neither the body nor the answer is logged: they carry bank accounts and documents.
        try:
            response = requests.request(
                method, f'{LIVE_URL if connection.is_live else TEST_URL}/{path}', params=params, headers=headers,
                timeout=TIMEOUT, allow_redirects=False, **body)
        except requests.RequestException as error:
            _logger.warning("Wompi payouts: no answer to %s (%s)", method, type(error).__name__)
            raise WompiNoAnswer(self.env._("Wompi did not answer.")) from None
        try:
            answer = response.json()
        except ValueError:
            answer = None
        status = response.status_code
        _logger.info("Wompi payouts: %s %s answered %s", method, path.split('/')[1], status)
        if 200 <= status < 300 and isinstance(answer, (dict, list)):
            return answer['data'] if isinstance(answer, dict) and 'data' in answer else answer
        if 400 <= status < 500 and status not in (408, 429) and isinstance(answer, dict):
            message = answer.get('message')
            reason = '; '.join(map(str, message)) if isinstance(message, list) else str(message or '')
            raise WompiRefused(
                self.env._("Wompi refused the request (%(status)s): %(reason)s", status=status, reason=reason[:300]),
                status=status, details={'code': str(answer.get('code') or '')})
        raise WompiNoAnswer(self.env._("Wompi did not give a valid answer (%s).", status))

    # === ACCOUNTS AND BANKS === #

    def action_update(self):
        """Test the keys, and bring the accounts with their balance, the banks and the limits."""
        self.ensure_one()
        if not self.env.user.has_group('wompi_payouts.group_payout_prepare'):
            self.check_access('write')
        self.sudo()._update_from_wompi()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'message': self.env._("Wompi answers. The accounts and banks are up to date."),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def _update_from_wompi(self):
        self._sync(self.source_ids, rows(self._wompi_request('GET', 'v1/accounts'), 'accounts'), lambda row: {
            'name': ' '.join(filter(None, [
                str(row.get('bankName') or row.get('name') or self.env._("Account")),
                str(row.get('accountNumber') or '')[-4:]])),
            'balance': int(row.get('balanceInCents') or 0) / 100,
            'active': row.get('status') in (None, 'ACTIVE'),
        })
        if not self.bank_ids or self.env.context.get('update_banks', True):
            self._sync(self.bank_ids, rows(self._wompi_request('GET', 'v1/banks'), 'banks'), lambda row: {
                'name': str(row.get('name') or row.get('code') or row['id']), 'active': True})
        try:
            limits = self._wompi_request('GET', 'v1/limits')
        except WompiError:
            limits = None  # information only
        self.limits = self._limits_text(limits)

    def _sync(self, records, wompi_rows, values):
        records = records.with_context(active_test=False).search([('connection_id', '=', self.id)])
        known = {record.wompi_ref: record for record in records}
        for row in wompi_rows:
            if not row.get('id'):
                continue
            record = known.pop(str(row['id']), None)
            if record:
                record.write(values(row))
            else:
                records.create({**values(row), 'connection_id': self.id, 'wompi_ref': str(row['id'])})
        for record in known.values():
            record.active = False

    @api.model
    def _limits_text(self, limits):
        """Wompi does not document this answer, so what it says is shown as it comes."""
        def lines(value, path=''):
            if isinstance(value, dict):
                for key, item in value.items():
                    yield from lines(item, f'{path} {key}'.strip())
            elif isinstance(value, list):
                for number, item in enumerate(value, 1):
                    yield from lines(item, f'{path} {number}'.strip())
            elif value is not None:
                yield f'{path}: {value}'
        return '\n'.join(list(lines(limits))[:40])

    def _check_breb_key(self, key, key_type=None, document_type=None, document=None):
        """Ask who has a Bre-B key. No money moves.

        :return: 'holder' (masked by Wompi), 'bank', and 'match': True or False if the document was given, None if
            it was not or Wompi cannot tell.
        """
        payload = {'keyValue': key}
        if key_type:
            payload['keyType'] = key_type
        if document_type and document:
            payload['holder'] = {'documentType': document_type, 'documentNumber': document}
        unknown_owner = False
        try:
            data = self._wompi_request('POST', 'v2/breb/keys/resolve', payload)
        except WompiRefused as error:
            if error.details.get('code') != 'EXC_049':
                raise
            unknown_owner = True
            data = self._wompi_request('POST', 'v2/breb/keys/resolve', {k: v for k, v in payload.items() if k != 'holder'})
        if not isinstance(data, dict):
            raise WompiNoAnswer(self.env._("Wompi did not give a valid answer."))
        result = (data.get('ownershipValidation') or {}).get('result')
        return {
            'holder': data.get('holderName') or '', 'bank': (data.get('financialEntity') or {}).get('name') or '',
            'match': None if unknown_owner or not result else result == 'OWNERSHIP_MATCH',
        }

    # === NOTICES === #

    @api.model
    def _connection_of_event(self, event):
        """The connection whose secret signed a notice, or none."""
        signature, data = event.get('signature'), event.get('data')
        if not isinstance(signature, dict) or not isinstance(signature.get('properties'), list) or not isinstance(data, dict):
            return self.browse()
        values = []
        for path in signature['properties']:
            value = data
            for key in str(path).split('.'):
                value = value.get(key) if isinstance(value, dict) else None
            values.append('' if value is None else str(value))
        if not any(values) or not event.get('timestamp'):
            return self.browse()
        received = str(signature.get('checksum') or '').lower().encode()
        for connection in self.sudo().search([('events_secret', '!=', False)]):
            text = f"{''.join(values)}{event['timestamp']}{connection.events_secret}"
            if hmac.compare_digest(hashlib.sha256(text.encode()).hexdigest().encode(), received):
                return connection
        return self.browse()


class WompiPayoutSource(models.Model):
    _name = 'wompi.payout.source'
    _description = "Account that pays"

    name = fields.Char(required=True, readonly=True)
    connection_id = fields.Many2one('wompi.payout.connection', required=True, readonly=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='connection_id.company_id', store=True)
    currency_id = fields.Many2one(related='connection_id.currency_id')
    is_live = fields.Boolean(related='connection_id.is_live')
    wompi_ref = fields.Char(string="Wompi Account", required=True, readonly=True)
    balance = fields.Monetary(readonly=True)
    active = fields.Boolean(default=True, readonly=True)

    def action_add_test_balance(self):
        """Add pretend money. Only Wompi's test environment has it."""
        self.ensure_one()
        self.connection_id.check_access('write')
        if self.is_live:
            raise UserError(self.env._("Only the test environment has pretend money."))
        self.connection_id._wompi_request('POST', 'v1/accounts/balance-recharge', {
            'accountId': self.wompi_ref, 'amountInCents': 1000000000})
        return self.connection_id.action_update()


class WompiPayoutBank(models.Model):
    _name = 'wompi.payout.bank'
    _description = "Bank that Wompi can pay to"
    _order = 'name'

    name = fields.Char(required=True, readonly=True)
    connection_id = fields.Many2one('wompi.payout.connection', required=True, readonly=True, ondelete='cascade', index=True)
    wompi_ref = fields.Char(string="Wompi Bank", required=True, readonly=True)
    active = fields.Boolean(default=True, readonly=True)
