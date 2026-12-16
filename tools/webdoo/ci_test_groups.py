#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Split the modules whose tests CI runs into groups, as a GitHub Actions matrix.

    tools/webdoo/ci_test_groups.py [--upstream odoo/20.0]

Prints ``{"include": [{"group": ..., "modules": "a,b", "tags": "/a,/b"}, ...]}``.

* ``webdoo``: every Webdoo module (manifest by Issen Software Group);
* the Odoo modules Webdoo changes in code (``check_patches.py --list-modules``),
  split into ``core``, ``website``, ``shop`` and ``l10n`` so each job stays
  well under the runner's time limit. Without the upstream branch (a fork
  without the ``odoo`` remote), every group of kept Odoo modules is listed by
  ``keep.txt`` instead.

``test_lint`` has its own job and is never in a group.

``--leaf-first`` prints the Webdoo modules instead, comma-separated, modules
that others depend on last: the order in which uninstalling one never takes
another one of the list with it (for the install/uninstall/reinstall job).
"""
import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHOP = ('account', 'analytic', 'product', 'sale', 'stock', 'loyalty', 'payment', 'website_sale', 'website_payment')
WEBSITE = ('website', 'theme_', 'mass_mailing', 'survey', 'event', 'gamification')
SKIP = {'test_lint'}


def webdoo_modules():
    return sorted(
        m.parent.name
        for base in ('addons', 'odoo/addons') for m in (ROOT / base).glob('*/__manifest__.py')
        if 'Issen Software Group' in m.read_text(encoding='utf-8'))


def leaf_first(modules):
    """``modules`` ordered so that each comes before every module it depends on."""
    depends = {}
    for name in modules:
        path = next(p for base in ('addons', 'odoo/addons') if (p := ROOT / base / name / '__manifest__.py').is_file())
        depends[name] = set(ast.literal_eval(path.read_text(encoding='utf-8')).get('depends', [])) & set(modules)
    order, done = [], set()
    while len(order) < len(modules):
        # A module goes next when every module that depends on it is already listed.
        ready = sorted(m for m in modules if m not in done
                       and all(o in done for o in modules if m in depends[o]))
        if not ready:
            raise SystemExit('dependency cycle between Webdoo modules')
        order += ready
        done.update(ready)
    return order


def changed_odoo_modules(upstream):
    result = subprocess.run([sys.executable, str(ROOT / 'tools/webdoo/check_patches.py'), '--upstream', upstream,
                             '--list-modules'], cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode:
        sys.stderr.write(result.stderr)
        keep = (ROOT / 'tools/webdoo/keep.txt').read_text(encoding='utf-8').split()
        return sorted(m for m in keep if not m.startswith('#') and (ROOT / 'addons' / m).is_dir())
    return result.stdout.split()


def group_of(module):
    if module.startswith('l10n_'):
        return 'l10n'
    if module.startswith(SHOP) or module.endswith('_sale') or '_sale_' in module:
        return 'shop'
    if module.startswith(WEBSITE):
        return 'website'
    return 'core'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--upstream', default='odoo/20.0')
    parser.add_argument('--leaf-first', action='store_true')
    args = parser.parse_args(argv)
    if args.leaf_first:
        print(','.join(leaf_first(webdoo_modules())))  # noqa: T201
        return 0
    groups = {'webdoo': webdoo_modules()}
    for module in changed_odoo_modules(args.upstream):
        if module not in SKIP and module not in groups['webdoo']:
            groups.setdefault(group_of(module), []).append(module)
    include = [{'group': name, 'modules': ','.join(mods), 'tags': ','.join(f'/{m}' for m in mods)}
               for name, mods in groups.items() if mods]
    print(json.dumps({'include': include}))  # noqa: T201
    return 0


if __name__ == '__main__':
    sys.exit(main())
