# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Lienzo Theme',
    'description': 'Dark canvas that lets pictures speak: a big carousel, an image wall, a short story and the services. Suited for photographers, filmmakers and video studios.',
    'category': 'Theme/Personal',
    'summary': 'Photography, Film, Video, Portfolio, Wedding',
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
        'static/description/lienzo_description.webp',
        'static/description/lienzo_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_quadrant', 's_images_wall', 's_tabs_images', 's_text_block', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
