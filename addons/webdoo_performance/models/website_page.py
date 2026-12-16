# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import re
import time

from odoo import api, models
from odoo.http import Response
from odoo.http.session import get_default_session

# Session keys that do not change what a visitor sees. Anything else (a cart,
# a portal counter, a form in progress...) means the page is rendered for them.
SAFE_SESSION_KEYS = frozenset(get_default_session()) | {'_trace', '_trace_disable', 'geoip'}
CSRF_MARK = '__webdoo_csrf_%s__'
MAX_BODY = 1024 * 1024
SKIPPED_HEADERS = {'set-cookie', 'content-length'}


class WebsitePage(models.Model):
    _inherit = 'website.page'

    @api.model
    @api.ormcache('key', cache='templates.cached_values')
    def _webdoo_cache_bucket(self, key):
        """A holder for one rendered page. It lives in the template cache, so it
        is dropped, in every worker, whenever a view, a page, a menu, an asset
        or a setting changes."""
        return {}

    def _webdoo_cache_key(self, req):
        if req.httprequest.method not in ('GET', 'HEAD') or req.httprequest.query_string:
            return None
        if not req.env.user._is_public() or req.session.debug or set(req.session) - SAFE_SESSION_KEYS:
            return None
        if self.group_ids or req.env.context.get('edit_translations'):
            return None
        # Publishing is stored on the page, not on its view, so unpublishing
        # does not clear the template cache: check it on every request (the
        # page record is read fresh) and let Odoo answer 404 for hidden pages.
        if not self.is_visible:
            return None
        website = self.env.website
        cookies_bar = req.cookies.get('website_cookies_bar', '') if website.cookies_bar else ''
        # The layout prints the visitor's GeoIP country (and blocks can be
        # shown per country), so the country is part of what they see.
        country = req.geoip.country_code or ''
        # The session info printed in the page carries the hash of the
        # frontend translations once they are cached (empty before), so the
        # browser can skip fetching them: a page cached before must not hide
        # it. Reading the hash only looks the ormcache up.
        translations = req.env['ir.http']._get_cached_frontend_translations_hash(req.lang.code)
        return (website.id, req.lang.code, req.httprequest.path, req.httprequest.url_root, cookies_bar, country,
                translations)

    def _get_response(self, request):
        minutes = self.env['ir.config_parameter'].sudo().get_int('webdoo_performance.cache_minutes', 5)
        key = minutes > 0 and self._webdoo_cache_key(request)
        if not key:
            return super()._get_response(request)
        bucket = self._webdoo_cache_bucket(key)
        entry = bucket.get('page')
        if entry and entry['until'] > time.time():
            return self._webdoo_cached_response(request, entry, 'hit')

        # Render with stand-ins for the session-bound CSRF tokens, so that the
        # same HTML can be served to every visitor with their own token.
        request.csrf_token = lambda time_limit=None: CSRF_MARK % (time_limit or '')
        try:
            response = super()._get_response(request)
            if response is None:
                return None
            response.flatten()
        finally:
            del request.csrf_token
        body = response.get_data(as_text=True)
        if response.status_code == 200 and len(body) <= MAX_BODY:
            bucket['page'] = entry = {
                'until': time.time() + minutes * 60,
                'body': body,
                'status': response.status_code,
                'headers': [(k, v) for k, v in response.headers.items() if k.lower() not in SKIPPED_HEADERS],
            }
            return self._webdoo_cached_response(request, entry, 'miss', response)
        response.set_data(self._webdoo_fill_tokens(request, body))
        return response

    def _webdoo_fill_tokens(self, request, body):
        if '__webdoo_csrf_' not in body:
            return body
        body = body.replace(CSRF_MARK % '', request.csrf_token())
        if '__webdoo_csrf_' in body:  # tokens with a time limit
            body = re.sub(r'__webdoo_csrf_(\d+)__', lambda m: request.csrf_token(int(m.group(1))), body)
        return body

    def _webdoo_cached_response(self, request, entry, state, response=None):
        body = self._webdoo_fill_tokens(request, entry['body'])
        if response is None:
            response = Response(body, status=entry['status'], headers=entry['headers'])
        else:
            response.set_data(body)
        response.headers['X-Webdoo-Cache'] = state
        return response
