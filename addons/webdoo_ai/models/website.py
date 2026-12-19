# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""El configurador y el texto con IA de ``website`` usan el motor de IA del
sitio en vez de los servicios de Odoo (website.api y olg.api)."""
import json
import logging

from requests import RequestException

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools import file_open, webdoo_rpc

_logger = logging.getLogger(__name__)

# Odoo's configurator tests mock the remote services by patching
# ``webdoo_rpc.iap_jsonrpc``; when they do, the mock answers instead of the
# local industries and the site's AI engine.
_IAP_JSONRPC = webdoo_rpc.iap_jsonrpc


def _remote_mocked():
    return webdoo_rpc.iap_jsonrpc is not _IAP_JSONRPC

PLACEHOLDER_SYSTEM = (
    "You write website copy. Answer ONLY with a JSON object that maps each given key to its new text. "
    "Keep every value about as long as its key text, keep the same meaning slot (title, subtitle, button, "
    "paragraph), write in the requested language and never add HTML or markdown. Use XXXX where the "
    "business name should appear."
)


class Website(models.Model):
    _inherit = 'website'

    @api.model
    def _webdoo_industries(self):
        with file_open('webdoo_ai/data/industries.json') as f:
            return json.load(f)

    def _website_api_rpc(self, route, params):
        if _remote_mocked():
            return super()._website_api_rpc(route, params)
        if route.startswith('/api/website/1/configurator/industries'):
            return {'industries': self._webdoo_industries()}
        if route.startswith('/api/website/unknown_industry'):
            _logger.info("Unknown industry typed in the configurator: %s", params.get('unknown_industry'))
            return {}
        if '/configurator/custom_resources/' in route:
            return {'images': {}}
        raise RequestException(f"Webdoo has no remote website service ({route})")

    def _OLG_api_rpc(self, route, params, **kwargs):
        if _remote_mocked():
            return super()._OLG_api_rpc(route, params, **kwargs)
        engine = self.env['webdoo.ai.engine']
        try:
            if route.startswith('/api/olg/1/chat'):
                content = engine.generate(params.get('prompt') or '',
                                          history=params.get('conversation_history') or [],
                                          queue=False)
                return {'status': 'success', 'content': content}
            if route.startswith('/api/olg/1/generate_placeholder'):
                return self._webdoo_generate_placeholders(params)
        except UserError as e:
            # Sin motor de IA, o el agente MCP lo hará después: el configurador
            # sigue con los textos de la plantilla.
            raise RequestException(str(e)) from e
        raise RequestException(f"Webdoo has no remote AI service ({route})")

    def _webdoo_generate_placeholders(self, params):
        placeholders = [p for p in params.get('placeholders') or [] if isinstance(p, str) and p.strip()]
        result = {}
        engine = self.env['webdoo.ai.engine']
        for start in range(0, len(placeholders), 40):
            chunk = placeholders[start:start + 40]
            prompt = (
                f"Business: {params.get('industry') or 'a business'}.\n"
                f"Language: {params.get('lang') or 'English'}.\n"
                "Rewrite these website texts for that business:\n"
                + json.dumps({p: p for p in chunk}, ensure_ascii=False)
            )
            data = engine.generate_json(prompt, system=PLACEHOLDER_SYSTEM, max_tokens=4096,
                                        queue=False)
            if isinstance(data, dict):
                result.update({k: v for k, v in data.items() if k in chunk and isinstance(v, str)})
        return result

    @api.model
    def configurator_apply(self, **kwargs):
        res = super().configurator_apply(**kwargs)
        engine = self.env['webdoo.ai.engine']._get()
        if engine.mode == 'mcp':
            website = (self.env.website or self.search([], limit=1))
            business = kwargs.get('industry_name') or 'a business'
            self.env['webdoo.ai.task'].sudo().create({
                'name': "Write the content of the new website",
                'kind': 'optimize',
                'prompt': (
                    f"The website \"{website.name}\" was just created for {business}"
                    f" ({kwargs.get('website_purpose') or 'general purpose'}). Its pages still have template "
                    "texts. Read every page with the website tools, then rewrite titles, paragraphs, buttons, "
                    "image descriptions (alt) and the SEO title and description of each page for this business, "
                    f"in {website.default_lang_id.name}. Keep the layout and the snippets."
                ),
                'lang': website.default_lang_id.code,
            })
        return res
