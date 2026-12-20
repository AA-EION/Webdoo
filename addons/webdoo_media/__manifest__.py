# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Free Photos and Icons',
    'category': 'Website/Website',
    'summary': "Free photos and icons in the image dialog, with no account or key",
    'description': """
Free photos and icons for the website, with nothing to set up
=============================================================

The image dialog of the editor searches open, free services instead of Odoo's
media library, so it works out of the box with no account and no key:

* **Free photos** from Openverse (openly licensed images from Wikimedia
  Commons, Flickr, museums...; only licenses that allow commercial use and
  changes), or from Wikimedia Commons directly when Openverse is busy. A site
  with a Pexels key (AI engine settings) gets Pexels photos first.
* **Icons** from Iconify (over 200 000 open source icons), drawn in the
  theme's color like the editor's illustrations.

Every picture keeps its author, license and original page inside the file's
own metadata (XMP, EXIF, PNG text, SVG metadata), also in the copies the
editor makes, so the page looks the same and the credit travels with the
image. The page /media-credits lists them too (not linked by default).
""",
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'depends': ['website', 'html_editor', 'web_unsplash'],
    'data': [
        'views/ir_attachment_views.xml',
        'views/templates.xml',
    ],
    'assets': {
        'html_editor.assets_media_dialog': [
            'webdoo_media/static/src/media_dialog/*',
        ],
    },
    'auto_install': ['website'],
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'license': 'LGPL-3',
}
