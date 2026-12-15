# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Galería Theme',
    'description': 'Black, white and one bold accent; neo-grotesque type, square shapes and big images: a split intro, a masonry of works, a quote and contact. Suited for artists, illustrators and galleries.',
    'category': 'Theme/Personal',
    'summary': 'Artist, Portfolio, Gallery, Illustration, Creative',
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
        'static/description/galeria_description.webp',
        'static/description/galeria_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_images_constellation', 's_image_frame', 's_masonry_block', 's_title_split', 's_quotes_carousel_minimal', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
