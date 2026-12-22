# Part of Webdoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Webdoo Modules',
    'summary': 'Install and update modules from a zip, GitHub, GitLab, a URL or PyPI',
    'description': """
Module installer of Webdoo.

* Upload a module zip (with Python code), validated without executing it.
* Module sources: GitHub and GitLab releases, any URL serving a
  webdoo-manifest.json, or PyPI (OCA modules are published there). One
  repository may publish several modules.
* Checks for updates of the installed series and of the next one, downloads
  and verifies them (sha256) so an upgrade has everything ready.
* When a module has no compatible release, asks for its zip.

Code is never written by Webdoo itself: packages are applied by the Webdoo
orchestrator (module webdoo_orchestrator), or in development mode directly.
""",
    'category': 'Administration',
    'version': '1.1.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'depends': ['base_setup', 'web'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'wizard/webdoo_module_upload_views.xml',
        'views/webdoo_module_views.xml',
    ],
    'auto_install': ['base_setup'],
    'author': 'Issen Software Group',
    'license': 'LGPL-3',
}
