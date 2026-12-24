# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Webdoo Upgrade',
    'version': '1.1.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Hidden/Tools',
    'summary': 'Restore Webdoo backups and move to new Webdoo series with OpenUpgrade',
    'description': """
* Upload a Webdoo backup and restore it; backups of older series are migrated
  with OpenUpgrade, one series at a time. Only Webdoo backups are accepted.
  A backup of another installation is restored as the real site or as a test
  copy, with payments, emails and connections switched off.
* Prepare the move to the next series: every extra module needs a package for
  that series (downloaded from its source or uploaded as a zip), and its
  database changes must be declared (upgrade/records and migrations/).
* The Webdoo Orchestrator does the work: backup, OpenUpgrade, smoke test and
  automatic rollback.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['webdoo_orchestrator'],
    'data': [
        'security/ir.access.csv',
        'wizard/webdoo_upgrade_views.xml',
    ],
    'auto_install': True,
    'license': 'LGPL-3',
}
