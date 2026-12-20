# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas MCP del orquestador: estado del despliegue, trabajos y respaldos."""
from odoo.tools import webdoo_runtime

from odoo.addons.webdoo_mcp.tools import mcp_tool

JOB_FIELDS = ['job_id', 'kind', 'state', 'step', 'error', 'result', 'create_date', 'ended']
BACKUP_FIELDS = ['backup_id', 'label', 'kind', 'series', 'created']


def _require_managed():
    if not webdoo_runtime.is_managed():
        raise ValueError("this Webdoo is not run by the Webdoo Orchestrator (development mode); backups, "
                         "restores and upgrades need a Docker or direct install")


@mcp_tool('deploy_status', module='webdoo_orchestrator', readonly=True, title="Deployment status",
          description="How this Webdoo runs (Docker, direct install or development), its instance, series, "
                      "pinned version (20.0.N), the update found by the last check (latest of the series, "
                      "whether it is a security fix, newer series), PostgreSQL, the latest orchestrator jobs "
                      "and the backups.")
def deploy_status(env):
    result = {'runtime': webdoo_runtime.runtime(), 'managed': webdoo_runtime.is_managed(),
              'instance': webdoo_runtime.instance_name()}
    if result['managed']:
        status = env['webdoo.orchestrator']._request('GET', '/v1/status')
        env['webdoo.backup']._sync(status.get('backups'))
        updates = status.get('updates') or {}
        result.update(series=status.get('series'), version=status.get('version'),
                      orchestrator=status.get('orchestrator'), postgres=status.get('postgres'),
                      modules_generation=status.get('modules_generation'),
                      updates={k: updates.get(k) for k in ('checked', 'latest', 'security', 'major')})
    jobs = env['webdoo.orchestrator.job'].search([], limit=10)
    jobs._refresh()
    result['jobs'] = jobs.read(JOB_FIELDS)
    result['backups'] = env['webdoo.backup'].search([], limit=20).read(BACKUP_FIELDS)
    return result


@mcp_tool('deploy_get_job', module='webdoo_orchestrator', readonly=True, title="Orchestrator job",
          description="Progress of an orchestrator job (backup, restore, module update, upgrade): its current "
                      "step, and its result or error when it ends.",
          schema={'type': 'object', 'required': ['job_id'], 'properties': {'job_id': {'type': 'string'}}})
def deploy_get_job(env, job_id):
    job = env['webdoo.orchestrator.job'].search([('job_id', '=', job_id)], limit=1)
    if not job:
        raise ValueError(f"job {job_id!r} not found")
    job._refresh()
    return job.read(JOB_FIELDS)[0]


@mcp_tool('backup_now', module='webdoo_orchestrator', title="Back up now",
          description="Ask the orchestrator for a full backup (database and files). Returns a job to follow "
                      "with deploy_get_job. Backups also run every 24 hours and before every update.")
def backup_now(env):
    _require_managed()
    job = env['webdoo.orchestrator']._request('POST', '/v1/backup', {})
    record = env['webdoo.orchestrator.job']._track(job, 'backup')
    return record.read(JOB_FIELDS)[0]


@mcp_tool('backup_restore', module='webdoo_orchestrator', gates=('irreversible',), title="Restore a backup",
          description="Replace the whole site with a backup (backup_id from deploy_status). The orchestrator "
                      "first backs up the current state. Everything changed after the backup is lost.",
          schema={'type': 'object', 'required': ['backup_id', 'confirm'], 'properties': {
              'backup_id': {'type': 'string'},
              'confirm': {'type': 'boolean', 'description': 'Must be true: the current site will be replaced'}}})
def backup_restore(env, backup_id, confirm):
    _require_managed()
    if not confirm:
        raise ValueError("set confirm to true: the current site will be replaced")
    job = env['webdoo.orchestrator']._request('POST', '/v1/rollback', {'backup_id': backup_id.strip()})
    record = env['webdoo.orchestrator.job']._track(job, 'rollback')
    return record.read(JOB_FIELDS)[0]


@mcp_tool('deploy_check_updates', module='webdoo_orchestrator', title="Check for Webdoo updates",
          description="Ask the orchestrator to look for new Webdoo releases now (it also checks once a day). "
                      "Returns the current version, the latest release of the same series (a minor update, "
                      "applied with deploy_update), whether a pending one fixes a vulnerability, and newer "
                      "series (a major upgrade, done with the upgrade tools).")
def deploy_check_updates(env):
    _require_managed()
    result = env['webdoo.orchestrator']._request('POST', '/v1/check', {})
    return {k: result.get(k) for k in ('checked', 'current', 'series', 'latest', 'security', 'major')} | {
        'releases': [{k: r.get(k) for k in ('version', 'date', 'security', 'min_orchestrator')}
                     for r in result.get('releases') or []]}


@mcp_tool('deploy_update', module='webdoo_orchestrator', gates=('code',), title="Update Webdoo",
          description="Update Webdoo to a newer release of the same series (default: the latest found by "
                      "deploy_check_updates). The orchestrator backs up, updates only the modules whose "
                      "version changed, restarts the site and goes back to the current version if anything "
                      "fails. The site is down for a few minutes. Returns a job to follow with deploy_get_job.",
          schema={'type': 'object', 'required': ['confirm'], 'properties': {
              'version': {'type': 'string', 'description': 'Release such as 20.0.4 (default: the latest)'},
              'confirm': {'type': 'boolean', 'description': 'Must be true: the site restarts'}}})
def deploy_update(env, confirm, version=None):
    _require_managed()
    if not confirm:
        raise ValueError("set confirm to true: the site restarts during the update")
    job = env['webdoo.orchestrator']._request('POST', '/v1/update', {'version': version} if version else {})
    record = env['webdoo.orchestrator.job']._track(job, 'update')
    return record.read(JOB_FIELDS)[0]
