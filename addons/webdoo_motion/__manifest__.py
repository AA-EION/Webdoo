# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Motion Effects',
    'category': 'Website/Website',
    'summary': "Generative backgrounds and text and image effects for the website builder",
    'description': """
Motion effects for the website builder
======================================

Generative backgrounds for any block (code rain, a climbing rose, a tribal
flourish, a flow field, Truchet tiles and circuit traces), drawn on a plain
2D canvas with the colors of the theme. Three blocks use them: Motion Hero,
Motion Banner and Motion Split.

New effects in the Animation option of any text, image, column, button or
card: Blur, Wipe, Decode and Typewriter. A new Image effect option: Tilt on
hover and Duotone in the theme colors.

Everything is written for Webdoo from published techniques (see SOURCES.md);
nothing is loaded from another server. The background code is only fetched
by the pages that use it, stops while the block is off screen and stays
still for visitors who ask for reduced motion. Without this module the
blocks keep their normal background and the texts and images show as usual,
so sites stay portable.
""",
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'depends': ['website'],
    'data': [
        'views/snippets.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'webdoo_motion/static/src/interactions/*.js',
            'webdoo_motion/static/src/scss/*.scss',
        ],
        'website.website_builder_assets': [
            'webdoo_motion/static/src/builder/*',
        ],
    },
    # small without a motion block (three interactions and some CSS), so the
    # options are in the builder out of the box; uninstall it to remove them
    'auto_install': ['website'],
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'license': 'LGPL-3',
}
