# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import base64
import hashlib
import json
import logging
import re
import secrets
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from odoo import _, api, fields, models, modules
from odoo.exceptions import AccessError, UserError

from odoo.addons.webdoo_ai import providers as P

_logger = logging.getLogger(__name__)

# The configurator opens the AI engine setup first. Odoo's own configurator
# tours do not expect that dialog, so it is not offered while tests run unless
# a test turns this on.
ASK_SETUP_IN_TESTS = False

MODES = [
    ('none', "Not configured"),
    ('mcp', "My AI agent (MCP)"),
    ('oauth', "Sign in with an AI account"),
    ('api', "API key"),
]

CHATGPT_AUTHORIZE = 'https://auth.openai.com/api/accounts/authorize'
CHATGPT_TOKEN = 'https://auth.openai.com/api/accounts/oauth/token'
CHATGPT_SCOPE = 'openid profile email offline_access resource.invoke chatgpt.tokens.use.direct'
CHATGPT_RESOURCE = 'https://api.openai.com/v1'
CHATGPT_LOOPBACK = 'http://127.0.0.1:1455/auth/callback'
HF_AUTHORIZE = 'https://huggingface.co/oauth/authorize'
HF_TOKEN = 'https://huggingface.co/oauth/token'
OPENROUTER_AUTHORIZE = 'https://openrouter.ai/auth'
OPENROUTER_KEYS = 'https://openrouter.ai/api/v1/auth/keys'


class AIQueued(UserError):
    """El motor es el agente MCP: la petición quedó en cola como tarea."""


def _pkce():
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return verifier, challenge


class WebdooAiModel(models.Model):
    _name = 'webdoo.ai.model'
    _description = "AI model offered by a provider"
    _order = 'provider, name'

    provider = fields.Selection(P.provider_selection(), required=True)
    model = fields.Char(required=True, string="Model ID")
    name = fields.Char(required=True)

    _unique_model = models.Constraint('unique(provider, model)', "This model is already listed.")


