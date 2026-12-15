# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    webdoo_forms_notify_email = fields.Char(
        "Send form submissions to", config_parameter='webdoo_forms.notify_email',
        help="Email address that receives each form submission. Empty: the company email.")
    webdoo_forms_webhook_url = fields.Char("Form webhook URL", config_parameter='webdoo_forms.webhook_url')
    webdoo_forms_webhook_secret = fields.Char(
        "Webhook secret", config_parameter='webdoo_forms.webhook_secret', groups='base.group_system',
        help="Each request carries X-Webdoo-Signature: sha256=HMAC of the body with this secret.")
