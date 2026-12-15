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
    ],
    'images': [
        'static/description/atelier_description.webp',
        'static/description/atelier_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_cover', 's_images_wall', 's_text_image', 's_title', 's_image_text', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
