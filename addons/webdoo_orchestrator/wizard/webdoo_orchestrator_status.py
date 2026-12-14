# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import webdoo_runtime


class WebdooOrchestratorStatus(models.TransientModel):
    _name = 'webdoo.orchestrator.status'
    _description = 'Webdoo deployment status'

    runtime = fields.Char(readonly=True)
    instance = fields.Char(readonly=True)
    series = fields.Char(readonly=True)
    postgres = fields.Char(readonly=True, string='PostgreSQL')
    modules_generation = fields.Char(readonly=True)
    backups_html = fields.Html(readonly=True, sanitize=False, string='Backups')
    backup_id = fields.Char(string='Backup to restore', help="Id of a backup listed above")
    managed = fields.Boolean(readonly=True)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        values.update(runtime=webdoo_runtime.runtime(), managed=webdoo_runtime.is_managed(),
                      instance=webdoo_runtime.instance_name())
        if not values['managed']:
            return values
        status = self.env['webdoo.orchestrator']._request('GET', '/v1/status')
        rows = ''.join(
            Markup('<tr><td><code>%s</code></td><td>%s</td><td>%s</td></tr>') % (b['id'], b.get('label'), b.get('series'))
            for b in status.get('backups', []))
        values.update(
            series=status.get('series'), postgres=status.get('postgres'),
            modules_generation=status.get('modules_generation'),
            backups_html=Markup('<table class="table table-sm"><tr><th>%s</th><th>%s</th><th>%s</th></tr>%s</table>') % (
                _('Backup'), _('Reason'), _('Series'), rows) if rows else escape(_('No backups yet.')),
        )
        return values

    def _job_action(self, job, kind):
        record = self.env['webdoo.orchestrator.job']._track(job, kind)
        return {'type': 'ir.actions.act_window', 'res_model': 'webdoo.orchestrator.job', 'res_id': record.id,
                'view_mode': 'form', 'target': 'current'}

    def action_backup(self):
        return self._job_action(self.env['webdoo.orchestrator']._request('POST', '/v1/backup', {}), 'backup')

    def action_rollback(self):
        self.ensure_one()
        if not self.backup_id:
            raise UserError(_("Write the id of the backup to restore."))
        job = self.env['webdoo.orchestrator']._request('POST', '/v1/rollback', {'backup_id': self.backup_id.strip()})
        return self._job_action(job, 'rollback')
