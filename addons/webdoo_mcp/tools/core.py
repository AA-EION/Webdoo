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

from . import GATE_MODELS, mcp_tool, register_gate_models

# An operator that is not here only makes the check of a domain stricter.
DOMAIN_OPERATORS = {
    '=', '!=', '==', '<>', '=?', '<', '>', '<=', '>=', 'in', 'not in', 'any', 'not any', 'any!', 'not any!',
    'like', 'not like', 'ilike', 'not ilike', '=like', 'not =like', '=ilike', 'not =ilike',
    'child_of', 'parent_of', 'access',
}
MAX_LIMIT = 500
DEFAULT_LIMIT = 80

# Modelos cuyo contenido es un secreto o una credencial.
SECRET_MODELS = {
    'ir.config_parameter', 'res.users.apikeys', 'res.users.apikeys.description',
    'webdoo.mcp.token', 'webdoo.mcp.oauth.code', 'webdoo.mcp.oauth.client',
    'ir.mail_server', 'fetchmail.server', 'auth.totp.device', 'auth.passkey.key',
    'payment.provider', 'payment.token', 'webdoo.module.source', 'webdoo.ai.engine',
}
SECRET_FIELD_RE = re.compile(r'(password|passwd|secret|token|api_?key|private_key|smtp_pass|totp)', re.I)
# Modelos que definen quién puede hacer qué.
USER_MODELS = {
    'res.users', 'res.groups', 'ir.access', 'ir.rule', 'res.users.apikeys',
    'webdoo.mcp.policy', 'webdoo.mcp.oauth.client', 'webdoo.mcp.token',
    'res.users.settings', 'res.groups.privilege', 'res.device', 'res.device.log',
    'change.password.wizard', 'change.password.user', 'change.password.own',
    'portal.wizard', 'portal.wizard.user',
    'base_import.import',  # imports into any model
}
# Modelos cuyo contenido se ejecuta o se sirve como código.
CODE_MODELS = {
    'ir.ui.view', 'ir.actions.server', 'ir.cron', 'ir.asset', 'ir.model', 'ir.model.fields',
    'ir.ui.menu', 'ir.actions.act_window', 'ir.actions.report', 'ir.module.module',
    'base.automation', 'website.controller.page', 'ir.filters', 'mail.template',
    'webdoo.module.package', 'webdoo.module.upload', 'webdoo.upgrade.plan', 'webdoo.backup.restore',
    'ir.model.data', 'ir.actions.actions', 'ir.actions.client', 'ir.actions.act_url', 'ir.actions.todo',
    'ir.embedded.actions', 'theme.ir.ui.view', 'theme.ir.asset', 'base.module.update', 'base.module.uninstall',
    'base.language.import', 'base_import.import',
}
# Records that move money when they are created, changed or run.
register_gate_models('money', 'payment.transaction', 'payment.capture.wizard', 'payment.refund.wizard',
                     'account.payment', 'account.payment.register')
MONEY_METHOD_RE = re.compile(r'(^|_)(refund|capture|void|charge)(_|$)')
CODE_FIELDS = {'website': {'custom_code_head', 'custom_code_footer', 'robots_txt'}}
FILE_MODELS = {'ir.attachment', 'base_import.import'}
# Lo que solo se cambia por el editor visual (herramientas de bloques), nunca
# escribiendo la base de datos: la arquitectura de las vistas y los campos HTML
# que el editor edita en el sitio.
ARCH_FIELDS = {'arch', 'arch_db', 'arch_base', 'arch_fs', 'arch_prev', 'arch_updated'}
EDITOR_METHODS = {'save', 'save_embedded_field', 'save_oe_structure', 'replace_arch_section', 'save_snippet',
                  'delete_snippet', 'rename_snippet', 'reset_arch', '_save_oe_structure_hook'}
# Methods that take field names in a list or a string instead of a dict of values.
FIELD_NAME_WRITERS = {'load', 'update_field_translations', 'web_update_field_translations'}
IRREVERSIBLE_METHOD_RE = re.compile(
    r'(^unlink$|uninstall|^action_(delete|cancel|archive)|purge|restore|rollback|^button_immediate_install$|^button_upgrade$)')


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
    field_names = [name.removeprefix('default_') for name in field_names]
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


def nested_values(env, model_name, values):
    """``(model, values, deletes)`` of the records that ``values`` also changes
    through x2many commands, at any depth: writing ``user_ids`` on a contact
    writes users, so it needs what writing users needs."""
    if model_name not in env or not isinstance(values, dict):
        return
    model = env[model_name]
    for name, value in values.items():
        field = model._fields.get(name.removeprefix('default_') if name not in model._fields else name)
        if not field or field.type not in ('one2many', 'many2many') or not isinstance(value, (list, tuple)):
            continue
        # Linking only changes the linked records when they hold the other side.
        owned = field.type == 'one2many' or bool(env.registry.field_inverses[field])
        for command in value:
            if not isinstance(command, (list, tuple)) or not command:
                continue
            sub_values = command[2] if len(command) > 2 and isinstance(command[2], dict) else {}
            if command[0] in (0, 1, 2) or owned:
                yield field.comodel_name, sub_values, command[0] == 2
                yield from nested_values(env, field.comodel_name, sub_values)


