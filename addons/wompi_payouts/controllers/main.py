# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import logging

from werkzeug.exceptions import Forbidden

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class WompiPayoutsController(http.Controller):

    @http.route('/wompi/payouts/webhook', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def wompi_payouts_webhook(self):
        """A notice only says that something changed: what changed is asked to Wompi."""
        try:
            event = json.loads(request.httprequest.get_data(as_text=True) or '')
        except ValueError:
            event = None
        if not isinstance(event, dict):
            return request.make_json_response({}, status=400)
        connection = request.env['wompi.payout.connection']._connection_of_event(event)
        if not connection:
            _logger.warning("Wompi payouts: refused a notice with a wrong signature")
            raise Forbidden
        data = event['data']
        payout, transaction = data.get('payout'), data.get('transaction')
        ref = payout.get('id') if isinstance(payout, dict) else (
            transaction.get('payoutId') if isinstance(transaction, dict) else None)
        if ref:
            request.env['wompi.payout'].sudo().search([
                ('wompi_ref', '=', str(ref)), ('connection_id', '=', connection.id)], limit=1)._check_from_notice()
        return request.make_json_response({})
