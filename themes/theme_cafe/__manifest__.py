# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Café Theme',
    'description': 'Roasted browns and cream with an antique serif: a cover, the menu, the origin story, a picture wall and opening hours. Suited for coffee shops, roasteries and brunch places.',
    'category': 'Theme/Food',
    'summary': 'Coffee shop, Tea room, Brunch, Roastery, Bar',
    'sequence': 300,
    'version': '1.0.0',
    'depends': ['website'],
    'data': [
        'data/generate_primary_template.xml',
        'data/ir_asset.xml',
    ],
    'images': [
        'static/description/cafe_description.webp',
        'static/description/cafe_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_cover', 's_product_list', 's_text_image', 's_images_wall', 's_opening_hours_alt', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
