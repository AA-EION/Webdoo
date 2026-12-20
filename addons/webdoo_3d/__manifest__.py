# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': '3D Backgrounds',
    'category': 'Website/Website',
    'summary': "Animated 3D backgrounds for any block of the website",
    'description': """
3D backgrounds for the website builder
======================================

Adds a "3D background" option to every section of the website builder, and a
"3D Hero" block. Scenes: glass panes, terrain, particles, blob, silk, contour
lines and orbits, all painted with the colors of the theme.

three.js (MIT) is shipped inside the module and is only downloaded by the
pages that use a 3D background; nothing is loaded from another server. The
animation stops while the block is off screen, keeps still for visitors who
ask for reduced motion, and the block keeps its normal background when the
browser has no WebGL. Without this module a block just shows its normal
background, so sites stay portable.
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
            'webdoo_3d/static/src/interactions/*.js',
            'webdoo_3d/static/src/scss/*.scss',
        ],
        'website.website_builder_assets': [
            'webdoo_3d/static/src/builder/*',
        ],
    },
    # tiny without a 3D block (one interaction and a few CSS lines), so the
    # option is in the builder out of the box; uninstall it to remove it
    'auto_install': ['website'],
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'license': 'LGPL-3',
}
