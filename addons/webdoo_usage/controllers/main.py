# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json

from odoo import http
from odoo.http import request
from odoo.tools import webdoo_runtime, webdoo_signing


class WebdooUsageController(http.Controller):

    @http.route('/webdoo/usage.json', type='http', auth='none', methods=['GET'], csrf=False, save_session=False)
    def usage(self):
        """Métricas para monitoreo, firmadas con el secreto del orquestador (HMAC)."""
        secret = webdoo_runtime.orchestrator_token()
        headers = request.httprequest.headers
        if not secret or not webdoo_signing.verify(secret, 'GET', '/webdoo/usage.json', b'', headers):
            return request.make_response(json.dumps({'error': 'invalid signature'}), status=401,
                                         headers=[('Content-Type', 'application/json')])
        report = request.env['webdoo.usage'].sudo()._report()
        report['instance'] = webdoo_runtime.instance_name()
        return request.make_json_response(report, headers={'Cache-Control': 'no-store'})
