# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Cifra Theme',
    'description': 'Amber-on-black terminal style for security and infrastructure firms: a code-rain intro whose title decodes on load, monospace headings and server-room photographs.',
    'category': 'Theme/Technology',
    'summary': 'Security, Software, Consulting, Infrastructure, DevOps',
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
        'static/description/cifra_description.webp',
        'static/description/cifra_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_banner_contained', 's_numbers_grid', 's_features_grid', 's_timeline_list', 's_faq_collapse', 's_cta_card'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
