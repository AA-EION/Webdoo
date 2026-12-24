# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import http
from odoo.http import request


class WebdooAnalytics(http.Controller):

    @http.route('/webdoo/analytics/hit', type='http', auth='public', methods=['POST'], csrf=False,
                website=True, sitemap=False, multilang=False)
    def hit(self, p='/', r='', w='0', s='', m='', c='', **kw):
        user = request.env.user
        # el equipo del sitio no cuenta (editan, revisan); los prefetch tampoco
        purpose = request.httprequest.headers.get('Sec-Purpose') or request.httprequest.headers.get('Purpose') or ''
        if (not user._is_public() and user._is_internal()) or 'prefetch' in purpose \
                or request.session.get('webdoo_preview'):    # a viewing link of webdoo_preview is not a visit
            return request.make_response('', status=204)
        request.env['webdoo.analytics.hit']._record(
            request.env.website, p, r, w, request.httprequest.remote_addr,
            request.httprequest.headers.get('User-Agent', ''), s, m, c)
        return request.make_response('', status=204)
