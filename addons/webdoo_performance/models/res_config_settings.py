# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    webdoo_page_cache_minutes = fields.Integer(
        "Page cache (minutes)", default=5, config_parameter='webdoo_performance.cache_minutes',
        help="How long a page seen by visitors stays in memory. Any change to pages, menus, theme "
             "or settings empties the cache at once. 0 turns the cache off.")
