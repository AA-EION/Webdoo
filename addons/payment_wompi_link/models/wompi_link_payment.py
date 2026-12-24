# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class WompiLinkPayment(models.Model):
    _name = 'wompi.link.payment'
    _description = "Payment of a Wompi link"
    _order = 'date DESC, id DESC'
    _rec_name = 'wompi_ref'

    link_id = fields.Many2one('wompi.payment.link', string="Link", required=True, ondelete='cascade', index=True, readonly=True)
    company_id = fields.Many2one(related='link_id.company_id', store=True)
    currency_id = fields.Many2one(related='link_id.currency_id')
    wompi_ref = fields.Char(string="Wompi Payment", required=True, readonly=True)
    reference = fields.Char(readonly=True)
    state = fields.Selection(readonly=True, required=True, default='pending', selection=[
        ('pending', "Pending"), ('paid', "Paid"), ('declined', "Declined"), ('voided', "Voided")])
    amount = fields.Monetary(readonly=True)
    method = fields.Char(string="Payment Method", readonly=True)
    date = fields.Datetime(readonly=True, default=fields.Datetime.now)
    customer_name = fields.Char(string="Customer", readonly=True)
    customer_email = fields.Char(string="Email", readonly=True)
    customer_phone = fields.Char(string="Phone", readonly=True)
    customer_document = fields.Char(string="Legal ID", readonly=True)
    answers = fields.Text(readonly=True)
    shipping_address = fields.Text(readonly=True)

    _wompi_ref_unique = models.Constraint('UNIQUE(link_id, wompi_ref)', "This payment is already recorded.")
