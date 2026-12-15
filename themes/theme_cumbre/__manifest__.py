# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Cumbre Theme',
    'description': 'Forest green and granite, sturdy slab headings and big photo sections: a parallax, key images, the itinerary as a timeline and the reviews. Suited for tour operators, guides and outdoor gear shops.',
    'category': 'Theme/Travel',
    'summary': 'Outdoor, Adventure, Hiking, Tourism, Mountain',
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
        'static/description/cumbre_description.webp',
        'static/description/cumbre_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_adventure', 's_key_images', 's_wavy_grid', 's_timeline', 's_reviews_wall', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
