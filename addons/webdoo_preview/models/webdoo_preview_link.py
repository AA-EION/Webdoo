# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Temporary links that show one unpublished record of the website.

The link holds a random token, of which only the hash is stored. Opening it
notes the link in the visitor's session; from then on, each request of that
session asks this model which records it may see (``_active``). Nobody is
signed in, and the only thing that changes is that those records count as
visible for reading.
"""
import hashlib
import secrets
import typing
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.http import request

SESSION_KEY = 'webdoo_preview'
MINUTES = 15
MAX_OPENINGS = 10
KEEP_DAYS = 90


class Preview(typing.NamedTuple):
    """What the links in the session allow, checked once per request (see ir.http)."""
    links: models.Model
    grants: dict


def current_preview():
    preview = getattr(request, 'webdoo_preview', None) if request else None
    # Other modules' tests replace the request by a mock that has every attribute.
    return preview if isinstance(preview, Preview) else None


def current_links():
    """Links that the request being served may use."""
    preview = current_preview()
    return preview.links if preview else None


def current_grants():
    """``{model: ids}`` that the current request may read thanks to its links."""
    preview = current_preview()
    return preview.grants if preview else {}


class WebdooPreviewLink(models.Model):
    _name = 'webdoo.preview.link'
    _description = 'Viewing link'
    _order = 'id desc'

    name = fields.Char("Page", required=True, readonly=True)
    res_model = fields.Char("Model", required=True, readonly=True)
    res_id = fields.Many2oneReference("Record ID", model_field='res_model', required=True, readonly=True)
    website_id = fields.Many2one('website', required=True, readonly=True, ondelete='cascade')
    lang = fields.Char("Language", readonly=True)
    user_id = fields.Many2one('res.users', "Made by", required=True, readonly=True, ondelete='cascade')
    token_hash = fields.Char(required=True, readonly=True, index=True, copy=False, groups='base.group_system')
    expires = fields.Datetime(required=True, readonly=True)
    cancelled = fields.Boolean(readonly=True)
    openings = fields.Integer("Openings", readonly=True)
    last_opening = fields.Datetime("Last opened", readonly=True)
    state = fields.Selection([('active', 'Active'), ('expired', 'Expired'), ('cancelled', 'Cancelled')],
                             compute='_compute_state')

    @api.depends('expires', 'cancelled')
    def _compute_state(self):
        now = fields.Datetime.now()
        for link in self:
            link.state = 'cancelled' if link.cancelled else 'active' if link.expires > now else 'expired'

    # Creating ----------------------------------------------------------------

    @api.model
    def _is_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_bool('webdoo_preview.enabled')

    @api.model
    def share(self, res_model, res_id, lang=None):
        """An address where a visitor sees this record: its own when it is
        public, or a temporary link. Returns ``{url, public, expires}``."""
        record = self.env[res_model].browse(res_id).exists() if res_model in self.env else None
        if not record or not getattr(record, '_webdoo_preview_supported', bool)():
            raise UserError(_("This page cannot have a viewing link."))
        if not self._may_edit(record):
            raise AccessError(_("Only someone who can edit this page can create a viewing link."))
        website = record.website_id if 'website_id' in record else self.env['website']
        website = website or self.env.website or self.env['website'].search([], limit=1)
        if lang and lang not in website.language_ids.mapped('code'):
            raise UserError(_("The website does not have the language %s.", lang))
        lang = lang or website.default_lang_id.code
        record = record.with_context(website_id=website.id)
        if record._webdoo_preview_is_public():
            return {'url': website.get_base_url() + self._path(record, website, lang), 'public': True, 'expires': False}
        if not self._is_enabled():
            raise UserError(_("Viewing links are turned off in the website settings."))
        token = secrets.token_urlsafe(32)
        link = self.sudo().create({
            'name': record.display_name, 'res_model': res_model, 'res_id': record.id, 'website_id': website.id,
            'lang': lang, 'user_id': self.env.uid, 'token_hash': self._hash(token),
            'expires': fields.Datetime.now() + timedelta(minutes=MINUTES),
        })
        # After the #, the token stays in the browser: it is never in a server log.
        return {'url': f'{website.get_base_url()}/webdoo/preview#{token}', 'public': False,
                'expires': fields.Datetime.to_string(link.expires), 'link_id': link.id, 'minutes': MINUTES,
                'openings': MAX_OPENINGS}

    @api.model
    def _hash(self, token):
        return hashlib.sha256(token.encode()).hexdigest()

    @api.model
    def _may_edit(self, record):
        return (record.env.user.active and record.env.user.has_group('website.group_website_restricted_editor')
                and record.has_access('write'))

    @api.model
    def _path(self, record, website, lang):
        path = record.with_context(lang=lang).website_url
        if lang == website.default_lang_id.code:
            return path
        code = self.env['res.lang']._get_data(code=lang).url_code
        return f'/{code}{path}'.rstrip('/')

    # Using -------------------------------------------------------------------

    def _record(self):
        self.ensure_one()
        record = self.env[self.res_model].browse(self.res_id) if self.res_model in self.env else None
        return record and record.exists().with_context(website_id=self.website_id.id)

    def _usable(self):
        """Links that still work: neither expired nor cancelled, and made by someone
        who can still edit the page."""
        if not self or not self._is_enabled():
            return self.browse()
        now = fields.Datetime.now()

        def usable(link):
            if link.cancelled or link.expires <= now:
                return False
            record = link._record()
            return record and record._webdoo_preview_supported() and self._may_edit(record.with_user(link.user_id))
        return self.filtered(usable)

    @api.model
    def _open(self, token):
        """Count one opening of the link with this token. Empty when it does not work."""
        link = self.sudo().search([('token_hash', '=', self._hash(token or ''))])._usable()
        if not link:
            return link
        # In one statement: two openings at once cannot both be the last one.
        self.env.cr.execute("""
            UPDATE webdoo_preview_link SET openings = COALESCE(openings, 0) + 1, last_opening = now() at time zone 'UTC'
             WHERE id = %s AND COALESCE(openings, 0) < %s
        """, [link.id, MAX_OPENINGS])
        opened = self.env.cr.rowcount
        link.invalidate_recordset(['openings', 'last_opening'])
        return link if opened else link.browse()

    def _grants(self):
        grants = {}
        for link in self:
            for model, ids in link._record()._webdoo_preview_records().items():
                grants.setdefault(model, set()).update(ids)
        return grants

    @api.model
    def _is_preview(self, record):
        """Whether the visitor sees this record only because of a link."""
        links = current_links()
        return bool(links and record and any(
            link.res_model == record._name and link.res_id == record.id for link in links
        ) and not record.sudo().with_context(webdoo_preview=False)._webdoo_preview_is_public())

    # Cancelling --------------------------------------------------------------

    def action_cancel(self):
        self.check_access('read')      # editors read their own links, designers all of them
        self.sudo().filtered(lambda link: link.state == 'active').cancelled = True

    @api.model
    def action_cancel_all(self):
        self.search([('cancelled', '=', False), ('expires', '>', fields.Datetime.now())]).action_cancel()

    @api.autovacuum
    def _gc_links(self):
        self.sudo().search([('expires', '<', fields.Datetime.now() - timedelta(days=KEEP_DAYS))]).unlink()
