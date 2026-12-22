# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Servidor MCP (streamable HTTP, sin estado) y servidor de autorización OAuth 2.1."""
import base64
import binascii
import json
import logging
import re
import time
from datetime import timedelta
from urllib.parse import urlencode, urlsplit

import psycopg2.errors

from odoo import fields, http
from odoo.exceptions import (
    AccessDenied,
    AccessError,
    MissingError,
    UserError,
    ValidationError,
)
from odoo.http import request
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import json_default

from odoo.addons.webdoo_mcp.prompts import installed_prompts
from odoo.addons.webdoo_mcp.tools import Tool

_logger = logging.getLogger(__name__)

# Since 2026-07-28 there is no `initialize` handshake: every request says its
# version in `_meta` and headers repeat part of the body. Older clients still
# open with `initialize`; both are served on the same address.
MODERN_VERSION = '2026-07-28'
LEGACY_VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26')
PROTOCOL_VERSIONS = (MODERN_VERSION, *LEGACY_VERSIONS)
META = 'io.modelcontextprotocol/'
NAMED_METHODS = {'tools/call', 'prompts/get'}
CACHEABLE_METHODS = {'server/discover', 'tools/list', 'prompts/list'}
CACHE_MS = 5 * 60 * 1000
SERVER_NAME = 'webdoo'
MAX_BODY = 32 * 1024 * 1024
MAX_REDIRECT_URIS = 10
MAX_REGISTRATIONS_PER_HOUR = 30
FORBIDDEN_SCHEMES = {'javascript', 'data', 'file', 'vbscript', 'about', 'blob'}
SCHEME_RE = re.compile(r'^[a-z][a-z0-9+.-]*$')
LOOPBACK = {'localhost', '127.0.0.1', '[::1]', '::1'}

INSTRUCTIONS = (
    "Webdoo website builder. Tools run as the signed-in user, with their access rights, and do what "
    "the user does in the visual editor, saved the same way. Use website_list_pages, "
    "website_list_areas and website_list_blocks to see what can be edited, website_list_block_types "
    "and website_insert_block to add blocks from the catalog, website_set_text, "
    "website_set_rich_text, website_set_image, website_set_link, website_set_animation and "
    "website_set_block_options to change them (website_list_option_values), website_set_video, "
    "website_set_map and the website_*_form tools for videos, maps and forms, and "
    "website_set_embed_code for own HTML in an Embed Code block. There is no tool to write a page's HTML directly. Use website_get_design "
    "and website_set_design for colors, fonts, header and footer, website_list_themes for themes, "
    "settings_get for every setting. Use server_info, list_models and the generic record tools "
    "only for data that no specific tool covers; they cannot change editor content."
)

# Errores JSON-RPC
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602
HEADER_MISMATCH, UNSUPPORTED_VERSION = -32020, -32022


