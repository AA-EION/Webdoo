# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas MCP del motor de IA: el agente conectado toma y completa las
tareas de IA que Webdoo deja en cola (modo "Mi agente de IA")."""
from odoo.addons.webdoo_mcp.tools import mcp_tool
from odoo.addons.webdoo_mcp.prompts import mcp_prompt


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


@mcp_tool('ai_complete_task', module='webdoo_ai', title="Complete an AI task",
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
