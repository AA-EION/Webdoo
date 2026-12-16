# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Website Speed',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Website/Website',
    'summary': 'Page cache for visitors',
    'description': """
Makes the public website faster without any external service:

* Page cache: pages seen by visitors who are not signed in are rendered once
  and served from memory. The cache is emptied as soon as a page, a menu, the
  theme or a setting changes, and every entry expires after a few minutes
  (5 by default) so that content coming from records is never stale for long.
  Signed-in users, carts, forms in progress and pages with parameters are
  never cached. Each worker keeps its own cache in memory.

Images are already light without this module: uploads larger than 1920 px are
reduced (setting base.image_autoresize_max_px), the editor saves the images it
shows as resized WebP copies, and every image is loaded lazily.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website'],
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
