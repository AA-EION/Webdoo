# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas MCP del motor de IA: el agente conectado toma y completa las
tareas de IA que Webdoo deja en cola (modo "Mi agente de IA")."""
from odoo.addons.webdoo_mcp.prompts import mcp_prompt
from odoo.addons.webdoo_mcp.tools import mcp_tool
from odoo.addons.webdoo_mcp.tools.core import write_gates


@mcp_tool('ai_list_tasks', module='webdoo_ai', readonly=True, title="Pending AI tasks",
          description="AI work Webdoo is waiting for: write texts, translate, optimize pages. Each task has a "
                      "prompt and instructions; do the work, then call ai_complete_task with the result. "
                      "Tasks of kind 'optimize' are done with the website tools and completed with a summary.",
          schema={'type': 'object', 'properties': {
              'state': {'type': 'string', 'enum': ['pending', 'done', 'cancelled'], 'default': 'pending'},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 20}}})
def ai_list_tasks(env, state='pending', limit=20):
    tasks = env['webdoo.ai.task'].search([('state', '=', state)], limit=limit)
    return {'tasks': [t._as_dict() for t in tasks],
            'pending': env['webdoo.ai.task'].search_count([('state', '=', 'pending')])}


def _task_gates(env, args):
    """Delivering a task writes on its record: it needs what writing there needs."""
    task = env['webdoo.ai.task'].browse(args.get('task_id')).exists()
    if not (task and task.res_model and task.field_name):
        return set()
    return write_gates(env, {'model': task.res_model, 'values': {task.field_name: ''}})


@mcp_tool('ai_complete_task', module='webdoo_ai', dynamic_gates=_task_gates, title="Complete an AI task",
          description="Deliver the result of an AI task. If the task applies to a record field, Webdoo writes "
                      "the result there (HTML is sanitized).",
          schema={'type': 'object', 'properties': {
              'task_id': {'type': 'integer'},
              'result': {'type': 'string', 'description': "The text, translation or a summary of what was done"}},
              'required': ['task_id', 'result']})
def ai_complete_task(env, task_id, result):
    task = env['webdoo.ai.task'].browse(task_id).exists()
    if not task:
        raise ValueError(f"task {task_id} not found")
    task.action_complete(result)
    return task._as_dict(full=True)


@mcp_tool('ai_cancel_task', module='webdoo_ai', title="Cancel an AI task",
          description="Cancel an AI task that should not be done.",
          schema={'type': 'object', 'properties': {'task_id': {'type': 'integer'}}, 'required': ['task_id']})
def ai_cancel_task(env, task_id):
    task = env['webdoo.ai.task'].browse(task_id).exists()
    if not task:
        raise ValueError(f"task {task_id} not found")
    task.action_cancel()
    return task._as_dict(full=True)


@mcp_prompt('webdoo_ai_tasks', module='webdoo_ai', title="Do the pending Webdoo AI tasks",
            description="Work through the AI tasks this Webdoo site is waiting for.")
def prompt_ai_tasks(env):
    count = env['webdoo.ai.task'].search_count([('state', '=', 'pending')])
    return (f"This Webdoo website has {count} pending AI tasks. Call ai_list_tasks, then do each task: "
            "write or translate what it asks and deliver it with ai_complete_task; for 'optimize' tasks, "
            "use the website tools to edit the pages, then complete the task with a short summary. "
            "Keep the site's language and tone, never invent prices, phones or addresses.")


@mcp_prompt('webdoo_optimize_site', module='webdoo_ai', title="Optimize my website",
            description="Review every page and improve texts, SEO and image descriptions.",
            arguments=[{'name': 'focus', 'description': "What to improve first (optional)", 'required': False}])
def prompt_optimize_site(env, focus=''):
    website = (env.website or env['website'].search([], limit=1))
    return (f"Optimize the Webdoo website \"{website.name}\". List its pages with the website tools, read each "
            "one and improve: clear titles and paragraphs for the business, calls to action, SEO title and "
            "meta description, and alt text for every image. Run the site health check if it is available "
            "and fix what it reports. Keep the layout. "
            + (f"Focus first on: {focus}." if focus else ""))


# -- Configuración del motor de IA ----------------------------------------------------

ENGINE_FIELDS = ['mode', 'api_provider', 'oauth_provider', 'provider', 'base_url', 'account', 'connected',
                 'status', 'last_error', 'pending_task_count', 'mcp_url']


def _engine_data(engine):
    from . import providers as P
    data = engine.read(ENGINE_FIELDS)[0]
    data['model'] = engine.model_id.model or False
    data['api_key_set'] = bool(engine.sudo().api_key)
    data['pexels_api_key_set'] = bool(engine.sudo().pexels_api_key)
    data['modes'] = {'none': 'Not configured', 'mcp': 'Your own AI agent connected through MCP',
                     'oauth': 'Sign in with an AI account', 'api': 'API key'}
    data['api_providers'] = dict(P.provider_selection('api'))
    data['oauth_providers'] = dict(P.provider_selection('oauth'))
    return data


@mcp_tool('ai_get_engine', module='webdoo_ai', readonly=True, title="AI engine",
          description="How Webdoo uses AI for its own features (write texts, translate, generate pages): your "
                      "agent through MCP, an AI account (OAuth) or an API key, with the provider, model and "
                      "connection status. Secrets are reported as set or not set.")
def ai_get_engine(env):
    return _engine_data(env['webdoo.ai.engine']._get().with_env(env))


def _engine_gates(args):
    # base_url too: the saved API key is sent to that address.
    return {'secrets'} if {'api_key', 'pexels_api_key', 'base_url'} & {k for k, v in args.items() if v} else set()


@mcp_tool('ai_set_engine', module='webdoo_ai', title="Set up the AI engine",
          dynamic_gates=lambda env, args: _engine_gates(args),
          description="Choose how Webdoo uses AI: mode 'mcp' (your agent does the AI tasks through ai_list_tasks), "
                      "'api' (api_provider and api_key; the model list is fetched automatically), 'oauth' "
                      "(oauth_provider; the user must finish the sign-in in the browser at the returned URL) or "
                      "'none'. model is a model id of the provider (ai_list_models). Optionally a Pexels key for "
                      "stock photos.",
          schema={'type': 'object', 'properties': {
              'mode': {'type': 'string', 'enum': ['none', 'mcp', 'oauth', 'api']},
              'api_provider': {'type': 'string'}, 'oauth_provider': {'type': 'string'},
              'api_key': {'type': 'string'}, 'base_url': {'type': 'string', 'description': 'Ollama or another '
                                                                                         'OpenAI-compatible API'},
              'model': {'type': 'string'}, 'pexels_api_key': {'type': 'string'},
              'test': {'type': 'boolean', 'default': False, 'description': 'Send a test prompt after saving'}}})
def ai_set_engine(env, model=None, test=False, **values):
    engine = env['webdoo.ai.engine']._get().with_env(env)
    values = {k: v for k, v in values.items() if v is not None}
    engine.write(values)
    result = {}
    if model:
        record = env['webdoo.ai.model'].search([('provider', '=', engine.provider), ('model', '=', model)], limit=1)
        if not record:
            engine._refresh_models()
            record = env['webdoo.ai.model'].search([('provider', '=', engine.provider), ('model', '=', model)], limit=1)
        if not record:
            raise ValueError(f"model {model!r} not offered by {engine.provider}; see ai_list_models")
        engine.model_id = record
    if engine.mode == 'oauth' and not engine.connected:
        result['sign_in_url'] = engine.action_oauth_start()['url']
    if test:
        try:
            result['test_answer'] = (engine.generate("Reply with the single word: ready", max_tokens=20,
                                                     queue=False) or '').strip()[:80]
        except Exception as e:  # noqa: BLE001
            result['test_error'] = str(e)
    result['engine'] = _engine_data(engine)
    return result


@mcp_tool('ai_list_models', module='webdoo_ai', title="AI models",
          description="Models offered by the configured AI provider, fetched again from the provider when "
                      "refresh is true.",
          schema={'type': 'object', 'properties': {'refresh': {'type': 'boolean', 'default': False},
                                                   'search': {'type': 'string'}}})
def ai_list_models(env, refresh=False, search=None):
    engine = env['webdoo.ai.engine']._get().with_env(env)
    if refresh:
        engine._refresh_models()
    domain = [('provider', '=', engine.provider)]
    if search:
        domain += ['|', ('model', 'ilike', search), ('name', 'ilike', search)]
    return {'provider': engine.provider, 'current': engine.model_id.model or False,
            'models': env['webdoo.ai.model'].search_read(domain, ['model', 'name'], limit=300)}


@mcp_tool('ai_sign_out', module='webdoo_ai', gates=('secrets',), title="Sign out of the AI account",
          description="Forget the AI account tokens (and the API key in OAuth mode).")
def ai_sign_out(env):
    engine = env['webdoo.ai.engine']._get().with_env(env)
    engine.action_sign_out()
    return _engine_data(engine)
