# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import _, models


class WebsitePage(models.Model):
    _inherit = 'website.page'

    def action_webdoo_versions(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('webdoo_page_versions.action_website_page_version')
        action.update({
            'name': _("Versions of %s", self.name),
            'domain': [('view_key', '=', self.key), ('website_id', 'in', (self.website_id.id, False))],
        })
        return action
