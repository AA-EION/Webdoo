# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import pprint

from werkzeug.exceptions import Forbidden

from odoo import http
from odoo.http import request

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.logging import get_payment_logger

_logger = get_payment_logger(__name__)


class WompiController(http.Controller):
    _return_url = '/payment/wompi/return'
    _webhook_url = '/payment/wompi/webhook'

    @http.route(_return_url, type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def wompi_return_from_checkout(self, id=None, **_kw):  # noqa: A002
        """Vuelta desde el checkout de Wompi (``?id=<transacción>``).

        La redirección no prueba nada: el estado se consulta en el API de Wompi
        y se registra solo si la referencia coincide con una transacción nuestra.
        """
        if id and len(id) < 100:
            Transaction = request.env['payment.transaction'].sudo()
            for provider in request.env['payment.provider'].sudo().search([('code', '=', 'wompi')]):
                data = provider._wompi_fetch_transaction(id)
                if data:
                    tx = Transaction._search_by_reference('wompi', data)
                    if tx and tx.provider_id == provider:
                        tx._record(data)
                    break
        return request.redirect('/payment/status')

    @http.route(_webhook_url, type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def wompi_webhook(self):
        """Eventos ``transaction.updated``: se acepta solo si el checksum es válido."""
        try:
            event = json.loads(request.httprequest.get_data(as_text=True) or '{}')
        except ValueError:
            return request.make_json_response({}, status=400)
        _logger.info("notification received from Wompi with data:\n%s", pprint.pformat(event))
        if event.get('event') != 'transaction.updated':
            return request.make_json_response({})  # otros eventos se ignoran (200, sin reintentos)
        data = (event.get('data') or {}).get('transaction') or {}
        tx = request.env['payment.transaction'].sudo()._search_by_reference('wompi', data)
        if tx:
            received = (event.get('signature') or {}).get('checksum') \
                or request.httprequest.headers.get('X-Event-Checksum')
            try:
                payment_utils.verify_signature(received, tx.provider_id._wompi_event_checksum(event))
            except Forbidden:
                _logger.warning("Wompi event with an invalid checksum for %s", tx.reference)
                raise
            tx._record(data)
        return request.make_json_response({})
