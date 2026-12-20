# Part of Webdoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    webdoo_source_id = fields.Many2one('webdoo.module.source', compute='_compute_webdoo_source')

    def _compute_webdoo_source(self):
        sources = {s.module: s for s in self.env['webdoo.module.source'].search([('module', 'in', self.mapped('name'))])}
        for module in self:
            module.webdoo_source_id = sources.get(module.name)
