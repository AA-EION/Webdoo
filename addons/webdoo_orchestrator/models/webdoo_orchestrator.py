# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import logging
import os
import shutil
import time

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import webdoo_runtime, webdoo_signing

_logger = logging.getLogger(__name__)
TIMEOUT = 30
OUTBOX_KEEP = 2 * 24 * 3600


class WebdooOrchestrator(models.AbstractModel):
    _name = 'webdoo.orchestrator'
    _description = 'Webdoo Orchestrator client'

    @api.model
    def _request(self, method, path, payload=None):
        """Petición firmada al orquestador de esta instancia (solo administradores)."""
        if not self.env.is_system():
            raise UserError(_("Only administrators can talk to the orchestrator."))
        url, secret = webdoo_runtime.orchestrator_url(), webdoo_runtime.orchestrator_token()
        if not url or not secret:
            raise UserError(_("This instance has no orchestrator configured (WEBDOO_ORCHESTRATOR_URL)."))
        body = json.dumps(payload).encode() if payload is not None else b''
        headers = webdoo_signing.sign(secret, method, path, body)
        headers['Content-Type'] = 'application/json'
        try:
            response = requests.request(method, url + path, data=body or None, headers=headers, timeout=TIMEOUT)
        except requests.RequestException as e:
            raise UserError(_("The orchestrator is not reachable: %s", e)) from e
        try:
            data = response.json()
        except ValueError:
            data = {'error': response.text[:500]}
        if response.status_code != 200:
            raise UserError(_("The orchestrator refused the request: %s", data.get('error') or response.status_code))
        return data

    @api.model
    def _to_outbox(self, source_path, name):
        """Copia un archivo al outbox compartido (lo único que el orquestador lee de Webdoo)."""
        outbox = webdoo_runtime.outbox_path()
        os.makedirs(outbox, exist_ok=True)
        # What was sent days ago was already used (plans expire within the hour).
        for entry in os.scandir(outbox):
            if entry.name.endswith(('.zip', '.tar', '.part')) and entry.stat().st_mtime < time.time() - OUTBOX_KEEP:
                os.unlink(entry.path)
        target = os.path.join(outbox, name)
        tmp = target + '.part'
        shutil.copyfile(source_path, tmp)
        os.replace(tmp, target)
        return target


class WebdooOrchestratorJob(models.Model):
    _name = 'webdoo.orchestrator.job'
    _description = 'Webdoo Orchestrator job'
    _order = 'create_date desc'

    job_id = fields.Char(required=True, readonly=True, index=True)
    kind = fields.Selection([
        ('apply', 'Install or update modules'), ('update', 'Update Webdoo'), ('upgrade', 'Upgrade to a new series'),
        ('backup', 'Backup'), ('rollback', 'Restore a backup'),
    ], required=True, readonly=True)
    state = fields.Selection([('running', 'Running'), ('done', 'Done'), ('failed', 'Failed')],
                             default='running', readonly=True)
    step = fields.Char(readonly=True)
    error = fields.Text(readonly=True)
    result = fields.Text(readonly=True)
    package_ids = fields.Many2many('webdoo.module.package', readonly=True)
    ended = fields.Datetime(readonly=True)

    @api.model
    def _track(self, job, kind, packages=None):
        return self.create({'job_id': job['id'], 'kind': kind,
                            'package_ids': [(6, 0, packages.ids if packages else [])]})

    def _refresh(self):
        Orchestrator = self.env['webdoo.orchestrator']
        for record in self.filtered(lambda j: j.state == 'running'):
            try:
                job = Orchestrator._request('GET', f'/v1/jobs/{record.job_id}')
            except UserError as e:
                _logger.warning("Could not refresh orchestrator job %s: %s", record.job_id, e)
                continue
            steps = job.get('steps') or []
            values = {'step': steps[-1]['name'] if steps else False}
            if job.get('state') in ('done', 'failed'):
                values.update(state=job['state'], error=job.get('error') or False,
                              result=json.dumps(job.get('result'), indent=1) if job.get('result') else False,
                              ended=fields.Datetime.now())
                record.package_ids.write({
                    'state': 'applied' if job['state'] == 'done' else 'failed',
                    'note': job.get('error') or False,
                })
            record.write(values)

    def action_refresh(self):
        self._refresh()

    @api.model
    def _cron_poll(self):
        if webdoo_runtime.is_managed():
            self.sudo().search([('state', '=', 'running')])._refresh()
