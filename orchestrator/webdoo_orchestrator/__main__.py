# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""python -m webdoo_orchestrator <comando>

    serve       API firmada (lo que usa la interfaz de Webdoo)
    autotune    escribe la configuración ajustada a CPU/RAM (arranque)
    import SHA256 [--mode move|copy]   takes outbox/<SHA256>.tar into the backups (then: rollback ID)
    status | backup | rollback ID | plan SHA… | apply PLAN
    check            busca versiones nuevas de Webdoo
    update [VERSIÓN] update menor dentro de la serie (20.0.N -> 20.0.M)
    upgrade SERIE|VERSIÓN [PLAN]   migración a otra serie
"""
import argparse
import json
import logging
import sys
from pathlib import Path

from . import autotune
from . import config as config_mod
from .api import serve
from .drivers import make_driver
from .engine import IMPORT_MODES, Engine


def main(argv=None):
    parser = argparse.ArgumentParser(prog='webdoo-orchestrator', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('-c', '--config', help='TOML configuration file')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('serve')
    tune = sub.add_parser('autotune')
    tune.add_argument('--odoo-conf', help='write the Webdoo configuration (base + tuning) to this file')
    tune.add_argument('--base', help='base Webdoo configuration file ([options] section) to extend')
    tune.add_argument('--postgres-conf', help='write PostgreSQL settings to this file')
    tune.add_argument('--reserve-mb', type=int)
    tune.add_argument('--external-postgres', action='store_true')
    sub.add_parser('status')
    sub.add_parser('backup')
    p = sub.add_parser('rollback')
    p.add_argument('backup_id')
    p = sub.add_parser('import')
    p.add_argument('sha256')
    p.add_argument('--mode', choices=IMPORT_MODES,
                   help='for a backup of another installation: move the site here, or a test copy')
    p = sub.add_parser('plan')
    p.add_argument('sha256', nargs='+')
    p.add_argument('--series')
    p = sub.add_parser('apply')
    p.add_argument('plan_id')
    sub.add_parser('check')
    p = sub.add_parser('update')
    p.add_argument('version', nargs='?')
    p = sub.add_parser('upgrade')
    p.add_argument('series')
    p.add_argument('plan_id', nargs='?')
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')

    if args.command == 'autotune':
        # No necesita la configuración completa: lo usa el entrypoint de cada contenedor.
        reserve = args.reserve_mb
        bundled = not args.external_postgres
        if args.config:
            cfg = config_mod.load(args.config)
            reserve = reserve if reserve is not None else cfg.reserve_mb
            bundled = cfg.postgres.mode == 'bundled'
        tuning = autotune.compute(autotune.detect(), 512 if reserve is None else reserve, bundled)
        if args.odoo_conf:
            base = Path(args.base).read_text(encoding='utf-8') if args.base else '[options]\n'
            Path(args.odoo_conf).write_text(base.rstrip('\n') + '\n# autotune\n' + autotune.odoo_options(tuning), encoding='utf-8')
        if args.postgres_conf:
            Path(args.postgres_conf).write_text(autotune.postgres_options(tuning), encoding='utf-8')
        print(json.dumps(tuning.to_dict(), indent=1))  # noqa: T201
        return 0

    cfg = config_mod.load(args.config)
    engine = Engine(cfg, make_driver(cfg), background=args.command == 'serve')
    if args.command == 'serve':
        engine.ensure_initialized()
        engine.recover()
        serve(engine, cfg.secret(), cfg.listen)
        return 0
    actions = {
        'status': lambda: engine.status(),
        'backup': lambda: engine.backup(),
        'rollback': lambda: engine.rollback(args.backup_id),
        'import': lambda: engine.import_backup(args.sha256, args.mode),
        'plan': lambda: engine.plan([{'sha256': s} for s in args.sha256], args.series),
        'apply': lambda: engine.apply(args.plan_id),
        'upgrade': lambda: engine.upgrade(args.series, args.plan_id),
        'check': lambda: engine.check_updates(),
        'update': lambda: engine.update(args.version),
    }
    result = actions[args.command]()
    engine.restart_if_pending()    # direct install: the server takes the new version's code
    print(json.dumps(result, indent=1, default=str))  # noqa: T201
    return 1 if isinstance(result, dict) and result.get('state') == 'failed' else 0


if __name__ == '__main__':
    sys.exit(main())
