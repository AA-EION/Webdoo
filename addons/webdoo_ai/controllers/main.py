# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging

import requests
import werkzeug

from odoo import SUPERUSER_ID, _, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request, route

from odoo.addons.html_editor.controllers.main import HTML_Editor
from odoo.addons.html_editor.models.ir_attachment import SUPPORTED_IMAGE_MIMETYPES

_logger = logging.getLogger(__name__)

OPENVERSE = 'https://api.openverse.org/v1/images/'
PEXELS = 'https://api.pexels.com/v1/'
PAGE_SIZE = 30
MAX_IMAGE_BYTES = 15 * 1024 * 1024


def _library():
    """Banco de imágenes: Pexels con clave propia, si no Openverse (libre, sin clave)."""
    key = request.env['ir.config_parameter'].sudo().get_str('webdoo_ai.pexels_api_key')
    return ('pexels', key) if key else ('openverse', None)


class WebdooHtmlEditor(HTML_Editor):

    # Texto e IA ------------------------------------------------------------

    @route()
    def generate_text(self, prompt, conversation_history):
        if not request.env.user._is_internal():
            raise AccessError(_("Only internal users can use AI text generation."))
        return request.env['webdoo.ai.engine'].generate(
            prompt, history=conversation_history or [], task_name=_("Text from the editor"))

    @route()
    def google_translate(self, originalText, targetLang):
        if not request.env.user._is_internal():
            raise AccessError(_("Only internal users can translate with AI."))
        if len(originalText or '') > 20000:
            raise UserError(_("The text you are trying to translate is too long. Please select less text and try it again."))
        text = request.env['webdoo.ai.engine'].generate(
            f"Target language: {targetLang}\n\n{originalText}",
            system="Translate the user's text into the target language. Keep any HTML tags, placeholders and "
                   "line breaks exactly as they are. Answer only with the translation.",
            max_tokens=4096, task_kind='translate', task_name=_("Translate to %s", targetLang))
        return {'translated_text': text, 'isError': False}

    # Banco de imágenes -----------------------------------------------------

    @route()
    def media_library_search(self, **params):
        query = (params.get('query') or '').strip()
        offset = int(params.get('offset') or 0)
        if not query:
            return {'results': 0, 'media': []}
        source, key = _library()
        page = offset // PAGE_SIZE + 1
        try:
            if source == 'pexels':
                response = requests.get(PEXELS + 'search', params={'query': query, 'per_page': PAGE_SIZE, 'page': page},
                                        headers={'Authorization': key}, timeout=10)
                response.raise_for_status()
                data = response.json()
                media = [{
                    'id': f"pexels-{p['id']}",
                    'thumbnail_url': p['src'].get('medium') or p['src'].get('small'),
                    'tooltip': p.get('alt') or query,
                    'author': p.get('photographer'),
                    'author_link': p.get('photographer_url'),
                    'query': query,
                } for p in data.get('photos', [])]
                return {'results': data.get('total_results', len(media)), 'media': media}
            response = requests.get(OPENVERSE, params={
                'q': query, 'page_size': PAGE_SIZE, 'page': page,
                'license_type': 'commercial,modification', 'mature': 'false',
            }, timeout=10)
            response.raise_for_status()
            data = response.json()
            media = [{
                'id': f"openverse-{item['id']}",
                'thumbnail_url': item.get('thumbnail') or item.get('url'),
                'tooltip': item.get('title') or query,
                'author': item.get('creator') or item.get('provider'),
                'author_link': item.get('creator_url') or item.get('foreign_landing_url'),
                'query': query,
            } for item in data.get('results', [])]
            return {'results': data.get('result_count', len(media)), 'media': media}
        except (requests.RequestException, ValueError) as e:
            _logger.warning("Image library search failed: %s", e)
            return {'error': str(e)}

    @route()
    def save_library_media(self, media):
        attachments = []
        source, key = _library()
        IrAttachment = request.env['ir.attachment'].with_user(SUPERUSER_ID)
        for media_id, info in media.items():
            provider, _sep, remote_id = media_id.partition('-')
            try:
                if provider == 'pexels' and key:
                    meta = requests.get(f'{PEXELS}photos/{remote_id}', headers={'Authorization': key}, timeout=10)
                    meta.raise_for_status()
                    meta = meta.json()
                    url = meta['src'].get('large2x') or meta['src']['original']
                    credit = f"Photo by {meta.get('photographer')} on Pexels ({meta.get('url')})"
                elif provider == 'openverse':
                    meta = requests.get(f'{OPENVERSE}{remote_id}/', timeout=10)
                    meta.raise_for_status()
                    meta = meta.json()
                    url = meta['url']
                    credit = (f"\"{meta.get('title') or ''}\" by {meta.get('creator') or 'unknown'}, "
                              f"{(meta.get('license') or '').upper()} {meta.get('license_version') or ''} "
                              f"({meta.get('foreign_landing_url') or meta.get('license_url') or ''})").strip()
                else:
                    continue
                image = requests.get(url, timeout=20, stream=True)
                image.raise_for_status()
                raw = image.raw.read(MAX_IMAGE_BYTES + 1, decode_content=True)
            except (requests.RequestException, KeyError, ValueError) as e:
                raise UserError(_("Could not download the image: %s", e)) from e
            if len(raw) > MAX_IMAGE_BYTES:
                raise UserError(_("The image is too large."))
            mimetype = (image.headers.get('content-type') or '').split(';')[0].strip()
            if mimetype not in SUPPORTED_IMAGE_MIMETYPES:
                raise UserError(_("This image format is not supported."))
            name = '_'.join(filter(None, [info.get('query'), url.rsplit('/', 1)[-1].split('?')[0]]))[:200]
            attachment = IrAttachment.create({
                'name': name or 'image', 'mimetype': mimetype, 'public': True, 'raw': raw,
                'res_model': 'ir.ui.view', 'res_id': 0, 'description': credit[:500],
            })
            attachments.append(attachment._get_media_info())
        return attachments


