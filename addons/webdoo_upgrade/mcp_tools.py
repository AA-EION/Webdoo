# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas MCP de webdoo_upgrade: restaurar un respaldo subido y pasar a otra serie."""
import base64
import binascii

from odoo.tools.binary import BinaryBytes

from odoo.addons.webdoo_mcp.tools import mcp_tool

LINE_FIELDS = ['module', 'installed_version', 'status', 'has_records', 'records_problems']


def _plan(env, target_series=None):
    values = {'target_series': target_series} if target_series else {}
    return env['webdoo.upgrade.plan'].create(values)


def _plan_data(plan):
    return {'plan_id': plan.id, 'current_series': plan.current_series, 'target_series': plan.target_series,
            'ready': plan.ready, 'managed': plan.managed, 'modules': plan.line_ids.read(LINE_FIELDS),
            'next_steps': "Modules with status 'download' are fetched with upgrade_plan(download=true); "
                          "'upload' ones need their zip for the target series (modules_upload with series)."}


@mcp_tool('upgrade_plan', module='webdoo_upgrade', title="Plan the move to a new Webdoo series",
          description="Check whether every extra module has a version for the next Webdoo series (or "
                      "target_series), optionally downloading the ones that are available.",
          schema={'type': 'object', 'properties': {
              'target_series': {'type': 'string', 'description': 'e.g. 21.0; the next one if omitted'},
              'download': {'type': 'boolean', 'default': False}}})
def upgrade_plan(env, target_series=None, download=False):
    plan = _plan(env, target_series)
    if download:
        plan.action_download_available()
    return _plan_data(plan)


@mcp_tool('upgrade_start', module='webdoo_upgrade', gates=('code', 'irreversible'), title="Upgrade Webdoo",
          description="Move this site to the target Webdoo series with OpenUpgrade, through the orchestrator "
                      "(backup first, migrate, smoke test, roll back on failure). The plan must be ready.",
          schema={'type': 'object', 'required': ['confirm'], 'properties': {
              'target_series': {'type': 'string'}, 'confirm': {'type': 'boolean'}}})
def upgrade_start(env, confirm, target_series=None):
    if not confirm:
        raise ValueError("set confirm to true to start the upgrade")
    plan = _plan(env, target_series)
    action = plan.action_start()
    job = env['webdoo.orchestrator.job'].browse(action['res_id'])
    return {'job_id': job.job_id, 'state': job.state, 'target_series': plan.target_series}


@mcp_tool('backup_restore_upload', module='webdoo_upgrade', gates=('irreversible', 'files'),
          title="Restore an uploaded backup",
          description="Replace the whole site with a Webdoo backup file (.tar, base64) from this or an older "
                      "series; older backups are migrated. Only Webdoo backups are accepted. A backup made by another "
                      "installation needs mode: 'move' (this is the real site from now on; the original must be "
                      "off) or 'copy' (a test copy: payments, emails, scheduled actions and connected services "
                      "are switched off). Ask the person which one it is.",
          schema={'type': 'object', 'required': ['backup_base64', 'confirm'], 'properties': {
              'backup_base64': {'type': 'string'}, 'filename': {'type': 'string'}, 'confirm': {'type': 'boolean'},
              'mode': {'type': 'string', 'enum': ['move', 'copy']}}})
def backup_restore_upload(env, backup_base64, confirm, filename=None, mode=None):
    try:
        data = base64.b64decode(backup_base64, validate=True)
    except binascii.Error as e:
        raise ValueError("backup_base64 is not valid base64") from e
    wizard = env['webdoo.backup.restore'].create({'file': BinaryBytes(data), 'filename': filename or 'backup.tar',
                                                  'confirm': bool(confirm), 'mode': mode})
    action = wizard.action_restore()
    if action['res_model'] == wizard._name:
        raise ValueError("this backup was not made by this installation: ask the person whether it is a 'move' or "
                         "a test 'copy' and call again with mode")
    job = env['webdoo.orchestrator.job'].browse(action['res_id'])
    return {'job_id': job.job_id, 'state': job.state, 'result': job.result}
