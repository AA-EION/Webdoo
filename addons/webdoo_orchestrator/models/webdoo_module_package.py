# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import _, models
from odoo.tools import webdoo_runtime


class WebdooModulePackage(models.Model):
    _inherit = 'webdoo.module.package'

    def _webdoo_apply(self):
        if not webdoo_runtime.is_managed():
            return super()._webdoo_apply()
        Orchestrator = self.env['webdoo.orchestrator']
        for package in self:
            Orchestrator._to_outbox(package.path(), f'{package.sha256}.zip')
        plan = Orchestrator._request('POST', '/v1/plan', {
            'packages': [{'sha256': p.sha256} for p in self], 'series': self[:1].series})
        job = Orchestrator._request('POST', '/v1/apply', {'plan_id': plan['id']})
        self.write({'state': 'scheduled', 'note': _("Orchestrator job %s", job['id'])})
        record = self.env['webdoo.orchestrator.job']._track(job, 'apply', self)
        return {
            'type': 'ir.actions.act_window', 'res_model': 'webdoo.orchestrator.job', 'res_id': record.id,
            'view_mode': 'form', 'target': 'current',
        }
