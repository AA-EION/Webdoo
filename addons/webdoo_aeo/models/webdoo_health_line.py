# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class WebdooHealthLine(models.TransientModel):
    _inherit = 'webdoo.health.line'

    category = fields.Selection(selection_add=[('aeo', "AI answers")], ondelete={'aeo': 'cascade'})
