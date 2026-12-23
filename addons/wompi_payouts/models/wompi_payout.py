# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging
import secrets
from datetime import timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.payment_wompi_advanced.errors import (
    WompiNoAnswer,
    WompiRefused,
    WompiStopped,
)
from odoo.addons.wompi_payouts.models.wompi_payout_connection import rows

_logger = logging.getLogger(__name__)

COLOMBIA = ZoneInfo('America/Bogota')
# Wompi's key against repeated payouts lasts 24 hours. Only then "Wompi does not have it" is final.
FINAL_HOURS = 25
FOLLOW_DAYS = 400  # repeated payouts last up to 12 months
STATES = {
    'PENDING': 'sent', 'PENDING_APPROVAL': 'sent', 'PENDING_CANCELLATION': 'sent', 'AFE_ON_HOLD': 'sent',
    'TOTAL_PAYMENT': 'paid', 'PARTIAL_PAYMENT': 'partial',
    'REJECTED': 'rejected', 'NOT_APPROVED': 'rejected', 'AFE_REJECTED': 'rejected', 'CANCELLED': 'cancelled',
}
LINE_STATES = {'APPROVED': 'paid', 'PENDING': 'pending', 'PROCESSING': 'pending',
               'FAILED': 'failed', 'REJECTED': 'failed', 'CANCELLED': 'failed'}
# Written by the buttons, never by a person
PROTECTED = {'name', 'state', 'requested_by', 'approved_by', 'approved_date', 'sent_date', 'idempotency_key',
             'wompi_ref', 'wompi_status', 'problem', 'last_check'}
EDITABLE_ALWAYS = {'message_follower_ids', 'message_ids', 'activity_ids', 'message_main_attachment_id'}


