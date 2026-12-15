# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Sendero Theme',
    'description': 'Fountain-pen blue and stamp red with an old-style serif for reading, over 3D map contour lines: an image title, featured stories, a long text block, quotes and the newsletter. Suited for travel blogs, writers and small magazines.',
    'category': 'Theme/Blog',
    'summary': 'Travel blog, Magazine, Writer, Journal, Stories',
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
        'static/description/sendero_description.webp',
        'static/description/sendero_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_image_title', 's_media_list', 's_text_block', 's_picture', 's_quotes_carousel_minimal', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
