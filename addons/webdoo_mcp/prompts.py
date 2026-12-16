# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Registro de prompts MCP.

Un módulo ofrece un prompt (una tarea lista para que el agente la ejecute con
las herramientas de Webdoo) así::

    from odoo.addons.webdoo_mcp.prompts import mcp_prompt

    @mcp_prompt('blog_write_post', title="Write a blog post",
                description="Draft a post about a topic.",
                arguments=[{'name': 'topic', 'required': True}])
    def blog_write_post(env, topic):
        return f"Write a blog post about {topic} with blog_create_post..."

La función devuelve el texto del mensaje del usuario. Un prompt solo aparece
si su módulo está instalado.
"""
from dataclasses import dataclass, field

PROMPTS = {}


@dataclass(frozen=True)
class Prompt:
    name: str
    description: str
    func: object
    module: str
    title: str = ''
    arguments: tuple = field(default_factory=tuple)

    def to_mcp(self):
        data = {'name': self.name, 'description': self.description,
                'arguments': [dict(a) for a in self.arguments]}
        if self.title:
            data['title'] = self.title
        return data


def mcp_prompt(name, *, description, title='', arguments=(), module=None):
    def decorator(func):
        from . import tools
        PROMPTS[name] = Prompt(name=name, description=description, func=func,
                               module=module or tools._module_of(func), title=title,
                               arguments=tuple(arguments))
        return func
    return decorator


def installed_prompts(env):
    from .tools import _installed_modules
    installed = _installed_modules(env)
    return {name: p for name, p in PROMPTS.items() if p.module in installed}
