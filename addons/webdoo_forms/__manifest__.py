# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Form Submissions',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Website/Website',
    'summary': 'Inbox of the website forms, owner email, webhook and local antispam',
    'description': """
Every form sent from the website lands in an inbox, whatever the form does
(send an email, create a contact...):

* The owner gets an email with the answers (address in the settings).
* A webhook can receive each submission as JSON, signed with HMAC-SHA256,
  with retries.
* Antispam without external services: hidden honeypot field, minimum fill time
  and a limit per visitor. Cloudflare Turnstile stays available as an option.
* Reply from the submission, export to CSV, MCP tools for agents.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'mail', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'data/webdoo_forms_data.xml',
        'views/webdoo_form_submission_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'webdoo_forms/static/src/interactions/**/*',
        ],
    },
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
