# Part of Webdoo. See LICENSE file for full copyright and licensing details.
import logging

from odoo import _, api, fields, models, release
from odoo.exceptions import UserError
from odoo.tools import webdoo_package, webdoo_version

from ..tools import sources

_logger = logging.getLogger(__name__)

KINDS = [
    ('github', 'GitHub releases'),
    ('gitlab', 'GitLab releases'),
    ('url', 'URL (webdoo-manifest.json)'),
    ('pypi', 'PyPI'),
    ('upload', 'Manual upload only'),
]


def parse_source(value):
    """``'github:owner/repo'`` -> ``('github', 'owner/repo')``."""
    if not value or ':' not in value:
        return None, None
    kind, _sep, location = value.partition(':')
    kind = kind.strip().lower()
    return (kind, location.strip()) if kind in dict(KINDS) else (None, None)


class WebdooModuleSource(models.Model):
    _name = 'webdoo.module.source'
    _description = 'Webdoo module source'
    _order = 'module'

    module = fields.Char(required=True, index=True, help="Technical name of the module")
    kind = fields.Selection(KINDS, required=True, default='github')
    location = fields.Char(help="owner/repo, group/repo, URL or PyPI package, depending on the kind")
    token = fields.Char(groups='base.group_system', help="Access token for private repositories or storage")
    from_manifest = fields.Boolean(readonly=True, help="Declared by the module itself in its manifest")
    installed_version = fields.Char(compute='_compute_installed_version')
    latest_version = fields.Char(readonly=True, help="Newest release for this Webdoo series")
    next_series_version = fields.Char(readonly=True, help="Newest release for the next Webdoo series")
    last_check = fields.Datetime(readonly=True)
    last_error = fields.Char(readonly=True)
    update_available = fields.Boolean(compute='_compute_installed_version')

    _module_unique = models.Constraint('UNIQUE(module)', 'A module can only have one source.')

    @api.depends('module', 'latest_version')
    def _compute_installed_version(self):
        modules = {m.name: m for m in self.env['ir.module.module'].sudo().search([('name', 'in', self.mapped('module'))])}
        for source in self:
            module = modules.get(source.module)
            source.installed_version = module.latest_version if module else False
            source.update_available = bool(
                module and source.latest_version
                and webdoo_package.version_key(source.latest_version) > webdoo_package.version_key(module.latest_version or ''))

    @api.model
    def current_series(self):
        return release.serie

    @api.model
    def next_series(self):
        value = self.env['ir.config_parameter'].sudo().get_str('webdoo.next_series')
        if value:
            return value
        major, minor = release.serie.split('.')[:2]
        return f'{int(major) + 1}.0'

    @api.model
    def _sync_from_manifests(self):
        """Crea las fuentes que los módulos instalados declaran en ``webdoo['source']``."""
        existing = set(self.search([]).mapped('module'))
        for module in self.env['ir.module.module'].sudo().search([('state', '=', 'installed')]):
            manifest = module.get_module_info(module.name) or {}
            kind, location = parse_source((manifest.get('webdoo') or {}).get('source'))
            if kind and module.name not in existing:
                self.create({'module': module.name, 'kind': kind, 'location': location, 'from_manifest': True})

    def _releases(self):
        self.ensure_one()
        if self.kind == 'upload':
            return []
        return sources.list_releases(self.kind, self.location, self.sudo().token or None, self.module)

    def _other_modules_error(self, releases):
        """Message when the source publishes modules, but not this one."""
        published = {r.manifest['module'] for r in releases}
        if not published or self.module in published:
            return False
        return _("This source does not publish %(module)s, but: %(others)s",
                 module=self.module, others=', '.join(sorted(published)))

    def action_check(self):
        for source in self:
            try:
                releases = source._releases()
            except sources.SourceError as e:
                source.write({'last_check': fields.Datetime.now(), 'last_error': str(e)[:500]})
                continue
            current = sources.best_release(releases, source.module, self.current_series(), webdoo_version.version())
            nxt = sources.best_release(releases, source.module, self.next_series())
            source.write({
                'last_check': fields.Datetime.now(),
                'last_error': source._other_modules_error(releases),
                'latest_version': current.version if current else False,
                'next_series_version': nxt.version if nxt else False,
            })
        return True

    def action_download(self, series=None):
        """Descarga y deja preparada la mejor versión para ``series`` (por defecto, la actual)."""
        series = series or self.current_series()
        Package = self.env['webdoo.module.package']
        packages = Package
        for source in self:
            running = webdoo_version.version() if series == self.current_series() else None
            release_ = sources.best_release(source._releases(), source.module, series, running)
            if not release_:
                raise UserError(_("%(module)s has no release for Webdoo %(series)s. Upload its zip instead.",
                                  module=source.module, series=running or series))
            existing = Package.search([('module', '=', source.module), ('version', '=', release_.version),
                                       ('state', 'in', ('staged', 'scheduled'))], limit=1)
            if existing:
                packages |= existing
                continue
            try:
                data = sources.download(release_)
            except sources.SourceError as e:
                raise UserError(str(e)) from e
            packages |= Package._store(data, origin='download', series=series, source=source)
        return packages

    @api.model
    def _cron_check_updates(self):
        self._sync_from_manifests()
        for source in self.search([('kind', '!=', 'upload')]):
            try:
                source.action_check()
                self.env.cr.commit()
            except Exception:  # noqa: BLE001 - una fuente rota no debe parar las demás
                self.env.cr.rollback()
                _logger.exception('Webdoo: checking %s failed', source.module)
