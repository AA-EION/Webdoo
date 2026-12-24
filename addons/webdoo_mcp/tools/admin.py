# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas de administración: usuarios y roles, y los permisos del propio MCP
(políticas, clientes OAuth, tokens y registro de llamadas)."""
from datetime import timedelta

from odoo import fields

from . import mcp_tool
from .core import policy_gates

# Rol -> grupos que lo dan. Los roles son excluyentes.
ROLES = {
    'admin': ['base.group_user', 'base.group_system', 'website.group_website_designer'],
    'designer': ['base.group_user', 'website.group_website_designer'],
    'editor': ['base.group_user', 'website.group_website_restricted_editor'],
    'portal': ['base.group_portal'],
}
ROLE_DESCRIPTION = ("admin: everything, settings and modules; designer: edits the whole website, theme and "
                    "code; editor: edits page contents only; portal: a visitor account (shop orders, "
                    "member pages)")
USER_FIELDS = ['name', 'login', 'email', 'active', 'login_date', 'share']
POLICY_FIELDS = ['name', 'active', 'sequence', 'group_ids', 'user_ids', 'all_tools', 'tool_ids', 'readonly_only']


def _role(user):
    for role in ('admin', 'designer', 'editor', 'portal'):
        if all(user.has_group(xmlid) for xmlid in ROLES[role]):
            return role
    return 'internal' if user._is_internal() else 'public'


def _user_data(user):
    data = user.read(USER_FIELDS)[0]
    data['role'] = _role(user)
    return data


def _role_groups(env):
    groups = env['res.groups']
    for xmlids in ROLES.values():
        for xmlid in xmlids:
            groups |= env.ref(xmlid)
    return groups


# -- Usuarios ----------------------------------------------------------------------

@mcp_tool('users_list', readonly=True, title="List users",
          description="People who can sign in, with their role (" + ROLE_DESCRIPTION + ").",
          schema={'type': 'object', 'properties': {
              'role': {'type': 'string', 'enum': ['admin', 'designer', 'editor', 'portal', 'internal']},
              'search': {'type': 'string'}, 'include_archived': {'type': 'boolean', 'default': False}}})
def users_list(env, role=None, search=None, include_archived=False):
    domain = [('id', 'not in', [env.ref('base.public_user').id, env.ref('base.user_root').id])]
    if search:
        domain += ['|', '|', ('name', 'ilike', search), ('login', 'ilike', search), ('email', 'ilike', search)]
    if include_archived:
        domain += [('active', 'in', [True, False])]
    users = env['res.users'].search(domain, order='name', limit=500)
    result = [_user_data(u) for u in users]
    if role:
        result = [u for u in result if u['role'] == role]
    return {'users': result, 'roles': ROLE_DESCRIPTION}


@mcp_tool('users_save', gates=('users',), title="Invite or change a user",
          description="Create a user (no user_id) with a role, or change the name, email or role of one. New "
                      "users get an invitation email to set their password when send_invitation is true. "
                      "Roles: " + ROLE_DESCRIPTION + ".",
          schema={'type': 'object', 'properties': {
              'user_id': {'type': 'integer'}, 'name': {'type': 'string'},
              'login': {'type': 'string', 'description': 'Usually the email'}, 'email': {'type': 'string'},
              'role': {'type': 'string', 'enum': list(ROLES)},
              'send_invitation': {'type': 'boolean', 'default': True}}})
def users_save(env, user_id=None, name=None, login=None, email=None, role=None, send_invitation=True):
    Users = env['res.users']
    values = {k: v for k, v in (('name', name), ('login', login), ('email', email)) if v}
    if user_id:
        user = Users.browse(user_id).exists()
        if not user:
            raise ValueError(f"user {user_id} not found")
        if user == env.user and role and role != 'admin' and _role(user) == 'admin':
            raise ValueError("you cannot remove your own administrator role")
        if values:
            user.write(values)
    else:
        if not (name and (login or email) and role):
            raise ValueError("a new user needs name, login or email, and role")
        values.setdefault('login', email)
        values.setdefault('email', login if '@' in (login or '') else False)
        user = Users.with_context(no_reset_password=True).create(dict(values, group_ids=[(6, 0, [])]))
    if role:
        keep = user.group_ids - _role_groups(env)
        role_groups = env['res.groups'].browse([env.ref(x).id for x in ROLES[role]])
        user.write({'group_ids': [(6, 0, (keep | role_groups).ids)]})
    if not user_id and send_invitation and user.email:
        user.with_context(create_user=True).action_reset_password()
    return _user_data(user)


@mcp_tool('users_set_active', gates=('users',), title="Archive or restore a user",
          description="Archive a user (they can no longer sign in; their content stays) or restore one.",
          schema={'type': 'object', 'required': ['user_id', 'active'], 'properties': {
              'user_id': {'type': 'integer'}, 'active': {'type': 'boolean'}}})
def users_set_active(env, user_id, active):
    user = env['res.users'].with_context(active_test=False).browse(user_id).exists()
    if not user:
        raise ValueError(f"user {user_id} not found")
    if user == env.user and not active:
        raise ValueError("you cannot archive yourself")
    user.active = active
    return _user_data(user)


# -- MCP: herramientas y políticas -----------------------------------------------------

@mcp_tool('mcp_list_tools', readonly=True, title="MCP tools",
          description="Every MCP tool of the installed modules, with its module and the sensitive permissions "
                      "it needs (mcp_list_policies explains them).",
          schema={'type': 'object', 'properties': {'module': {'type': 'string'}}})
def mcp_list_tools(env, module=None):
    domain = [('module', '=', module)] if module else []
    tools = env['webdoo.mcp.tool'].search(domain)
    return {'tools': tools.read(['name', 'title', 'module', 'gates', 'readonly'])}


@mcp_tool('mcp_list_policies', readonly=True, title="MCP permissions",
          description="Policies that decide which MCP tools and sensitive permissions (gates) each group or user "
                      "gets, and what each permission means. A user gets the union of the active policies naming "
                      "them or one of their groups.")
def mcp_list_policies(env):
    policies = env['webdoo.mcp.policy'].with_context(active_test=False).search([])
    gate_fields = policies._gate_fields()
    result = []
    for policy in policies:
        data = policy.read([*POLICY_FIELDS, *gate_fields.values()])[0]
        data['group_ids'] = policy.group_ids.mapped('full_name')
        data['user_ids'] = policy.user_ids.mapped('login')
        data['tool_ids'] = policy.tool_ids.mapped('name')
        result.append(data)
    labels = policies.fields_get(list(gate_fields.values()), ['string', 'help'])
    return {'policies': result, 'gates': {
        gate: {'title': labels[name]['string'], 'description': labels[name].get('help') or ''}
        for gate, name in gate_fields.items() if name in labels}}


def _save_policy_gates(env, args):
    values = {}
    if args.get('gates') is not None:
        values = {name: gate in args['gates'] for gate, name in env['webdoo.mcp.policy']._gate_fields().items()}
    return policy_gates(env, [args['policy_id']] if args.get('policy_id') else [], values)


@mcp_tool('mcp_save_policy', gates=('users',), dynamic_gates=_save_policy_gates,
          title="Create or change an MCP permission policy",
          description="Give groups or users access to MCP tools: all tools, a list of tools, or read-only tools, "
                      "plus the sensitive permissions (gates: code, secrets, irreversible, files, users, money and "
                      "those of other modules, see mcp_list_policies). 'gates' is the whole list: the ones left "
                      "out are turned off. You can only save a policy whose permissions you have yourself. Groups "
                      "and users are given by XML id (e.g. website.group_website_designer) or login.",
          schema={'type': 'object', 'properties': {
              'policy_id': {'type': 'integer'}, 'name': {'type': 'string'}, 'active': {'type': 'boolean'},
              'groups': {'type': 'array', 'items': {'type': 'string'}},
              'users': {'type': 'array', 'items': {'type': 'string'}},
              'all_tools': {'type': 'boolean'}, 'tools': {'type': 'array', 'items': {'type': 'string'}},
              'readonly_only': {'type': 'boolean'},
              'gates': {'type': 'array', 'items': {'type': 'string'}}}})
def mcp_save_policy(env, policy_id=None, name=None, active=None, groups=None, users=None, all_tools=None,
                    tools=None, readonly_only=None, gates=None):
    Policy = env['webdoo.mcp.policy'].with_context(active_test=False)
    values = {k: v for k, v in (('name', name), ('active', active), ('all_tools', all_tools),
                                ('readonly_only', readonly_only)) if v is not None}
    if groups is not None:
        values['group_ids'] = [(6, 0, [env.ref(x).id for x in groups])]
    if users is not None:
        found = env['res.users'].search([('login', 'in', users)])
        missing = set(users) - set(found.mapped('login'))
        if missing:
            raise ValueError(f"unknown users: {sorted(missing)}")
        values['user_ids'] = [(6, 0, found.ids)]
    if tools is not None:
        found = env['webdoo.mcp.tool'].search([('name', 'in', tools)])
        missing = set(tools) - set(found.mapped('name'))
        if missing:
            raise ValueError(f"unknown tools: {sorted(missing)}")
        values['tool_ids'] = [(6, 0, found.ids)]
    if gates is not None:
        gate_fields = Policy._gate_fields()
        if unknown := set(gates) - set(gate_fields):
            raise ValueError(f"unknown gates: {sorted(unknown)}. There are: {', '.join(gate_fields)}")
        values.update({name: gate in gates for gate, name in gate_fields.items()})
    if policy_id:
        policy = Policy.browse(policy_id).exists()
        if not policy:
            raise ValueError(f"policy {policy_id} not found")
        policy.write(values)
    else:
        if not name:
            raise ValueError("a new policy needs a name")
        policy = Policy.create(values)
    if not env['webdoo.mcp.policy']._can(env.user, 'mcp_save_policy', {'users'}):
        raise ValueError("this change would take away your own permission to manage MCP policies")
    return mcp_list_policies(env)


@mcp_tool('mcp_delete_policy', gates=('users', 'irreversible'), title="Delete an MCP permission policy",
          description="Delete an MCP policy.",
          schema={'type': 'object', 'required': ['policy_id'], 'properties': {'policy_id': {'type': 'integer'}}})
def mcp_delete_policy(env, policy_id):
    env['webdoo.mcp.policy'].with_context(active_test=False).browse(policy_id).exists().unlink()
    if not env['webdoo.mcp.policy']._can(env.user, 'mcp_save_policy', {'users'}):
        raise ValueError("this would take away your own permission to manage MCP policies")
    return mcp_list_policies(env)


# -- MCP: clientes, tokens y registro ---------------------------------------------------

@mcp_tool('mcp_list_clients', readonly=True, title="Connected AI apps",
          description="Apps connected to this website's MCP through OAuth, with when they were last used and how "
                      "many active sessions they have.")
def mcp_list_clients(env):
    now = fields.Datetime.now()
    clients = env['webdoo.mcp.oauth.client'].with_context(active_test=False).search([])
    result = []
    for client in clients:
        active_tokens = client.token_ids.filtered(lambda t: not t.revoked and t.expires > now)
        result.append({
            'id': client.id, 'name': client.name, 'active': client.active, 'software': client.software or '',
            'registered_dynamically': client.registered_dynamically, 'last_used': client.last_used,
            'redirect_uris': client._redirect_uris(),
            'users': sorted(set(active_tokens.user_id.mapped('login'))), 'active_sessions': len(active_tokens),
        })
    return {'clients': result}


@mcp_tool('mcp_revoke_client', gates=('users',), title="Disconnect an AI app",
          description="Sign out every session of an app and, optionally, block it from connecting again.",
          schema={'type': 'object', 'required': ['client_id'], 'properties': {
              'client_id': {'type': 'integer'}, 'block': {'type': 'boolean', 'default': False}}})
def mcp_revoke_client(env, client_id, block=False):
    client = env['webdoo.mcp.oauth.client'].with_context(active_test=False).browse(client_id).exists()
    if not client:
        raise ValueError(f"client {client_id} not found")
    client.action_revoke_tokens()
    if block:
        client.active = False
    return {'client_id': client.id, 'revoked': True, 'blocked': not client.active}


@mcp_tool('mcp_list_calls', readonly=True, title="MCP call log",
          description="Recent MCP tool calls (who, which app, which tool, success or error, duration). Kept 90 days.",
          schema={'type': 'object', 'properties': {
              'tool': {'type': 'string'}, 'user_login': {'type': 'string'},
              'errors_only': {'type': 'boolean', 'default': False},
              'days': {'type': 'integer', 'minimum': 1, 'maximum': 90, 'default': 7},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500, 'default': 100}}})
def mcp_list_calls(env, tool=None, user_login=None, errors_only=False, days=7, limit=100):
    domain = [('date', '>=', fields.Datetime.now() - timedelta(days=days))]
    if tool:
        domain.append(('tool', '=', tool))
    if user_login:
        domain.append(('user_id.login', '=', user_login))
    if errors_only:
        domain.append(('ok', '=', False))
    calls = env['webdoo.mcp.call'].search(domain, limit=limit, order='date desc')
    return {'calls': [{
        'date': c.date, 'user': c.user_id.login, 'client': c.client_id.name or 'API key', 'tool': c.tool,
        'ok': c.ok, 'error': c.error or '', 'duration_ms': c.duration_ms} for c in calls]}