def check_editor_only(env, model_name, values):
    """``editor_only_fields`` for ``values`` and for the records nested in it."""
    editor_only_fields(env, model_name, list(values))
    for sub_model, sub_values, _deletes in nested_values(env, model_name, values):
        editor_only_fields(env, sub_model, list(sub_values))


def settings_gates(names):
    """What the switches of the Settings screen need: ``module_*`` installs a
    module and ``group_*`` gives a group to every user."""
    gates = set()
    for name in names:
        if name.startswith('module_'):
            gates.add('code')
        if name.startswith('group_'):
            gates.add('users')
        if SECRET_FIELD_RE.search(name):
            gates.add('secrets')
    return gates


def _model_gates(model_name):
    gates = set()
    if model_name in SECRET_MODELS:
        gates.add('secrets')
    if model_name in USER_MODELS:
        gates.add('users')
    if model_name in CODE_MODELS:
        gates.add('code')
    if model_name in FILE_MODELS:
        gates.add('files')
    gates |= {gate for gate, models in GATE_MODELS.items() if model_name in models}
    return gates


def policy_gates(env, policy_ids, values):
    """The sensitive permissions that policies give once ``values`` are written:
    nobody hands out through the MCP a permission they do not have."""
    names = {name.removeprefix('default_'): value for name, value in values.items()}
    policies = env['webdoo.mcp.policy'].sudo().browse(policy_ids or []).exists()
    return {gate for gate, field in policies._gate_fields().items()
            if (names[field] if field in names else any(policies.mapped(field)))}


def _field_gates(env, model_name, field_names):
    gates = set()
    if not field_names or model_name not in env:
        return gates
    model = env[model_name]
    if model_name == 'res.config.settings':
        gates |= settings_gates(field_names)
    for name in field_names:
        gates |= _path_gates(env, model_name, name)
        field = model._fields.get(name) or model._fields.get(name.removeprefix('default_'))
        if not field:
            continue
        if field.type == 'binary':
            gates.add('files')
        if field.name in CODE_FIELDS.get(model_name, ()):
            gates.add('code')
        if field.related and not field.inherited:
            target = field.related_field
            if target.name in CODE_FIELDS.get(target.model_name, ()):
                gates.add('code')
            if target.model_name in SECRET_MODELS:
                gates.add('secrets')
    return gates


def _comodel(env, model_name, name):
    field = env[model_name]._fields.get(str(name).split('.')[0]) if model_name in env else None
    return field.comodel_name if field and field.relational else None


def _is_leaf(value):
    return (len(value) == 3 and isinstance(value[0], str) and isinstance(value[1], str)
            and value[1].strip().lower() in DOMAIN_OPERATORS)


def _path_gates(env, model_name, path):
    """``secrets`` if a field path (``provider_id.api_key``) goes through a secret."""
    model = env.get(model_name)
    for part in re.split(r'[./:]', str(path)):
        if SECRET_FIELD_RE.search(part):
            return {'secrets'}
        if model is not None and model._name in SECRET_MODELS and model._name != model_name:
            return {'secrets'}
        field = model._fields.get(part) if model is not None else None
        model = env[field.comodel_name] if field and field.relational else None
    return set()


def _names_gates(env, model_name, value):
    """Gates of the field names in a domain, an order, a group by or a list of
    fields: filtering or sorting on a secret tells it as well as reading it."""
    gates = set()
    if isinstance(value, str):
        # "name desc, id" or one field name; other texts are not field names
        if re.fullmatch(r'[\w.:/]+(\s+\w+){0,3}(\s*,\s*[\w.:/]+(\s+\w+){0,3})*\s*', value.strip()):
            for part in value.split(','):
                gates |= _path_gates(env, model_name, part.split()[0] if part.split() else '')
    elif isinstance(value, (list, tuple)):
        if _is_leaf(value):
            gates |= _path_gates(env, model_name, value[0])
            if isinstance(value[2], (list, tuple)) and 'any' in value[1]:
                gates |= _names_gates(env, _comodel(env, model_name, value[0]), value[2])
        else:
            for item in value:
                gates |= _names_gates(env, model_name, item)
    elif isinstance(value, dict):  # a web_read specification
        for name, sub in value.items():
            gates |= _path_gates(env, model_name, name)
            if isinstance(sub, dict):
                gates |= _names_gates(env, _comodel(env, model_name, name), sub.get('fields') or {})
    return gates


def read_gates(env, args):
    model = args.get('model')
    gates = {'secrets'} if model in SECRET_MODELS else set()
    return (gates | _field_gates(env, model, args.get('fields') or ())
            | _names_gates(env, model, args.get('domain') or [])
            | _names_gates(env, model, args.get('order') or ''))


