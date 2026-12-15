# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Brisa Theme',
    'description': 'Soft sea-glass palette, slow 3D silk behind the intro, rounded buttons and airy sections: a banner, features, a timeline of the visit and the opening hours. Suited for spas, yoga studios and wellness centers.',
    'category': 'Theme/Health and Fitness',
    'summary': 'Spa, Wellness, Yoga, Beauty, Massage',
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
        'static/description/brisa_description.webp',
        'static/description/brisa_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_banner_connected', 's_key_benefits', 's_image_text_box', 's_hours_and_place', 's_quotes_carousel_minimal', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
