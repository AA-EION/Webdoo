# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Café Theme',
    'description': 'Green coffee, crema and kraft paper with condensed headings like a coffee sack: a cover, the menu, the origin story, a picture wall and opening hours. Suited for coffee shops, roasteries and brunch places.',
    'category': 'Theme/Food',
    'summary': 'Coffee shop, Tea room, Brunch, Roastery, Bar',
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
        'static/description/cafe_description.webp',
        'static/description/cafe_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_bento_block', 's_pricelist_cafe', 's_text_image', 's_images_wall', 's_hours_and_place', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
