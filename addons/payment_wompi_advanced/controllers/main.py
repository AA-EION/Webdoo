# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import logging
from datetime import timedelta

from werkzeug.exceptions import Forbidden, NotFound

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.controllers.payment_status import PaymentStatus
from odoo.addons.payment_wompi.controllers.main import WompiController
from odoo.addons.payment_wompi_advanced import const
from odoo.addons.payment_wompi_advanced.errors import WompiError

_logger = logging.getLogger(__name__)

DOCUMENT_TYPES = ('CC', 'CE', 'NIT', 'PP', 'TI')


class WompiAdvancedController(WompiController):

    @http.route()
    def wompi_webhook(self):
        """Every notice is checked against the events secrets before anything is done with it."""
        try:
            event = json.loads(request.httprequest.get_data(as_text=True) or '')
        except ValueError:
            event = None
        if not isinstance(event, dict):
            return request.make_json_response({}, status=400)
        name = str(event.get('event') or '')[:100]
        provider = request.env['payment.provider']._wompi_provider_of_event(event)
        if not provider:
            _logger.warning("Wompi: refused a notice %r with a wrong signature", name)
            raise Forbidden
        _logger.info("Wompi: notice %s for provider %s", name, provider.id)
        if isinstance(event.get('data'), dict):
            provider._wompi_handle_event(name, event['data'])
        return request.make_json_response({})

    # === SAVING A PAYMENT METHOD === #

    def _wompi_get_saving(self, tx_id, access_token):
        tx = request.env['payment.transaction'].sudo().browse(tx_id).exists()
        if not tx or tx.provider_code != 'wompi' or not payment_utils.check_access_token(
            access_token, 'wompi_save', tx.id, tx.reference,
        ):
            raise NotFound
        return tx

    @http.route('/payment/wompi/save/<int:tx_id>/<string:access_token>', type='http', auth='public',
                methods=['GET'], website=True, sitemap=False)
    def wompi_save(self, tx_id, access_token, problem=None, **_kw):
        tx = self._wompi_get_saving(tx_id, access_token)
        if tx.state != 'draft' and not (tx.state == 'pending' and tx.wompi_preauth_ref):
            PaymentStatus.monitor_transaction(tx)
            return request.redirect('/payment/status')
        step = tx.wompi_next_step or {}
        values = {
            'tx': tx, 'access_token': access_token, 'url': tx._wompi_save_url(), 'problem': problem,
            'code': tx.payment_method_id.code, 'widget_url': const.WIDGET_URL,
            'public_key': tx.provider_id.wompi_public_key, 'step': 'form', 'contracts': {},
        }
        if tx.wompi_token or tx.wompi_preauth_ref:
            values.update(step='code' if step.get('type') == 'code' else 'wait', wrong=step.get('wrong'),
                          bank_url=step.get('url') if step.get('type') == 'redirect' else None)
        else:
            try:
                values['contracts'] = tx.provider_id._wompi_contracts()
            except WompiError:
                values['step'] = 'unavailable'
        response = request.render('payment_wompi_advanced.save_method', values)
        # The address opens this payment: it is not kept in caches nor told to other sites.
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'same-origin'
        return response

    @http.route('/payment/wompi/save/<int:tx_id>/<string:access_token>', type='http', auth='public',
                methods=['POST'], website=True, sitemap=False)
    def wompi_save_submit(self, tx_id, access_token, **post):
        tx = self._wompi_get_saving(tx_id, access_token)
        url = tx._wompi_save_url()
        # As the card widget submits the form by itself, the check box is not enough on the browser's side.
        if not post.get('accept_terms') or not post.get('accept_personal_data'):
            return request.redirect(f'{url}?problem=contracts')
        contracts = {
            'terms': {'token': post.get('terms_token')}, 'personal_data': {'token': post.get('personal_data_token')}}
        if not all(contract['token'] for contract in contracts.values()):
            return request.redirect(f'{url}?problem=contracts')
        # Wompi does not document the name of the field that its widget adds. Its value has a fixed form.
        prefix = f"tok_{'prod' if tx.provider_id.is_live else 'test'}_"
        token = next((v for v in post.values() if isinstance(v, str) and v.startswith(prefix)), None)
        document_type = post.get('document_type') if post.get('document_type') in DOCUMENT_TYPES else None
        try:
            tx._wompi_start_saving(
                contracts, token=token, phone=post.get('phone'), document_type=document_type,
                document=post.get('document'))
        except WompiError as error:
            _logger.info("Wompi: transaction %s could not start saving: %s", tx.reference, error)
            return request.redirect(f'{url}?problem=wompi')
        except UserError:
            return request.redirect(f'{url}?problem=details')
        step = tx.wompi_next_step or {}
        if step.get('type') == 'redirect' and tx.state == 'draft':
            return request.redirect(step['url'], local=False)
        return request.redirect(url)

    @http.route('/payment/wompi/save/<int:tx_id>/<string:access_token>/code', type='http', auth='public',
                methods=['POST'], website=True, sitemap=False)
    def wompi_save_code(self, tx_id, access_token, code=None, again=None, **_kw):
        tx = self._wompi_get_saving(tx_id, access_token)
        problem = ''
        try:
            if again:
                tx._wompi_send_code()
            else:
                tx._wompi_validate_code((code or '').strip())
        except WompiError:
            problem = '?problem=wompi'
        except UserError:
            problem = '?problem=details'
        return request.redirect(tx._wompi_save_url() + problem)

    @http.route('/payment/wompi/save/status', type='jsonrpc', auth='public')
    def wompi_save_status(self, tx_id, access_token):
        """The state of a method that is being saved, for the page that waits."""
        tx = self._wompi_get_saving(int(tx_id), access_token)
        last = tx.wompi_last_check
        if not last or last < fields.Datetime.now() - timedelta(seconds=2):
            tx._wompi_advance()
        step = tx.wompi_next_step or {}
        waiting = tx.state == 'draft' or (tx.state == 'pending' and bool(tx.wompi_preauth_ref))
        answer = {'waiting': waiting}
        if waiting and step.get('type') == 'three_ds':
            answer.update(html=step['html'], visible=step['step'] == 'CHALLENGE')
        return answer
