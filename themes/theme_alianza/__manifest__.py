# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Alianza Theme',
    'description': 'Blush, sage and champagne with Didone headings: an image title, the story, the program as a timeline, a gallery and the RSVP. Suited for weddings, event planners and venues.',
    'category': 'Theme/Events',
    'summary': 'Wedding, Events, Planner, Party, Celebration',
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
        'static/description/alianza_description.webp',
        'static/description/alianza_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_carousel_intro', 's_text_block_split', 's_timeline', 's_duo_images', 's_quotes_carousel_minimal', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
