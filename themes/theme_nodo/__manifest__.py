# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Nodo Theme',
    'description': 'Cobalt and teal on blue ink, with a slow fan of 3D glass panes beside the intro: a split intro, a bento grid of features, numbers, pricing comparison and the FAQ. Suited for startups, apps and software companies.',
    'category': 'Theme/Technology',
    'summary': 'Startup, Software, App, SaaS, Technology',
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
        'static/description/nodo_description.webp',
        'static/description/nodo_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_closer_look', 's_numbers', 's_comparisons', 's_references_tiles', 's_faq_collapse', 's_cta_mockups'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
