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


@mcp_tool('website_create_page_draft', module='webdoo_page_versions', gates=('code',),
          title="Create a page draft",
          description="A hidden, unpublished copy of a page to prepare changes on. Edit the draft page, then "
                      "publish it with website_publish_page_drafts. Returns the existing draft if there is one.",
          schema={'type': 'object', 'properties': {'page_id': {'type': 'integer'}}, 'required': ['page_id']})
def website_create_page_draft(env, page_id):
    page = env['website.page'].browse(page_id).exists()
    if not page:
        raise ValueError(f"page {page_id} not found")
    draft = page._webdoo_new_draft()
    return {'draft_id': draft.id, 'url': draft.url, 'view_key': draft.key, 'draft_of': page.id}


@mcp_tool('website_publish_page_drafts', module='webdoo_page_versions', gates=('code',),
          title="Publish page drafts",
          description="Put drafts on their pages (all drafts when no id is given). Each page keeps its previous "
                      "content as a version.",
          schema={'type': 'object', 'properties': {
              'draft_ids': {'type': 'array', 'items': {'type': 'integer'}}}})
def website_publish_page_drafts(env, draft_ids=None):
    Page = env['website.page']
    drafts = Page.browse(draft_ids).exists() if draft_ids else Page.search([('webdoo_draft_of_id', '!=', False)])
    published = [draft._webdoo_publish_draft() for draft in drafts]
    return {'published': [{'page_id': p.id, 'url': p.url} for p in published]}
