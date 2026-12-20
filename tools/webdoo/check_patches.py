#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Checks that every change Webdoo makes to Odoo's files is accounted for.

    tools/webdoo/check_patches.py [--upstream odoo/20.0] [--list-modules]

Compares the tree with the Odoo commit it was last merged with
(``git merge-base HEAD <upstream>``). Each file of a module Webdoo keeps that
differs from Odoo must be one of:

* reproduced by the re-runnable scripts: running ``rebrand.py`` and
  ``monochrome.py`` on Odoo's version of the file gives exactly Webdoo's;
* deleted by ``strip_calls.py`` or listed in ``removed_paths.txt``;
* listed in ``tools/webdoo/PATCHES.md`` (a path, a glob such as
  ``addons/website/views/snippets/s_*.xml``, a folder ending in ``/``, or a
  module name for whole-module notes).

Anything else is an undocumented patch: it would be lost or conflict at the
next merge (AGENTS.md 2.1). Exit code 1 lists them.

``--list-modules`` prints the Odoo modules that Webdoo changes, one per line,
for CI to run their tests. Changes to translations only (``i18n/``) and to
tests only do not count; modules that are not installable in Webdoo (pruned
test modules) are left out too.
"""
import argparse
import ast
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / 'tools' / 'webdoo'
MODULE_DIRS = ('addons/', 'odoo/addons/')


def git(*args, check=True):
    return subprocess.run(['git', *args], cwd=ROOT, check=check, capture_output=True, text=True).stdout


def module_of(path):
    for base in MODULE_DIRS:
        if path.startswith(base):
            rest = path[len(base):]
            if '/' in rest:
                return base + rest.split('/', 1)[0]
    return None


def is_webdoo_module(module_dir):
    manifest = ROOT / module_dir / '__manifest__.py'
    return manifest.is_file() and 'Issen Software Group' in manifest.read_text(encoding='utf-8')


def patches_patterns():
    """Paths, globs and module names written in backticks in PATCHES.md."""
    text = (TOOLS / 'PATCHES.md').read_text(encoding='utf-8')
    patterns, modules = [], set()
    for token in re.findall(r'`([^`\s]+)`', text):
        token = token.strip().rstrip(',')
        if '/' in token or token.endswith(('.py', '.xml', '.js', '.scss', '.css', '.svg', '.png', '.po', '.pot')):
            patterns.append(token)
        elif re.fullmatch(r'[a-z][a-z0-9_]+', token):
            modules.add(token)
    return patterns, modules


def covered(path, patterns, modules):
    for pattern in patterns:
        if pattern.endswith('/') and path.startswith(pattern):
            return True
        if path == pattern or fnmatch.fnmatch(path, pattern):
            return True
        # `addons/web/static/img/` style folders written without the slash
        if not any(c in pattern for c in '*?[') and path.startswith(pattern.rstrip('/') + '/'):
            return True
    # Short paths in PATCHES.md are relative to the module (`controllers/main.py` of `website`).
    module = module_of(path)
    if module and module.rsplit('/', 1)[1] in modules:
        relative = path[len(module) + 1:]
        if any(fnmatch.fnmatch(relative, p) or relative == p for p in patterns):
            return True
    return False


def removed_patterns():
    lines = (TOOLS / 'removed_paths.txt').read_text(encoding='utf-8').splitlines()
    removed = [re.sub(r'#.*', '', line).strip() for line in lines]
    strip = ast.parse((TOOLS / 'strip_calls.py').read_text(encoding='utf-8'))
    for node in ast.walk(strip):
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'PATHS' for t in node.targets):
            removed += ['addons/mail/' + ast.literal_eval(elt) for elt in node.value.elts]
    return [r for r in removed if r]


def reproduce(base, paths):
    """Odoo's version of ``paths`` after the re-runnable scripts, in a scratch tree."""
    scratch = Path(tempfile.mkdtemp(prefix='webdoo-patches-'))
    try:
        modules = sorted({module_of(p) for p in paths if module_of(p)})
        wanted = list(paths) + [f'{m}/__manifest__.py' for m in modules]
        for base_dir in ('addons', 'odoo/addons'):
            (scratch / base_dir).mkdir(parents=True, exist_ok=True)
        archive = subprocess.run(['git', 'archive', base, '--', *wanted], cwd=ROOT, capture_output=True, check=False)
        if archive.returncode:
            # Some of the paths are not in Odoo's tree: extract them one by one.
            for path in wanted:
                data = subprocess.run(['git', 'show', f'{base}:{path}'], cwd=ROOT, capture_output=True, check=False)
                if data.returncode == 0:
                    target = scratch / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data.stdout)
        else:
            subprocess.run(['tar', '-x', '-C', str(scratch)], input=archive.stdout, check=True)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        for script in ('rebrand.py', 'monochrome.py'):
            done = subprocess.run([sys.executable, str(TOOLS / script), str(scratch)], cwd=scratch, env=env,
                                  check=False, capture_output=True, text=True)
            if done.returncode:
                # A script that cannot run (Pillow missing for monochrome.py) would
                # make its changes look unexplained: stop with its error instead.
                sys.exit(f'{script} failed in the scratch tree:\n{done.stderr[-2000:]}')
        result = {}
        for path in paths:
            target = scratch / path
            result[path] = target.read_bytes() if target.is_file() else None
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--upstream', default='odoo/20.0')
    parser.add_argument('--list-modules', action='store_true')
    args = parser.parse_args(argv)

    base = git('merge-base', 'HEAD', args.upstream).strip()
    changes = []
    for line in git('diff', '--name-status', '--no-renames', base, 'HEAD').splitlines():
        status, path = line.split('\t', 1)
        module = module_of(path)
        if not module or is_webdoo_module(module):
            continue
        if not (ROOT / module / '__manifest__.py').is_file():
            continue                     # pruned module
        changes.append((status, path, module))

    if args.list_modules:
        code = {m for _s, p, m in changes if '/i18n/' not in p and '/tests/' not in p}
        for module in sorted(m.rsplit('/', 1)[1] for m in code if (ROOT / m / '__manifest__.py').is_file()):
            print(module)  # noqa: T201
        return 0

    patterns, modules = patches_patterns()
    removed = removed_patterns()
    modified = [p for s, p, _m in changes if s == 'M']
    reproduced = reproduce(base, modified) if modified else {}
    problems = []
    by_script = 0
    for status, path, _module in changes:
        if status == 'D' and any(path == r.rstrip('/') or path.startswith(r.rstrip('/') + '/') for r in removed):
            continue
        if status == 'M' and reproduced.get(path) == (ROOT / path).read_bytes():
            by_script += 1
            continue
        if covered(path, patterns, modules):
            continue
        problems.append(f'{status} {path}')
    print(f'Odoo {base[:10]}: {len(changes)} files of kept Odoo modules differ; '  # noqa: T201
          f'{by_script} come from the re-runnable scripts, {len(changes) - by_script - len(problems)} '
          f'are in PATCHES.md or removed_paths.txt.')
    if problems:
        print('\nChanges to Odoo files that tools/webdoo/PATCHES.md does not list '  # noqa: T201
              '(add them there, or make a script redo them):')
        for problem in problems:
            print('  ' + problem)  # noqa: T201
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
