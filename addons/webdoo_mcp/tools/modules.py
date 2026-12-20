# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas del instalador de módulos (``webdoo_modules``)."""
import base64
import binascii

from . import mcp_tool

PACKAGE_FIELDS = ['module', 'version', 'series', 'state', 'kind', 'installed_version', 'origin', 'note', 'create_date']
SOURCE_FIELDS = ['module', 'kind', 'location', 'installed_version', 'latest_version',
                 'next_series_version', 'update_available', 'last_check', 'last_error']


@mcp_tool('modules_list', module='webdoo_modules', readonly=True, title="List modules",
          description="Installed modules, staged packages and update sources.")
def modules_list(env):
    installed = env['ir.module.module'].search_read(
        [('state', '=', 'installed')], ['name', 'shortdesc', 'latest_version', 'author'], order='name')
    return {
        'installed': installed,
        'packages': env['webdoo.module.package'].search_read([], PACKAGE_FIELDS),
        'sources': env['webdoo.module.source'].search_read([], SOURCE_FIELDS),
    }


@mcp_tool('modules_check_updates', module='webdoo_modules', title="Check for module updates",
          description="Ask every module source for new releases and download them (not applied).")
def modules_check_updates(env):
    sources = env['webdoo.module.source'].search([('kind', '!=', 'upload')])
    sources.action_check()
    return {'sources': sources.read(SOURCE_FIELDS)}


@mcp_tool('modules_upload', module='webdoo_modules', gates=('files', 'code'), title="Upload a module zip",
          description="Stage a module zip (validated, not installed). Apply it with modules_apply.",
          schema={'type': 'object', 'required': ['zip_base64'], 'properties': {
              'zip_base64': {'type': 'string'},
              'series': {'type': 'string', 'description': 'Target series; the current one if omitted'},
          }})
def modules_upload(env, zip_base64, series=None):
    try:
        data = base64.b64decode(zip_base64, validate=True)
    except binascii.Error as e:
        raise ValueError("zip_base64 is not valid base64") from e
    package = env['webdoo.module.package']._store(data, 'upload', series=series)
    return package.read(PACKAGE_FIELDS)[0]


@mcp_tool('modules_apply', module='webdoo_modules', gates=('code',), title="Install or update a module",
          description="Install or update staged packages. On Docker and systemd installs the Webdoo "
                      "Orchestrator applies them (backup, upgrade, smoke test, rollback).",
          schema={'type': 'object', 'required': ['package_ids'], 'properties': {
              'package_ids': {'type': 'array', 'items': {'type': 'integer'}},
          }})
def modules_apply(env, package_ids):
    packages = env['webdoo.module.package'].browse(package_ids).exists()
    packages.action_apply()
    return {'packages': packages.read(PACKAGE_FIELDS)}


@mcp_tool('modules_install', module='webdoo_modules', gates=('code',), title="Install a module",
          description="Install a module that is already available on this server.",
          schema={'type': 'object', 'required': ['name'], 'properties': {'name': {'type': 'string'}}})
def modules_install(env, name):
    module = env['ir.module.module'].search([('name', '=', name)])
    if not module:
        raise ValueError(f"module {name!r} is not available")
    module.button_immediate_install()
    return {'name': name, 'state': module.state}


@mcp_tool('modules_uninstall', module='webdoo_modules', gates=('code', 'irreversible'), title="Uninstall a module",
          description="Uninstall a module and delete its data. This cannot be undone.",
          schema={'type': 'object', 'required': ['name'], 'properties': {'name': {'type': 'string'}}})
def modules_uninstall(env, name):
    module = env['ir.module.module'].search([('name', '=', name), ('state', '=', 'installed')])
    if not module:
        raise ValueError(f"module {name!r} is not installed")
    module.button_immediate_uninstall()
    return {'name': name, 'state': module.state}


@mcp_tool('modules_save_source', module='webdoo_modules', title="Set where a module updates from",
          dynamic_gates=lambda env, args: {'secrets'} if args.get('token') else set(),
          description="Tell Webdoo where to find new releases of a module: GitHub or GitLab releases "
                      "(owner/repo), a URL with webdoo-manifest.json, a PyPI package, or upload only (you upload "
                      "each new zip). token is for private repositories or storage.",
          schema={'type': 'object', 'required': ['module', 'kind'], 'properties': {
              'module': {'type': 'string'},
              'kind': {'type': 'string', 'enum': ['github', 'gitlab', 'url', 'pypi', 'upload']},
              'location': {'type': 'string'}, 'token': {'type': 'string'}}})
def modules_save_source(env, module, kind, location=None, token=None):
    Source = env['webdoo.module.source']
    source = Source.search([('module', '=', module)], limit=1)
    values = {'module': module, 'kind': kind, 'location': location or False}
    if token is not None:
        values['token'] = token
    if source:
        source.write(values)
    else:
        source = Source.create(values)
    return source.read(SOURCE_FIELDS)[0]


@mcp_tool('modules_discard', module='webdoo_modules', title="Discard a staged package",
          description="Remove a downloaded or uploaded package that was not applied.",
          schema={'type': 'object', 'required': ['package_ids'], 'properties': {
              'package_ids': {'type': 'array', 'items': {'type': 'integer'}}}})
def modules_discard(env, package_ids):
    packages = env['webdoo.module.package'].browse(package_ids).exists()
    packages.action_discard()
    return {"packages": packages.read(PACKAGE_FIELDS)}
