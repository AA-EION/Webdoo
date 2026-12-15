# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Viento Theme',
    'description': 'Wind and climate engineering style: a flow field of moving air behind the intro, open sky blues with a signal orange, geometric headings and engineering photographs.',
    'category': 'Theme/Energy',
    'summary': 'Energy, Wind, Climate, Engineering, Infrastructure',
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
        'static/description/viento_description.webp',
        'static/description/viento_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_kickoff', 's_numbers_framed', 's_image_features', 's_projects_grid', 's_tabs_images', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