def write_gates(env, args):
    model, values = args.get('model'), args.get('values') or {}
    gates = _model_gates(model) | _field_gates(env, model, list(values))
    if model == 'webdoo.mcp.policy':
        gates |= policy_gates(env, args.get('ids'), values)
    for sub_model, sub_values, deletes in nested_values(env, model, values):
        gates |= _model_gates(sub_model) | _field_gates(env, sub_model, list(sub_values))
        if deletes:
            gates.add('irreversible')
    return gates


def call_gates(env, args):
    model, method = args.get('model'), args.get('method') or ''
    call_args, kwargs = args.get('args') or [], args.get('kwargs') or {}
    gates = write_gates(env, {'model': model, 'ids': args.get('ids')})
    for values in _values_of_call(call_args, kwargs):
        gates |= write_gates(env, {'model': model, 'values': values}) | _names_gates(env, model, values)
    for value in [*call_args, *kwargs.values()]:
        if not isinstance(value, dict):
            gates |= _names_gates(env, model, value)
    if method == 'load' and call_args and isinstance(call_args[0], list):
        if model == 'webdoo.mcp.policy':
            gates |= policy_gates(env, [], dict.fromkeys(map(str, call_args[0]), True))
        for path in call_args[0]:
            comodel = model
            for part in str(path).split('/')[:-1]:
                comodel = _comodel(env, comodel, part)
                gates |= _model_gates(comodel)
    if IRREVERSIBLE_METHOD_RE.search(method):
        gates.add('irreversible')
    if MONEY_METHOD_RE.search(method):
        gates.add('money')
    return gates


def mask_secrets(data):
    """Secrets are never returned, only whether they are set."""
    if isinstance(data, dict):
        return {k: ('(set)' if isinstance(v, (str, bytes)) and v and isinstance(k, str) and SECRET_FIELD_RE.search(k)
                    else mask_secrets(v)) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [mask_secrets(v) for v in data]
    return data


def _mask_rows(records, rows):
    rows = mask_secrets(rows)
    if records._name == 'ir.config_parameter':
        keys = {p.id: p.key for p in records.browse([row['id'] for row in rows])}
        for row in rows:
            if row.get('value') and SECRET_FIELD_RE.search(keys.get(row['id']) or ''):
                row['value'] = '(set)'
    return rows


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
                      "left out unless named in 'fields'; secrets are only reported as (set).",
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
    return {'model': model, 'total': total, 'records': _mask_rows(records, rows)}


@mcp_tool('read_records', readonly=True, dynamic_gates=read_gates, title="Read records",
          description="Read records by id.",
          schema={'type': 'object', 'required': ['model', 'ids'], 'properties': {
              'model': {'type': 'string'},
              'ids': {'type': 'array', 'items': {'type': 'integer'}, 'maxItems': MAX_LIMIT},
              'fields': {'type': 'array', 'items': {'type': 'string'}},
          }})
def read_records(env, model, ids, fields=None):
    records = _model(env, model)
    return {'model': model, 'records': _mask_rows(
        records, records.browse(ids).read(fields or _default_fields(records)))}


@mcp_tool('create_record', dynamic_gates=write_gates, title="Create a record",
          description="Create one record. Returns its id and display name.",
          schema={'type': 'object', 'required': ['model', 'values'], 'properties': {
              'model': {'type': 'string'},
              'values': {'type': 'object'},
          }})
def create_record(env, model, values):
    check_editor_only(env, model, values)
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
    check_editor_only(env, model, values)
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
        check_editor_only(env, model, values)
    if method in FIELD_NAME_WRITERS:
        names = [n for a in [*(args or ()), *(kwargs or {}).values()] for n in (a if isinstance(a, list) else [a])
                 if isinstance(n, str)]
        editor_only_fields(env, model, [n.split('/')[0] for n in names])
    func = getattr(type(records), method, None)
    call_args = list(args or [])
    if not getattr(func, '_api_model', False):
        call_args = [ids or [], *call_args]
    result = call_kw(records, method, call_args, kwargs or {})
    if isinstance(result, dict) and result.get('type', '').startswith('ir.actions'):
        # Acción de cliente: se devuelve resumida, no se ejecuta.
        result = {k: result.get(k) for k in ('type', 'name', 'res_model', 'res_id', 'url', 'domain', 'tag') if k in result}
    if model == 'ir.config_parameter':
        # its secrets are values, named by their key
        if isinstance(result, list) and result and all(isinstance(row, dict) and 'id' in row for row in result):
            result = _mask_rows(records, result)
    if model == 'ir.config_parameter' and isinstance(result, str) and result:
        named = [a for a in [*(args or ()), *(kwargs or {}).values()] if isinstance(a, str)]
        if any(SECRET_FIELD_RE.search(name) for name in named):
            result = '(set)'
    return {'result': mask_secrets(result)}
