# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Balance Theme',
    'description': 'Bottle green and gold, transitional serif headings and precise layouts: a banner, numbers, services, a comparison of plans, references and the FAQ. Suited for finance and insurance firms.',
    'category': 'Theme/Corporate',
    'summary': 'Finance, Insurance, Accounting, Bank, Investment',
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
        'static/description/balance_description.webp',
        'static/description/balance_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_card_offset', 's_numbers_showcase', 's_comparisons', 's_references_tiles', 's_faq_horizontal', 's_call_to_action'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
