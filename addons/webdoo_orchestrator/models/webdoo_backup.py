# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import re
from datetime import UTC, datetime

from odoo import _lt, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import webdoo_runtime

LABELS = {'manual': _lt("By hand"), 'scheduled': _lt("Scheduled"), 'before-apply': _lt("Before an update"),
          'before-upgrade': _lt("Before a series upgrade"), 'before-rollback': _lt("Before a restore")}


class WebdooBackup(models.Model):
    """Copia local de la lista de respaldos del orquestador (la fuente de verdad)."""
    _name = 'webdoo.backup'
    _description = "Webdoo backup"
    _order = 'created desc'
    _rec_name = 'backup_id'

    backup_id = fields.Char("Backup", required=True, readonly=True, index=True)
    label = fields.Char("Kind", readonly=True)
    kind = fields.Char("Reason", compute='_compute_kind')
    series = fields.Char(readonly=True)
    created = fields.Datetime(readonly=True)

    _backup_id_uniq = models.Constraint('unique(backup_id)', "A backup is listed once.")

    @api.depends('label')
    def _compute_kind(self):
        for backup in self:
            label = backup.label or ''
            if not LABELS.get(label) and re.match(r'before-\d', label):  # before-20.0.3
                label = 'before-apply' if label.count('.') > 1 else 'before-upgrade'
            backup.kind = str(LABELS[label]) if label in LABELS else backup.label

    @api.model
    def _sync(self, backups):
        """``backups``: the ``backups`` list of ``GET /v1/status``."""
        known = {b.backup_id: b for b in self.sudo().search([])}
        seen = set()
        for item in backups or []:
            seen.add(item['id'])
            if item['id'] in known:
                continue
            created = item.get('created')
            self.sudo().create({
                'backup_id': item['id'], 'label': item.get('label'), 'series': item.get('series'),
                'created': datetime.fromtimestamp(created, UTC).replace(tzinfo=None) if created else False,
            })
        for backup_id, record in known.items():
            if backup_id not in seen:
                record.unlink()

    @api.model
    def action_refresh_backups(self):
        status = self.env['webdoo.orchestrator']._request('GET', '/v1/status')
        self._sync(status.get('backups'))
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.model
    def action_backup_now(self):
        job = self.env['webdoo.orchestrator']._request('POST', '/v1/backup', {})
        record = self.env['webdoo.orchestrator.job']._track(job, 'backup')
        return {'type': 'ir.actions.act_window', 'res_model': record._name, 'res_id': record.id, 'view_mode': 'form'}

    def action_restore(self):
        self.ensure_one()
        job = self.env['webdoo.orchestrator']._request('POST', '/v1/rollback', {'backup_id': self.backup_id})
        record = self.env['webdoo.orchestrator.job']._track(job, 'rollback')
        return {'type': 'ir.actions.act_window', 'res_model': record._name, 'res_id': record.id, 'view_mode': 'form'}

    @api.model
    def _cron_sync(self):
        if not webdoo_runtime.is_managed():
            return
        try:
            self.action_refresh_backups()
        except UserError:
            pass

    @api.model
    def _summary(self):
        last = self.sudo().search([], limit=1)
        return {
            'last': fields.Datetime.to_string(last.created) if last else False,
            'count': self.sudo().search_count([]),
            'managed': webdoo_runtime.is_managed(),
        }
