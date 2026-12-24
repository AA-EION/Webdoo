# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Registro de herramientas MCP.

Un módulo declara una herramienta así::

    from odoo.addons.webdoo_mcp.tools import mcp_tool

    @mcp_tool('blog_publish_post',
              description="Publish a blog post.",
              schema={'type': 'object', 'properties': {'post_id': {'type': 'integer'}},
                      'required': ['post_id']})
    def blog_publish_post(env, post_id):
        post = env['blog.post'].browse(post_id)
        post.website_published = True
        return {'id': post.id, 'url': post.website_url}

La función recibe un ``env`` del usuario que llama (sus permisos y reglas de
registro se aplican) y los argumentos ya validados contra ``schema``. Lo que
devuelve debe poderse serializar a JSON.

``gates`` marca lo delicado de la herramienta; la política del usuario debe
permitir cada uno:

* ``code``: cambia código que se ejecuta o se sirve (vistas QWeb, acciones de
  servidor, código personalizado del sitio, assets).
* ``secrets``: lee o escribe tokens, contraseñas o parámetros de sistema.
* ``irreversible``: borra, desinstala o hace algo que no se puede deshacer.
* ``files``: sube o descarga archivos.
* ``users``: cambia usuarios, grupos o permisos.
* ``money``: devuelve, cobra, captura o anula pagos, o envía dinero.

A module can add its own: a boolean field ``gate_<name>`` on
``webdoo.mcp.policy``, whose label and help are what the administrator reads,
shown in the policy views (group ``gates`` of the form). A tool that names a
gate this Webdoo does not have is never offered nor run. The models that the
generic record tools must not touch without a gate are declared with
``register_gate_models``.

Una herramienta solo aparece si su módulo está instalado.
"""
import re
from dataclasses import dataclass, field

GATES = ('code', 'secrets', 'irreversible', 'files', 'users', 'money')   # Webdoo's own
GATE_RE = re.compile(r'[a-z][a-z0-9_]*')
GATE_MODELS = {}  # gate -> models that need it in create_record, update_records, call_method...
TOOLS = {}


def register_gate_models(gate, *models):
    """Changing ``models`` with the generic record tools needs ``gate``."""
    GATE_MODELS.setdefault(gate, set()).update(models)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict
    func: object
    module: str
    gates: frozenset = field(default_factory=frozenset)
    readonly: bool = False
    dynamic_gates: object = None  # callable(env, arguments) -> iterable de gates extra
    title: str = ''

    def required_gates(self, env, arguments):
        gates = set(self.gates)
        if self.dynamic_gates:
            gates.update(self.dynamic_gates(env, arguments) or ())
        return gates

    def to_mcp(self):
        data = {
            'name': self.name,
            'description': self.description,
            'inputSchema': self.schema,
            'annotations': {
                'readOnlyHint': self.readonly,
                'destructiveHint': bool(self.gates & {'irreversible', 'money'}),
            },
        }
        if self.title:
            data['title'] = self.title
            data['annotations']['title'] = self.title
        return data


def _module_of(func):
    parts = func.__module__.split('.')
    if len(parts) > 2 and parts[:2] == ['odoo', 'addons']:
        return parts[2]
    raise ValueError(f"cannot infer the module of {func.__module__}; pass module=")


def mcp_tool(name, *, description, schema=None, gates=(), readonly=False,
             module=None, dynamic_gates=None, title=''):
    """Registra ``func`` como herramienta MCP (ver el docstring del paquete)."""
    invalid = [gate for gate in gates if not GATE_RE.fullmatch(gate)]
    if invalid:
        raise ValueError(f"invalid gates for {name}: {invalid}")

    def decorator(func):
        TOOLS[name] = Tool(
            name=name,
            description=description,
            schema=schema or {'type': 'object', 'properties': {}},
            func=func,
            module=module or _module_of(func),
            gates=frozenset(gates),
            readonly=readonly,
            dynamic_gates=dynamic_gates,
            title=title,
        )
        return func
    return decorator


def installed_tools(env):
    """Herramientas cuyo módulo está instalado en esta base de datos."""
    installed = _installed_modules(env)
    return {name: t for name, t in TOOLS.items() if t.module in installed}


def _installed_modules(env):
    env.cr.execute("SELECT name FROM ir_module_module WHERE state = 'installed'")
    return {name for name, in env.cr.fetchall()}


# Herramientas propias de Webdoo
from . import (
    admin,  # noqa: E402
    apps,  # noqa: E402
    blocks,  # noqa: E402
    core,  # noqa: E402
    design,  # noqa: E402
    forms,  # noqa: E402
    media,  # noqa: E402
    modules,  # noqa: E402
    settings,  # noqa: E402
    site,  # noqa: E402
    website,  # noqa: E402
)
