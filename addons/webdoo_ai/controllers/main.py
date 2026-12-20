# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging

import werkzeug

from odoo import _, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request, route

from odoo.addons.html_editor.controllers.main import HTML_Editor

_logger = logging.getLogger(__name__)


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
