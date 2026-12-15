# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Bloques Theme',
    'description': 'Landing-page style of the open-source page builders: big hero, feature grid, a picture, numbers, testimonials and a sign-up block, with a soft 3D shape behind the intro. Suited for product launches and campaigns.',
    'category': 'Theme/Personal',
    'summary': 'Landing page, Product, Launch, Waitlist, Simple',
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
        'static/description/bloques_description.webp',
        'static/description/bloques_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_hero_about', 's_bento_grid', 's_cta_mockups', 's_numbers', 's_quotes_carousel', 's_cta_box'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
