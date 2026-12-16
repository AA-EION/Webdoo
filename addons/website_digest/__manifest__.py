# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Website Digest',
    'summary': 'Website KPIs (visitors, page views) in the periodic digest emails',
    'description': "Webdoo moves the digest integration out of `website`, so a site "
                   "does not need `digest`, `resource` and their data unless both are installed.",
    'category': 'Website/Website',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'depends': ['website', 'digest'],
    'data': [
        'data/digest_data.xml',
        'views/digest_digest_views.xml',
    ],
    'auto_install': True,
    'author': 'Issen Software Group, Odoo S.A.',
    'license': 'LGPL-3',
}
