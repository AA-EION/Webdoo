# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models

ARCH_FIELDS = {'arch', 'arch_db', 'arch_base'}


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    def write(self, vals):
        if ARCH_FIELDS & set(vals) and self._webdoo_keeps_versions():
            website = self.env['website'].browse(self.env.context.get('website_id'))
            Version = self.env['website.page.version']
            for view in self.filtered(lambda v: v.type == 'qweb' and v.key):
                Version._snapshot(view, view.website_id or website)
        return super().write(vals)

    def _webdoo_keeps_versions(self):
        """Edits from the website (or the MCP), not module installs or updates."""
        ctx = self.env.context
        if not self.env.registry.ready or ctx.get('install_mode') or ctx.get('webdoo_no_version'):
            return False
        return bool(ctx.get('website_id') or any(self.mapped('website_id')))
