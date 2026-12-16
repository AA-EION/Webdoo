# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Page Versions',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Website/Website',
    'summary': 'Version history, drafts and autosave of the website pages',
    'description': """
Every time a page (or any website template: header, footer...) is edited, the
state it had before the editing session is kept as a version, with all its
translations. Versions can be compared with the current page and restored in
one click; restoring keeps a version of what it replaces, so it can be undone.

Drafts: "Edit as draft" prepares changes in a hidden copy of a page; "Publish
draft" (one page, or every draft at once from the list of pages) puts them on
the page, keeping the previous content as a version.

The editor also keeps unsaved changes in the browser: after a closed tab, a
crash or a lost connection, it offers to restore them.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'html_editor', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'views/website_page_version_views.xml',
    ],
    'assets': {
        'website.website_builder_assets': [
            'webdoo_page_versions/static/src/builder/**/*',
        ],
    },
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
