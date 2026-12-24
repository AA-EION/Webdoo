# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas para autores de módulos de Webdoo.

    odoo-bin webdoo new NOMBRE [-d CARPETA]           # módulo nuevo listo para publicar
    odoo-bin webdoo package RUTA_MODULO [-o dist]     # zip + webdoo-manifest.json
    odoo-bin webdoo package MODULO_A MODULO_B…        # zip + webdoo-manifest-<modulo>.json de cada uno
    odoo-bin webdoo inspect PAQUETE.zip [--series 20.0] [--webdoo-version 20.0.3]
    odoo-bin webdoo snapshot -d BD -m MODULO [--out RUTA]
    odoo-bin webdoo diff VIEJA.json NUEVA.json
    odoo-bin webdoo check RUTA_MODULO                 # instantáneas, migraciones, MCP, versiones
    odoo-bin webdoo runtime                           # docker / local / dev
"""
import json
import sys
from pathlib import Path

from odoo.cli.command import Command


class Webdoo(Command):
    """Package, inspect and snapshot Webdoo modules"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        sub = self.parser.add_subparsers(dest='subcommand', required=True)

        p = sub.add_parser('new', help="Create a module ready to release (model, page, MCP tools, tests, CI)")
        p.add_argument('name', help="technical name, e.g. my_module")
        p.add_argument('-d', '--dest', default='.', help="folder where the module is created")
        p.add_argument('--title')
        p.add_argument('--summary')
        p.add_argument('--author')
        p.add_argument('--website')
        p.add_argument('--source', help="github:owner/repo, gitlab:group/project, url:https://... or pypi:name")
        p.add_argument('--license', default='LGPL-3')
        p.set_defaults(func=self._new)

        p = sub.add_parser('package', help="Build <module>-<version>.zip and webdoo-manifest.json")
        p.add_argument('module_dirs', nargs='+', metavar='module_dir')
        p.add_argument('--per-module', action='store_true',
                       help="write webdoo-manifest-<module>.json, for a repository that publishes several modules "
                            "(always so when several folders are given)")
        p.add_argument('-o', '--out', default='dist')
        p.add_argument('--changelog', help="JSON file with {lang: text}")
        p.set_defaults(func=self._package)

        p = sub.add_parser('inspect', help="Validate a module zip against the release contract")
        p.add_argument('zip')
        p.add_argument('--series')
        p.add_argument('--webdoo-version', help="Webdoo release that must be supported, e.g. 20.0.3")
        p.set_defaults(func=self._inspect)

        p = sub.add_parser('snapshot', help="Write upgrade/records/<version>.json for an installed module")
        p.add_argument('-c', '--config')
        p.add_argument('-d', '--database', dest='db_name', required=True)
        p.add_argument('-m', '--module', required=True)
        p.add_argument('--out', help="module directory (default: the module's path)")
        p.add_argument('--addons-path')
        p.set_defaults(func=self._snapshot)

        p = sub.add_parser('diff', help="Compare two snapshots")
        p.add_argument('old')
        p.add_argument('new')
        p.set_defaults(func=self._diff)

        p = sub.add_parser('check', help="Check snapshots, migration scripts and the MCP rules of a module")
        p.add_argument('module_dir')
        p.set_defaults(func=self._check)

        p = sub.add_parser('runtime', help="Print how this Webdoo is deployed")
        p.set_defaults(func=self._runtime)

    def run(self, cmdargs):
        args, extra = self.parser.parse_known_args(args=cmdargs)
        if extra and args.subcommand != 'snapshot':
            self.parser.error(f"unrecognized arguments: {' '.join(extra)}")
        args.server_args = extra  # snapshot: --db_host, --db_port… van a la config
        sys.exit(args.func(args) or 0)

    def _new(self, args):
        from odoo.tools.webdoo_scaffold import ScaffoldError, new_module  # noqa: PLC0415
        try:
            path = new_module(args.name, args.dest, title=args.title, summary=args.summary, author=args.author,
                              website=args.website, source=args.source, license=args.license)
        except ScaffoldError as e:
            print(f"error: {e}", file=sys.stderr)  # noqa: T201
            return 2
        print(path)  # noqa: T201
        return 0

    def _package(self, args):
        from odoo.tools.webdoo_package import PackageError, build_package  # noqa: PLC0415
        changelog = json.loads(Path(args.changelog).read_text('utf-8')) if args.changelog else None
        per_module = args.per_module or len(args.module_dirs) > 1
        failed = False
        for module_dir in args.module_dirs:
            try:
                zip_path, manifest_path, info = build_package(module_dir, args.out, changelog, per_module)
            except PackageError as e:
                failed = True
                for error in e.errors:
                    print(f"error: {module_dir}: {error}", file=sys.stderr)  # noqa: T201
                continue
            print(f"{zip_path}\n{manifest_path}\nsha256 {info.sha256}")  # noqa: T201
        return 2 if failed else 0

    def _inspect(self, args):
        from odoo.tools.webdoo_package import PackageError, inspect_zip  # noqa: PLC0415
        try:
            info = inspect_zip(Path(args.zip), series=args.series, webdoo_version=args.webdoo_version,
                               require_versions=True)
        except PackageError as e:
            for error in e.errors:
                print(f"error: {error}", file=sys.stderr)  # noqa: T201
            return 2
        print(json.dumps(info.to_release_manifest(Path(args.zip).name), indent=2))  # noqa: T201
        return 0

    def _snapshot(self, args):
        from odoo import SUPERUSER_ID  # noqa: PLC0415
        from odoo.api import Environment  # noqa: PLC0415
        from odoo.modules.module import get_module_path  # noqa: PLC0415
        from odoo.modules.registry import Registry  # noqa: PLC0415
        from odoo.tools import config, webdoo_records  # noqa: PLC0415

        config_args = ['--no-http', '-d', args.db_name, *args.server_args]
        if args.config:
            config_args += ['-c', args.config]
        if args.addons_path:
            config_args += ['--addons-path', args.addons_path]
        config.parse_config(config_args, setup_logging=True)
        with Registry(args.db_name).cursor() as cr:
            env = Environment(cr, SUPERUSER_ID, {})
            data = webdoo_records.snapshot(env, args.module)
        module_path = args.out or get_module_path(args.module)
        if not module_path:
            print(f"error: cannot find the path of {args.module}; use --out", file=sys.stderr)  # noqa: T201
            return 2
        print(webdoo_records.write_snapshot(data, module_path))  # noqa: T201
        return 0

    def _diff(self, args):
        from odoo.tools import webdoo_records  # noqa: PLC0415
        change = webdoo_records.diff(webdoo_records.load(args.old), webdoo_records.load(args.new))
        change['needs_migration_script'] = webdoo_records.needs_migration_script(change)
        print(json.dumps(change, indent=2, ensure_ascii=False))  # noqa: T201
        return 0

    def _check(self, args):
        from odoo.tools import webdoo_mcp_policy, webdoo_package, webdoo_records  # noqa: PLC0415
        problems = webdoo_records.check_chain(args.module_dir) + webdoo_mcp_policy.check_module_dir(args.module_dir)
        problems += webdoo_package.module_dir_compat_problems(args.module_dir)
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)  # noqa: T201
        return 2 if problems else 0

    def _runtime(self, args):
        from odoo.tools import webdoo_runtime  # noqa: PLC0415
        print(webdoo_runtime.runtime())  # noqa: T201
        return 0
