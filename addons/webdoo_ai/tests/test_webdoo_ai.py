# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
from unittest.mock import patch

from requests import RequestException

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.webdoo_ai import providers as P
from odoo.addons.webdoo_ai.models.webdoo_ai_engine import AIQueued


class FakeResponse:
    def __init__(self, data=None, status=200, lines=None, headers=None):
        self._data, self.status_code, self._lines = data, status, lines or []
        self.headers = headers or {'content-type': 'application/json'}
        self.text = json.dumps(data) if data is not None else ''

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        return self._data

    def raise_for_status(self):
        if not self.ok:
            raise RequestException(str(self.status_code))

    def iter_lines(self, decode_unicode=False):
        return iter(self._lines)


@tagged('post_install', '-at_install')
class TestWebdooAi(TransactionCase):

    def setUp(self):
        super().setUp()
        self.engine = self.env['webdoo.ai.engine']._get()
        # Tests start from an engine that is not configured, whatever the database has.
        self.engine.sudo().write({'mode': 'none', 'model_id': False, 'base_url': False, 'api_key': False,
                                  'access_token': False, 'refresh_token': False, 'account': False})

    def test_industries_are_local(self):
        result = self.env['website']._website_api_rpc('/api/website/1/configurator/industries', {})
        self.assertGreater(len(result['industries']), 50)
        self.assertTrue(all({'id', 'label'} <= set(i) for i in result['industries']))

    def test_no_engine(self):
        with self.assertRaises(UserError):
            self.env['webdoo.ai.engine'].generate("hello")
        with self.assertRaises(RequestException):
            self.env['website']._OLG_api_rpc('/api/olg/1/chat', {'prompt': 'x'})

    def test_mcp_mode_queues_tasks(self):
        self.engine.mode = 'mcp'
        page = self.env['website.page'].search([], limit=1)
        queued = []
        Engine = type(self.env['webdoo.ai.engine'])
        original = Engine._queue_task
        with patch.object(Engine, '_queue_task', lambda s, vals: queued.append(original(s, vals)) or queued[-1]):
            with self.assertRaises(AIQueued):
                self.env['webdoo.ai.engine'].generate("Write a title", apply_to=(page, 'website_meta_title'))
        task = self.env['webdoo.ai.task'].create({k: v for k, v in [
            ('name', 'Write a title'), ('prompt', 'Write a title'), ('res_model', 'website.page'),
            ('res_id', page.id), ('field_name', 'website_meta_title')]})
        self.assertEqual(len(queued), 1)
        self.assertEqual(task.res_model, 'website.page')
        task.action_complete("A great title")
        self.assertEqual(task.state, 'done')
        self.assertEqual(page.website_meta_title, "A great title")
        # El configurador no deja tareas sueltas en modo MCP
        before = self.env['webdoo.ai.task'].search_count([])
        with self.assertRaises(RequestException):
            self.env['website']._OLG_api_rpc('/api/olg/1/chat', {'prompt': 'x'})
        self.assertEqual(self.env['webdoo.ai.task'].search_count([]), before)

    def test_api_mode_openai_compatible(self):
        models_response = FakeResponse({'data': [{'id': 'openai/gpt-5-mini', 'name': 'GPT-5 mini'},
                                                 {'id': 'meta/llama', 'name': 'Llama'}]})
        with patch.object(P.requests, 'get', return_value=models_response):
            self.engine.write({'mode': 'api', 'api_provider': 'openrouter', 'api_key': ' sk-test '})
        self.assertEqual(self.engine.sudo().api_key, 'sk-test')
        self.assertEqual(self.engine.model_id.model, 'openai/gpt-5-mini')
        self.assertTrue(self.engine.connected)
        answer = FakeResponse({'choices': [{'message': {'content': '{"Hello": "Hola"}'}}]})
        with patch.object(P.requests, 'post', return_value=answer) as post:
            data = self.env['website']._OLG_api_rpc('/api/olg/1/generate_placeholder',
                                                    {'placeholders': ['Hello'], 'lang': 'Spanish'})
        self.assertEqual(data, {'Hello': 'Hola'})
        body = json.loads(post.call_args.kwargs['data'])
        self.assertEqual(body['model'], 'openai/gpt-5-mini')
        self.assertEqual(post.call_args.kwargs['headers']['Authorization'], 'Bearer sk-test')

    def test_anthropic(self):
        with patch.object(P.requests, 'get', return_value=FakeResponse(
                {'data': [{'id': 'claude-sonnet-x', 'display_name': 'Claude Sonnet'}]})):
            self.engine.write({'mode': 'api', 'api_provider': 'anthropic', 'api_key': 'k'})
        with patch.object(P.requests, 'post', return_value=FakeResponse(
                {'content': [{'type': 'text', 'text': 'ready'}]})) as post:
            self.assertEqual(self.env['webdoo.ai.engine'].generate("hi", system="be brief"), 'ready')
        body = json.loads(post.call_args.kwargs['data'])
        self.assertEqual(body['system'], 'be brief')
        self.assertEqual(post.call_args.kwargs['headers']['x-api-key'], 'k')

    def test_chatgpt_plan_responses(self):
        self.engine.sudo().write({'mode': 'oauth', 'oauth_provider': 'chatgpt', 'access_token': 'tok'})
        self.engine.model_id = self.env['webdoo.ai.model'].create(
            {'provider': 'chatgpt', 'model': 'gpt-5', 'name': 'GPT-5'})
        lines = ['data: {"type": "response.output_text.delta", "delta": "Hel"}',
                 'data: {"type": "response.output_text.delta", "delta": "lo"}',
                 'data: {"type": "response.completed", "response": {}}']
        with patch.object(P.requests, 'post', return_value=FakeResponse({}, lines=lines)) as post:
            self.assertEqual(self.env['webdoo.ai.engine'].generate("hi", system="sys"), 'Hello')
        body = json.loads(post.call_args.kwargs['data'])
        self.assertIs(body['store'], False)
        self.assertIs(body['stream'], True)
        self.assertNotIn('temperature', body)
        self.assertTrue(body['input'][0]['content'].startswith('sys'))

    def test_chatgpt_sign_in_paste(self):
        self.engine.write({'mode': 'oauth', 'oauth_provider': 'chatgpt'})
        action = self.engine.action_oauth_start()
        self.assertIn('dynamic_agent_client', action['url'])
        self.assertIn('127.0.0.1%3A1455', action['url'])
        state = self.engine.sudo().oauth_state
        self.engine.chatgpt_return_url = f'http://127.0.0.1:1455/auth/callback?code=abc&state={state}&client_id=oaiapp_1'
        token = FakeResponse({'access_token': 'at', 'refresh_token': 'rt', 'expires_in': 3600,
                              'scope': 'openid chatgpt.tokens.use.direct'})
        models = FakeResponse({'models': [{'slug': 'gpt-5', 'display_name': 'GPT-5', 'visibility': 'list'},
                                          {'slug': 'hidden', 'visibility': 'hide'}]})
        with patch('odoo.addons.webdoo_ai.models.webdoo_ai_engine.requests.post', return_value=token) as post, \
                patch.object(P.requests, 'get', return_value=models):
            self.engine.action_chatgpt_finish()
        self.assertEqual(post.call_args.kwargs['data']['client_id'], 'oaiapp_1')
        self.assertEqual(self.engine.sudo().oauth_client_id, 'oaiapp_1')
        self.assertEqual(self.engine.model_id.model, 'gpt-5')
        self.assertTrue(self.engine.connected)

    def test_sign_in_rejects_wrong_state(self):
        self.engine.write({'mode': 'oauth', 'oauth_provider': 'openrouter'})
        self.engine.action_oauth_start()
        with self.assertRaises(UserError):
            self.engine._oauth_complete('openrouter', 'code', 'forged')


