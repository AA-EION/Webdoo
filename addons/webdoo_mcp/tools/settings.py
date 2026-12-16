# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Ajustes: la pantalla de Ajustes completa (de todo módulo instalado), la empresa
y el servidor de correo saliente."""
from . import mcp_tool
from .core import SECRET_FIELD_RE

COMPANY_FIELDS = ['name', 'email', 'phone', 'website', 'vat', 'street', 'street2', 'city', 'zip',
                  'state_id', 'country_id', 'currency_id', 'company_details', 'report_footer']
MAIL_SERVER_FIELDS = ['name', 'smtp_host', 'smtp_port', 'smtp_encryption', 'smtp_authentication', 'smtp_user',
                      'from_filter', 'sequence', 'active']
SKIPPED_SETTINGS = {'id', 'display_name', 'create_uid', 'create_date', 'write_uid', 'write_date', 'company_id'}


def _settings_fields(env):
    Settings = env['res.config.settings']
    result = {}
    for name, field in Settings._fields.items():
        if name in SKIPPED_SETTINGS or field.type in ('one2many', 'binary', 'many2many') \
                or not Settings._has_field_access(field, 'read'):
            continue
        if field.compute and not field.inverse and not field.related and not getattr(field, 'config_parameter', None) \
                and not name.startswith(('module_', 'group_', 'default_')):
            continue  # solo informativo
        result[name] = field
    return result


def _settings_gates(env, args):
    gates = set()
    for name in (args.get('values') or {}):
        if name.startswith('module_'):
            gates.add('code')
        if name.startswith('group_'):
            gates.add('users')
        if SECRET_FIELD_RE.search(name):
            gates.add('secrets')
    return gates


@mcp_tool('settings_get', readonly=True, title="Get settings",
          description="Every setting of the Settings screen of the installed modules (website, forms, cache, AI, "
                      "shop, payments, mail...), with its label, type and current value. Secret values are only "
                      "reported as set or not set. module_* settings install a module when turned on.",
          schema={'type': 'object', 'properties': {
              'search': {'type': 'string', 'description': 'Filter on name or label'}}})
def settings_get(env, search=None):
    Settings = env['res.config.settings']
    fields_map = _settings_fields(env)
    if search:
        fields_map = {n: f for n, f in fields_map.items()
                      if search.lower() in n.lower() or search.lower() in (f.string or '').lower()}
    values = Settings.default_get(list(fields_map))
    result = []
    for name, field in sorted(fields_map.items()):
        value = values.get(name)
        if SECRET_FIELD_RE.search(name):
            value = '(set)' if value else '(not set)'
        elif field.type == 'many2one' and value:
            value = {'id': value, 'name': env[field.comodel_name].browse(value).display_name}
        item = {'name': name, 'label': field.string, 'type': field.type, 'value': value}
        if field.type == 'selection':
            item['options'] = [k for k, _v in field._description_selection(env)]
        if field.help:
            item['help'] = field.help[:200]
        result.append(item)
    return {'settings': result}


@mcp_tool('settings_set', dynamic_gates=_settings_gates, title="Change settings",
          description="Change settings of the Settings screen (names from settings_get) and save them, like the "
                      "Save button. Turning on a module_* setting installs that module.",
          schema={'type': 'object', 'required': ['values'], 'properties': {'values': {'type': 'object'}}})
def settings_set(env, values):
    fields_map = _settings_fields(env)
    unknown = set(values) - set(fields_map)
    if unknown:
        raise ValueError(f"unknown settings: {sorted(unknown)}; see settings_get")
    wizard = env['res.config.settings'].create(values)
    wizard.execute()
    changed = env['res.config.settings'].default_get(list(values))
    return {'saved': {k: ('(set)' if SECRET_FIELD_RE.search(k) and changed.get(k) else changed.get(k))
                      for k in values}}


@mcp_tool('company_get', readonly=True, title="Get company details",
          description="Name, contact details, address and currency of the business, shown in the footer, the "
                      "contact page, emails and invoices.")
def company_get(env):
    company = env.company
    data = company.read([f for f in COMPANY_FIELDS if f in company._fields])[0]
    data['logo_url'] = f'/web/image/res.company/{company.id}/logo'
    return data


@mcp_tool('company_set', title="Change company details",
          description="Change the name, contact details, address or currency of the business. state_id and "
                      "country_id are ids, or give country_code (ISO, e.g. CO) instead.",
          schema={'type': 'object', 'required': ['values'], 'properties': {
              'values': {'type': 'object', 'description': ', '.join(COMPANY_FIELDS)},
              'country_code': {'type': 'string'}}})
def company_set(env, values, country_code=None):
    unknown = set(values) - set(COMPANY_FIELDS)
    if unknown:
        raise ValueError(f"not company fields: {sorted(unknown)}")
    values = dict(values)
    if country_code:
        country = env['res.country'].search([('code', '=', country_code.upper())], limit=1)
        if not country:
            raise ValueError(f"unknown country {country_code!r}")
        values['country_id'] = country.id
    env.company.write(values)
    return company_get(env)


@mcp_tool('mail_get_servers', readonly=True, title="Outgoing mail servers",
          description="Servers used to send the website's emails (form notifications, sign-up, orders). "
                      "Without one, Webdoo uses the server given at deploy time, if any.")
def mail_get_servers(env):
    servers = env['ir.mail_server'].with_context(active_test=False).search([])
    data = servers.read(MAIL_SERVER_FIELDS)
    for row, server in zip(data, servers, strict=True):
        row['password_set'] = bool(server.sudo().smtp_pass)
    return {'servers': data, 'default_from': env['ir.config_parameter'].sudo().get_str('mail.default.from') or ''}


@mcp_tool('mail_save_server', gates=('secrets',), title="Set an outgoing mail server",
          description="Create (no server_id) or change an SMTP server, then test the connection.",
          schema={'type': 'object', 'properties': {
              'server_id': {'type': 'integer'}, 'name': {'type': 'string'}, 'smtp_host': {'type': 'string'},
              'smtp_port': {'type': 'integer'},
              'smtp_encryption': {'type': 'string', 'enum': ['none', 'starttls', 'ssl']},
              'smtp_user': {'type': 'string'}, 'smtp_pass': {'type': 'string'},
              'from_filter': {'type': 'string', 'description': 'Domain or address this server sends for'},
              'active': {'type': 'boolean'}, 'test': {'type': 'boolean', 'default': True}}})
def mail_save_server(env, server_id=None, test=True, **values):
    values = {k: v for k, v in values.items() if v is not None}
    if values.get('smtp_user'):
        values.setdefault('smtp_authentication', 'login')
    Server = env['ir.mail_server'].with_context(active_test=False)
    if server_id:
        server = Server.browse(server_id).exists()
        if not server:
            raise ValueError(f"mail server {server_id} not found")
        server.write(values)
    else:
        values.setdefault('name', values.get('smtp_host') or 'SMTP')
        server = Server.create(values)
    result = {'server': server.read(MAIL_SERVER_FIELDS)[0]}
    if test:
        try:
            server.test_smtp_connection()
            result['test'] = 'ok'
        except Exception as e:  # noqa: BLE001
            result['test'] = f'failed: {e}'
    return result
