# Part of Webdoo. See LICENSE file for full copyright and licensing details.

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class WebdooModuleUpload(models.TransientModel):
    _name = 'webdoo.module.upload'
    _description = 'Upload a Webdoo module zip'

    file = fields.Binary(required=True, string='Module zip')
    filename = fields.Char()
    series = fields.Char(required=True, default=lambda self: self.env['webdoo.module.source'].current_series(),
                         help="Webdoo series the module must be built for. Use the next series to prepare an upgrade.")
    apply_now = fields.Boolean(default=True, help="Install or update the module right after uploading it")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get('webdoo_target_series'):
            values['series'] = self.env.context['webdoo_target_series']
            values['apply_now'] = False
        return values

    def action_upload(self):
        self.ensure_one()
        if not self.file:
            raise UserError(_("Choose a zip file."))
        package = self.env['webdoo.module.package']._store(bytes(self.file.content), origin='upload', series=self.series)
        current = self.env['webdoo.module.source'].current_series()
        if self.apply_now and package.series == current:
            return package.action_apply()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'webdoo.module.package',
            'res_id': package.id,
            'view_mode': 'form',
            'target': 'current',
        }
