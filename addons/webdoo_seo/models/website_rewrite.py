# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models


class WebsiteRewrite(models.Model):
    _inherit = 'website.rewrite'

    @api.model_create_multi
    def create(self, vals_list):
        rewrites = super().create(vals_list)
        rewrites._webdoo_seo_clear_not_found()
        return rewrites

    def write(self, vals):
        res = super().write(vals)
        if 'url_from' in vals or 'active' in vals:
            self._webdoo_seo_clear_not_found()
        return res

    def _webdoo_seo_clear_not_found(self):
        """A missing address that now redirects leaves the list of missing pages."""
        for rewrite in self.filtered(lambda r: r.active and r.url_from and r.redirect_type in ('301', '302', '308')):
            domain = [('url', '=', rewrite.url_from)]
            if rewrite.website_id:
                domain.append(('website_id', '=', rewrite.website_id.id))
            self.env['webdoo.seo.not_found'].sudo().search(domain).unlink()
