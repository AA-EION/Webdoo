# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging

import requests

from odoo.http import request, route

from odoo.addons.html_editor.controllers.main import HTML_Editor

_logger = logging.getLogger(__name__)

# Odoo's tests replace this method with a mock so that no outside service is
# called; when they do, the mock answers instead of the free APIs.
_ODOO_LIBRARY_SEARCH = HTML_Editor.media_library_search


class WebdooMediaEditor(HTML_Editor):
    """The image dialog's library search and save, on free open APIs instead
    of Odoo's media library (see ``webdoo.media``). Same routes and answers,
    so Odoo's image dialog works unchanged."""

    @route(['/html_editor/media_library_search'], type='jsonrpc', auth="user", website=True)
    def media_library_search(self, **params):
        if HTML_Editor.media_library_search is not _ODOO_LIBRARY_SEARCH:
            return super().media_library_search(**params)
        try:
            return request.env['webdoo.media'].search_media(
                params.get('query'), kind=params.get('kind') or 'photos', offset=params.get('offset') or 0)
        except (requests.RequestException, ValueError, KeyError) as e:
            # Same answer as Odoo's library when its service is down: the dialog
            # shows no results instead of an error.
            _logger.info("Free photos and icons unavailable: %s", e)
            return {'error': 'unavailable'}

    @route(['/web_editor/save_library_media', '/html_editor/save_library_media'], type='jsonrpc', auth='user', methods=['POST'])
    def save_library_media(self, media):
        return request.env['webdoo.media'].save_media(media)

    @route('/media-credits', type='http', auth='public', website=True, sitemap=False)
    def media_credits(self, **kwargs):
        attachments = request.env['ir.attachment'].sudo().search([
            ('webdoo_media_provider', '!=', False), ('public', '=', True),
        ], order='id desc', limit=1000)
        return request.render('webdoo_media.media_credits', {'attachments': attachments})
