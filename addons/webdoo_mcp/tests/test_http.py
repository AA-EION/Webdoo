# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import re
from datetime import timedelta
from urllib.parse import parse_qs, urlencode, urlsplit

from odoo import fields
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.webdoo_mcp.controllers.main import redirect_matches, valid_redirect_uri
from odoo.addons.webdoo_mcp.models.webdoo_mcp import pkce_s256

VERIFIER = 'v' * 20 + 'erifier-' + 'x' * 30
REDIRECT = 'http://127.0.0.1:33418/callback'


@tagged('post_install', '-at_install')
class TestWebdooMcpHttp(HttpCase):

    def _post_json(self, url, payload, token=None, headers=None):
        all_headers = {'Content-Type': 'application/json', **(headers or {})}
        if token:
            all_headers['Authorization'] = f'Bearer {token}'
        return self.url_open(url, data=json.dumps(payload), headers=all_headers)

    def _rpc(self, token, method, params=None, msg_id=1):
        response = self._post_json('/mcp', {'jsonrpc': '2.0', 'id': msg_id, 'method': method, 'params': params or {}}, token)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _register(self, redirect=REDIRECT):
        response = self._post_json('/mcp/oauth/register', {'client_name': 'Test agent', 'redirect_uris': [redirect]})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()['client_id']

    def _authorize(self, client_id, login='admin', password='admin', state='xyz'):
        self.authenticate(login, password)
        params = {
            'response_type': 'code', 'client_id': client_id, 'redirect_uri': REDIRECT, 'state': state,
            'code_challenge': pkce_s256(VERIFIER), 'code_challenge_method': 'S256',
        }
        page = self.url_open('/mcp/oauth/authorize?' + urlencode(params))
        self.assertEqual(page.status_code, 200)
        self.assertIn('Test agent', page.text)
        csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.text).group(1)
        response = self.url_open('/mcp/oauth/authorize', data=dict(params, decision='allow', csrf_token=csrf),
                                 allow_redirects=False)
        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlsplit(response.headers['Location']).query)
        self.assertEqual(query['state'], [state])
        self.logout()
        return query['code'][0]

    def _token(self, **data):
        return self.url_open('/mcp/oauth/token', data=data)

    def _full_flow(self):
        client_id = self._register()
        code = self._authorize(client_id)
        response = self._token(grant_type='authorization_code', code=code, client_id=client_id,
                               redirect_uri=REDIRECT, code_verifier=VERIFIER)
        self.assertEqual(response.status_code, 200, response.text)
        return client_id, code, response.json()

    def test_metadata_and_unauthorized(self):
        meta = self.url_open('/.well-known/oauth-protected-resource').json()
        self.assertTrue(meta['resource'].endswith('/mcp'))
        server = self.url_open('/.well-known/oauth-authorization-server').json()
        self.assertEqual(server['code_challenge_methods_supported'], ['S256'])
        self.assertIn('registration_endpoint', server)
        response = self._post_json('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})
        self.assertEqual(response.status_code, 401)
        self.assertIn('resource_metadata=', response.headers['WWW-Authenticate'])
        self.assertEqual(self.url_open('/mcp').status_code, 405)

    def test_redirect_uri_rules(self):
        self.assertTrue(valid_redirect_uri('https://claude.ai/api/mcp/auth_callback'))
        self.assertTrue(valid_redirect_uri('http://localhost:6274/callback'))
        self.assertTrue(valid_redirect_uri('cursor://anysphere.cursor-retrieval/oauth/callback'))
        for bad in ('http://evil.example/cb', 'javascript:alert(1)', 'https://a.example/cb#frag', 'data:text/html,x'):
            self.assertFalse(valid_redirect_uri(bad), bad)
        self.assertTrue(redirect_matches(['http://127.0.0.1/callback'], 'http://127.0.0.1:5555/callback'))
        self.assertFalse(redirect_matches(['https://a.example/cb'], 'https://a.example/cb2'))
        response = self._post_json('/mcp/oauth/register', {'redirect_uris': ['http://evil.example/cb']})
        self.assertEqual(response.status_code, 400)

    def test_oauth_flow_and_tools(self):
        client_id, code, tokens = self._full_flow()
        access = tokens['access_token']
        # Un código sirve una sola vez.
        again = self._token(grant_type='authorization_code', code=code, client_id=client_id,
                            redirect_uri=REDIRECT, code_verifier=VERIFIER)
        self.assertEqual(again.json()['error'], 'invalid_grant')

        init = self._rpc(access, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                                'clientInfo': {'name': 't', 'version': '1'}})
        self.assertEqual(init['result']['protocolVersion'], '2025-06-18')
        names = {t['name'] for t in self._rpc(access, 'tools/list')['result']['tools']}
        self.assertIn('website_create_page', names)
        result = self._rpc(access, 'tools/call', {'name': 'server_info', 'arguments': {}})['result']
        self.assertFalse(result['isError'])
        self.assertEqual(result['structuredContent']['product'], 'Webdoo')
        bad = self._rpc(access, 'tools/call', {'name': 'search_read', 'arguments': {'model': 'res.partner', 'nope': 1}})
        self.assertEqual(bad['error']['code'], -32602)
        failing = self._rpc(access, 'tools/call', {'name': 'search_read', 'arguments': {'model': 'no.such.model'}})
        self.assertTrue(failing['result']['isError'])
        self.assertEqual(self.env['webdoo.mcp.call'].search_count([('tool', '=', 'search_read'), ('ok', '=', False)]), 1)

        # Refresh: rota, y reutilizar el viejo revoca la familia.
        refreshed = self._token(grant_type='refresh_token', refresh_token=tokens['refresh_token'], client_id=client_id).json()
        self.assertIn('access_token', refreshed)
        reuse = self._token(grant_type='refresh_token', refresh_token=tokens['refresh_token'], client_id=client_id)
        self.assertEqual(reuse.json()['error'], 'invalid_grant')
        response = self._post_json('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, refreshed['access_token'])
        self.assertEqual(response.status_code, 401, "the whole token family is revoked")

    def test_pkce_is_required(self):
        client_id = self._register()
        code = self._authorize(client_id)
        response = self._token(grant_type='authorization_code', code=code, client_id=client_id,
                               redirect_uri=REDIRECT, code_verifier='w' * 50)
        self.assertEqual(response.json()['error'], 'invalid_grant')

    def test_origin_and_batch(self):
        _client, _code, tokens = self._full_flow()
        response = self._post_json('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, tokens['access_token'],
                                   headers={'Origin': 'https://evil.example'})
        self.assertEqual(response.status_code, 403)
        response = self._post_json('/mcp', [{'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}], tokens['access_token'])
        self.assertEqual(response.status_code, 400)
        response = self._post_json('/mcp', {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, tokens['access_token'])
        self.assertEqual(response.status_code, 202)

    def test_internal_user_is_read_only_and_api_key(self):
        user = new_test_user(self.env, 'mcp_reader', groups='base.group_user')
        expires = fields.Datetime.now() + timedelta(days=1)
        key = self.env['res.users.apikeys'].with_user(user)._generate('mcp', 'agent', expires)
        names = {t['name'] for t in self._rpc(key, 'tools/list')['result']['tools']}
        self.assertIn('search_read', names)
        self.assertNotIn('create_record', names)
        denied = self._rpc(key, 'tools/call', {'name': 'create_record', 'arguments': {'model': 'res.partner', 'values': {'name': 'x'}}})
        self.assertEqual(denied['error']['code'], -32602)
        rpc_key = self.env['res.users.apikeys'].with_user(user)._generate('rpc', 'other', expires)
        response = self._post_json('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, rpc_key)
        self.assertEqual(response.status_code, 401, "keys of another scope are refused")

    def _modern(self, token, method, params=None, meta_version='2026-07-28', **headers):
        meta = {'io.modelcontextprotocol/protocolVersion': meta_version,
                'io.modelcontextprotocol/clientCapabilities': {}}
        all_headers = {'MCP-Protocol-Version': '2026-07-28', 'Mcp-Method': method, **headers}
        return self._post_json('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': method,
                                        'params': dict(params or {}, _meta=meta)}, token,
                               {k: v for k, v in all_headers.items() if v is not None})

    def test_revision_2026_07_28(self):
        """No handshake: version in ``_meta``, mirrored headers, ``server/discover``."""
        admin = self.env.ref('base.user_admin')
        key = self.env['res.users.apikeys'].with_user(admin)._generate(
            'mcp', 'agent', fields.Datetime.now() + timedelta(days=1))
        discover = self._modern(key, 'server/discover').json()['result']
        self.assertEqual(discover['supportedVersions'][0], '2026-07-28')
        self.assertEqual(discover['resultType'], 'complete')
        self.assertEqual(discover['_meta']['io.modelcontextprotocol/serverInfo']['name'], 'webdoo')
        tools = self._modern(key, 'tools/list').json()['result']
        self.assertEqual(tools['cacheScope'], 'private')
        self.assertIn('server_info', {t['name'] for t in tools['tools']})
        call = {'name': 'server_info', 'arguments': {}}
        self.assertFalse(self._modern(key, 'tools/call', call, **{'Mcp-Name': 'server_info'}).json()['result']['isError'])
        encoded = {'Mcp-Name': '=?base64?c2VydmVyX2luZm8=?='}
        self.assertEqual(self._modern(key, 'tools/call', call, **encoded).status_code, 200)

        for headers in ({'Mcp-Name': 'other'}, {}, {'Mcp-Name': 'server_info', 'Mcp-Method': 'tools/list'},
                        {'Mcp-Name': 'server_info', 'MCP-Protocol-Version': None}):
            with self.subTest(headers=headers):
                response = self._modern(key, 'tools/call', call, **headers)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['error']['code'], -32020)
        response = self._modern(key, 'tools/list', meta_version='2999-01-01', **{'MCP-Protocol-Version': '2999-01-01'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error']['code'], -32022)
        self.assertIn('2025-11-25', response.json()['error']['data']['supported'])
        response = self._modern(key, 'initialize')
        self.assertEqual((response.status_code, response.json()['error']['code']), (404, -32601))
