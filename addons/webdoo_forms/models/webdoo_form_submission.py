# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import hmac
import json
import logging

import requests

from odoo import _, api, fields, models
from odoo.tools import email_normalize, html_escape

_logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
WEBHOOK_TIMEOUT = 8


class WebdooFormSubmission(models.Model):
    _name = 'webdoo.form.submission'
    _description = "Website form submission"
    _inherit = ['mail.thread']
    _order = 'create_date desc, id desc'

    name = fields.Char("Subject", required=True)
    website_id = fields.Many2one('website', index=True, ondelete='cascade')
    page_url = fields.Char("Page")
    form_model = fields.Char("Form action", help="Model the form created a record in")
    res_id = fields.Integer("Created record")
    email = fields.Char(index=True)
    partner_id = fields.Many2one('res.partner', ondelete='set null')
    data = fields.Json("Answer data", help="List of {label, value}")
    answers_html = fields.Html("Answers", compute='_compute_answers_html', sanitize=False)
    is_read = fields.Boolean("Read", default=False)
    active = fields.Boolean(default=True)
    webhook_state = fields.Selection([
        ('none', "No webhook"), ('pending', "Pending"), ('sent', "Sent"), ('failed', "Failed"),
    ], default='none', required=True)
    webhook_attempts = fields.Integer()
    webhook_error = fields.Char()

    @api.depends('data')
    def _compute_answers_html(self):
        for sub in self:
            rows = ''.join(
                f'<tr><th class="pe-3 align-top">{html_escape(item.get("label"))}</th>'
                f'<td style="white-space: pre-wrap">{html_escape(item.get("value"))}</td></tr>'
                for item in (sub.data or []))
            sub.answers_html = f'<table class="table table-sm">{rows}</table>' if rows else ''

    # ------------------------------------------------------------------
    # Creación desde el formulario
    # ------------------------------------------------------------------
    @api.model
    def _record_submission(self, website, page_url, form_model, res_id, answers):
        """Store a submission sent from the website (called as superuser)."""
        email = next((email_normalize(a['value']) for a in answers
                      if a.get('value') and email_normalize(a['value'])), False)
        subject = next((a['value'] for a in answers
                        if a.get('label', '').lower() in ('subject', 'asunto') and a.get('value')), False)
        Param = self.env['ir.config_parameter'].sudo()
        webhook = Param.get_str('webdoo_forms.webhook_url')
        sub = self.create({
            'name': (subject or _("Form on %s", page_url or website.name))[:200],
            'website_id': website.id,
            'page_url': page_url,
            'form_model': form_model,
            'res_id': res_id or 0,
            'email': email,
            'partner_id': email and self.env['res.partner'].search([('email_normalized', '=', email)], limit=1).id,
            'data': answers,
            'webhook_state': 'pending' if webhook else 'none',
        })
        if form_model != 'mail.mail':  # "Send an email" already wrote to the company
            sub._notify_owner()
        if webhook:
            # después del commit: un webhook lento no frena la respuesta al visitante
            sub_id, dbname = sub.id, self.env.cr.dbname

            @self.env.cr.postcommit.add
            def _send():
                from odoo.modules.registry import Registry  # noqa: PLC0415
                with Registry(dbname).cursor() as cr:
                    env = api.Environment(cr, self.env.uid, {})
                    env['webdoo.form.submission'].browse(sub_id)._send_webhook()
        return sub

    def _owner_email(self):
        self.ensure_one()
        return (self.env['ir.config_parameter'].sudo().get_str('webdoo_forms.notify_email')
                or self.website_id.company_id.email or self.env.company.email)

    def _notify_owner(self):
        for sub in self:
            to = sub._owner_email()
            if not to:
                continue
            body = (f'<p>{html_escape(_("New form submission on %s", sub.page_url or sub.website_id.name))}</p>'
                    f'{sub.answers_html}')
            self.env['mail.mail'].sudo().create({
                'subject': _("[%(site)s] %(subject)s", site=sub.website_id.name, subject=sub.name),
                'email_to': to,
                'reply_to': sub.email or False,
                'body_html': body,
                'model': sub._name,
                'res_id': sub.id,
                'auto_delete': True,
            })

    def _webhook_payload(self):
        self.ensure_one()
        return {
            'id': self.id,
            'website': self.website_id.name,
            'page': self.page_url,
            'subject': self.name,
            'email': self.email,
            'form_model': self.form_model,
            'record_id': self.res_id or None,
            'answers': self.data or [],
            'date': fields.Datetime.to_string(self.create_date),
        }

    def _send_webhook(self):
        Param = self.env['ir.config_parameter'].sudo()
        url = Param.get_str('webdoo_forms.webhook_url')
        secret = Param.get_str('webdoo_forms.webhook_secret')
        for sub in self.filtered(lambda s: s.webhook_state in ('pending', 'failed')):
            if not url:
                sub.webhook_state = 'none'
                continue
            body = json.dumps(sub._webhook_payload(), ensure_ascii=False).encode()
            headers = {'Content-Type': 'application/json', 'User-Agent': 'Webdoo-Forms'}
            if secret:
                headers['X-Webdoo-Signature'] = 'sha256=' + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
            try:
                resp = requests.post(url, data=body, headers=headers, timeout=WEBHOOK_TIMEOUT)
                resp.raise_for_status()
            except requests.RequestException as e:
                attempts = sub.webhook_attempts + 1
                sub.write({'webhook_attempts': attempts, 'webhook_error': str(e)[:250],
                           'webhook_state': 'failed' if attempts >= MAX_ATTEMPTS else 'pending'})
                _logger.info("webhook for form submission %s failed: %s", sub.id, e)
            else:
                sub.write({'webhook_state': 'sent', 'webhook_error': False,
                           'webhook_attempts': sub.webhook_attempts + 1})

    @api.model
    def _cron_retry_webhooks(self):
        self.search([('webhook_state', '=', 'pending')], limit=200)._send_webhook()

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_mark_read(self):
        self.is_read = True

    def action_retry_webhook(self):
        self.write({'webhook_state': 'pending', 'webhook_attempts': 0})
        self._send_webhook()

    def action_open_record(self):
        self.ensure_one()
        if not (self.form_model and self.res_id and self.form_model in self.env):
            return False
        return {'type': 'ir.actions.act_window', 'res_model': self.form_model, 'res_id': self.res_id,
                'view_mode': 'form'}

    @api.model
    def _summary(self, website):
        domain = [('website_id', 'in', (website.id, False))]
        return {
            'unread': self.search_count(domain + [('is_read', '=', False)]),
            'week': self.search_count(domain + [('create_date', '>=', fields.Datetime.subtract(fields.Datetime.now(), days=7))]),
        }

    def _as_dict(self):
        return {'id': self.id, 'subject': self.name, 'page': self.page_url, 'email': self.email,
                'date': fields.Datetime.to_string(self.create_date), 'read': self.is_read,
                'answers': self.data or [], 'webhook': self.webhook_state}
