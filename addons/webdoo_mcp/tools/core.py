# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas genéricas del ORM: cubren todo modelo de todo módulo instalado.

Corren con el ``env`` del usuario que llama, así que los permisos de acceso y
las reglas de registro de Webdoo se aplican igual que en el cliente web.
Los métodos se llaman con ``odoo.service.model.call_kw``, el mismo camino que
el JSON-RPC del cliente web: los métodos privados no se pueden llamar.
"""
import re

from odoo import release
from odoo.service.model import call_kw
from odoo.tools import webdoo_runtime
from odoo.tools.translate import html_translate

from . import mcp_tool

MAX_LIMIT = 500
DEFAULT_LIMIT = 80

# Modelos cuyo contenido es un secreto o una credencial.
SECRET_MODELS = {
    'ir.config_parameter', 'res.users.apikeys', 'res.users.apikeys.description',
    'webdoo.mcp.token', 'webdoo.mcp.oauth.code', 'webdoo.mcp.oauth.client',
    'ir.mail_server', 'fetchmail.server', 'auth.totp.device', 'auth.passkey.key',
    'payment.provider', 'payment.token', 'webdoo.module.source',
}
SECRET_FIELD_RE = re.compile(r'(password|passwd|secret|token|api_?key|private_key|smtp_pass|totp)', re.I)
# Modelos que definen quién puede hacer qué.
USER_MODELS = {
    'res.users', 'res.groups', 'ir.access', 'ir.rule', 'res.users.apikeys',
    'webdoo.mcp.policy', 'webdoo.mcp.oauth.client', 'webdoo.mcp.token',
    'res.users.settings', 'res.groups.privilege',
}
# Modelos cuyo contenido se ejecuta o se sirve como código.
CODE_MODELS = {
    'ir.ui.view', 'ir.actions.server', 'ir.cron', 'ir.asset', 'ir.model', 'ir.model.fields',
    'ir.ui.menu', 'ir.actions.act_window', 'ir.actions.report', 'ir.module.module',
    'base.automation', 'website.controller.page', 'ir.filters', 'mail.template',
    'webdoo.module.package',
}
CODE_FIELDS = {'website': {'custom_code_head', 'custom_code_footer', 'robots_txt'}}
FILE_MODELS = {'ir.attachment', 'base_import.import'}
# Lo que solo se cambia por el editor visual (herramientas de bloques), nunca
# escribiendo la base de datos: la arquitectura de las vistas y los campos HTML
# que el editor edita en el sitio.
ARCH_FIELDS = {'arch', 'arch_db', 'arch_base', 'arch_fs', 'arch_prev', 'arch_updated'}
EDITOR_METHODS = {'save', 'save_embedded_field', 'save_oe_structure', 'replace_arch_section', 'save_snippet',
                  'delete_snippet', 'rename_snippet', 'reset_arch', '_save_oe_structure_hook'}
IRREVERSIBLE_METHOD_RE = re.compile(
    r'(^unlink$|uninstall|^action_(delete|cancel|archive)|purge|^button_immediate_install$|^button_upgrade$)')


def _model(env, name):
    if name not in env:
        raise ValueError(f"unknown model {name!r}")
    model = env[name]
    if model._abstract:
        raise ValueError(f"{name!r} is abstract")
    return model


def _is_view_model(model):
    return model._name == 'ir.ui.view' or 'ir.ui.view' in model._inherits


def editor_only_fields(env, model_name, field_names):
    """Campos de ``field_names`` que solo el editor visual cambia (``ValueError`` si hay)."""
    if model_name not in env or not field_names:
        return
    model = env[model_name]
    blocked = []
    for name in field_names:
        field = model._fields.get(name)
        if not field:
            continue
        if (name in ARCH_FIELDS and _is_view_model(model)) or (
                field.type == 'html' and field.translate is html_translate):
            blocked.append(name)
    if blocked:
        raise ValueError(
            f"{model_name}.{', '.join(sorted(blocked))} is content of the visual editor and is only changed with "
            f"the block tools, as a user does in the editor: website_list_areas, website_list_blocks, "
            f"website_insert_block, website_set_text, website_set_rich_text, website_set_image, "
            f"website_set_block_options, website_set_embed_code")


def _values_of_call(args, kwargs):
    """Diccionarios de valores que una llamada ``write``/``create`` lleva, en posición o con nombre."""
    found = []
    for value in [*(args or ()), *(kwargs or {}).values()]:
        if isinstance(value, dict):
            found.append(value)
        elif isinstance(value, list):
            found += [v for v in value if isinstance(v, dict)]
    return found


def _field_gates(env, model_name, field_names):
    gates = set()
    if not field_names or model_name not in env:
        return gates
    model = env[model_name]
    for name in field_names:
        if SECRET_FIELD_RE.search(name):
            gates.add('secrets')
        field = model._fields.get(name)
        if not field:
            continue
        if field.type == 'binary':
            gates.add('files')
        if name in CODE_FIELDS.get(model_name, ()):
            gates.add('code')
    return gates


def read_gates(env, args):
    model = args.get('model')
    gates = set()
    if model in SECRET_MODELS:
        gates.add('secrets')
    return gates | _field_gates(env, model, args.get('fields') or ())


def write_gates(env, args):
    model = args.get('model')
    gates = read_gates(env, {'model': model, 'fields': list((args.get('values') or {}).keys())})
    if model in USER_MODELS:
        gates.add('users')
    if model in CODE_MODELS:
        gates.add('code')
    if model in FILE_MODELS:
        gates.add('files')
    return gates


def call_gates(env, args):
    values = {}
    for found in _values_of_call(args.get('args'), args.get('kwargs')):
        values.update(found)
    gates = write_gates(env, {'model': args.get('model'), 'values': values})
    if IRREVERSIBLE_METHOD_RE.search(args.get('method') or ''):
        gates.add('irreversible')
    return gates


def _default_fields(model):
    """Campos que se leen si no se piden: sin binarios ni x2many pesados ni secretos."""
    return [
        name for name, field in model._fields.items()
        if field.type not in ('binary', 'one2many', 'many2many', 'properties_definition')
        and not SECRET_FIELD_RE.search(name)
        and model._has_field_access(field, 'read')
    ]


def _limit(value):
    return max(1, min(int(value or DEFAULT_LIMIT), MAX_LIMIT))


@mcp_tool('server_info', readonly=True, title="Server information",
          description="Webdoo version, deploy mode, installed modules, languages and the signed-in user.")
def server_info(env):
    env.cr.execute("SELECT name, latest_version FROM ir_module_module WHERE state = 'installed' ORDER BY name")
    return {
        'product': 'Webdoo',
        'version': release.version,
        'series': release.serie,
        'runtime': webdoo_runtime.runtime(),
        'user': {'id': env.user.id, 'name': env.user.name, 'login': env.user.login,
                 'internal': env.user._is_internal()},
        'languages': [code for code, _name in env['res.lang'].get_installed()],
        'modules': dict(env.cr.fetchall()) if env.user._is_internal() else {},
    }


@mcp_tool('list_models', readonly=True, title="List models",
          description="Models the user can read. Use describe_model before reading or writing one.",
          schema={'type': 'object', 'properties': {
              'search': {'type': 'string', 'description': 'Filter on technical name or description'},
          }})
def list_models(env, search=None):
    result = []
    for name in sorted(env.registry):
        model = env[name]
        if model._abstract or model._transient:
            continue
        if search and search.lower() not in name.lower() and search.lower() not in (model._description or '').lower():
            continue
        if model.has_access('read'):
            result.append({'model': name, 'description': model._description})
    return {'models': result}


@mcp_tool('describe_model', readonly=True, title="Describe a model",
          description="Fields of a model (type, relation, required, readonly, selection values, help).",
          schema={'type': 'object', 'required': ['model'], 'properties': {
              'model': {'type': 'string'},
          }})
def describe_model(env, model):
    records = _model(env, model)
    records.check_access('read')
    attributes = ['string', 'type', 'relation', 'required', 'readonly', 'selection', 'help', 'store']
    return {'model': model, 'description': records._description,
            'fields': records.fields_get(attributes=attributes)}


@mcp_tool('search_read', readonly=True, dynamic_gates=read_gates, title="Search and read records",
          description="Search records with an Odoo domain and read fields. Binary and secret fields are "
                      "left out unless named in 'fields'.",
          schema={'type': 'object', 'required': ['model'], 'properties': {
              'model': {'type': 'string'},
              'domain': {'type': 'array', 'description': "Odoo domain, e.g. [['is_published', '=', true]]"},
              'fields': {'type': 'array', 'items': {'type': 'string'}},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': MAX_LIMIT},
              'offset': {'type': 'integer', 'minimum': 0},
              'order': {'type': 'string'},
          }})
def search_read(env, model, domain=None, fields=None, limit=None, offset=0, order=None):
    records = _model(env, model)
    fields = fields or _default_fields(records)
    total = records.search_count(domain or [])
    rows = records.search_read(domain or [], fields, limit=_limit(limit), offset=int(offset or 0), order=order)
    return {'model': model, 'total': total, 'records': rows}


@mcp_tool('read_records', readonly=True, dynamic_gates=read_gates, title="Read records",
          description="Read records by id.",
          schema={'type': 'object', 'required': ['model', 'ids'], 'properties': {
              'model': {'type': 'string'},
              'ids': {'type': 'array', 'items': {'type': 'integer'}, 'maxItems': MAX_LIMIT},
              'fields': {'type': 'array', 'items': {'type': 'string'}},
          }})
def read_records(env, model, ids, fields=None):
    records = _model(env, model)
    return {'model': model, 'records': records.browse(ids).read(fields or _default_fields(records))}


@mcp_tool('create_record', dynamic_gates=write_gates, title="Create a record",
          description="Create one record. Returns its id and display name.",
          schema={'type': 'object', 'required': ['model', 'values'], 'properties': {
              'model': {'type': 'string'},
              'values': {'type': 'object'},
          }})
def create_record(env, model, values):
    editor_only_fields(env, model, list(values))
    record = _model(env, model).create(values)
    return {'model': model, 'id': record.id, 'display_name': record.display_name}


@mcp_tool('update_records', dynamic_gates=write_gates, title="Update records",
          description="Write the same values on records.",
          schema={'type': 'object', 'required': ['model', 'ids', 'values'], 'properties': {
              'model': {'type': 'string'},
              'ids': {'type': 'array', 'items': {'type': 'integer'}, 'maxItems': MAX_LIMIT},
              'values': {'type': 'object'},
          }})
def update_records(env, model, ids, values):
    editor_only_fields(env, model, list(values))
    records = _model(env, model).browse(ids)
    records.write(values)
    return {'model': model, 'ids': records.ids}


@mcp_tool('delete_records', gates=('irreversible',), dynamic_gates=write_gates, title="Delete records",
          description="Delete records. This cannot be undone.",
          schema={'type': 'object', 'required': ['model', 'ids'], 'properties': {
              'model': {'type': 'string'},
              'ids': {'type': 'array', 'items': {'type': 'integer'}, 'maxItems': MAX_LIMIT},
          }})
def delete_records(env, model, ids):
    records = _model(env, model).browse(ids).exists()
    deleted = records.ids
    records.unlink()
    return {'model': model, 'deleted': deleted}


@mcp_tool('call_method', dynamic_gates=call_gates, title="Call a model method",
          description="Call a public method of a model, like a button in the web client does "
                      "(e.g. action_publish). 'ids' is required unless the method works on the model.",
          schema={'type': 'object', 'required': ['model', 'method'], 'properties': {
              'model': {'type': 'string'},
              'method': {'type': 'string', 'pattern': '^[a-zA-Z][a-zA-Z0-9_]*$'},
              'ids': {'type': 'array', 'items': {'type': 'integer'}},
              'args': {'type': 'array'},
              'kwargs': {'type': 'object'},
          }})
def call_method(env, model, method, ids=None, args=None, kwargs=None):
    records = _model(env, model)
    if _is_view_model(records) and method in EDITOR_METHODS:
        raise ValueError(f"{model}.{method} is the editor's own saving; use the block tools "
                         f"(website_list_blocks, website_insert_block, website_save_custom_block...)")
    for values in _values_of_call(args, kwargs):
        editor_only_fields(env, model, list(values))
    func = getattr(type(records), method, None)
    call_args = list(args or [])
    if not getattr(func, '_api_model', False):
        call_args = [ids or [], *call_args]
    result = call_kw(records, method, call_args, kwargs or {})
    if isinstance(result, dict) and result.get('type', '').startswith('ir.actions'):
        # Acción de cliente: se devuelve resumida, no se ejecuta.
        result = {k: result.get(k) for k in ('type', 'name', 'res_model', 'res_id', 'url', 'domain', 'tag') if k in result}
    return {'result': result}
