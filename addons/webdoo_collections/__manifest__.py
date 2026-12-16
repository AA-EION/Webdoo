# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Content Collections',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Website/Website',
    'summary': 'Lists of items with their own pages (team, portfolio, services...) without code',
    'description': """
Collections are lists of similar items, such as team members, projects,
services, recipes or press articles. Each collection gets a page with all its
items (grid or list, search and pages) and every item gets its own page, with
its SEO settings. Items have a title, an image, a summary, a date, a text that
is edited in the website editor and an optional button.

Collections are built on the model pages of the website module (/model/...),
so the listing and item pages can be edited, translated and extended with
blocks like any other page.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'views/templates.xml',
        'views/webdoo_collection_views.xml',
    ],
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
