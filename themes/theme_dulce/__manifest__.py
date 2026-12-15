# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Dulce Theme',
    'description': 'Strawberry and cream palette, handwritten headings and pill buttons; a cover, the menu as a product list, a picture wall and opening hours. Suited for bakeries, pastry shops and ice-cream parlors.',
    'category': 'Theme/Food',
    'summary': 'Bakery, Pastry, Cakes, Ice cream, Sweets',
    'sequence': 300,
    'version': '1.0.0',
    'depends': ['website'],
    'data': [
        'data/generate_primary_template.xml',
        'data/ir_asset.xml',
    ],
    'images': [
        'static/description/dulce_description.webp',
        'static/description/dulce_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_cover', 's_product_list', 's_text_image', 's_images_wall', 's_opening_hours_alt', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
