# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    webdoo_aeo_llms_auto = fields.Boolean(related='website_id.webdoo_aeo_llms_auto', readonly=False)
    webdoo_aeo_summary = fields.Text(related='website_id.webdoo_aeo_summary', readonly=False)
    webdoo_aeo_markdown = fields.Boolean(related='website_id.webdoo_aeo_markdown', readonly=False)
    webdoo_aeo_block_training = fields.Boolean(related='website_id.webdoo_aeo_block_training', readonly=False)
    webdoo_aeo_block_answer = fields.Boolean(related='website_id.webdoo_aeo_block_answer', readonly=False)
