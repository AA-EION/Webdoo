# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import _, http
from odoo.http import request

from odoo.addons.webdoo_preview.models.webdoo_preview_link import SESSION_KEY

HEADERS = {'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow', 'Referrer-Policy': 'no-referrer'}


class WebdooPreview(http.Controller):

    @http.route('/webdoo/preview', type='http', auth='public', website=True, sitemap=False, multilang=False,
                methods=['GET'])
    def landing(self, **kw):
        """The token is after the #, which browsers do not send: this page hands it over."""
        response = request.render('webdoo_preview.landing')
        response.headers.update(HEADERS)
        return response

    # No CSRF token: the only thing it does is to show a page to whoever has its link.
    @http.route('/webdoo/preview/open', type='http', auth='public', website=True, sitemap=False, multilang=False,
                methods=['POST'], csrf=False)
    def open(self, token='', **kw):
        link = request.env['webdoo.preview.link']._open(token)
        if not link:
            return request.make_json_response(
                {'error': _("This link has expired or was cancelled. Ask for a new one.")}, headers=HEADERS)
        ids = request.session.get(SESSION_KEY) or []
        request.session[SESSION_KEY] = [*(i for i in ids if i != link.id), link.id]
        website = link.website_id
        if website != request.env.website:       # sites without a domain of their own
            request.session['force_website_id'] = website.id
        return request.make_json_response({'url': link._path(link._record(), website, link.lang)}, headers=HEADERS)
