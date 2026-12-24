# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    webdoo_preview_enabled = fields.Boolean(
        "Viewing links", config_parameter='webdoo_preview.enabled',
        help="People who can edit a page can create a temporary link to see it before it is published.")
