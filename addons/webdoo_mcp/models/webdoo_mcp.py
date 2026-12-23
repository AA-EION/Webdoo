# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import logging
import secrets
import uuid
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessDenied

from odoo.addons.webdoo_mcp.tools import installed_tools

_logger = logging.getLogger(__name__)

ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=30)
CODE_TTL = timedelta(minutes=2)
CALL_LOG_DAYS = 90
UNUSED_CLIENT_DAYS = 30


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(prefix):
    return f'{prefix}_{secrets.token_urlsafe(32)}'


class WebdooMcpTool(models.Model):
    _name = 'webdoo.mcp.tool'
    _description = 'MCP tool'
    _order = 'module, name'

    name = fields.Char(required=True, readonly=True)
    title = fields.Char(readonly=True)
    module = fields.Char(readonly=True)
    description = fields.Text(readonly=True)
    gates = fields.Char(readonly=True, help="Sensitive capabilities this tool needs")
    readonly = fields.Boolean(readonly=True, help="The tool only reads data")
    active = fields.Boolean(default=True, readonly=True)

    _name_unique = models.Constraint('UNIQUE(name)', "A tool name must be unique.")

    def _register_hook(self):
        # Cada carga del registro (instalar o quitar módulos) refleja las herramientas.
        super()._register_hook()
        try:
            with self.env.cr.savepoint():
                self._sync()
        except Exception:  # noqa: BLE001
            _logger.warning("Could not sync MCP tools", exc_info=True)

    @api.model
    def _sync(self):
        """Refleja en la base de datos las herramientas de los módulos instalados."""
        tools = installed_tools(self.env)
        known = set(self.env['webdoo.mcp.policy']._gate_fields())
        for name, tool in tools.items():
            if unknown := tool.gates - known:
                _logger.warning("MCP tool %s needs permissions that do not exist, so nobody can use it: %s",
                                name, ', '.join(sorted(unknown)))
        existing = {t.name: t for t in self.sudo().with_context(active_test=False).search([])}
        for name, tool in tools.items():
            values = {
                'title': tool.title, 'module': tool.module, 'description': tool.description,
                'gates': ','.join(sorted(tool.gates)), 'readonly': tool.readonly, 'active': True,
            }
            if name in existing:
                record = existing.pop(name)
                if any(record[k] != v for k, v in values.items()):
                    record.write(values)
            else:
                self.sudo().create(dict(values, name=name))
        for record in existing.values():
            if record.active:
                record.active = False
        return True


class WebdooMcpPolicy(models.Model):
    _name = 'webdoo.mcp.policy'
    _description = 'MCP access policy'
    _order = 'sequence, id'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    group_ids = fields.Many2many('res.groups', string='Groups',
                                 help="Members of any of these groups get this policy")
    user_ids = fields.Many2many('res.users', string='Users', help="These users get this policy")
    all_tools = fields.Boolean(help="Every installed tool, including tools of modules installed later")
    tool_ids = fields.Many2many('webdoo.mcp.tool', string='Tools')
    readonly_only = fields.Boolean(string='Read-only', help="Only tools that do not change data")
    gate_code = fields.Boolean(string='Code', help="Change QWeb views, custom code, server actions, modules")
    gate_secrets = fields.Boolean(string='Secrets', help="Read or change tokens, passwords and system parameters")
    gate_irreversible = fields.Boolean(string='Irreversible actions', help="Delete records, uninstall modules")
    gate_files = fields.Boolean(string='Files', help="Upload and download files")
    gate_users = fields.Boolean(string='Users and permissions', help="Change users, groups and access rights")
    gate_money = fields.Boolean(string='Money', help="Move money: refund, charge, capture or void payments, or pay out")

    @api.model
    def _gate_fields(self):
        """``{gate: field name}`` of every sensitive permission: Webdoo's own and those
        that installed modules add as ``gate_<name>`` boolean fields."""
        return {name.removeprefix('gate_'): name for name, field in self._fields.items()
                if name.startswith('gate_') and field.type == 'boolean' and field.store}

    @api.model
    def _grants(self, user):
        """Lo que da cada política de ``user``: ``[(tool_names | None, gates)]``.

        ``None`` en ``tool_names`` significa todas las herramientas. Cada política
        se evalúa sola: una llamada se permite si UNA política da a la vez la
        herramienta y todos los permisos sensibles que necesita, de modo que los
        permisos de una política no se suman a las herramientas de otra.
        """
        user = user.sudo()
        policies = self.sudo().search([]).filtered(
            lambda p: user in p.user_ids or (p.group_ids & user.all_group_ids))
        Tool = self.env['webdoo.mcp.tool'].sudo()
        gate_fields = self._gate_fields()
        grants = []
        for policy in policies:
            gates = frozenset(g for g, name in gate_fields.items() if policy[name])
            if policy.all_tools and not policy.readonly_only:
                names = None
            elif policy.all_tools:
                names = frozenset(Tool.search([('readonly', '=', True)]).mapped('name'))
            else:
                names = frozenset(t.name for t in policy.tool_ids if t.readonly or not policy.readonly_only)
            grants.append((names, gates))
        return grants

    @api.model
    def _effective(self, user):
        """Unión de lo que dan las políticas: ``(tool_names | None, gates)`` (solo informativo)."""
        names, gates, everything = set(), set(), False
        for tool_names, tool_gates in self._grants(user):
            gates |= tool_gates
            if tool_names is None:
                everything = True
            else:
                names |= tool_names
        return (None if everything else names), gates

    @api.model
    def _can(self, user, tool_name, gates=()):
        """True si una sola política da ``tool_name`` con todos los ``gates``."""
        return any((names is None or tool_name in names) and set(gates) <= granted
                   for names, granted in self._grants(user))

    @api.model
    def _check(self, user, tool, arguments):
        """Lanza ``AccessDenied`` si ``user`` no puede llamar ``tool`` con ``arguments``."""
        grants = [(names, gates) for names, gates in self._grants(user) if names is None or tool.name in names]
        if not grants:
            raise AccessDenied(_("The tool %s is not allowed for this user.", tool.name))
        required = tool.required_gates(self.env(user=user), arguments)
        if not any(required <= gates for _names, gates in grants):
            best = min((required - gates for _names, gates in grants), key=len)
            raise AccessDenied(_("This call needs the permission(s): %s", ', '.join(sorted(best))))

    @api.model
    def _allowed_tools(self, user):
        """Herramientas que alguna política da con sus permisos fijos (los que dependen
        de los argumentos se comprueban en cada llamada)."""
        grants = self._grants(user)
        tools = installed_tools(self.env)
        return {n: t for n, t in tools.items()
                if any((names is None or n in names) and t.gates <= gates for names, gates in grants)}


