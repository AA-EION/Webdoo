# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Marea Theme',
    'description': 'Ocean blue and sand, geometric type and rounded corners: a cover, rooms as cards, key images, reviews and booking. Suited for hotels, surf schools and holiday rentals.',
    'category': 'Theme/Travel',
    'summary': 'Hotel, Beach, Surf, Resort, Holiday rental',
    'sequence': 300,
    'version': '1.0.0',
    'depends': ['website'],
    'data': [
        'data/generate_primary_template.xml',
        'data/ir_asset.xml',
    ],
    'images': [
        'static/description/marea_description.webp',
        'static/description/marea_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_cover', 's_cards_soft', 's_key_images', 's_text_image', 's_reviews_wall', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