class WebdooAiEngine(models.Model):
    _name = 'webdoo.ai.engine'
    _description = "AI engine of the website"

    name = fields.Char(default="AI engine", required=True)
    mode = fields.Selection(MODES, default='none', required=True, string="How Webdoo uses AI")
    api_provider = fields.Selection(P.provider_selection('api'), string="Provider", default='openrouter')
    oauth_provider = fields.Selection(P.provider_selection('oauth'), string="Account", default='chatgpt')
    provider = fields.Selection(P.provider_selection(), compute='_compute_provider', store=True,
                                string="Engine provider")
    model_id = fields.Many2one('webdoo.ai.model', string="Model", domain="[('provider', '=', provider)]")
    model_count = fields.Integer(compute='_compute_model_count')
    base_url = fields.Char("API URL", help="Only for Ollama or another OpenAI-compatible API.")
    needs_base_url = fields.Boolean(compute='_compute_provider_info')
    key_url = fields.Char(compute='_compute_provider_info')
    api_key = fields.Char("API key", groups='base.group_system', copy=False)
    # OAuth
    access_token = fields.Char(groups='base.group_system', copy=False)
    refresh_token = fields.Char(groups='base.group_system', copy=False)
    token_expiry = fields.Datetime(groups='base.group_system', copy=False)
    oauth_client_id = fields.Char(groups='base.group_system', copy=False)
    oauth_state = fields.Char(groups='base.group_system', copy=False)
    oauth_verifier = fields.Char(groups='base.group_system', copy=False)
    oauth_pending = fields.Boolean(copy=False)
    chatgpt_return_url = fields.Char("Address shown after signing in", copy=False,
                                     help="Paste the full address of the page you landed on after signing in.")
    account = fields.Char("Signed in as", readonly=True, copy=False)
    connected = fields.Boolean(compute='_compute_connected')
    status = fields.Char(compute='_compute_connected')
    last_error = fields.Char(readonly=True, copy=False)
    pending_task_count = fields.Integer(compute='_compute_pending_task_count')
    mcp_url = fields.Char(compute='_compute_mcp_url')
    chatgpt_paste = fields.Boolean(compute='_compute_mcp_url')
    pexels_api_key = fields.Char("Pexels API key", compute='_compute_pexels', inverse='_inverse_pexels',
                                 groups='base.group_system',
                                 help="Optional. Without it the image dialog uses free photos (Openverse, Wikimedia Commons).")

    def _compute_mcp_url(self):
        site = self._site_url()
        commercial = bool(self._chatgpt_commercial_client())
        for engine in self:
            engine.mcp_url = f'{site}/mcp'
            engine.chatgpt_paste = engine.provider == 'chatgpt' and engine.oauth_pending and not commercial

    def _compute_pexels(self):
        key = self.env['ir.config_parameter'].sudo().get_str('webdoo_ai.pexels_api_key')
        for engine in self:
            engine.pexels_api_key = key

    def _inverse_pexels(self):
        for engine in self:
            self.env['ir.config_parameter'].sudo().set_str('webdoo_ai.pexels_api_key', (engine.pexels_api_key or '').strip())

    @api.depends('mode', 'api_provider', 'oauth_provider')
    def _compute_provider(self):
        for engine in self:
            if engine.mode == 'api':
                engine.provider = engine.api_provider
            elif engine.mode == 'oauth':
                engine.provider = engine.oauth_provider
            else:
                engine.provider = False

    @api.depends('provider', 'mode')
    def _compute_provider_info(self):
        for engine in self:
            spec = P.PROVIDERS.get(engine.provider) or {}
            engine.needs_base_url = bool(spec.get('custom_url')) and engine.mode == 'api'
            engine.key_url = spec.get('key_url') or False

    @api.depends('provider')
    def _compute_model_count(self):
        for engine in self:
            engine.model_count = self.env['webdoo.ai.model'].search_count([('provider', '=', engine.provider)]) \
                if engine.provider else 0

    @api.depends('mode', 'provider', 'model_id')
    @api.depends_context('uid')
    def _compute_connected(self):
        for engine in self:
            sudo = engine.sudo()
            if engine.mode == 'mcp':
                engine.connected = True
                engine.status = _("Your AI agent does the work through MCP.")
            elif engine.mode == 'api':
                spec = P.PROVIDERS.get(engine.provider) or {}
                ok = bool(sudo.api_key or spec.get('key_optional')) and bool(engine.model_id)
                engine.connected = ok
                engine.status = _("Ready: %(provider)s, %(model)s", provider=spec.get('label'), model=engine.model_id.name) if ok \
                    else _("Add the API key and choose a model.")
            elif engine.mode == 'oauth':
                ok = bool(sudo.access_token or (engine.provider == 'openrouter' and sudo.api_key)) and bool(engine.model_id)
                engine.connected = ok
                engine.status = _("Ready: %s", engine.account or P.PROVIDERS[engine.provider]['label']) if ok \
                    else _("Sign in and choose a model.")
            else:
                engine.connected = False
                engine.status = _("No AI engine yet.")

    def _compute_pending_task_count(self):
        count = self.env['webdoo.ai.task'].search_count([('state', '=', 'pending')])
        for engine in self:
            engine.pending_task_count = count

    # ------------------------------------------------------------------
    # Acceso
    # ------------------------------------------------------------------

    @api.model
    def _get(self):
        engine = self.sudo().search([], limit=1)
        if not engine:
            engine = self.sudo().create({})
        return engine

    def _check_internal(self):
        """These methods answer RPC calls: a visitor with an account must not
        read the engine's status nor spend the site's AI credit."""
        if not self.env.su and not self.env.user._is_internal():
            raise AccessError(_("Only internal users can use the AI engine."))

    @api.model
    def get_status(self):
        self._check_internal()
        engine = self._get()
        ask = engine.mode == 'none' and (ASK_SETUP_IN_TESTS or not modules.module.current_test)
        return {'mode': engine.mode, 'connected': engine.connected, 'status': engine.status,
                'provider': engine.provider or False, 'model': engine.model_id.model or False,
                'ask_setup': ask}

    @api.model
    def action_open(self):
        self._check_internal()
        engine = self._get()
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': engine.id,
            'view_mode': 'form', 'target': 'new' if self.env.context.get('dialog') else 'current',
            'name': _("AI engine"),
            'views': [(self.env.ref('webdoo_ai.webdoo_ai_engine_view_form').id, 'form')],
            'context': {'dialog_size': 'large'},
        }

    @api.onchange('mode', 'api_provider', 'oauth_provider')
    def _onchange_provider(self):
        if self.model_id and self.model_id.provider != self.provider:
            self.model_id = False

    def write(self, vals):
        if vals.get('api_key'):
            vals['api_key'] = vals['api_key'].strip()
        res = super().write(vals)
        if {'api_provider', 'oauth_provider', 'mode', 'api_key', 'base_url'} & set(vals):
            for engine in self:
                if engine.provider and engine.mode in ('api', 'oauth') and not engine.model_id \
                        and engine._credentials_present():
                    try:
                        engine._refresh_models()
                    except UserError as e:
                        engine.sudo().last_error = str(e)
        return res

    def _credentials_present(self):
        sudo = self.sudo()
        spec = P.PROVIDERS.get(self.provider) or {}
        return bool(sudo.api_key or sudo.access_token or spec.get('key_optional') or spec.get('public_models'))

    def _token(self):
        """Credencial vigente del proveedor (refresca el token OAuth si venció)."""
        self.ensure_one()
        sudo = self.sudo()
        if self.mode == 'api' or (self.provider == 'openrouter'):
            return sudo.api_key
        if sudo.refresh_token and sudo.token_expiry and sudo.token_expiry <= fields.Datetime.now() + timedelta(seconds=60):
            self._oauth_refresh()
        return sudo.access_token

    def _base_url(self):
        spec = P.PROVIDERS[self.provider]
        return (self.base_url if spec.get('custom_url') and self.base_url else spec['base_url'])

    # ------------------------------------------------------------------
    # Modelos
    # ------------------------------------------------------------------

    def _refresh_models(self):
        self.ensure_one()
        if not self.provider:
            raise UserError(_("Choose a provider first."))
        try:
            rows = P.list_models(self.provider, self._token(), self._base_url())
        except P.AIError as e:
            raise UserError(str(e)) from e
        Model = self.env['webdoo.ai.model'].sudo()
        existing = {m.model: m for m in Model.search([('provider', '=', self.provider)])}
        keep = set()
        for model_id, name in rows:
            keep.add(model_id)
            if model_id in existing:
                if existing[model_id].name != name:
                    existing[model_id].name = name
            else:
                Model.create({'provider': self.provider, 'model': model_id, 'name': name})
        stale = Model.browse([m.id for k, m in existing.items() if k not in keep and m != self.model_id])
        stale.unlink()
        if not self.model_id and rows:
            preferred = P.preferred_model(self.provider, [r[0] for r in rows])
            self.sudo().model_id = Model.search([('provider', '=', self.provider), ('model', '=', preferred)], limit=1)
        self.sudo().last_error = False
        return len(rows)

    def action_refresh_models(self):
        count = self._refresh_models()
        return self._notify(_("%s models found.", count))

    def action_test(self):
        self.ensure_one()
        answer = self.generate("Reply with the single word: ready", max_tokens=20, queue=False)
        return self._notify(_("The AI engine answered: %s", (answer or '').strip()[:80]))

    def action_save(self):
        return {'type': 'ir.actions.act_window_close'}

    def action_open_tasks(self):
        return self.env['ir.actions.act_window']._for_xml_id('webdoo_ai.webdoo_ai_task_action')

    def _notify(self, message, kind='success'):
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': message, 'type': kind, 'sticky': False}}

    # ------------------------------------------------------------------
    # Generación
    # ------------------------------------------------------------------

    @api.model
    def generate(self, prompt, *, system=None, history=None, max_tokens=2048, json_mode=False,
                 queue=True, task_kind='text', task_name=None, apply_to=None):
        """Texto generado por el motor de IA del sitio.

        En modo MCP la petición queda como tarea para el agente conectado y se
        lanza :class:`AIQueued` (salvo ``queue=False``, que solo avisa).
        ``apply_to``: ``(registro, campo)`` donde el agente debe escribir el
        resultado al completar la tarea.
        """
        self._check_internal()
        engine = self._get()
        if engine.mode == 'none':
            raise UserError(_("Set up the AI engine first (Website > Configuration > AI engine)."))
        if engine.mode == 'mcp':
            if not queue:
                raise UserError(_("Your AI engine is your own agent through MCP: ask it to run the pending AI tasks."))
            task_id = self._queue_task({
                'name': task_name or (prompt[:80] + ('…' if len(prompt) > 80 else '')),
                'kind': task_kind, 'prompt': prompt, 'system': system or False,
                'user_id': self.env.uid,
                'res_model': apply_to[0]._name if apply_to else False,
                'res_id': apply_to[0].id if apply_to else False,
                'field_name': apply_to[1] if apply_to else False,
                'lang': self.env.context.get('lang') or False,
            })
            raise AIQueued(_("Sent to your AI agent as task #%s. Ask your agent (connected through MCP) "
                             "to complete the pending Webdoo AI tasks.", task_id))
        if not engine.model_id:
            raise UserError(_("Choose a model for the AI engine first."))
        messages = []
        for item in history or []:
            role = 'assistant' if item.get('role') in ('assistant', 'model') else 'user'
            content = item.get('content') or item.get('text') or ''
            if content:
                messages.append({'role': role, 'content': content})
        messages.append({'role': 'user', 'content': prompt})
        try:
            return P.chat(engine.provider, engine._token(), engine.model_id.model, messages, system=system,
                          max_tokens=max_tokens, base_url=engine._base_url(), json_mode=json_mode)
        except P.AIError as e:
            engine.sudo().last_error = str(e)[:250]
            raise UserError(str(e)) from e

    @api.model
    def _queue_task(self, vals):
        """Crea la tarea en su propia transacción: la petición que la pidió
        termina con un error (para avisar al usuario) y se deshace."""
        if modules.module.current_test:
            return self.env['webdoo.ai.task'].sudo().create(vals).id
        with self.env.registry.cursor() as cr:
            task = self.env(cr=cr)['webdoo.ai.task'].sudo().create(vals)
            return task.id

    @api.model
    def generate_json(self, prompt, **kwargs):
        text = self.generate(prompt, json_mode=True, **kwargs)
        match = re.search(r'(\{[\s\S]*\}|\[[\s\S]*\])', text or '')
        if not match:
            raise UserError(_("The AI engine did not return valid data."))
        return json.loads(match.group(1))

    # ------------------------------------------------------------------
    # OAuth
    # ------------------------------------------------------------------

    def _site_url(self):
        return self.env['ir.config_parameter'].sudo().get_str('web.base.url').rstrip('/')

    def action_oauth_start(self):
        self.ensure_one()
        if self.mode != 'oauth':
            raise UserError(_("Choose \"Sign in with an AI account\" first."))
        verifier, challenge = _pkce()
        state = secrets.token_urlsafe(24)
        sudo = self.sudo()
        sudo.write({'oauth_state': state, 'oauth_verifier': verifier, 'oauth_pending': True,
                    'chatgpt_return_url': False})
        provider = self.provider
        site = self._site_url()
        if provider == 'openrouter':
            url = OPENROUTER_AUTHORIZE + '?' + urlencode({
                'callback_url': f'{site}/webdoo_ai/oauth/openrouter?state={state}',
                'code_challenge': challenge, 'code_challenge_method': 'S256'})
        elif provider == 'huggingface':
            url = HF_AUTHORIZE + '?' + urlencode({
                'client_id': f'{site}/.well-known/oauth-cimd',
                'redirect_uri': f'{site}/webdoo_ai/oauth/huggingface',
                'response_type': 'code', 'scope': 'openid profile inference-api',
                'state': state, 'code_challenge': challenge, 'code_challenge_method': 'S256'})
        elif provider == 'chatgpt':
            url = CHATGPT_AUTHORIZE + '?' + urlencode(self._chatgpt_authorize_params(state, challenge))
        else:
            raise UserError(_("This provider has no sign-in."))
        return {'type': 'ir.actions.act_url', 'url': url, 'target': 'new'}

    # ChatGPT -----------------------------------------------------------

    def _chatgpt_commercial_client(self):
        """Client ID comercial de OpenAI (para despliegues de pago o remotos)."""
        return self.env['ir.config_parameter'].sudo().get_str('webdoo_ai.chatgpt_client_id')

    def _chatgpt_redirect(self):
        if self._chatgpt_commercial_client():
            return f'{self._site_url()}/webdoo_ai/oauth/chatgpt'
        return CHATGPT_LOOPBACK

    def _chatgpt_authorize_params(self, state, challenge):
        sudo = self.sudo()
        ICP = self.env['ir.config_parameter'].sudo()
        host_id = ICP.get_str('webdoo_ai.chatgpt_host_id')
        if not host_id:
            host_id = str(uuid.uuid4())
            ICP.set_str('webdoo_ai.chatgpt_host_id', host_id)
        client_id = self._chatgpt_commercial_client() or sudo.oauth_client_id or 'dynamic_agent_client'
        params = {
            'client_id': client_id,
            'response_type': 'code',
            'redirect_uri': self._chatgpt_redirect(),
            'scope': CHATGPT_SCOPE,
            'resource': CHATGPT_RESOURCE,
            'state': state,
            'nonce': secrets.token_urlsafe(16),
            'code_challenge': challenge,
            'code_challenge_method': 'S256',
        }
        if client_id == 'dynamic_agent_client':
            params['agent_name_hint'] = 'Webdoo'
            params['ext_agent_host_id'] = host_id
        return params

    def action_chatgpt_finish(self):
        """Termina el inicio de sesión de ChatGPT con la dirección pegada."""
        self.ensure_one()
        url = (self.chatgpt_return_url or '').strip()
        if not url:
            raise UserError(_("Paste the address of the page you landed on after signing in."))
        query = parse_qs(urlparse(url).query)
        self._oauth_complete('chatgpt', query.get('code', [''])[0], query.get('state', [''])[0],
                             issued_client_id=query.get('client_id', [''])[0])
        return self._notify(_("Signed in with ChatGPT."))

    def _oauth_complete(self, provider, code, state, issued_client_id=None):
        """Canjea el código de autorización (callback o dirección pegada)."""
        self.ensure_one()
        sudo = self.sudo()
        if not code or not state or not sudo.oauth_state or not secrets.compare_digest(state, sudo.oauth_state):
            raise UserError(_("The sign-in could not be verified. Start it again."))
        verifier = sudo.oauth_verifier
        sudo.write({'oauth_state': False, 'oauth_verifier': False, 'oauth_pending': False, 'chatgpt_return_url': False})
        try:
            if provider == 'openrouter':
                response = requests.post(OPENROUTER_KEYS, json={
                    'code': code, 'code_verifier': verifier, 'code_challenge_method': 'S256'}, timeout=30)
                P._raise_for(response, provider)
                sudo.write({'api_key': response.json()['key'], 'account': 'OpenRouter',
                            'access_token': False, 'refresh_token': False})
            elif provider == 'huggingface':
                site = self._site_url()
                response = requests.post(HF_TOKEN, data={
                    'grant_type': 'authorization_code', 'code': code, 'code_verifier': verifier,
                    'redirect_uri': f'{site}/webdoo_ai/oauth/huggingface',
                    'client_id': f'{site}/.well-known/oauth-cimd'}, timeout=30)
                P._raise_for(response, provider)
                self._store_tokens(response.json())
            elif provider == 'chatgpt':
                client_id = self._chatgpt_commercial_client() or issued_client_id or sudo.oauth_client_id
                if not client_id or client_id == 'dynamic_agent_client':
                    raise UserError(_("The address does not include the app registration from ChatGPT. "
                                      "Copy the whole address and try again."))
                response = requests.post(CHATGPT_TOKEN, data={
                    'grant_type': 'authorization_code', 'client_id': client_id, 'code': code,
                    'code_verifier': verifier, 'redirect_uri': self._chatgpt_redirect(),
                    'resource': CHATGPT_RESOURCE}, timeout=30)
                P._raise_for(response, provider)
                data = response.json()
                if 'chatgpt.tokens.use.direct' not in (data.get('scope') or CHATGPT_SCOPE):
                    raise UserError(_("ChatGPT did not allow using the plan. A Plus or Pro plan is needed."))
                sudo.oauth_client_id = client_id
                self._store_tokens(data)
            else:
                raise UserError(_("This provider has no sign-in."))
        except P.AIError as e:
            raise UserError(str(e)) from e
        except requests.RequestException as e:
            raise UserError(_("Could not reach the provider: %s", e)) from e
        sudo.last_error = False
        self._refresh_models()

    def _store_tokens(self, data):
        sudo = self.sudo()
        vals = {'access_token': data.get('access_token'),
                'token_expiry': fields.Datetime.now() + timedelta(seconds=int(data.get('expires_in') or 3600))}
        if data.get('refresh_token'):
            vals['refresh_token'] = data['refresh_token']
        id_token = data.get('id_token')
        if id_token:
            try:
                payload = id_token.split('.')[1]
                claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
                vals['account'] = claims.get('email') or claims.get('name') or claims.get('preferred_username')
            except (IndexError, ValueError):
                pass
        sudo.write(vals)

    def _oauth_refresh(self):
        sudo = self.sudo()
        if self.provider == 'chatgpt':
            url, data = CHATGPT_TOKEN, {'grant_type': 'refresh_token', 'refresh_token': sudo.refresh_token,
                                        'client_id': sudo.oauth_client_id or self._chatgpt_commercial_client()}
        elif self.provider == 'huggingface':
            url, data = HF_TOKEN, {'grant_type': 'refresh_token', 'refresh_token': sudo.refresh_token,
                                   'client_id': f'{self._site_url()}/.well-known/oauth-cimd'}
        else:
            return
        try:
            response = requests.post(url, data=data, timeout=30)
        except requests.RequestException as e:
            raise UserError(_("Could not reach the provider: %s", e)) from e
        if not response.ok:
            sudo.write({'access_token': False, 'refresh_token': False, 'last_error': _("Sign in again.")})
            raise UserError(_("The sign-in expired. Sign in again in the AI engine settings."))
        self._store_tokens(response.json())

    def action_sign_out(self):
        self.sudo().write({'access_token': False, 'refresh_token': False, 'token_expiry': False,
                           'account': False, 'oauth_pending': False,
                           'api_key': False if self.mode == 'oauth' else self.sudo().api_key})
        return True
