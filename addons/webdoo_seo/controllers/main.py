# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hmac

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request


class WebdooSeo(http.Controller):

    @http.route('/indexnow-<string:key>.txt', type='http', auth='public', website=True, multilang=False,
                sitemap=False, readonly=True)
    def indexnow_key(self, key):
        """The key file that proves to IndexNow engines that this site sent the notice."""
        website = request.env.website.sudo()
        expected = website.webdoo_seo_indexnow_key or ''
        if not (website.webdoo_seo_indexnow and expected and hmac.compare_digest(key, expected)):
            raise NotFound()
        return request.make_response(expected, headers=[('Content-Type', 'text/plain; charset=utf-8')])

    @http.route('/webdoo_seo/insights', type='jsonrpc', auth='user', website=True, readonly=True)
    def insights(self, res_model, res_id, keyphrase=None):
        """The analysis shown in the editor's Optimize SEO dialog."""
        if res_model not in request.env or 'website_meta_title' not in request.env[res_model]._fields:
            raise NotFound()
        record = request.env[res_model].browse(int(res_id)).exists()
        if not record:
            raise NotFound()
        record.check_access('read')
        return request.env['webdoo.seo.analysis']._analyze(record, keyphrase=keyphrase)
