# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('website_list_page_versions', module='webdoo_page_versions', readonly=True,
          title="List page versions",
          description="Earlier versions of a page (or of any website template), newest first. Each edit "
                      "session keeps the state the page had before it.",
          schema={'type': 'object', 'properties': {
              'page_id': {'type': 'integer', 'description': "website.page id (or give view_key)"},
              'view_key': {'type': 'string'},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 20}}})
def website_list_page_versions(env, page_id=None, view_key=None, limit=20):
    domain = []
    if page_id:
        page = env['website.page'].browse(page_id).exists()
        if not page:
            raise ValueError(f"page {page_id} not found")
        domain = [('view_key', '=', page.key), ('website_id', 'in', (page.website_id.id, False))]
    elif view_key:
        domain = [('view_key', '=', view_key)]
    versions = env['website.page.version'].search(domain, limit=limit)
    return {'versions': [v._as_dict() for v in versions]}


@mcp_tool('website_restore_page_version', module='webdoo_page_versions', gates=('code',),
          title="Restore a page version",
          description="Put a page back as it was in a version. The current state is kept as a new version, "
                      "so a restore can be undone.",
          schema={'type': 'object', 'properties': {'version_id': {'type': 'integer'}},
                  'required': ['version_id']})
def website_restore_page_version(env, version_id):
    version = env['website.page.version'].browse(version_id).exists()
    if not version:
        raise ValueError(f"version {version_id} not found")
    version.action_restore()
    return {'restored': version._as_dict()}
