# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class Website(models.Model):
    _inherit = 'website'

    def get_suggested_controllers(self):
        """Odoo names an app per suggested address (its icon in the link
        dialog), some of them modules Webdoo removed, such as ``website_crm``
        for Contact Us. The link dialog then fails looking the module up, so
        fall back to the website's own icon for modules that are not here."""
        suggested = super().get_suggested_controllers()
        modules = {mod for _name, _url, mod in suggested if mod}
        known = set(self.env['ir.module.module'].sudo().search([('name', 'in', list(modules))]).mapped('name'))
        return [(name, url, mod if not mod or mod in known else 'website') for name, url, mod in suggested]
