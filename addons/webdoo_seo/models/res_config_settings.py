# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    webdoo_seo_auto_description = fields.Boolean(related='website_id.webdoo_seo_auto_description', readonly=False)
    webdoo_seo_faq_schema = fields.Boolean(related='website_id.webdoo_seo_faq_schema', readonly=False)
    webdoo_seo_organization_type = fields.Selection(related='website_id.webdoo_seo_organization_type',
                                                    readonly=False)
    webdoo_seo_organization_description = fields.Text(related='website_id.webdoo_seo_organization_description',
                                                       readonly=False)
    webdoo_seo_same_as = fields.Text(related='website_id.webdoo_seo_same_as', readonly=False)
    webdoo_seo_indexnow = fields.Boolean(related='website_id.webdoo_seo_indexnow', readonly=False)

    def action_webdoo_seo_not_found(self):
        return self.env['ir.actions.actions']._for_xml_id('webdoo_seo.webdoo_seo_not_found_action')
