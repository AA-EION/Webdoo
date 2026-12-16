# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class WebsiteStructuredDataMixin(models.AbstractModel):
    _inherit = 'website.structured_data.mixin'

    def _get_jsonld_dict(self, is_detail_page=False):
        schemas = super()._get_jsonld_dict(is_detail_page=is_detail_page)
        website = self.env.website or self.env['website'].browse(self.env.context.get('host_id'))
        if website and not any(s and s.get('@type') == 'WebSite' for s in schemas):
            schemas.insert(1, website._webdoo_seo_website_jsonld())
        return schemas
