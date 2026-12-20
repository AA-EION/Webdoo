#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Check that every Webdoo module declares the releases it supports.

Each module of this repository written for Webdoo (its manifest names Issen
Software Group) must have ``'webdoo': {'versions': '<spec>'}``: the releases of
the series it works with (see ``odoo/tools/webdoo_version.py``). Because these
modules ship inside Webdoo, the spec must accept the release being built: the
``--version`` given, the ``WEBDOO_VERSION`` file, or the next ``v<series>.<n>``
after the newest tag.

    tools/webdoo/check_compat.py [--version 20.0.4] [module_dir ...]

Exits with 1 and lists the problems if any module fails.
"""
import argparse
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'odoo' / 'tools' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def series():
    text = (ROOT / 'odoo' / 'release.py').read_text(encoding='utf-8')
    major, minor = re.search(r'^version_info = \((\d+), (\d+)', text, re.M).groups()
    return f'{major}.{minor}'


def upcoming(current_series):
    """The release this code will become."""
    path = ROOT / 'WEBDOO_VERSION'
    if path.is_file():
        return path.read_text(encoding='utf-8').strip()
    tags = subprocess.run(['git', 'tag', '--list', f'v{current_series}.*'], cwd=ROOT,
                          capture_output=True, text=True, check=False).stdout.split()
    numbers = [int(m.group(1)) for t in tags if (m := re.match(rf'^v{re.escape(current_series)}\.(\d+)$', t))]
    return f"{current_series}.{max(numbers, default=-1) + 1}"


def webdoo_modules():
    for base in ('addons', 'odoo/addons'):
        for manifest in sorted((ROOT / base).glob('*/__manifest__.py')):
            if 'Issen Software Group' in manifest.read_text(encoding='utf-8'):
                yield manifest.parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--version', help='Webdoo release that every module must accept')
    parser.add_argument('modules', nargs='*', type=Path)
    args = parser.parse_args(argv)
    package = _load('webdoo_package')
    current = series()
    version = args.version or upcoming(current)
    modules = args.modules or list(webdoo_modules())
    failures = 0
    for module_dir in modules:
        for problem in package.module_dir_compat_problems(module_dir, webdoo_version=version, series=current):
            print(f'{module_dir.name}: {problem}')  # noqa: T201
            failures += 1
    summary = 'all declare it supported.' if not failures else f'{failures} problem(s).'
    print(f'{len(modules)} modules checked against Webdoo {version}: {summary}')  # noqa: T201
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
