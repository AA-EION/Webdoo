# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Simple Analytics',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Website/Website',
    'summary': 'Visits, pages, sources and devices without cookies or external services',
    'description': """
Privacy-friendly statistics of the website, kept in its own database:

* No cookie and nothing stored in the browser, so no consent banner is needed
  for it. Unique visitors are counted with a hash of the IP and browser that
  is salted with a random value renewed every day: the same person cannot be
  followed from one day to the next, and the IP is never stored.
* Page views, unique visitors, top pages, sources (referrer and UTM), devices.
* Bots, prefetches and signed-in staff are not counted.
* Nothing is sent to Google or any other service.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'data/webdoo_analytics_data.xml',
        'views/webdoo_analytics_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'webdoo_analytics/static/src/js/beacon.js',
        ],
    },
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
