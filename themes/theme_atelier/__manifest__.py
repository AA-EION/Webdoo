# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Atelier Theme',
    'description': 'Editorial layout with a big cover, a wall of images and a quiet palette of ivory and ink; tall Didone headings over a clean sans body. Suited for fashion brands, design studios and boutiques.',
    'category': 'Theme/Fashion',
    'summary': 'Fashion, Design, Studio, Boutique, Luxury',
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
        'static/description/atelier_description.webp',
        'static/description/atelier_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_image_punchy', 's_duo_images', 's_text_block_split', 's_images_mosaic', 's_awards_list', 's_quotes_carousel_minimal', 's_cta_card'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