class WebdooMcpOauthClient(models.Model):
    _name = 'webdoo.mcp.oauth.client'
    _description = 'MCP OAuth client'
    _order = 'create_date desc'

    name = fields.Char(required=True)
    client_id = fields.Char(required=True, readonly=True, index=True, copy=False,
                            default=lambda self: secrets.token_urlsafe(18))
    redirect_uris = fields.Text(required=True, help="One URI per line")
    software = fields.Char(readonly=True, help="software_id / software_version sent at registration")
    active = fields.Boolean(default=True)
    registered_dynamically = fields.Boolean(readonly=True)
    token_ids = fields.One2many('webdoo.mcp.token', 'client_id')
    last_used = fields.Datetime(readonly=True)

    _client_id_unique = models.Constraint('UNIQUE(client_id)', "Client ids are unique.")

    def _redirect_uris(self):
        return [uri.strip() for uri in (self.redirect_uris or '').splitlines() if uri.strip()]

    def action_revoke_tokens(self):
        self.sudo().token_ids.write({'revoked': True})

    @api.autovacuum
    def _gc_unused_clients(self):
        limit = fields.Datetime.now() - timedelta(days=UNUSED_CLIENT_DAYS)
        self.sudo().search([
            ('registered_dynamically', '=', True), ('create_date', '<', limit),
            '|', ('last_used', '=', False), ('last_used', '<', limit - timedelta(days=60)),
        ]).unlink()


