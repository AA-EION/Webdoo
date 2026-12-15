# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Fogón Theme',
    'description': 'Tile green, saffron and charcoal with sign-painter slab headings: a full cover, the menu, a picture wall, reviews and a booking call to action. Suited for restaurants, grills and caterers.',
    'category': 'Theme/Food',
    'summary': 'Restaurant, Grill, Bistro, Tapas, Catering',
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
        'static/description/fogon_description.webp',
        'static/description/fogon_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_text_cover', 's_product_list', 's_image_frame', 's_masonry_block', 's_reviews_wall', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
