# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

KEY_FORMATS = {
    'ALPHANUMERIC': r'@[A-Za-z0-9]{5,20}', 'MAIL': r'[^@\s]+@[^@\s]+\.[^@\s]+', 'PHONE': r'3\d{9}',
    'IDENTIFICATION': r'[A-Za-z0-9]{1,18}', 'ESTABLISHMENT_CODE': r'\d{8}',
}
# Written by the system, never by a person
PROTECTED = {'reference', 'state', 'problem', 'key_check', 'key_holder', 'key_bank'}


class WompiPayoutLine(models.Model):
    _name = 'wompi.payout.line'
    _description = "Payment of a payout"
    _order = 'payout_id, id'

    payout_id = fields.Many2one('wompi.payout', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='payout_id.currency_id')
    connection_id = fields.Many2one(related='payout_id.connection_id')
    partner_id = fields.Many2one('res.partner', string="Contact")
    name = fields.Char(string="Holder", required=True, compute='_compute_from_partner', store=True, readonly=False, precompute=True)
    email = fields.Char(required=True, compute='_compute_from_partner', store=True, readonly=False, precompute=True)
    amount = fields.Monetary(required=True)
    way = fields.Selection([('bank', "Bank account"), ('key', "Bre-B key")], string="Pay To", default='bank', required=True)
    key = fields.Char(string="Bre-B Key")
    key_type = fields.Selection([
        ('ALPHANUMERIC', "Alias (@)"), ('MAIL', "Email"), ('PHONE', "Mobile number"), ('IDENTIFICATION', "Document"),
        ('ESTABLISHMENT_CODE', "Shop code")])
    bank_id = fields.Many2one('wompi.payout.bank', string="Bank")
    account_type = fields.Selection([('AHORROS', "Savings"), ('CORRIENTE', "Checking")], default='AHORROS')
    account_number = fields.Char()
    document_type = fields.Selection([
        ('CC', "Citizen ID (CC)"), ('NIT', "Tax ID (NIT)"), ('CE', "Foreigner ID (CE)"), ('TI', "Identity card (TI)"),
        ('PP', "Passport (PP)")], string="Document Type", default='CC')
    document = fields.Char(string="Document Number")
    person_type = fields.Selection([('NATURAL', "Person"), ('JURIDICA', "Company")])
    note = fields.Char(string="Description")
    # What Wompi says
    reference = fields.Char(readonly=True, copy=False, index='btree_not_null')
    state = fields.Selection([('pending', "Waiting"), ('paid', "Paid"), ('failed', "Not paid")], readonly=True, copy=False)
    problem = fields.Char(readonly=True, copy=False)
    key_check = fields.Selection([
        ('match', "The key is of this document"), ('mismatch', "The key is of somebody else"),
        ('found', "The key exists; its owner was not checked")], string="Key Check", readonly=True, copy=False)
    key_holder = fields.Char(string="Holder at Bre-B", readonly=True, copy=False)
    key_bank = fields.Char(string="Bank at Bre-B", readonly=True, copy=False)

    @api.depends('partner_id')
    def _compute_from_partner(self):
        for line in self:
            line.name = line.partner_id.name or line.name
            line.email = line.partner_id.email or line.email

    @api.constrains('amount', 'way', 'key', 'key_type', 'bank_id', 'account_number', 'document', 'payout_id')
    def _check_values(self):
        for line in self:
            if line.amount <= 0:
                raise ValidationError(self.env._("Write how much to pay to %s.", line.name))
            if line.way == 'key':
                if not line.key_type or not re.fullmatch(KEY_FORMATS[line.key_type], line.key or ''):
                    raise ValidationError(self.env._("The Bre-B key of %s does not have the right form.", line.name))
            elif not (line.bank_id and line.account_type and line.document_type and line.document) or not re.fullmatch(
                r'\d{4,20}', line.account_number or '',
            ):
                raise ValidationError(self.env._("The bank account or the document of %s is missing or wrong.", line.name))

    def _check_editable(self, names=()):
        if self.env.su:
            return
        if PROTECTED & set(names):
            raise AccessError(self.env._("Only Wompi's answers change this."))
        if any(line.payout_id.state != 'draft' for line in self):
            raise UserError(self.env._("Only a draft can change."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for values in vals_list:
            lines._check_editable(name for name, value in values.items() if value)
        return lines

    def copy_data(self, default=None):
        # The name is a person's: it is copied as it is.
        return [{**values, 'name': line.name} for line, values in zip(self, super().copy_data(default), strict=True)]

    def write(self, vals):
        self._check_editable(vals)
        if {'way', 'key', 'key_type', 'document', 'document_type'} & set(vals):
            super(WompiPayoutLine, self.sudo()).write({'key_check': False, 'key_holder': False, 'key_bank': False})
        result = super().write(vals)
        self._check_editable()  # nor moved to another payout
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_in_drafts(self):
        self._check_editable()

    def action_check_key(self):
        """Ask Wompi who has the Bre-B key."""
        self.check_access('write')
        for line in self.filtered(lambda line: line.way == 'key'):
            answer = line.sudo().connection_id._check_breb_key(
                line.key, line.key_type, line.document and line.document_type, line.document)
            line.sudo().write({
                'key_holder': answer['holder'], 'key_bank': answer['bank'],
                'key_check': {True: 'match', False: 'mismatch', None: 'found'}[answer['match']]})

    def _wompi_payload(self):
        self.ensure_one()
        payload = {'amount': round(self.amount * 100), 'name': self.name, 'email': self.email, 'reference': self.reference}
        if self.way == 'key':
            payload['key'] = self.key
        else:
            payload.update(bankId=self.bank_id.wompi_ref, accountType=self.account_type, accountNumber=self.account_number)
        if self.document:
            payload.update(legalIdType=self.document_type, legalId=self.document)
        if self.person_type:
            payload['personType'] = self.person_type
        if self.note:
            payload['description'] = self.note
        return payload
