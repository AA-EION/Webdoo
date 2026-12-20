#!/usr/bin/env python3
"""Poda de Webdoo: conserva solo los módulos de Odoo que Webdoo necesita.

Uso:
    python3 tools/webdoo/prune.py --check   # informa, no borra (sale con 1 si hay algo que podar)
    python3 tools/webdoo/prune.py --apply   # borra con `git rm` los módulos sobrantes

El conjunto que se conserva es:
  1. los módulos de keep.txt y su cierre de dependencias;
  2. las pasarelas de pago (payment_*) cuyas dependencias estén conservadas;
  3. las localizaciones (l10n_*) cuyas dependencias estén conservadas;
  4. los módulos auto_install cuyas dependencias estén conservadas, salvo exclude.txt.
En odoo/addons, base siempre se conserva y las pruebas del núcleo solo si sus
dependencias siguen existiendo.
"""
import argparse
import re
import ast
import fnmatch
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ADDONS = ROOT / 'addons'
CORE = ROOT / 'odoo' / 'addons'


def read_list(path):
    return [line.split('#')[0].strip() for line in path.read_text().splitlines()
            if line.split('#')[0].strip()]


def load_manifests():
    manifests = {}
    for root in (CORE, ADDONS):
        for manifest in root.glob('*/__manifest__.py'):
            manifests[manifest.parent.name] = (root, ast.literal_eval(manifest.read_text()))
    return manifests


def compute_keep(manifests, top, exclude):
    missing = [m for m in top if m not in manifests]
    if missing:
        sys.exit(f"keep.txt nombra módulos que no existen: {', '.join(missing)}")

    def closure(mods):
        seen, stack = set(), list(mods)
        while stack:
            mod = stack.pop()
            if mod in seen:
                continue
            if mod not in manifests:
                raise KeyError(mod)
            seen.add(mod)
            stack.extend(manifests[mod][1].get('depends', []))
        return seen

    def excluded(mod):
        return any(fnmatch.fnmatch(mod, pattern) for pattern in exclude)

    keep = closure(top) | {'base'}
    while True:
        added = set()
        for mod, (_root, manifest) in manifests.items():
            if mod in keep or excluded(mod):
                continue
            deps = set(manifest.get('depends', []))
            auto = manifest.get('auto_install')
            # Pasarelas, localizaciones, pruebas del núcleo y puentes auto_install se
            # conservan solo si todo lo que necesitan ya está conservado.
            family = mod.startswith(('payment_', 'l10n_')) or _root == CORE
            if (family or auto) and deps <= keep:
                added.add(mod)
        if not added:
            return keep
        keep |= added


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--apply', action='store_true')
    parser.add_argument('--list', action='store_true', help='imprime los módulos conservados')
    args = parser.parse_args()

    manifests = load_manifests()
    keep = compute_keep(manifests, read_list(HERE / 'keep.txt'), read_list(HERE / 'exclude.txt'))
    remove = sorted(str(root.relative_to(ROOT) / m) for m, (root, _) in manifests.items() if m not in keep)
    # Carpetas que upstream deja sin manifiesto (p. ej. solo traducciones de un módulo borrado).
    remove += sorted(
        str(d.relative_to(ROOT)) for root in (CORE, ADDONS) for d in root.iterdir()
        if d.is_dir() and not (d / '__manifest__.py').exists() and not d.name.startswith(('_', '.'))
        and subprocess.run(['git', 'ls-files', '--error-unmatch', '--', str(d)], cwd=ROOT,
                           capture_output=True).returncode == 0
    )
    # Las dependencias de lo conservado deben seguir existiendo tras la poda.
    broken = sorted(f'{m} -> {d}' for m in keep for d in manifests[m][1].get('depends', []) if d not in keep)

    # Código conservado que importa módulos podados (aviso: algunos imports son condicionales).
    import_re = re.compile(r'^\s*(?:from|import)\s+odoo\.addons\.([a-z0-9_]+)', re.M)
    dangling = sorted(
        f'{path.relative_to(ROOT)} -> {name}'
        for m in keep for path in (manifests[m][0] / m).rglob('*.py')
        for name in set(import_re.findall(path.read_text('utf-8', errors='ignore')))
        if name not in keep
    )

    if args.list:
        print('\n'.join(sorted(keep)))
    print(f'Conservados: {len(keep)} módulos. Por podar: {len(remove)}.', file=sys.stderr)
    if dangling:
        print('Aviso, importan módulos podados:\n  ' + '\n  '.join(dangling), file=sys.stderr)
    if broken:
        print('Dependencias rotas:\n  ' + '\n  '.join(broken), file=sys.stderr)
        return 2
    if args.check:
        return 1 if remove else 0
    if remove:
        subprocess.run(['git', 'rm', '-r', '-q', '-f', '--', *remove], cwd=ROOT, check=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
