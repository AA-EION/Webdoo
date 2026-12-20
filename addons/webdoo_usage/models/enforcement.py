# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Límites estrictos: no se crean páginas, usuarios ni archivos más allá del límite."""
from odoo import api, models


class WebsitePage(models.Model):
    _inherit = 'website.page'

    @api.model_create_multi
    def create(self, vals_list):
        self.env['webdoo.usage.limit']._check('pages', len(vals_list))
        return super().create(vals_list)


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        Limit = self.env['webdoo.usage.limit']
        if users.filtered(lambda u: not u.share):
            Limit._check('internal_users')
        if users.filtered('share'):
            Limit._check('portal_users')
        return users


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        stored = sum(a.file_size for a in attachments if a.store_fname)
        if stored:
            self.env['webdoo.usage.limit']._check('filestore_mb')
        return attachments
