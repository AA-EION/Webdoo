# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models

from odoo.addons.payment_wompi_advanced.errors import WompiNoAnswer
from odoo.addons.wompi_payouts.models.wompi_payout_connection import rows


class WompiPayoutReport(models.TransientModel):
    _name = 'wompi.payout.report'
    _description = "Payout reports made by Wompi"

    connection_id = fields.Many2one(
        'wompi.payout.connection', required=True,
        default=lambda self: self.env['wompi.payout.connection'].search([('company_id', '=', self.env.company.id)], limit=1))
    periodicity = fields.Selection([
        ('daily', "Daily"), ('weekly', "Weekly"), ('biweekly', "Every two weeks"), ('monthly', "Monthly")],
        default='monthly', required=True)
    report_type = fields.Selection([('payouts', "Payouts"), ('transactions', "Payments")], default='payouts', required=True)
    line_ids = fields.One2many('wompi.payout.report.line', 'report_id', string="Reports", readonly=True)

    def action_search(self):
        self.ensure_one()
        found = self.connection_id.sudo()._wompi_request(
            'GET', 'v1/reports/payouts', params={'periodicity': self.periodicity, 'reportType': self.report_type})
        self.line_ids.unlink()
        self.line_ids = [fields.Command.create({
            'name': self._report_name(row), 'wompi_ref': str(row['_id'])}) for row in rows(found, 'reports') if row.get('_id')]
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new'}

    @api.model
    def _report_name(self, row):
        dates = [str(value)[:10] for key, value in row.items() if 'date' in key.lower() or key.endswith('At')]
        return str(row.get('name') or row.get('fileName') or ' - '.join(dates) or row['_id'])


class WompiPayoutReportLine(models.TransientModel):
    _name = 'wompi.payout.report.line'
    _description = "Payout report made by Wompi"

    report_id = fields.Many2one('wompi.payout.report', required=True, ondelete='cascade')
    name = fields.Char(readonly=True)
    wompi_ref = fields.Char(readonly=True)

    def _get_url(self):
        self.ensure_one()
        data = self.report_id.connection_id.sudo()._wompi_request('GET', 'v1/reports/presigned_url', params={
            'reportExecutionId': self.wompi_ref, 'reportIntegration': 'payouts'})
        url = data if isinstance(data, str) else next(
            (value for value in (data or {}).values() if isinstance(value, str) and value.startswith('https://')), '')
        if not url.startswith('https://'):
            raise WompiNoAnswer(self.env._("Wompi did not give a valid answer."))
        return url

    def action_download(self):
        return {'type': 'ir.actions.act_url', 'url': self._get_url(), 'target': 'new'}
