# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Page Versions',
    'version': '1.0.0',
    'category': 'Website/Website',
    'summary': 'Version history of the website pages, compare and restore',
    'description': """
Every time a page (or any website template: header, footer...) is edited, the
state it had before the editing session is kept as a version, with all its
translations. Versions can be compared with the current page and restored in
one click; restoring keeps a version of what it replaces, so it can be undone.
""",
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'depends': ['website', 'html_editor', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'views/website_page_version_views.xml',
    ],
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
