# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Pulso Theme',
    'description': 'Olympic plate red, blue and yellow on chalk white, condensed industrial headings and hard edges: a cover, the classes, numbers, pricing and the coaches. Suited for gyms, sport clubs and personal trainers.',
    'category': 'Theme/Health and Fitness',
    'summary': 'Gym, Fitness, CrossFit, Sports club, Coach',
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
        'static/description/pulso_description.webp',
        'static/description/pulso_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_striped_center_top', 's_numbers_showcase', 's_services_grid', 's_company_team', 's_comparisons', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
