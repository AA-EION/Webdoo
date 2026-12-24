# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models


class Website(models.Model):
    _inherit = 'website'

    def _is_tracking_enabled(self, main_object):
        # Looking at a preview is not a visit.
        return (not self.env['webdoo.preview.link']._is_preview(main_object)
                and super()._is_tracking_enabled(main_object))
