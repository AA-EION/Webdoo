# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import threading

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request

from odoo.addons.website.controllers.main import Website

_FULL_CACHE = {}
_FULL_CACHE_LOCK = threading.Lock()
TEXT = [('Content-Type', 'text/plain; charset=utf-8'), ('Cache-Control', 'public, max-age=3600')]


class WebsiteAeo(Website):

    @http.route()
    def llms_txt(self):
        """llms.txt: the one written in Settings, or the automatic one."""
        content = request.env.website._webdoo_aeo_llms_txt()
        if not content or not content.strip():
            raise request.not_found()
        return request.make_response(content, headers=TEXT)

    @http.route('/llms-full.txt', type='http', auth='public', website=True, multilang=False, sitemap=False)
    def llms_full_txt(self):
        """The whole text of the published pages, in Markdown, for AI assistants."""
        website = request.env.website
        if not website.webdoo_aeo_llms_auto:
            raise NotFound()
        pages = website._webdoo_aeo_pages()
        # pages change rarely; rendering all of them on every visit would be wasteful
        stamp = hashlib.sha1(repr((request.env.cr.dbname, website.id, request.lang.code,
                                   sorted((p.id, str(p.view_write_date or p.write_date)) for p in pages)))
                             .encode()).hexdigest()
        with _FULL_CACHE_LOCK:
            content = _FULL_CACHE.get(stamp)
        if content is None:
            IrHttp = request.env['ir.http']
            content = website._webdoo_aeo_llms_full_txt(IrHttp._webdoo_aeo_render_page)
            with _FULL_CACHE_LOCK:
                if len(_FULL_CACHE) > 16:
                    _FULL_CACHE.clear()
                _FULL_CACHE[stamp] = content
        return request.make_response(content, headers=TEXT)
