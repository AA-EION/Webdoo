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
    ],
    'images': [
        'static/description/clinica_description.webp',
        'static/description/clinica_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_banner', 's_three_columns', 's_company_team', 's_numbers', 's_faq_collapse', 's_opening_hours_alt'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
