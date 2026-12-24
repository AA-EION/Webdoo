# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models

from .webdoo_preview_link import current_links


class WebsitePage(models.Model):
    _inherit = 'website.page'

    def _webdoo_preview_is_public(self):
        self.ensure_one()
        return self.website_published and self.view_id.sudo().visibility in (False, '', 'public') and not self.group_ids

    def _webdoo_preview_records(self):
        return {}      # Webdoo serves pages itself: a visitor never reads the records

    def _webdoo_previewed(self):
        links = current_links()
        ids = {link.res_id for link in links if link.res_model == 'website.page'} if links else ()
        return self.filtered(lambda page: page.id in ids)

    @api.depends_context('webdoo_preview')
    def _compute_visible(self):
        super()._compute_visible()
        if self.env.context.get('webdoo_preview'):
            self._webdoo_previewed().is_visible = True

    def _get_response(self, request):
        if self._webdoo_previewed():
            # Only for the page itself: menus and lists keep hiding it.
            self = self.with_context(webdoo_preview=True)  # noqa: PLW0642
        return super()._get_response(request)
