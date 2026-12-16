# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.http import request, route

from odoo.addons.html_editor.controllers.main import HTML_Editor


class WebdooMediaEditor(HTML_Editor):
    """The image dialog's library search and save, on free open APIs instead
    of Odoo's media library (see ``webdoo.media``). Same routes and answers,
    so Odoo's image dialog works unchanged."""

    @route(['/html_editor/media_library_search'], type='jsonrpc', auth="user", website=True)
    def media_library_search(self, **params):
        return request.env['webdoo.media'].search_media(
            params.get('query'), kind=params.get('kind') or 'photos', offset=params.get('offset') or 0)

    @route(['/web_editor/save_library_media', '/html_editor/save_library_media'], type='jsonrpc', auth='user', methods=['POST'])
    def save_library_media(self, media):
        return request.env['webdoo.media'].save_media(media)

    @route('/media-credits', type='http', auth='public', website=True, sitemap=False)
    def media_credits(self, **kwargs):
        attachments = request.env['ir.attachment'].sudo().search([
            ('webdoo_media_provider', '!=', False), ('public', '=', True),
        ], order='id desc', limit=1000)
        return request.render('webdoo_media.media_credits', {'attachments': attachments})
