# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Viewing Links',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Website/Website',
    'summary': 'Temporary links to see a page that is not published yet',
    'description': """
A temporary link shows one unpublished page, draft or product to someone
without an account, or to an AI assistant that looks at the page in its
own browser. It lasts 15 minutes and shows the page as a visitor would see it:
it gives no access to the backend or to anything else.

Only someone who can edit the page can create its link. Links are listed with
who made them and how often they were opened, and can be cancelled at any time.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'data/webdoo_preview_data.xml',
        'views/webdoo_preview_templates.xml',
        'views/webdoo_preview_link_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'webdoo_preview/static/src/share_link/**/*',
        ],
    },
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
