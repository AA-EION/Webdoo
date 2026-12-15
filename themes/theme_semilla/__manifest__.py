# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Semilla Theme',
    'description': "Bright primaries, rounded type and buttons, playful shapes: a banner, features, the timetable, the teachers and the FAQ. Suited for schools, kindergartens and kids' activities.",
    'category': 'Theme/Education',
    'summary': 'School, Kindergarten, Kids, Classes, Daycare',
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
        'static/description/semilla_description.webp',
        'static/description/semilla_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_image_hexagonal', 's_features', 's_cards_soft', 's_company_team_shapes', 's_faq_collapse', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
