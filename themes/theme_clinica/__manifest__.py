# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Clínica Theme',
    'description': 'Calm blue and mint, clean neo-grotesque type: a banner with booking, services, the doctors, numbers of trust, the FAQ and opening hours. Suited for clinics, dentists and vets.',
    'category': 'Theme/Health and Fitness',
    'summary': 'Clinic, Doctor, Dentist, Health, Veterinary',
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
        'static/description/clinica_description.webp',
        'static/description/clinica_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_image_text_box', 's_three_columns', 's_numbers_framed', 's_company_team', 's_faq_collapse', 's_hours_and_place'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
