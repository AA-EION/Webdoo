# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class ThemeUtils(models.AbstractModel):
    _inherit = 'theme.utils'

    def _theme_galeria_post_copy(self, mod):
        self.enable_view('website.template_header_hamburger')
        self.enable_view('website.template_footer_minimalist')
