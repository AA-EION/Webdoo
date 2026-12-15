# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Rosal Theme',
    'description': 'Florist style with a climbing rose that grows beside the intro each time the page opens, an old-style serif, garden greens and rose reds, and photographs of the workshop.',
    'category': 'Theme/Florist',
    'summary': 'Florist, Roses, Garden, Wedding flowers, Nursery',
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
        'static/description/rosal_description.webp',
        'static/description/rosal_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_split_intro', 's_showcase', 's_text_image', 's_quotes_carousel_minimal', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
