# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Brisa Theme',
    'description': 'Soft sea-glass palette, rounded buttons and airy sections: a banner, features, a timeline of the visit and the opening hours. Suited for spas, yoga studios and wellness centers.',
    'category': 'Theme/Health and Fitness',
    'summary': 'Spa, Wellness, Yoga, Beauty, Massage',
    'sequence': 300,
    'version': '1.0.0',
    'depends': ['website'],
    'data': [
        'data/generate_primary_template.xml',
        'data/ir_asset.xml',
    ],
    'images': [
        'static/description/brisa_description.webp',
        'static/description/brisa_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_banner', 's_features', 's_text_image', 's_timeline', 's_opening_hours_alt', 's_quotes_carousel', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
