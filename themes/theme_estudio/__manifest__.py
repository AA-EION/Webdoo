# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Estudio Theme',
    'description': 'Black, white and a loud yellow; heavy geometric headings and big type: a kickoff intro, services, work, clients and a bold call to action. Suited for agencies and creative studios.',
    'category': 'Theme/Services',
    'summary': 'Agency, Marketing, Branding, Digital, Creative studio',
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
        'static/description/estudio_description.webp',
        'static/description/estudio_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_features_wall', 's_services_grid', 's_big_number', 's_images_mosaic', 's_references_tiles', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
