# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from psycopg2.extras import Json as PgJson

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class WebsitePage(models.Model):
    _inherit = 'website.page'

    webdoo_draft_of_id = fields.Many2one(
        'website.page', string="Draft of", ondelete='cascade', index='btree_not_null', copy=False,
        help="This page is a draft: it is not published, and publishing it replaces the content of this page.")
    webdoo_draft_ids = fields.One2many('website.page', 'webdoo_draft_of_id', string="Drafts")
    webdoo_is_draft = fields.Boolean("Is a draft", compute='_compute_webdoo_is_draft', search='_search_webdoo_is_draft')

    @api.depends('webdoo_draft_of_id')
    def _compute_webdoo_is_draft(self):
        for page in self:
            page.webdoo_is_draft = bool(page.webdoo_draft_of_id)

    def _search_webdoo_is_draft(self, operator, value):
        if operator not in ('in', 'not in'):
            return NotImplemented
        return [('webdoo_draft_of_id', '!=' if operator == 'in' else '=', False)]

    def action_webdoo_versions(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('webdoo_page_versions.action_website_page_version')
        action.update({
            'name': _("Versions of %s", self.name),
            'domain': [('view_key', '=', self.key), ('website_id', 'in', (self.website_id.id, False))],
        })
        return action

    # Drafts ------------------------------------------------------------------

    def _webdoo_check_designer(self):
        if not self.env.user.has_group('website.group_website_designer'):
            raise UserError(_("Only website designers can work with drafts."))

    def _webdoo_new_draft(self):
        """A hidden copy of the page to prepare changes without touching the
        published page. There is at most one draft per page."""
        self.ensure_one()
        self._webdoo_check_designer()
        if self.webdoo_draft_of_id:
            return self
        if self.webdoo_draft_ids:
            return self.webdoo_draft_ids[0]
        website = self.website_id or self.env.website or self.env['website'].search([], limit=1)
        url = self.env['website'].with_context(website_id=website.id).get_unique_path(
            (self.url.rstrip('/') or '/home') + '-draft')
        return self.with_context(webdoo_no_version=True).copy({
            'name': _("%s (draft)", self.name),
            'url': url,
            'website_id': self.website_id.id,
            'is_published': False,
            'website_indexed': False,
            'webdoo_draft_of_id': self.id,
        })

    def action_webdoo_edit_draft(self):
        draft = self._webdoo_new_draft()
        return self.env['website'].get_client_action(draft.url, mode_edit=True, website_id=draft.website_id.id)

    def _webdoo_publish_draft(self):
        """Put the content of the draft in the page it was made from, keep the
        previous content as a version, and delete the draft."""
        self.ensure_one()
        self._webdoo_check_designer()
        page = self.webdoo_draft_of_id
        if not page:
            raise UserError(_("%s is not a draft.", self.name))
        target, source = page.view_id, self.view_id
        Version = self.env['website.page.version']
        Version._snapshot(target, page.website_id, reason='draft')
        arch = {lang: (value or '').replace(f't-name="{source.key}"', f't-name="{target.key}"')
                for lang, value in self._webdoo_raw_arch(source).items()}
        with self.env.cr.savepoint():
            self.env.cr.execute(
                "UPDATE ir_ui_view SET arch_db = %s, write_date = now() at time zone 'UTC', write_uid = %s "
                "WHERE id = %s", [PgJson(arch), self.env.uid, target.id])
            target.invalidate_recordset()
            target._check_xml()
        self.env.transaction.invalidate_ormcache('templates')
        self.with_context(webdoo_no_version=True).unlink()
        return page

    def _webdoo_raw_arch(self, view):
        view.flush_recordset(['arch_db'])
        self.env.cr.execute("SELECT arch_db FROM ir_ui_view WHERE id = %s", [view.id])
        return self.env.cr.fetchone()[0] or {}

    def action_webdoo_publish_draft(self):
        pages = self.env['website.page']
        for draft in self:
            pages |= draft._webdoo_publish_draft()
        if len(pages) == 1 and len(self) == 1:
            return self.env['website'].get_client_action(pages.url, website_id=pages.website_id.id)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'message': _("%s drafts published.", len(pages)),
                       'next': {'type': 'ir.actions.act_window_close'}},
        }

    @api.model
    def action_webdoo_publish_all_drafts(self):
        drafts = self.search([('webdoo_draft_of_id', '!=', False)])
        if not drafts:
            raise UserError(_("There is no draft to publish."))
        return drafts.action_webdoo_publish_draft()
