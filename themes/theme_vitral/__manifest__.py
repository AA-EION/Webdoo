# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Vitral Theme',
    'description': 'Deep crimson and gold with classical humanist type: a parallax, the program, key images, a timeline of history and opening hours. Suited for museums, theaters, churches and cultural centers.',
    'category': 'Theme/Community',
    'summary': 'Museum, Culture, Theater, Church, Heritage',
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
        'static/description/vitral_description.webp',
        'static/description/vitral_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_motto', 's_key_images', 's_timeline_images', 's_hours_and_place', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
