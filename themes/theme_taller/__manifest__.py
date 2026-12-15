# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Taller Theme',
    'description': 'Workwear blue, wood and sawdust grey with slab headings: a cover, the craft in steps, a picture wall, products and reviews. Suited for workshops, carpenters, craftsmen and repair shops.',
    'category': 'Theme/Services',
    'summary': 'Crafts, Workshop, Carpentry, Repair, Handmade',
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
        'static/description/taller_description.webp',
        'static/description/taller_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_image_text_overlap', 's_process_steps', 's_images_wall', 's_product_list', 's_reviews_wall', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
