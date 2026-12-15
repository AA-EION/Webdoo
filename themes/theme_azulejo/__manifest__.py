# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Azulejo Theme',
    'description': 'Ceramic-tile and interior studio style: Truchet tiles turning slowly behind a cover card, cobalt and white with a glaze yellow, transitional headings and interior photographs.',
    'category': 'Theme/Interior',
    'summary': 'Tiles, Ceramics, Interior design, Architecture, Furniture',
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
        'static/description/azulejo_description.webp',
        'static/description/azulejo_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_text_cover', 's_showcase', 's_images_wall', 's_media_list', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
