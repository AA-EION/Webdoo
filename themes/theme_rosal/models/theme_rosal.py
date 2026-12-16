# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class ThemeUtils(models.AbstractModel):
    _inherit = 'theme.utils'

    def _theme_rosal_post_copy(self, mod):
        self.enable_view('website.template_header_sales_one')
        self.enable_view('website.template_footer_descriptive')
