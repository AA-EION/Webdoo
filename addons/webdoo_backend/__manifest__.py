# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Webdoo Backend',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Website/Website',
    'summary': 'Website dashboard as the first screen, no chat or calls',
    'description': """
The backend of Webdoo is about the website:

* The first screen is a website dashboard: publishing state, visits of the
  week, most visited pages, new form submissions, orders when the shop is
  installed, pending updates, the AI engine and its tasks.
* No chat, channels, meetings or calls: the Discuss app is hidden and chats or
  channels cannot be created. The chatter of records (notes, messages to
  customers, the inbox) stays.
* Nothing points to apps that Webdoo does not ship: Settings hide the options
  that would install them, and the website's "New" menu and link suggestions
  only offer apps that exist.
* No call home: Odoo's weekly publisher warranty message (database id, users,
  apps, company contact) is never sent.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'mail', 'webdoo_ai'],
    'data': [
        'data/webdoo_backend_data.xml',
        'views/theme_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'webdoo_backend/static/src/**/*',
        ],
    },
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
