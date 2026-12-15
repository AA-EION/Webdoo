# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Quieto Theme',
    'description': 'Minimal single-color style of the open-source site builders: one accent, lots of white, fine 3D orbits, system fonts, a title, a text block, three columns and contact. Suited for personal sites and one-pagers.',
    'category': 'Theme/Personal',
    'summary': 'Minimal, Personal, Resume, One page, Simple',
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
        'static/description/quieto_description.webp',
        'static/description/quieto_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_unveil', 's_text_block', 's_three_columns', 's_hr', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