def _json(data, status=200, headers=None):
    body = json.dumps(data, default=json_default, ensure_ascii=False)
    base = {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store'}
    base.update(headers or {})
    return request.make_response(body, headers=list(base.items()), status=status)


def _header_value(value):
    """A mirrored header, decoded when it comes as ``=?base64?...?=``."""
    if value and value.startswith('=?base64?') and value.endswith('?='):
        try:
            return base64.b64decode(value[9:-2], validate=True).decode()
        except (binascii.Error, UnicodeDecodeError):
            return None
    return value


def _oauth_error(error, description=None, status=400):
    data = {'error': error}
    if description:
        data['error_description'] = description
    return _json(data, status=status)


def valid_redirect_uri(uri):
    """https, http de loopback o esquema propio de app nativa; nunca fragmentos."""
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    scheme = parts.scheme.lower()
    if not scheme or parts.fragment or not SCHEME_RE.match(scheme) or scheme in FORBIDDEN_SCHEMES:
        return False
    if scheme == 'https':
        return bool(parts.hostname)
    if scheme == 'http':
        return (parts.hostname or '') in LOOPBACK
    return True  # esquema privado de app nativa (RFC 8252 §7.1)


def redirect_matches(registered, uri):
    """Coincidencia exacta; en loopback el puerto puede variar (RFC 8252 §7.3)."""
    if uri in registered:
        return True
    target = urlsplit(uri)
    if target.scheme != 'http' or target.hostname not in LOOPBACK:
        return False
    for candidate in registered:
        reg = urlsplit(candidate)
        if (reg.scheme, reg.hostname, reg.path, reg.query) == (target.scheme, target.hostname, target.path, target.query):
            return True
    return False


def validate_arguments(schema, arguments):
    """Validación mínima de JSON Schema: requeridos, desconocidos y tipos simples."""
    if not isinstance(arguments, dict):
        return ["arguments must be an object"]
    errors = []
    properties = schema.get('properties') or {}
    for name in schema.get('required') or ():
        if name not in arguments:
            errors.append(f"missing argument: {name}")
    if not schema.get('additionalProperties', False):
        errors += [f"unknown argument: {name}" for name in arguments if name not in properties]
    types = {'string': str, 'integer': int, 'number': (int, float), 'boolean': bool,
             'array': list, 'object': dict}
    for name, value in arguments.items():
        spec = properties.get(name) or {}
        expected = types.get(spec.get('type'))
        if value is None or not expected:
            continue
        if not isinstance(value, expected) or (spec.get('type') in ('integer', 'number') and isinstance(value, bool)):
            errors.append(f"argument {name} must be of type {spec['type']}")
        elif spec.get('enum') and value not in spec['enum']:
            errors.append(f"argument {name} must be one of {spec['enum']}")
        elif isinstance(value, list) and spec.get('maxItems') and len(value) > spec['maxItems']:
            errors.append(f"argument {name} has more than {spec['maxItems']} items")
    return errors


class WebdooMcp(http.Controller):

    # ------------------------------------------------------------------
    # Metadatos
    # ------------------------------------------------------------------
    def _base_url(self):
        return request.httprequest.host_url.rstrip('/')

    def _dcr_enabled(self):
        return request.env['ir.config_parameter'].sudo().get_bool('webdoo_mcp.allow_dynamic_registration', True)

    @http.route(['/.well-known/oauth-protected-resource', '/.well-known/oauth-protected-resource/mcp'],
                type='http', auth='none', methods=['GET'], csrf=False, save_session=False)
    def protected_resource_metadata(self):
        base = self._base_url()
        return _json({
            'resource': f'{base}/mcp',
            'authorization_servers': [base],
            'bearer_methods_supported': ['header'],
            'scopes_supported': ['mcp'],
            'resource_name': 'Webdoo',
        }, headers={'Access-Control-Allow-Origin': '*'})

    @http.route('/.well-known/oauth-authorization-server', type='http', auth='public',
                methods=['GET'], csrf=False, save_session=False)
    def authorization_server_metadata(self):
        base = self._base_url()
        data = {
            'issuer': base,
            'authorization_endpoint': f'{base}/mcp/oauth/authorize',
            'token_endpoint': f'{base}/mcp/oauth/token',
            'revocation_endpoint': f'{base}/mcp/oauth/revoke',
            'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'refresh_token'],
            'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none'],
            'revocation_endpoint_auth_methods_supported': ['none'],
            'scopes_supported': ['mcp'],
            'authorization_response_iss_parameter_supported': True,
        }
        if self._dcr_enabled():
            data['registration_endpoint'] = f'{base}/mcp/oauth/register'
        return _json(data, headers={'Access-Control-Allow-Origin': '*'})

    # ------------------------------------------------------------------
    # OAuth 2.1
    # ------------------------------------------------------------------
    @http.route('/mcp/oauth/register', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def register(self):
        if not self._dcr_enabled():
            return _oauth_error('access_denied', 'dynamic client registration is disabled', 403)
        Client = request.env['webdoo.mcp.oauth.client'].sudo()
        recent = Client.with_context(active_test=False).search_count([
            ('registered_dynamically', '=', True),
            ('create_date', '>', fields.Datetime.now() - timedelta(hours=1))])
        if recent >= MAX_REGISTRATIONS_PER_HOUR:
            return _oauth_error('temporarily_unavailable', 'too many registrations, try later', 429)
        try:
            data = json.loads(request.httprequest.get_data(as_text=True) or '{}')
        except ValueError:
            return _oauth_error('invalid_client_metadata', 'body must be JSON')
        uris = data.get('redirect_uris')
        if (not isinstance(uris, list) or not uris or len(uris) > MAX_REDIRECT_URIS
                or not all(isinstance(u, str) and len(u) < 2000 and valid_redirect_uri(u) for u in uris)):
            return _oauth_error('invalid_redirect_uri', 'redirect_uris must be https, loopback http or a private app scheme')
        if data.get('token_endpoint_auth_method', 'none') != 'none':
            return _oauth_error('invalid_client_metadata', 'only public clients (token_endpoint_auth_method=none)')
        if set(data.get('grant_types') or ['authorization_code']) - {'authorization_code', 'refresh_token'}:
            return _oauth_error('invalid_client_metadata', 'unsupported grant_types')
        name = str(data.get('client_name') or 'MCP client')[:120]
        software = ' '.join(str(data.get(k))[:60] for k in ('software_id', 'software_version') if data.get(k))
        client = Client.create({
            'name': name, 'redirect_uris': '\n'.join(uris), 'software': software or False,
            'registered_dynamically': True,
        })
        return _json({
            'client_id': client.client_id,
            'client_id_issued_at': int(time.time()),
            'client_name': name,
            'redirect_uris': uris,
            'grant_types': ['authorization_code', 'refresh_token'],
            'response_types': ['code'],
            'token_endpoint_auth_method': 'none',
        }, status=201)

    def _authorize_params(self, kw):
        """Valida la petición de autorización.

        Devuelve ``(client, params, error)``. Si el cliente o la URI de retorno
        no son válidos, ``error`` es una respuesta que NO redirige (RFC 6749 §4.1.2.1).
        """
        client = request.env['webdoo.mcp.oauth.client'].sudo().search(
            [('client_id', '=', kw.get('client_id') or '')], limit=1)
        redirect_uri = kw.get('redirect_uri') or ''
        if not client or not redirect_matches(client._redirect_uris(), redirect_uri):
            return None, None, request.render('webdoo_mcp.oauth_error', {
                'message': "Unknown client or redirect URI."}, status=400)
        params = {
            'client_id': client.client_id, 'redirect_uri': redirect_uri,
            'state': kw.get('state') or '', 'code_challenge': kw.get('code_challenge') or '',
            'code_challenge_method': kw.get('code_challenge_method') or '',
            'resource': kw.get('resource') or '', 'scope': kw.get('scope') or 'mcp',
            'response_type': kw.get('response_type') or '',
        }
        error = None
        if params['response_type'] != 'code':
            error = 'unsupported_response_type'
        elif params['code_challenge_method'] != 'S256' or not re.fullmatch(r'[A-Za-z0-9_-]{43}', params['code_challenge']):
            error = 'invalid_request'
        elif params['resource'] and params['resource'].rstrip('/') not in (f'{self._base_url()}/mcp', self._base_url()):
            error = 'invalid_target'
        if error:
            return client, params, self._redirect_back(params, error=error)
        return client, params, None

    def _redirect_back(self, params, **values):
        query = dict(values, iss=self._base_url())
        if params.get('state'):
            query['state'] = params['state']
        sep = '&' if '?' in params['redirect_uri'] else '?'
        return request.redirect(params['redirect_uri'] + sep + urlencode(query), code=302, local=False)

    @http.route('/mcp/oauth/authorize', type='http', auth='user', methods=['GET'], website=True, sitemap=False)
    def authorize(self, **kw):
        client, params, error = self._authorize_params(kw)
        if error:
            return error
        return request.render('webdoo_mcp.oauth_consent', {
            'client': client, 'params': params, 'user': request.env.user,
            'redirect_host': urlsplit(params['redirect_uri']).netloc or urlsplit(params['redirect_uri']).scheme,
        }, headers={'X-Frame-Options': 'DENY', 'Content-Security-Policy': "frame-ancestors 'none'"})

    @http.route('/mcp/oauth/authorize', type='http', auth='user', methods=['POST'], website=True, sitemap=False)
    def authorize_post(self, decision=None, **kw):
        client, params, error = self._authorize_params(kw)
        if error:
            return error
        if decision != 'allow':
            return self._redirect_back(params, error='access_denied')
        code = request.env['webdoo.mcp.oauth.code']._issue(
            client, request.env.user, params['redirect_uri'], params['code_challenge'], params['resource'])
        return self._redirect_back(params, code=code)

    @http.route('/mcp/oauth/token', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def token(self, **kw):
        client = request.env['webdoo.mcp.oauth.client'].sudo().search(
            [('client_id', '=', kw.get('client_id') or '')], limit=1)
        if not client:
            return _oauth_error('invalid_client', status=401)
        grant = kw.get('grant_type')
        if grant == 'authorization_code':
            user = request.env['webdoo.mcp.oauth.code']._redeem(
                kw.get('code'), client, kw.get('redirect_uri') or '', kw.get('code_verifier'))
            if not user:
                return _oauth_error('invalid_grant')
            return _json(request.env['webdoo.mcp.token']._issue_pair(client, user))
        if grant == 'refresh_token':
            pair = request.env['webdoo.mcp.token']._rotate(kw.get('refresh_token'), client)
            return _json(pair) if pair else _oauth_error('invalid_grant')
        return _oauth_error('unsupported_grant_type')

    @http.route('/mcp/oauth/revoke', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def revoke(self, **kw):
        request.env['webdoo.mcp.token']._revoke(kw.get('token'))
        return _json({})

    # ------------------------------------------------------------------
    # MCP
    # ------------------------------------------------------------------
    def _unauthorized(self, description='authentication required'):
        metadata = f'{self._base_url()}/.well-known/oauth-protected-resource'
        return _json({'error': 'invalid_token', 'error_description': description}, status=401, headers={
            'WWW-Authenticate': f'Bearer resource_metadata="{metadata}", scope="mcp"'})

    def _authenticate(self):
        header = request.httprequest.headers.get('Authorization') or ''
        match = re.match(r'^Bearer\s+(\S+)$', header, re.IGNORECASE)
        if not match:
            return None, None
        token = match.group(1)
        user, client = request.env['webdoo.mcp.token']._authenticate(token)
        if user:
            return user, client
        uid = request.env['res.users.apikeys'].sudo()._check_credentials(scope='mcp', key=token)
        if uid:
            user = request.env['res.users'].sudo().browse(uid)
            return (user, None) if user.active else (None, None)
        return None, None

    def _origin_ok(self):
        """Protección contra DNS rebinding: un Origin, si viene, debe ser este host."""
        origin = request.httprequest.headers.get('Origin')
        if not origin:
            return True
        return urlsplit(origin).netloc == urlsplit(self._base_url()).netloc

    @http.route('/mcp', type='http', auth='public', methods=['GET', 'POST', 'DELETE'],
                csrf=False, save_session=False, website=False)
    def mcp(self):
        if request.httprequest.method != 'POST':
            return request.make_response('', headers=[('Allow', 'POST')], status=405)
        if not self._origin_ok():
            return _json({'error': 'forbidden origin'}, status=403)
        user, client = self._authenticate()
        if not user:
            return self._unauthorized()
        if (request.httprequest.content_length or 0) > MAX_BODY:
            return _json({'error': 'request too large'}, status=413)
        try:
            message = json.loads(request.httprequest.get_data(as_text=True))
        except ValueError:
            return _json(self._error(None, PARSE_ERROR, 'parse error'), status=400)
        if not isinstance(message, dict) or message.get('jsonrpc') != '2.0' or 'method' not in message:
            # JSON-RPC por lotes no existe desde la revisión 2025-06-18.
            return _json(self._error(None, INVALID_REQUEST, 'invalid request'), status=400)
        if not isinstance(message.get('params') or {}, dict):
            return _json(self._error(message.get('id'), INVALID_PARAMS, 'params must be an object'), status=400)
        modern, error = self._protocol_era(message)
        if error:
            return _json(error, status=400)
        if 'id' not in message:
            return request.make_response('', status=202)  # notificación
        request.update_env(user=user.id, context=dict(request.env.context, lang=user.lang))
        if not modern:
            return _json(self._dispatch(request.env, client, message))
        answer = self._dispatch_modern(request.env, client, message)
        unknown = answer.get('error', {}).get('code') == METHOD_NOT_FOUND
        return _json(answer, status=404 if unknown else 200)

    def _error(self, msg_id, code, text, data=None):
        error = {'code': code, 'message': text}
        if data:
            error['data'] = data
        return {'jsonrpc': '2.0', 'id': msg_id, 'error': error}

    def _protocol_era(self, message):
        """``(modern, error)``: whether the request follows revision 2026-07-28
        (its version comes in ``_meta``) or an older one, and the JSON-RPC error
        if its version is unknown or its headers do not match its body."""
        headers, msg_id = request.httprequest.headers, message.get('id')
        params = message.get('params') or {}
        meta = params.get('_meta') if isinstance(params.get('_meta'), dict) else {}
        declared, header = meta.get(f'{META}protocolVersion'), headers.get('MCP-Protocol-Version')
        for version in (declared, header):
            if version and version not in PROTOCOL_VERSIONS:
                return False, self._error(msg_id, UNSUPPORTED_VERSION, 'Unsupported protocol version',
                                          {'supported': list(PROTOCOL_VERSIONS), 'requested': version})
        if MODERN_VERSION not in (declared, header):
            return False, None
        if 'id' not in message:
            return True, None  # the headers of notifications are not defined
        expected = {'MCP-Protocol-Version': declared, 'Mcp-Method': message['method']}
        if message['method'] in NAMED_METHODS:
            expected['Mcp-Name'] = params.get('name')
        for name, value in expected.items():
            sent = _header_value(headers.get(name))
            if not value or sent != value:
                return True, self._error(msg_id, HEADER_MISMATCH,
                                         f'Header mismatch: {name} header value {sent!r} does not match body value {value!r}')
        return True, None

    def _server_info(self, env):
        version = env['ir.module.module'].sudo().search([('name', '=', 'webdoo_mcp')]).latest_version or ''
        return {'name': SERVER_NAME, 'title': 'Webdoo', 'version': version}

    def _dispatch_modern(self, env, client, message):
        method = message['method']
        if method in ('initialize', 'ping'):
            return self._error(message['id'], METHOD_NOT_FOUND, f'method not found: {method}')
        if method == 'server/discover':
            answer = {'jsonrpc': '2.0', 'id': message['id'], 'result': {
                'supportedVersions': list(PROTOCOL_VERSIONS), 'capabilities': {'tools': {}, 'prompts': {}},
                'instructions': INSTRUCTIONS}}
        else:
            answer = self._dispatch(env, client, message)
        if 'result' in answer:
            answer['result'].update(resultType='complete', _meta={f'{META}serverInfo': self._server_info(env)})
            if method in CACHEABLE_METHODS:
                # what a user sees depends on their permissions
                answer['result'].update(ttlMs=CACHE_MS, cacheScope='private')
        return answer

    def _dispatch(self, env, client, message):
        msg_id, method, params = message['id'], message['method'], message.get('params') or {}
        if method == 'initialize':
            asked = params.get('protocolVersion')
            return {'jsonrpc': '2.0', 'id': msg_id, 'result': {
                'protocolVersion': asked if asked in LEGACY_VERSIONS else LEGACY_VERSIONS[0],
                'capabilities': {'tools': {'listChanged': False}, 'prompts': {'listChanged': False}},
                'serverInfo': self._server_info(env),
                'instructions': INSTRUCTIONS,
            }}
        if method == 'ping':
            return {'jsonrpc': '2.0', 'id': msg_id, 'result': {}}
        if method == 'tools/list':
            tools = env['webdoo.mcp.policy']._allowed_tools(env.user)
            return {'jsonrpc': '2.0', 'id': msg_id, 'result': {
                'tools': [tool.to_mcp() for _name, tool in sorted(tools.items())]}}
        if method == 'tools/call':
            return self._call_tool(env, client, msg_id, params)
        if method == 'prompts/list':
            prompts = installed_prompts(env)
            return {'jsonrpc': '2.0', 'id': msg_id, 'result': {
                'prompts': [prompt.to_mcp() for _name, prompt in sorted(prompts.items())]}}
        if method == 'prompts/get':
            prompt = installed_prompts(env).get(params.get('name'))
            if not prompt:
                return self._error(msg_id, INVALID_PARAMS, f"unknown prompt: {params.get('name')}")
            arguments = {k: v for k, v in (params.get('arguments') or {}).items()
                         if k in {a['name'] for a in prompt.arguments} and isinstance(v, str)}
            text = prompt.func(env, **arguments)
            return {'jsonrpc': '2.0', 'id': msg_id, 'result': {
                'description': prompt.description,
                'messages': [{'role': 'user', 'content': {'type': 'text', 'text': text}}]}}
        return self._error(msg_id, METHOD_NOT_FOUND, f'method not found: {method}')

    def _call_tool(self, env, client, msg_id, params):
        name, arguments = params.get('name'), params.get('arguments') or {}
        tool = env['webdoo.mcp.policy']._allowed_tools(env.user).get(name)
        if not isinstance(tool, Tool):
            return self._error(msg_id, INVALID_PARAMS, f'unknown tool: {name}')
        errors = validate_arguments(tool.schema, arguments)
        if errors:
            return self._error(msg_id, INVALID_PARAMS, '; '.join(errors))
        started = time.monotonic()
        error = None
        try:
            env['webdoo.mcp.policy']._check(env.user, tool, arguments)
            with env.cr.savepoint():
                result = tool.func(env, **arguments)
                env.flush_all()
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise  # Odoo runs the whole request again, as it does for the web client
        except psycopg2.IntegrityError as e:
            error = env._("The operation cannot be completed: %s", env['base']._sql_error_to_message(e))
        except (AccessDenied, AccessError) as e:
            error = f'Access denied: {e}'
        except (UserError, ValidationError, MissingError, ValueError, KeyError, TypeError) as e:
            error = str(e) or e.__class__.__name__
        except Exception:
            _logger.exception("MCP tool %s failed", name)
            error = 'Internal error'
        env['webdoo.mcp.call'].sudo().create({
            'user_id': env.user.id, 'client_id': client.id if client else False, 'tool': name,
            'ok': error is None, 'error': (error or '')[:500] or False,
            'duration_ms': int((time.monotonic() - started) * 1000),
        })
        if error is not None:
            return {'jsonrpc': '2.0', 'id': msg_id, 'result': {
                'content': [{'type': 'text', 'text': error}], 'isError': True}}
        structured = result if isinstance(result, dict) else {'result': result}
        text = json.dumps(structured, default=json_default, ensure_ascii=False)
        return {'jsonrpc': '2.0', 'id': msg_id, 'result': {
            'content': [{'type': 'text', 'text': text}],
            'structuredContent': json.loads(text),
            'isError': False,
        }}