class WebdooAiOAuth(http.Controller):

    def _finish(self, provider, **kw):
        engine = request.env['webdoo.ai.engine']._get()
        if not request.env.user.has_group('base.group_system'):
            raise werkzeug.exceptions.Forbidden()
        error = kw.get('error_description') or kw.get('error')
        if not error:
            try:
                engine.with_user(request.env.user)._oauth_complete(provider, kw.get('code'), kw.get('state'))
            except UserError as e:
                error = str(e)
        return request.render('webdoo_ai.oauth_done', {'error': error, 'engine': engine})

    @route('/webdoo_ai/oauth/openrouter', type='http', auth='user', methods=['GET'])
    def oauth_openrouter(self, **kw):
        return self._finish('openrouter', **kw)

    @route('/webdoo_ai/oauth/huggingface', type='http', auth='user', methods=['GET'])
    def oauth_huggingface(self, **kw):
        return self._finish('huggingface', **kw)

    @route('/webdoo_ai/oauth/chatgpt', type='http', auth='user', methods=['GET'])
    def oauth_chatgpt(self, **kw):
        return self._finish('chatgpt', **kw)

    @route('/.well-known/oauth-cimd', type='http', auth='public', methods=['GET'], csrf=False)
    def client_id_metadata(self):
        """Client ID Metadata Document para iniciar sesión con Hugging Face
        sin registrar una aplicación (el client_id es esta URL)."""
        base = request.env['ir.config_parameter'].sudo().get_str('web.base.url').rstrip('/')
        website = (request.env.website or request.env['website'].sudo().search([], limit=1))
        return request.make_json_response({
            'client_id': f'{base}/.well-known/oauth-cimd',
            'client_name': website.name or 'Webdoo',
            'client_uri': base,
            'redirect_uris': [f'{base}/webdoo_ai/oauth/huggingface'],
            'grant_types': ['authorization_code', 'refresh_token'],
            'response_types': ['code'],
            'token_endpoint_auth_method': 'none',
        })
