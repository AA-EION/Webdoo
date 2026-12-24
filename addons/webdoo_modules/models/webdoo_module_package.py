# Part of Webdoo. See LICENSE file for full copyright and licensing details.
import importlib.util
import json
import logging
import os
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import config, webdoo_package, webdoo_runtime, webdoo_version

from .webdoo_module_source import parse_source

_logger = logging.getLogger(__name__)


def _import_name(requirement):
    """Nombre importable aproximado de un requisito pip (``Pillow>=9`` -> ``pillow``)."""
    return re.split(r'[<>=!~;\[ ]', requirement.strip(), maxsplit=1)[0].replace('-', '_').lower()


class WebdooModulePackage(models.Model):
    _name = 'webdoo.module.package'
    _description = 'Webdoo module package'
    _order = 'create_date desc, id desc'

    module = fields.Char(required=True, index=True, readonly=True)
    version = fields.Char(required=True, readonly=True)
    series = fields.Char(required=True, readonly=True)
    sha256 = fields.Char(required=True, readonly=True, index=True)
    size = fields.Integer(readonly=True)
    origin = fields.Selection([('upload', 'Uploaded'), ('download', 'Downloaded')], required=True, readonly=True)
    source_id = fields.Many2one('webdoo.module.source', readonly=True, ondelete='set null')
    depends = fields.Char(readonly=True)
    python_requirements = fields.Char(readonly=True)
    needs_rebuild = fields.Boolean(readonly=True, help="Declares Python packages that this instance does not have yet; "
                                                       "the orchestrator rebuilds the image before applying it")
    state = fields.Selection([
        ('staged', 'Ready'),
        ('scheduled', 'Sent to the orchestrator'),
        ('applied', 'Applied'),
        ('failed', 'Failed'),
        ('discarded', 'Discarded'),
    ], default='staged', required=True, readonly=True)
    note = fields.Text(readonly=True)
    installed_version = fields.Char(compute='_compute_installed_version')
    kind = fields.Selection([('install', 'New module'), ('update', 'Update'), ('downgrade', 'Older version'),
                             ('same', 'Same version')], compute='_compute_installed_version')

    _sha_unique = models.Constraint('UNIQUE(sha256, series)', 'This package is already staged.')

    @api.depends('module', 'version')
    def _compute_installed_version(self):
        modules = {m.name: m for m in self.env['ir.module.module'].sudo().search([('name', 'in', self.mapped('module'))])}
        for package in self:
            module = modules.get(package.module)
            installed = module.latest_version if module and module.state == 'installed' else False
            package.installed_version = installed
            if not installed:
                package.kind = 'install'
            else:
                new, old = webdoo_package.version_key(package.version), webdoo_package.version_key(installed)
                package.kind = 'update' if new > old else 'same' if new == old else 'downgrade'

    @api.model
    def storage_dir(self):
        """Carpeta de paquetes de esta base, dentro del data_dir (el orquestador la lee)."""
        path = os.path.join(config['data_dir'], 'webdoo', self.env.cr.dbname, 'packages')
        os.makedirs(path, mode=0o750, exist_ok=True)
        return path

    def path(self):
        self.ensure_one()
        return os.path.join(self.storage_dir(), f'{self.sha256}.zip')

    @api.model
    def _store(self, data, origin, series=None, source=None):
        """Valida ``data`` (bytes de un zip) y lo deja preparado. Nunca ejecuta nada del paquete."""
        if not self.env.is_admin():
            raise UserError(_("Only administrators can add modules."))
        current = self.env['webdoo.module.source'].current_series()
        series = series or current
        # A package for the running series must accept the running release.
        running = webdoo_version.version() if series == current else None
        try:
            info = webdoo_package.inspect_zip(data, module=source.module if source else None,
                                              series=series, webdoo_version=running)
        except webdoo_package.PackageError as e:
            raise UserError(_("This module package is not valid:\n%s", '\n'.join(f'- {err}' for err in e.errors))) from e
        existing = self.search([('sha256', '=', info.sha256), ('series', '=', series)], limit=1)
        if existing:
            if existing.state in ('failed', 'discarded'):
                existing.write({'state': 'staged', 'note': False})
            return existing
        missing_python = [req for req in info.python if not importlib.util.find_spec(_import_name(req))]
        package = self.create({
            'module': info.module,
            'version': info.version,
            'series': info.series,
            'sha256': info.sha256,
            'size': info.size,
            'origin': origin,
            'source_id': source.id if source else False,
            'depends': ','.join(info.depends),
            'python_requirements': json.dumps(info.python),
            'needs_rebuild': bool(missing_python),
        })
        tmp = package.path() + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, package.path())
        if not source:
            kind, location = parse_source((info.webdoo or {}).get('source'))
            Source = self.env['webdoo.module.source']
            if not Source.search_count([('module', '=', info.module)]):
                Source.create({'module': info.module, 'kind': kind or 'upload', 'location': location,
                               'from_manifest': bool(kind)})
        return package

    def unlink(self):
        for package in self:
            try:
                os.remove(package.path())
            except FileNotFoundError:
                pass
        return super().unlink()

    def action_discard(self):
        self.filtered(lambda p: p.state in ('staged', 'failed')).write({'state': 'discarded'})

    def _check_dependencies(self):
        """Dependencias que no estarán disponibles ni instaladas ni en este lote."""
        available = set(self.env['ir.module.module'].sudo().search([]).mapped('name')) | set(self.mapped('module'))
        missing = {}
        for package in self:
            gaps = [dep for dep in (package.depends or '').split(',') if dep and dep not in available]
            if gaps:
                missing[package.module] = gaps
        return missing

    def action_apply(self):
        """Aplica los paquetes preparados: los instala o actualiza.

        En una instancia gestionada (Docker o servicio local) el código lo
        cambia el orquestador: ``_webdoo_apply`` lo implementa
        ``webdoo_orchestrator``. En modo desarrollo se extraen en la carpeta
        ``webdoo_dev_addons_path`` de la configuración, si existe.
        """
        packages = self.filtered(lambda p: p.state == 'staged')
        if not packages:
            raise UserError(_("There are no packages ready to apply."))
        if missing := packages._check_dependencies():
            raise UserError(_("Some dependencies are missing:\n%s", '\n'.join(
                f'- {module}: {", ".join(deps)}' for module, deps in missing.items())))
        return packages._webdoo_apply()

    def _webdoo_apply(self):
        if webdoo_runtime.is_managed():
            raise UserError(_("This instance is managed by an orchestrator, but the module webdoo_orchestrator "
                              "is not installed."))
        target = config.get('webdoo_dev_addons_path')
        if not target or not os.path.isdir(target):
            raise UserError(_("In development mode, set webdoo_dev_addons_path in the configuration file to a "
                              "folder of the addons path where Webdoo may extract modules."))
        for package in self:
            webdoo_package.safe_extract(package.path(), target, module=package.module)
        Module = self.env['ir.module.module'].sudo()
        Module.update_list()
        modules = Module.search([('name', 'in', self.mapped('module'))])
        self.write({'state': 'applied'})
        to_install = modules.filtered(lambda m: m.state == 'uninstalled')
        to_upgrade = modules - to_install
        if to_upgrade:
            to_upgrade.button_upgrade()
        if to_install:
            to_install.button_install()
        return Module.browse().next()
