# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html_sanitize


class WebdooAiTask(models.Model):
    """Trabajo de IA en cola para el agente conectado por MCP.

    Cuando el motor de IA es "Mi agente de IA (MCP)", Webdoo no llama a ningún
    proveedor: deja aquí lo que necesita (redactar, traducir, optimizar) y el
    agente lo toma con ``ai_list_tasks`` y lo entrega con ``ai_complete_task``.
    """
    _name = 'webdoo.ai.task'
    _description = "AI task for the connected agent"
    _order = 'state desc, id'

    name = fields.Char(required=True)
    kind = fields.Selection([
        ('text', "Write text"),
        ('translate', "Translate"),
        ('optimize', "Optimize the site"),
        ('seo', "SEO"),
        ('images', "Image descriptions"),
    ], default='text', required=True)
    prompt = fields.Text(required=True)
    system = fields.Text("Instructions")
    state = fields.Selection([('pending', "Pending"), ('done', "Done"), ('cancelled', "Cancelled")],
                             default='pending', required=True, index=True)
    result = fields.Text()
    user_id = fields.Many2one('res.users', default=lambda self: self.env.user, readonly=True)
    res_model = fields.Char("Applies to model")
    res_id = fields.Integer("Applies to record")
    field_name = fields.Char("Applies to field")
    lang = fields.Char()
    done_date = fields.Datetime(readonly=True)

    def _as_dict(self, full=False):
        self.ensure_one()
        data = {'id': self.id, 'name': self.name, 'kind': self.kind, 'state': self.state,
                'created': fields.Datetime.to_string(self.create_date)}
        if full or self.state == 'pending':
            data.update({'prompt': self.prompt, 'instructions': self.system or '',
                         'lang': self.lang or '',
                         'applies_to': {'model': self.res_model, 'id': self.res_id, 'field': self.field_name}
                         if self.res_model else None})
        if self.result:
            data['result'] = self.result
        return data

    def action_complete(self, result):
        """Entrega el resultado; si la tarea apunta a un campo, lo escribe."""
        self.ensure_one()
        if self.state != 'pending':
            raise UserError(_("Task #%s is not pending.", self.id))
        if self.res_model and self.res_id and self.field_name:
            record = self.env[self.res_model].browse(self.res_id).exists()
            if not record:
                raise UserError(_("The record of task #%s no longer exists.", self.id))
            field = record._fields.get(self.field_name)
            if not field:
                raise UserError(_("Unknown field %s.", self.field_name))
            value = html_sanitize(result) if field.type == 'html' else result
            record.with_context(lang=self.lang or self.env.context.get('lang')).write({self.field_name: value})
        self.sudo().write({'state': 'done', 'result': result, 'done_date': fields.Datetime.now()})
        return True

    def action_cancel(self):
        self.filtered(lambda t: t.state == 'pending').write({'state': 'cancelled'})

    @api.autovacuum
    def _gc_done_tasks(self):
        limit = fields.Datetime.subtract(fields.Datetime.now(), days=60)
        self.sudo().search([('state', '!=', 'pending'), ('write_date', '<', limit)]).unlink()
