# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Huerta Theme',
    'description': 'Leaf green and tomato on kraft, humanist type and rounded buttons: a banner, categories, how it works, the farmers and the FAQ. Suited for organic farms, markets and grocers.',
    'category': 'Theme/Retail',
    'summary': 'Organic, Farm, Market, Grocery, Vegetables',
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
        'static/description/huerta_description.webp',
        'static/description/huerta_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_wavy_grid', 's_cards_soft', 's_showcase_square', 's_company_team_shapes', 's_faq_collapse', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
