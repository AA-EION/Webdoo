# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Tinta Theme',
    'description': 'Blackwork tattoo-studio style: a tribal flourish drawn in on the intro, bone and ink with an oxblood accent, condensed industrial headings and a mosaic of portraits.',
    'category': 'Theme/Tattoo',
    'summary': 'Tattoo, Studio, Piercing, Illustration, Barber',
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
        'static/description/tinta_description.webp',
        'static/description/tinta_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_hero_minimalist', 's_images_mosaic', 's_process_steps', 's_company_team', 's_faq_collapse', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
