# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Faro Theme',
    'description': 'Deep navy and brass with transitional serif headings: a clear banner, services in three columns, numbers, the team and the FAQ. Suited for law firms, consultancies and accountants.',
    'category': 'Theme/Corporate',
    'summary': 'Consulting, Law firm, Accounting, Advisory, Corporate',
    'sequence': 300,
    'version': '1.0.0',
    'depends': ['website'],
    'data': [
        'data/generate_primary_template.xml',
        'data/ir_asset.xml',
        'views/images_library.xml',
        'views/homepage_customizations.xml',
    ],
    'images': [
        'static/description/faro_description.webp',
        'static/description/faro_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_about_bold', 's_three_columns', 's_big_number', 's_achievements_list', 's_company_team', 's_faq_horizontal', 's_call_to_action'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