@tagged('post_install', '-at_install')
class TestWebdooAiAccess(TransactionCase):

    def test_portal_users_cannot_use_the_engine(self):
        portal = new_test_user(self.env, 'ai_portal', groups='base.group_portal')
        Engine = self.env['webdoo.ai.engine'].with_user(portal)
        for method, args in (('generate', ['hi']), ('generate_json', ['hi']), ('get_status', []), ('action_open', [])):
            with self.subTest(method=method), self.assertRaises(AccessError):
                getattr(Engine, method)(*args)

    def test_mcp_gates(self):
        """A task delivers with the permissions of what it writes, and the address
        that receives the API key counts as a secret."""
        try:
            from odoo.addons.webdoo_mcp.tools import TOOLS  # noqa: PLC0415
        except ImportError:
            self.skipTest("needs webdoo_mcp")
        task = self.env['webdoo.ai.task'].create({
            'name': 'x', 'prompt': 'x', 'res_model': 'res.users', 'res_id': self.env.uid, 'field_name': 'login'})
        gates = TOOLS['ai_complete_task'].required_gates(self.env, {'task_id': task.id, 'result': 'x'})
        self.assertIn('users', gates)
        gates = TOOLS['ai_set_engine'].required_gates(self.env, {'base_url': 'https://example.com'})
        self.assertIn('secrets', gates)
