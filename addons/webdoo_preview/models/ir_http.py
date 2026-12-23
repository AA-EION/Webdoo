# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models
from odoo.http import request

from .webdoo_preview_link import SESSION_KEY, current_links


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _webdoo_load_preview(cls):
        """Check the links in the session again on each request: they can expire or be cancelled."""
        ids = request.session.get(SESSION_KEY)
        if not ids or current_links() is not None:
            return
        Link = request.env['webdoo.preview.link'].sudo()
        links = Link.browse(ids).exists()._usable()
        if links.ids != ids:
            if links:
                request.session[SESSION_KEY] = links.ids
            else:
                # The page cache of webdoo_performance skips any session with extra keys, so it
                # neither keeps nor hides a preview; without them, the visitor is as before.
                request.session.pop(SESSION_KEY)
                request.session.pop('force_website_id', None)
        grants = links._grants()
        request.webdoo_preview_links = links
        request.webdoo_preview_grants = grants
        request.env.transaction.invalidate_access_cache()

    @classmethod
    def _pre_dispatch(cls, rule, args):
        cls._webdoo_load_preview()
        super()._pre_dispatch(rule, args)

    @classmethod
    def _serve_fallback(cls):
        cls._webdoo_load_preview()
        return super()._serve_fallback()

    @classmethod
    def _post_dispatch(cls, response):
        super()._post_dispatch(response)
        if current_links():
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
