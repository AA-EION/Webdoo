# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        """Settings offer to install apps with ``module_*`` checkboxes. Many of
        those apps are not part of Webdoo (live chat, event tracks, Gmail,
        LDAP...): ticking them did nothing, because there is no module to
        install. Hide the setting when its module is not in the apps list. A
        module uploaded later shows its setting once the apps list is updated
        (see ``ir.module.module.update_list`` below)."""
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type != 'form':
            return arch, view
        fields = arch.xpath("//field[starts-with(@name, 'module_')]")
        names = {field.get('name')[7:] for field in fields}
        if not names:
            return arch, view
        known = set(self.env['ir.module.module'].sudo().search([('name', 'in', list(names))]).mapped('name'))
        for field in fields:
            if field.get('name')[7:] in known:
                continue
            setting = next(field.iterancestors('setting'), None)
            node = setting if setting is not None else field
            if node.getparent() is not None:
                node.getparent().remove(node)
        return arch, view


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    def update_list(self):
        # Settings views hide the checkboxes of modules that are not in the
        # list (above); a module that just appeared must show its setting.
        res = super().update_list()
        self.env.transaction.invalidate_ormcache('templates')
        return res
