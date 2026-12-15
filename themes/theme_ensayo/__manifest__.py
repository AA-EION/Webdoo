# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Ensayo Theme',
    'description': 'Quiet editorial style of the open-source block themes: beige paper, a large serif, narrow reading column, a title, text, quotes and a newsletter. Suited for authors, blogs and publishers.',
    'category': 'Theme/Blog',
    'summary': 'Editorial, Blog, Essay, Publishing, Author',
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
        'static/description/ensayo_description.webp',
        'static/description/ensayo_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_title', 's_text_block_split', 's_picture', 's_manifesto', 's_text_block', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
