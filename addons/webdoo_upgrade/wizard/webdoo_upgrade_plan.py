# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Preparar y lanzar el paso a la siguiente serie de Webdoo."""
import os

from odoo import _, api, fields, models, release
from odoo.exceptions import UserError
from odoo.modules.module import get_module_path
from odoo.tools import webdoo_records, webdoo_runtime

WEBDOO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CORE_DIRS = {os.path.join(WEBDOO_ROOT, 'addons'), os.path.join(WEBDOO_ROOT, 'odoo', 'addons')}


def is_extra_module(name):
    """Módulo que no viene con Webdoo (instalado desde un paquete o un addons_path extra)."""
    path = get_module_path(name)
    return bool(path) and os.path.dirname(os.path.abspath(path)) not in CORE_DIRS


class WebdooUpgradePlan(models.TransientModel):
    _name = 'webdoo.upgrade.plan'
    _description = 'Plan the move to a new Webdoo series'

    current_series = fields.Char(default=lambda self: release.serie, readonly=True)
    target_series = fields.Char(required=True, default=lambda self: self.env['webdoo.module.source'].next_series())
    line_ids = fields.One2many('webdoo.upgrade.plan.line', 'plan_id')
    ready = fields.Boolean(compute='_compute_ready')
    managed = fields.Boolean(default=lambda self: webdoo_runtime.is_managed(), readonly=True)

    @api.depends('line_ids.status')
    def _compute_ready(self):
        for plan in self:
            plan.ready = all(line.status == 'ready' for line in plan.line_ids)

    @api.model_create_multi
    def create(self, vals_list):
        plans = super().create(vals_list)
        plans._build_lines()
        return plans

    def _build_lines(self):
        Module = self.env['ir.module.module'].sudo()
        Package = self.env['webdoo.module.package']
        Source = self.env['webdoo.module.source']
        for plan in self:
            plan.line_ids.unlink()
            lines = []
            for module in Module.search([('state', '=', 'installed')], order='name'):
                if not is_extra_module(module.name):
                    continue
                path = get_module_path(module.name)
                package = Package.search([('module', '=', module.name), ('series', '=', plan.target_series),
                                          ('state', '=', 'staged')], order='version desc', limit=1)
                lines.append({
                    'plan_id': plan.id, 'module': module.name, 'installed_version': module.latest_version,
                    'source_id': Source.search([('module', '=', module.name)], limit=1).id,
                    'package_id': package.id,
                    'has_records': bool(webdoo_records.available_versions(path)),
                    'records_problems': '\n'.join(webdoo_records.check_chain(path)) or False,
                })
            self.env['webdoo.upgrade.plan.line'].create(lines)

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new'}

    def action_refresh(self):
        self._build_lines()
        return self._reopen()

    def action_download_available(self):
        for line in self.line_ids.filtered(lambda l: l.status == 'download'):
            line.source_id.action_download(self.target_series)
        self._build_lines()
        return self._reopen()

    def action_start(self):
        self.ensure_one()
        if not self.managed:
            raise UserError(_("Upgrades need the Webdoo Orchestrator (Docker or direct install)."))
        if not self.ready:
            raise UserError(_("Every extra module needs a package for Webdoo %s first.", self.target_series))
        Orchestrator = self.env['webdoo.orchestrator']
        packages = self.line_ids.package_id
        plan_id = None
        if packages:
            for package in packages:
                Orchestrator._to_outbox(package.path(), f'{package.sha256}.zip')
            plan_id = Orchestrator._request('POST', '/v1/plan', {
                'packages': [{'sha256': p.sha256} for p in packages], 'series': self.target_series})['id']
        job = Orchestrator._request('POST', '/v1/upgrade', {'series': self.target_series, 'plan_id': plan_id})
        packages.write({'state': 'scheduled', 'note': _("Upgrade to %s", self.target_series)})
        record = self.env['webdoo.orchestrator.job']._track(job, 'upgrade', packages)
        return {'type': 'ir.actions.act_window', 'res_model': 'webdoo.orchestrator.job', 'res_id': record.id,
                'view_mode': 'form', 'target': 'current'}


class WebdooUpgradePlanLine(models.TransientModel):
    _name = 'webdoo.upgrade.plan.line'
    _description = 'Module in an upgrade plan'
    _order = 'module'

    plan_id = fields.Many2one('webdoo.upgrade.plan', required=True, ondelete='cascade')
    module = fields.Char(readonly=True)
    installed_version = fields.Char(readonly=True)
    source_id = fields.Many2one('webdoo.module.source', readonly=True)
    package_id = fields.Many2one('webdoo.module.package', readonly=True, string='Package')
    has_records = fields.Boolean(readonly=True, string='Declares its changes',
                                 help="The module ships upgrade/records snapshots of its database changes")
    records_problems = fields.Text(readonly=True)
    status = fields.Selection([
        ('ready', 'Ready'), ('download', 'Can be downloaded'), ('upload', 'Upload its zip'),
    ], compute='_compute_status')

    @api.depends('package_id', 'source_id.next_series_version')
    def _compute_status(self):
        for line in self:
            if line.package_id:
                line.status = 'ready'
            elif line.source_id and line.source_id.kind != 'upload' and line.source_id.next_series_version:
                line.status = 'download'
            else:
                line.status = 'upload'

    def action_upload(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'webdoo.module.upload', 'view_mode': 'form',
            'target': 'new', 'name': _("Upload %(module)s for Webdoo %(series)s", module=self.module,
                                       series=self.plan_id.target_series),
            'context': {'webdoo_target_series': self.plan_id.target_series},
        }
