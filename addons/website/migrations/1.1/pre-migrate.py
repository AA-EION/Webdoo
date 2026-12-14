# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Webdoo: la integración con digest pasó de ``website`` a ``website_digest``.

En una base que ya tenía website y digest, los registros (vista, consejos,
campos kpi_website_*) se reasignan a ``website_digest`` y ese módulo se marca
para instalar. Así la vista vieja no se valida contra campos que website ya
no define, y los datos del usuario (KPIs elegidos, consejos) se conservan.
"""

MOVED = (
    "(model = 'ir.ui.view' AND name = 'digest_digest_view_form')"
    " OR model = 'digest.tip'"
    " OR (model IN ('ir.model.fields', 'ir.model.fields.selection')"
    "     AND name LIKE 'field_digest_digest__kpi_website_%%')"
)


def migrate(cr, version):
    if not version:
        return
    cr.execute("SELECT state FROM ir_module_module WHERE name = 'digest'")
    row = cr.fetchone()
    if not row or row[0] not in ('installed', 'to upgrade'):
        return
    cr.execute(f"""
        UPDATE ir_model_data SET module = 'website_digest'
         WHERE module = 'website' AND ({MOVED})
    """)
    cr.execute("SELECT id, state FROM ir_module_module WHERE name = 'website_digest'")
    row = cr.fetchone()
    if row and row[1] in ('uninstalled', 'to remove'):
        cr.execute("UPDATE ir_module_module SET state = 'to install' WHERE id = %s", [row[0]])
