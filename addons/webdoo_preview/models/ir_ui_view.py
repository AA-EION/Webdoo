# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models

from .webdoo_preview_link import current_links


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    def _handle_visibility(self, do_raise=True):
        # do_raise: the page is being served. Otherwise it is a menu asking what to show.
        if do_raise and current_links():
            pages = self.env['website.page'].sudo().search([('view_id', '=', self.id)])
            if pages._webdoo_previewed():
                return True
        return super()._handle_visibility(do_raise=do_raise)
