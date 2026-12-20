# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models
from odoo.http import request


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _serve_fallback(cls):
        response = super()._serve_fallback()
        if not response and request.httprequest.method == 'GET':
            website = request.env.website
            if website:
                request.env['webdoo.seo.not_found']._record(
                    website.id, request.httprequest.path, request.httprequest.headers.get('Referer', ''))
        return response
