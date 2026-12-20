# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Proveedores de IA de Webdoo.

Tres formas de conectar el motor de IA:

* ``mcp``: no hay proveedor. El agente de IA del dueño del sitio (Claude,
  ChatGPT, Cursor...) se conecta al servidor MCP de Webdoo, toma las tareas de
  IA en cola y las completa con las herramientas del sitio.
* ``oauth``: el usuario inicia sesión con el proveedor (ChatGPT con su plan,
  OpenRouter, Hugging Face). Solo proveedores que lo permiten en sus términos.
* ``api``: clave de API de un proveedor. La lista de modelos se pide al
  proveedor, nunca está fija en el código.

Casi todos los proveedores hablan el API de chat de OpenAI (``openai``);
Anthropic tiene el suyo (``anthropic``) y el plan de ChatGPT solo acepta el API
de respuestas en streaming (``responses``).
"""
import json
import logging

import requests

_logger = logging.getLogger(__name__)

TIMEOUT = 60
LIST_TIMEOUT = 20


class AIError(Exception):
    """Error del proveedor, con un mensaje que se puede mostrar al usuario."""


# kind: openai | anthropic | responses
# key_url: dónde crea el usuario su clave
# prefer: subcadenas de modelos sugeridos, en orden, para preseleccionar uno
PROVIDERS = {
    'openai': {
        'label': 'OpenAI', 'modes': ('api',), 'kind': 'openai',
        'base_url': 'https://api.openai.com/v1',
        'key_url': 'https://platform.openai.com/api-keys',
        'prefer': ('gpt-5-mini', 'gpt-5', 'gpt-4.1-mini', 'gpt-4o-mini'),
        'chat_filter': ('gpt', 'o1', 'o3', 'o4', 'chatgpt'),
    },
    'anthropic': {
        'label': 'Anthropic (Claude)', 'modes': ('api',), 'kind': 'anthropic',
        'base_url': 'https://api.anthropic.com/v1',
        'key_url': 'https://console.anthropic.com/settings/keys',
        'prefer': ('sonnet', 'haiku', 'opus'),
    },
    'gemini': {
        'label': 'Google Gemini', 'modes': ('api',), 'kind': 'openai',
        'base_url': 'https://generativelanguage.googleapis.com/v1beta/openai',
        'key_url': 'https://aistudio.google.com/apikey',
        'prefer': ('gemini-2.5-flash', 'flash', 'gemini'),
        'chat_filter': ('gemini',),
    },
    'mistral': {
        'label': 'Mistral AI', 'modes': ('api',), 'kind': 'openai',
        'base_url': 'https://api.mistral.ai/v1',
        'key_url': 'https://console.mistral.ai/api-keys',
        'prefer': ('mistral-medium', 'mistral-small', 'mistral-large'),
    },
    'deepseek': {
        'label': 'DeepSeek', 'modes': ('api',), 'kind': 'openai',
        'base_url': 'https://api.deepseek.com',
        'key_url': 'https://platform.deepseek.com/api_keys',
        'prefer': ('deepseek-chat',),
    },
    'xai': {
        'label': 'xAI (Grok)', 'modes': ('api',), 'kind': 'openai',
        'base_url': 'https://api.x.ai/v1',
        'key_url': 'https://console.x.ai',
        'prefer': ('grok-4', 'grok-3', 'grok'),
    },
    'groq': {
        'label': 'Groq', 'modes': ('api',), 'kind': 'openai',
        'base_url': 'https://api.groq.com/openai/v1',
        'key_url': 'https://console.groq.com/keys',
        'prefer': ('llama-3.3-70b', 'llama'),
    },
    'openrouter': {
        'label': 'OpenRouter', 'modes': ('api', 'oauth'), 'kind': 'openai',
        'base_url': 'https://openrouter.ai/api/v1',
        'key_url': 'https://openrouter.ai/settings/keys',
        'prefer': ('anthropic/claude-sonnet', 'openai/gpt-5-mini', 'google/gemini-2.5-flash'),
        'public_models': True,
    },
    'huggingface': {
        'label': 'Hugging Face', 'modes': ('api', 'oauth'), 'kind': 'openai',
        'base_url': 'https://router.huggingface.co/v1',
        'key_url': 'https://huggingface.co/settings/tokens',
        'prefer': ('Qwen', 'meta-llama', 'deepseek'),
    },
    'chatgpt': {
        'label': 'ChatGPT (Plus or Pro plan)', 'modes': ('oauth',), 'kind': 'responses',
        'base_url': 'https://api.openai.com/v1',
        'prefer': ('gpt-5', 'gpt'),
    },
    'ollama': {
        'label': 'Ollama (local models)', 'modes': ('api',), 'kind': 'openai',
        'base_url': 'http://localhost:11434/v1', 'custom_url': True, 'key_optional': True,
        'prefer': ('llama', 'qwen', 'mistral', 'gemma'),
    },
    'custom': {
        'label': 'Other OpenAI-compatible API', 'modes': ('api',), 'kind': 'openai',
        'base_url': '', 'custom_url': True, 'key_optional': True,
        'prefer': (),
    },
}


def provider_selection(mode=None):
    return [(code, p['label']) for code, p in PROVIDERS.items() if mode is None or mode in p['modes']]


def _raise_for(response, provider):
    if response.ok:
        return
    detail = ''
    try:
        data = response.json()
        err = data.get('error') if isinstance(data, dict) else None
        if isinstance(err, dict):
            detail = err.get('message') or err.get('code') or ''
        elif isinstance(err, str):
            detail = err
        elif isinstance(data, dict):
            detail = data.get('message') or data.get('detail') or ''
    except ValueError:
        detail = response.text[:300]
    label = PROVIDERS.get(provider, {}).get('label', provider)
    if response.status_code in (401, 403):
        raise AIError(f"{label} rejected the credentials ({response.status_code}). {detail}".strip())
    if response.status_code == 429:
        raise AIError(f"{label} usage limit reached. Try again later. {detail}".strip())
    raise AIError(f"{label} error {response.status_code}. {detail}".strip())


def _headers(provider, token):
    if PROVIDERS[provider]['kind'] == 'anthropic':
        return {'x-api-key': token or '', 'anthropic-version': '2023-06-01', 'content-type': 'application/json'}
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    if provider == 'openrouter':
        headers['X-Title'] = 'Webdoo'
    return headers


def list_models(provider, token=None, base_url=None):
    """Modelos disponibles para estas credenciales: lista de ``(id, nombre)``."""
    spec = PROVIDERS[provider]
    base = (base_url or spec['base_url']).rstrip('/')
    if not base:
        raise AIError("Set the API URL first.")
    try:
        response = requests.get(f'{base}/models', headers=_headers(provider, token), timeout=LIST_TIMEOUT)
    except requests.RequestException as e:
        raise AIError(f"Could not reach {spec['label']}: {e}") from e
    _raise_for(response, provider)
    data = response.json()
    rows = []
    if isinstance(data, dict) and isinstance(data.get('models'), list):
        # Plan de ChatGPT: {"models": [{"slug", "display_name", "visibility"}]}
        for m in data['models']:
            if m.get('visibility', 'list') == 'list' and m.get('slug'):
                rows.append((m['slug'], m.get('display_name') or m['slug']))
    else:
        items = data.get('data', []) if isinstance(data, dict) else data
        for m in items or []:
            model_id = m.get('id') or m.get('name')
            if not model_id:
                continue
            if model_id.startswith('models/'):
                model_id = model_id[len('models/'):]
            rows.append((model_id, m.get('display_name') or m.get('name') or model_id))
    chat_filter = spec.get('chat_filter')
    if chat_filter:
        skip = ('embedding', 'tts', 'whisper', 'dall-e', 'image', 'audio', 'realtime', 'moderation',
                'transcribe', 'search', 'aqa', 'imagen', 'veo')
        rows = [r for r in rows if any(f in r[0] for f in chat_filter) and not any(s in r[0] for s in skip)]
    seen, result = set(), []
    for model_id, name in rows:
        if model_id not in seen:
            seen.add(model_id)
            result.append((model_id, name))
    return sorted(result, key=lambda r: r[1].lower())


def preferred_model(provider, model_ids):
    for hint in PROVIDERS[provider].get('prefer', ()):
        for model_id in model_ids:
            if hint.lower() in model_id.lower():
                return model_id
    return model_ids[0] if model_ids else False


def chat(provider, token, model, messages, *, system=None, max_tokens=2048, base_url=None, json_mode=False):
    """Una respuesta de texto. ``messages``: lista de ``{'role', 'content'}``."""
    spec = PROVIDERS[provider]
    if not model:
        raise AIError("Choose a model for the AI engine first.")
    base = (base_url or spec['base_url']).rstrip('/')
    kind = spec['kind']
    try:
        if kind == 'anthropic':
            body = {'model': model, 'max_tokens': max_tokens, 'messages': messages}
            if system:
                body['system'] = system
            response = requests.post(f'{base}/messages', headers=_headers(provider, token),
                                     data=json.dumps(body), timeout=TIMEOUT)
            _raise_for(response, provider)
            data = response.json()
            return ''.join(b.get('text', '') for b in data.get('content', []) if b.get('type') == 'text')
        if kind == 'responses':
            return _chat_responses(provider, token, model, messages, system, base)
        body = {'model': model, 'messages': ([{'role': 'system', 'content': system}] if system else []) + messages,
                'max_tokens': max_tokens}
        if json_mode and provider in ('openai', 'mistral', 'deepseek', 'groq', 'xai'):
            body['response_format'] = {'type': 'json_object'}
        response = requests.post(f'{base}/chat/completions', headers=_headers(provider, token),
                                 data=json.dumps(body), timeout=TIMEOUT)
        if response.status_code == 400 and 'max_tokens' in response.text:
            # Modelos de razonamiento de OpenAI: max_completion_tokens
            body['max_completion_tokens'] = body.pop('max_tokens')
            response = requests.post(f'{base}/chat/completions', headers=_headers(provider, token),
                                     data=json.dumps(body), timeout=TIMEOUT)
        _raise_for(response, provider)
        data = response.json()
        choices = data.get('choices') or []
        if not choices:
            raise AIError(f"{spec['label']} returned no answer.")
        content = choices[0].get('message', {}).get('content')
        if isinstance(content, list):
            content = ''.join(part.get('text', '') for part in content if isinstance(part, dict))
        return content or ''
    except requests.RequestException as e:
        raise AIError(f"Could not reach {spec['label']}: {e}") from e


def _chat_responses(provider, token, model, messages, system, base):
    """API de respuestas para el plan de ChatGPT: store=false, stream=true, sin
    mensajes de sistema ni temperatura (requisitos de "Sign in with ChatGPT")."""
    items = []
    for i, message in enumerate(messages):
        text = message['content']
        if i == 0 and system and message['role'] == 'user':
            text = f"{system}\n\n{text}"
        items.append({'role': message['role'], 'content': text})
    body = {'model': model, 'input': items, 'store': False, 'stream': True}
    response = requests.post(f'{base}/responses', headers=_headers(provider, token),
                             data=json.dumps(body), timeout=TIMEOUT, stream=True)
    _raise_for(response, provider)
    chunks, completed = [], False
    for line in response.iter_lines(decode_unicode=True):
        if not line or not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if payload == '[DONE]':
            break
        try:
            event = json.loads(payload)
        except ValueError:
            continue
        kind = event.get('type')
        if kind == 'response.output_text.delta':
            chunks.append(event.get('delta', ''))
        elif kind == 'response.completed':
            completed = True
            if not chunks:
                for out in event.get('response', {}).get('output', []):
                    for part in out.get('content', []) or []:
                        if part.get('type') == 'output_text':
                            chunks.append(part.get('text', ''))
            break
        elif kind in ('response.failed', 'error'):
            err = event.get('response', {}).get('error') or event.get('error') or {}
            code = err.get('code', '')
            if code == 'subscription_sharing_usage_limit_exceeded':
                raise AIError("Your ChatGPT plan limit for Webdoo was reached. Try again later.")
            if code == 'subscription_sharing_user_not_eligible':
                raise AIError("This ChatGPT account cannot share its plan with apps (Plus or Pro needed).")
            raise AIError(f"ChatGPT error: {err.get('message') or code or 'unknown'}")
    if not completed:
        raise AIError("ChatGPT did not finish the answer. Try again.")
    return ''.join(chunks)