class WompiPayout(models.Model):
    _name = 'wompi.payout'
    _description = "Wompi payout"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id DESC'

    name = fields.Char(string="Reference", readonly=True, copy=False, index=True)
    purpose = fields.Char(required=True, help="Only for you: Wompi does not get it.")
    source_id = fields.Many2one(
        'wompi.payout.source', string="Pay From", required=True, ondelete='restrict',
        default=lambda self: self.env['wompi.payout.source'].search([('company_id', '=', self.env.company.id)], limit=1))
    connection_id = fields.Many2one(related='source_id.connection_id')
    company_id = fields.Many2one(related='source_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='source_id.currency_id')
    balance = fields.Monetary(related='source_id.balance')
    is_live = fields.Boolean(related='source_id.is_live')
    payment_type = fields.Selection(
        [('PROVIDERS', "Suppliers"), ('PAYROLL', "Payroll"), ('OTHER', "Other")], default='PROVIDERS', required=True)
    mode = fields.Selection([('AGGREGATOR_DIRECT', "Direct"), ('AGGREGATOR_MANAGED', "Managed by Wompi")], help=(
        "How Wompi charges its fee, as in your contract. Empty: the one of your account."))
    scheduled_at = fields.Datetime(string="Pay On", help="From tomorrow on. Empty: as soon as it is approved.")
    repeat = fields.Selection([('biweek', "Every two weeks"), ('month', "Every month")], help=(
        "Wompi repeats the payout by itself. To stop it, use its panel."))
    repeat_months = fields.Selection([('3', "3 months"), ('6', "6 months"), ('12', "12 months")], string="During")
    line_ids = fields.One2many('wompi.payout.line', 'payout_id', string="Payments", copy=True)
    total = fields.Monetary(compute='_compute_total', store=True, tracking=True)
    file = fields.Binary(string="Bank File", attachment=True, copy=False)
    file_name = fields.Char(copy=False)
    file_type = fields.Selection([
        ('WOMPI', "Wompi"), ('PAB', "Bancolombia (PAB)"), ('SAP', "SAP"), ('DISFON', "DISFON"),
        ('BANCO_OCCIDENTE_FC', "Banco de Occidente (FC)"), ('DAVIVIENDA', "Davivienda")])
    state = fields.Selection([
        ('draft', "Draft"), ('to_approve', "To approve"), ('approved', "Approved"), ('sending', "Waiting for Wompi"),
        ('sent', "In progress"), ('paid', "Paid"), ('partial', "Partly paid"), ('rejected', "Rejected"),
        ('cancelled', "Cancelled")], default='draft', required=True, readonly=True, copy=False, tracking=True)
    requested_by = fields.Many2one('res.users', readonly=True, copy=False, tracking=True)
    approved_by = fields.Many2one('res.users', readonly=True, copy=False, tracking=True)
    approved_date = fields.Datetime(readonly=True, copy=False)
    sent_date = fields.Datetime(readonly=True, copy=False)
    idempotency_key = fields.Char(readonly=True, copy=False, groups='base.group_system')
    wompi_ref = fields.Char(string="Wompi Payout", readonly=True, copy=False, index='btree_not_null')
    wompi_status = fields.Char(readonly=True, copy=False)
    problem = fields.Char(readonly=True, copy=False, tracking=True)
    last_check = fields.Datetime(string="Last Asked to Wompi", readonly=True, copy=False)
    can_approve = fields.Boolean(compute='_compute_can_approve')

    _name_unique = models.Constraint('UNIQUE(name)', "The reference of a payout is unique.")

    @api.depends('line_ids.amount')
    def _compute_total(self):
        for payout in self:
            payout.total = sum(payout.line_ids.mapped('amount'))

    @api.depends('state', 'requested_by')
    @api.depends_context('uid')
    def _compute_can_approve(self):
        for payout in self:
            payout.can_approve = payout.state == 'to_approve' and not payout._why_not_approve()

    @api.constrains('repeat', 'repeat_months', 'scheduled_at', 'file', 'file_type', 'line_ids')
    def _check_values(self):
        for payout in self:
            if payout.repeat and not (payout.repeat_months and payout.scheduled_at):
                raise ValidationError(self.env._("To repeat a payout, write its first date and for how long."))
            if payout.file and not payout.file_type:
                raise ValidationError(self.env._("Choose the format of the file."))
            if payout.file and payout.line_ids:
                raise ValidationError(self.env._("Write the payments here or attach a file, not both."))

    @api.constrains('line_ids', 'source_id')
    def _check_same_connection(self):
        for payout in self:
            if payout.line_ids.bank_id.connection_id - payout.connection_id:
                raise ValidationError(self.env._("A bank belongs to another connection."))

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if not self.env.su and any(values.get(name) not in (None, False, 'draft') for name in PROTECTED):
                raise AccessError(self.env._("Use the buttons of the payout."))
            values['name'] = f'PAY-{secrets.token_hex(6).upper()}'
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if PROTECTED & set(vals):
                raise AccessError(self.env._("Use the buttons of the payout."))
            if set(vals) - EDITABLE_ALWAYS and any(payout.state != 'draft' for payout in self):
                raise UserError(self.env._("Only a draft can change."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(payout.state != 'draft' for payout in self):
            raise UserError(self.env._("Only a draft can be deleted."))

    # === PREPARE AND APPROVE === #

    def action_check_keys(self):
        self.ensure_one()
        self.line_ids.action_check_key()

    def action_request(self):
        """Ask for the approval. From here on the payout cannot change."""
        self.ensure_one()
        self.check_access('write')
        self.lock_for_update()
        if self.state != 'draft':
            raise UserError(self.env._("Only a draft can be sent for approval."))
        if not self.line_ids and not self.file:
            raise UserError(self.env._("Add at least one payment."))
        self._check_date()
        self.line_ids.filtered(lambda line: line.way == 'key' and not line.key_check).action_check_key()
        if wrong := self.line_ids.filtered(lambda line: line.key_check == 'mismatch'):
            raise UserError(self.env._(
                "These Bre-B keys belong to somebody else: %s", ', '.join(wrong.mapped('name'))))
        self.sudo().write({'state': 'to_approve', 'requested_by': self.env.user.id})

    def _check_date(self):
        if self.scheduled_at:
            tomorrow = fields.Datetime.now().astimezone(COLOMBIA).date() + timedelta(days=1)
            if self._colombian_time(self.scheduled_at).date() < tomorrow:
                raise UserError(self.env._("Wompi needs the date to be tomorrow or later."))

    @api.model
    def _colombian_time(self, date):
        return date.replace(tzinfo=ZoneInfo('UTC')).astimezone(COLOMBIA)

    def _why_not_approve(self):
        """Why this user cannot approve the payout, or nothing."""
        self.ensure_one()
        user = self.env.user
        if not user.has_group('wompi_payouts.group_payout_approve'):
            return self.env._("You do not have the permission to approve payouts.")
        prepared_by = self.requested_by | self.create_uid | self.line_ids.create_uid | self.line_ids.write_uid
        if user in prepared_by and not self.sudo().connection_id.single_person:
            return self.env._("Somebody else has to approve it: you prepared it.")
        return ''

    def action_approve(self):
        """Send the money. Only here, only once and only by the right person."""
        self.ensure_one()
        self.check_access('write')
        self.lock_for_update()
        if self.state != 'to_approve':
            raise UserError(self.env._("This payout is not waiting for approval."))
        if reason := self._why_not_approve():
            raise AccessError(reason)
        self._check_date()
        payout = self.sudo()
        payout.connection_id._check_can_pay()
        payout.write({'state': 'approved', 'approved_by': self.env.user.id, 'approved_date': fields.Datetime.now()})
        # It is sent by the scheduled job, which saves that it is being sent before asking Wompi.
        self.env.ref('wompi_payouts.cron_wompi_payouts').sudo()._trigger()

    def action_back_to_draft(self):
        """Take it back, by whoever prepared it or whoever has to approve it."""
        self.ensure_one()
        self.check_access('write')
        self.lock_for_update()
        if self.state not in ('to_approve', 'approved'):
            raise UserError(self.env._("It is too late: the payout was already sent."))
        self.sudo().write({
            'state': 'draft', 'requested_by': False, 'approved_by': False, 'approved_date': False, 'problem': False})

    def action_copy_not_paid(self):
        """A new draft with the payments that Wompi could not make."""
        self.ensure_one()
        failed = self.line_ids.filtered(lambda line: line.state == 'failed' or self.state in ('rejected', 'cancelled'))
        if not failed:
            raise UserError(self.env._("There is nothing to pay again."))
        new = self.copy({'line_ids': False, 'scheduled_at': False, 'repeat': False, 'repeat_months': False})
        failed.copy({'payout_id': new.id})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': new.id, 'view_mode': 'form'}

    # === SENDING === #

    def _wompi_payload(self):
        self.ensure_one()
        payload = {'reference': self.name, 'accountId': self.source_id.wompi_ref, 'paymentType': self.payment_type}
        if self.mode:
            payload['dispersionType'] = self.mode
        if self.scheduled_at:
            payload['dispersionDatetime'] = self._colombian_time(self.scheduled_at).strftime('%Y-%m-%dT%H:%M')
        repeat = {'interval': self.repeat, 'months': int(self.repeat_months)} if self.repeat else {}
        if self.file:
            return {**payload, **repeat, 'fileType': self.file_type}
        if repeat:
            payload['recurring'] = repeat
        return {**payload, 'transactions': [line._wompi_payload() for line in self.line_ids]}

    def _send(self):
        """Send an approved payout. Whoever calls it has to commit what is written before the request, so that a crash
        in the middle leaves it as 'sending', which is looked for and never sent again."""
        self.ensure_one()
        if self.state != 'sending' or self.wompi_ref:
            return
        files = None
        if self.file:
            files = {'file': (self.file_name or 'payout.txt', self.with_context(bin_size=False).file.content)}
        try:
            data = self.connection_id._wompi_request(
                'POST', 'v1/payouts/file' if files else 'v2/payouts', self._wompi_payload(), files=files,
                idempotency_key=self.idempotency_key)
        except WompiNoAnswer:
            self.problem = self.env._("Wompi has not answered yet. It is checked automatically: do not repeat it.")
            return
        except WompiRefused as error:
            if error.status == 409:
                self._check_with_wompi()  # it already has it
            else:
                self.write({'state': 'rejected', 'problem': str(error)})
            return
        except WompiStopped as error:
            self.write({'state': 'to_approve', 'approved_by': False, 'approved_date': False, 'problem': str(error)})
            return
        payout_ref = data.get('payoutId') or data.get('id') if isinstance(data, dict) else None
        if not payout_ref:
            self.problem = self.env._("Wompi has not answered yet. It is checked automatically: do not repeat it.")
            return
        self.write({'state': 'sent', 'wompi_ref': str(payout_ref), 'problem': False})
        self.line_ids.state = 'pending'

    def _check_with_wompi(self):
        """Ask Wompi how the payout is.

        :return: 'found', 'not_found' or 'unknown'.
        """
        self.ensure_one()
        payout = self.sudo()
        connection = payout.connection_id
        payout.last_check = fields.Datetime.now()
        try:
            if payout.wompi_ref:
                data = connection._wompi_request('GET', f"v1/payouts/{quote(payout.wompi_ref, safe='')}")
            else:
                answer = connection._wompi_request('GET', 'v1/payouts', params={'reference': payout.name})
                if not isinstance(answer, (list, dict)):
                    return 'unknown'
                data = next((row for row in rows(answer, 'payouts') if row.get('reference') == payout.name), None)
                if not data:
                    if payout.sent_date and payout.sent_date < fields.Datetime.now() - timedelta(hours=FINAL_HOURS):
                        payout.write({'state': 'rejected', 'problem': self.env._("It never reached Wompi. Nothing was paid.")})
                    return 'not_found'
                payout.wompi_ref = str(data['id'])
            transactions = rows(connection._wompi_request(
                'GET', f"v2/payouts/{quote(payout.wompi_ref, safe='')}/transactions", params={'limit': 1000}), 'transactions')
        except (WompiNoAnswer, WompiRefused, WompiStopped) as error:
            _logger.info("Wompi payouts: could not check %s: %s", payout.name, error.code)
            return 'unknown'
        status = data.get('status') if isinstance(data, dict) else None
        lines = {line.reference: line for line in payout.line_ids if line.reference}
        for transaction in transactions:
            line = lines.get(transaction.get('reference'))
            line_state = LINE_STATES.get(transaction.get('status'))
            if line and line_state:
                reason = transaction.get('failureReason')
                reason = reason.get('description') if isinstance(reason, dict) else reason
                line.write({'state': line_state, 'problem': str(reason)[:300] if line_state == 'failed' and reason else False})
        values = {'wompi_status': status}
        state = STATES.get(status)
        if state and state != payout.state:
            values.update(state=state, problem=False)
        payout.write(values)
        if state and state in ('paid', 'partial', 'rejected'):
            payout._on_result()
        return 'found'

    def _check_from_notice(self):
        for payout in self:
            if payout.try_lock_for_update():
                payout._check_with_wompi()

    def _on_result(self):
        """Wompi finished with the payout. For other modules to extend."""

    def action_check(self):
        self.ensure_one()
        self.check_access('read')
        if self.state in ('draft', 'to_approve', 'approved'):
            raise UserError(self.env._("This payout was not sent yet."))
        result = self._check_with_wompi()
        messages = {
            'found': self.env._("Up to date."), 'not_found': self.env._("Wompi does not have it yet."),
            'unknown': self.env._("Wompi could not tell. Try again later.")}
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success' if result == 'found' else 'warning', 'message': messages[result],
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    @api.model
    def _cron_wompi_payouts(self):
        IrCron = self.env['ir.cron']
        now = fields.Datetime.now()
        approved = self.search([('state', '=', 'approved')], order='approved_date')
        waiting = self.search([
            ('state', 'in', ('sending', 'sent')), ('sent_date', '>=', now - timedelta(days=FOLLOW_DAYS)),
            '|', ('last_check', '=', False), ('last_check', '<=', now - timedelta(minutes=25))])
        IrCron._commit_progress(remaining=len(approved) + len(waiting))
        for payout in approved | waiting:
            try:
                if payout.try_lock_for_update():
                    if payout.state == 'approved':
                        payout.connection_id._check_can_pay()
                        payout._prepare_sending()
                        # Saved before asking: if this stops now, the payout is looked for and not sent twice.
                        IrCron._commit_progress()
                        payout._send()
                    else:
                        payout._check_with_wompi()
            except WompiStopped as error:
                payout.problem = str(error)  # it stays approved
            except Exception:
                IrCron._rollback_progress()
                _logger.exception("Wompi payouts: could not process payout %s", payout.id)
            if not IrCron._commit_progress(processed=1):
                break

    def _prepare_sending(self):
        self.ensure_one()
        for line in self.line_ids:
            line.reference = f'{self.name}-{line.id}'
        self.write({'state': 'sending', 'sent_date': fields.Datetime.now(), 'last_check': fields.Datetime.now(),
                    'idempotency_key': self.name})
