# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Webdoo Usage',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Hidden/Tools',
    'summary': 'Usage metrics (database, files, pages, users, traffic) and optional limits',
    'description': """
Measures what this Webdoo instance uses every day (database and file storage,
pages, users, visitors and page views) and keeps a history. Administrators can
set limits; Webdoo warns as usage gets close and refuses to go past a hard
limit (new pages, users or files).

The metrics are also available to the MCP server (``usage_report``) and, signed
with the orchestrator secret, at ``/webdoo/usage.json`` for monitoring.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'webdoo_modules'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'views/webdoo_usage_views.xml',
    ],
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
