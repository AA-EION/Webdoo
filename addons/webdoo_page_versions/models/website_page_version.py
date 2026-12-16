# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

from psycopg2.extras import Json as PgJson

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html_sanitize

from odoo.addons.html_editor.models.diff_utils import generate_comparison

# Las ediciones de un mismo usuario dentro de esta ventana son una sola sesión:
# se guarda el estado de antes de la primera.
SESSION = timedelta(minutes=10)
DEFAULT_KEEP = 50


class WebsitePageVersion(models.Model):
    _name = 'website.page.version'
    _description = "Website page version"
    _order = 'create_date desc, id desc'

    name = fields.Char(required=True)
    view_key = fields.Char(required=True, index=True)
    website_id = fields.Many2one('website', ondelete='cascade', index=True)
    view_id = fields.Many2one('ir.ui.view', ondelete='set null', string="Template")
    page_url = fields.Char("Page URL")
    arch = fields.Json(required=True, help="The template with all its translations")
    reason = fields.Selection([
        ('edit', "Before editing"),
        ('restore', "Before restoring"),
        ('draft', "Before publishing a draft"),
        ('manual', "Saved by hand"),
    ], default='edit', required=True)
    comparison = fields.Html("Changes since this version", compute='_compute_comparison', sanitize=False)

    @api.depends('arch')
    def _compute_comparison(self):
        for version in self:
            current = version._target_view()
            old = (version.arch or {}).get('en_US') or ''
            new = current.arch_db or '' if current else ''
            version.comparison = html_sanitize(generate_comparison(new, old), sanitize_attributes=False,
                                               sanitize_style=True, strip_classes=False)

    @api.model
    def _keep(self):
        return self.env['ir.config_parameter'].sudo().get_int('webdoo_page_versions.keep') or DEFAULT_KEEP

    @api.model
    def _snapshot(self, view, website, reason='edit'):
        """Keep the current state of ``view`` (before it is written)."""
        Version = self.sudo()
        domain = [('view_key', '=', view.key), ('website_id', '=', website.id or False)]
        if reason == 'edit':
            recent = Version.search(domain + [('create_uid', '=', self.env.uid),
                                              ('create_date', '>=', fields.Datetime.now() - SESSION)], limit=1)
            if recent:
                return recent
        view.flush_recordset(['arch_db'])
        self.env.cr.execute('SELECT arch_db FROM ir_ui_view WHERE id = %s', [view.id])
        row = self.env.cr.fetchone()
        if not row or not row[0]:
            return Version
        page = self.env['website.page'].sudo().search([('view_id', '=', view.id)], limit=1)
        version = Version.create({
            'name': view.name or view.key,
            'view_key': view.key,
            'website_id': website.id or False,
            'view_id': view.id,
            'page_url': page.url or False,
            'arch': row[0],
            'reason': reason,
        })
        old = Version.search(domain, offset=self._keep())
        old.unlink()
        return version

    def _target_view(self):
        self.ensure_one()
        View = self.env['ir.ui.view'].sudo().with_context(active_test=False)
        return (View.search([('key', '=', self.view_key), ('website_id', '=', self.website_id.id)], limit=1)
                or View.search([('key', '=', self.view_key), ('website_id', '=', False)], limit=1))

    def action_restore(self):
        self.ensure_one()
        if not self.env.user.has_group('website.group_website_designer'):
            raise UserError(_("Only website designers can restore a version."))
        view = self._target_view()
        if not view:
            raise UserError(_("The template of this version no longer exists."))
        if self.website_id and not view.website_id:
            # La versión era de una copia del sitio que ya no existe: se vuelve a
            # crear la copia (COW) con el texto en inglés.
            view.with_context(website_id=self.website_id.id, webdoo_no_version=True).write(
                {'arch': self.arch.get('en_US')})
            return self._done(view)
        self.env['website.page.version']._snapshot(view, self.website_id, reason='restore')
        with self.env.cr.savepoint():
            self.env.cr.execute('UPDATE ir_ui_view SET arch_db = %s, write_date = now() at time zone \'UTC\', '
                                'write_uid = %s WHERE id = %s',
                                [PgJson(self.arch), self.env.uid, view.id])
            view.invalidate_recordset()
            view._check_xml()
        self.env.transaction.invalidate_ormcache('templates')
        return self._done(view)

    def _done(self, view):
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'title': _("Version restored"),
                       'message': _("%(name)s is back to its version of %(date)s.",
                                    name=view.name, date=fields.Datetime.to_string(self.create_date)),
                       'next': {'type': 'ir.actions.act_window_close'}},
        }

    def _as_dict(self):
        return {'id': self.id, 'name': self.name, 'key': self.view_key, 'url': self.page_url,
                'website_id': self.website_id.id, 'date': fields.Datetime.to_string(self.create_date),
                'user': self.create_uid.name, 'reason': self.reason}
