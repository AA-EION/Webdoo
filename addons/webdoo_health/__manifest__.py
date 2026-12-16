# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Site Health',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Website/Website',
    'summary': 'Checks SEO, accessibility, weight, external services and setup of the website',
    'description': """
A list of what to fix on the website, checked locally (nothing is sent out):

* SEO: pages without description, titles too long, pages without one main heading.
* Accessibility: images without alternative text.
* Weight: heavy images.
* Independence: pages and fonts that load from other servers (Google Fonts,
  maps, videos, scripts).
* Setup: outgoing email, owner email of the forms, domain, logo, favicon,
  default admin password, AI engine, backups and pending updates.

Every check links to where it is fixed. Also available to agents as an MCP tool.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'data/webdoo_health_data.xml',
        'views/webdoo_health_views.xml',
    ],
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
