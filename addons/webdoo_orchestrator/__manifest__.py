# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Webdoo Orchestrator connector',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Hidden/Tools',
    'summary': 'Applies module updates and upgrades through the Webdoo Orchestrator',
    'description': """
On Docker and direct (systemd) installs, Webdoo never changes its own code.
This module hands staged packages to the Webdoo Orchestrator of the instance,
follows the jobs (backup, update, smoke test, automatic rollback) and lets
administrators make backups and roll back.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['webdoo_modules', 'website'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'wizard/webdoo_orchestrator_status_views.xml',
        'views/webdoo_orchestrator_job_views.xml',
        'views/webdoo_backup_views.xml',
    ],
    'auto_install': True,
    'license': 'LGPL-3',
}