class WebdooMcpOauthCode(models.Model):
    _name = 'webdoo.mcp.oauth.code'
    _description = 'MCP OAuth authorization code'

    code_hash = fields.Char(required=True, index=True)
    client_id = fields.Many2one('webdoo.mcp.oauth.client', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', required=True, ondelete='cascade')
    redirect_uri = fields.Char(required=True)
    code_challenge = fields.Char(required=True)
    resource = fields.Char()
    expires = fields.Datetime(required=True)

    @api.model
    def _issue(self, client, user, redirect_uri, code_challenge, resource):
        code = new_token('wdm_code')
        self.sudo().create({
            'code_hash': token_hash(code), 'client_id': client.id, 'user_id': user.id,
            'redirect_uri': redirect_uri, 'code_challenge': code_challenge, 'resource': resource,
            'expires': fields.Datetime.now() + CODE_TTL,
        })
        return code

    @api.model
    def _redeem(self, code, client, redirect_uri, verifier):
        """Un código sirve una sola vez; se borra aunque la verificación falle."""
        record = self.sudo().search([('code_hash', '=', token_hash(code or ''))], limit=1)
        if not record:
            return None
        valid = (
            record.client_id == client
            and record.redirect_uri == redirect_uri
            and record.expires > fields.Datetime.now()
            and verifier and 43 <= len(verifier) <= 128
            and secrets.compare_digest(pkce_s256(verifier), record.code_challenge)
        )
        user = record.user_id
        record.unlink()
        return user if valid and user.active else None

    @api.autovacuum
    def _gc_expired(self):
        self.sudo().search([('expires', '<', fields.Datetime.now())]).unlink()


def pkce_s256(verifier):
    import base64  # noqa: PLC0415
    digest = hashlib.sha256(verifier.encode('ascii')).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')


class WebdooMcpToken(models.Model):
    _name = 'webdoo.mcp.token'
    _description = 'MCP token'
    _order = 'create_date desc'

    token_hash = fields.Char(required=True, index=True, readonly=True)
    kind = fields.Selection([('access', 'Access'), ('refresh', 'Refresh')], required=True, readonly=True)
    client_id = fields.Many2one('webdoo.mcp.oauth.client', required=True, ondelete='cascade', readonly=True)
    user_id = fields.Many2one('res.users', required=True, ondelete='cascade', readonly=True)
    family = fields.Char(required=True, index=True, readonly=True,
                         help="Tokens issued from the same authorization share a family")
    expires = fields.Datetime(required=True, readonly=True)
    used = fields.Boolean(readonly=True, help="Refresh token already exchanged")
    revoked = fields.Boolean()

    _token_hash_unique = models.Constraint('UNIQUE(token_hash)', "Token hashes are unique.")

    @api.model
    def _issue_pair(self, client, user, family=None):
        family = family or uuid.uuid4().hex
        access, refresh = new_token('wdm_at'), new_token('wdm_rt')
        now = fields.Datetime.now()
        self.sudo().create([
            {'token_hash': token_hash(access), 'kind': 'access', 'client_id': client.id,
             'user_id': user.id, 'family': family, 'expires': now + ACCESS_TTL},
            {'token_hash': token_hash(refresh), 'kind': 'refresh', 'client_id': client.id,
             'user_id': user.id, 'family': family, 'expires': now + REFRESH_TTL},
        ])
        client.sudo().last_used = now
        return {
            'access_token': access, 'token_type': 'Bearer',
            'expires_in': int(ACCESS_TTL.total_seconds()), 'refresh_token': refresh,
        }

    @api.model
    def _rotate(self, refresh_token, client):
        """Cambia un refresh token por un par nuevo.

        Si llega un refresh token ya usado, alguien lo copió: se revoca toda
        la familia (detección de reutilización, OAuth 2.1 §4.3.1).
        """
        record = self.sudo().search([('token_hash', '=', token_hash(refresh_token or '')),
                                     ('kind', '=', 'refresh')], limit=1)
        if not record or record.client_id != client:
            return None
        if record.used or record.revoked:
            self.sudo().search([('family', '=', record.family)]).write({'revoked': True})
            return None
        if record.expires < fields.Datetime.now() or not record.user_id.active:
            return None
        record.used = True
        return self._issue_pair(client, record.user_id, record.family)

    @api.model
    def _authenticate(self, access_token):
        """Usuario dueño de un access token vigente, o ``None``."""
        record = self.sudo().search([('token_hash', '=', token_hash(access_token or '')),
                                     ('kind', '=', 'access')], limit=1)
        if (not record or record.revoked or record.expires < fields.Datetime.now()
                or not record.user_id.active or not record.client_id.active):
            return None, None
        return record.user_id, record.client_id

    @api.model
    def _revoke(self, token):
        record = self.sudo().search([('token_hash', '=', token_hash(token or ''))], limit=1)
        if record:
            self.sudo().search([('family', '=', record.family)]).write({'revoked': True})

    @api.autovacuum
    def _gc_expired(self):
        self.sudo().search([('expires', '<', fields.Datetime.now() - timedelta(days=1))]).unlink()


class WebdooMcpCall(models.Model):
    _name = 'webdoo.mcp.call'
    _description = 'MCP call'
    _order = 'id desc'
    _log_access = False

    date = fields.Datetime(default=fields.Datetime.now, readonly=True, index=True)
    user_id = fields.Many2one('res.users', readonly=True, ondelete='set null', index=True)
    client_id = fields.Many2one('webdoo.mcp.oauth.client', readonly=True, ondelete='set null')
    tool = fields.Char(readonly=True, index=True)
    ok = fields.Boolean(readonly=True)
    error = fields.Char(readonly=True)
    duration_ms = fields.Integer(readonly=True)

    @api.autovacuum
    def _gc_old_calls(self):
        self.sudo().search([('date', '<', fields.Datetime.now() - timedelta(days=CALL_LOG_DAYS))]).unlink()
