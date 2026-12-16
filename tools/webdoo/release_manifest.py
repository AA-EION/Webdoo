#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Writes ``WEBDOO_VERSION`` and ``release.json`` for a Webdoo release.

    tools/webdoo/release_manifest.py --version 20.0.4 [--security] \\
        [--upstream-commit SHA] [--image ghcr.io/aa-eion/webdoo@sha256:...] \\
        [--source-asset webdoo-20.0.4.tar.gz] [--previous release.json] \\
        [--out release.json]

``release.json`` is what the Webdoo Orchestrator reads to decide and apply an
update (see ``doc/webdoo/releases.md``):

* ``modules``: every module shipped in this release with its full version
  (``20.0.1.6``). The orchestrator runs ``-u`` for each installed module whose
  version in the database differs, so it can jump several releases at once.
* ``security``: the release fixes a vulnerability.
* ``min_orchestrator``: oldest orchestrator that can apply it.
* ``image`` / ``source``: the pinned image (by digest) and the source tarball
  with its sha256 for the native install.

With ``--previous``, ``changed`` lists the modules whose version moved since
that release (for the release notes only; the orchestrator recomputes it).
"""
import argparse
import ast
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'odoo' / 'tools'))
import webdoo_version  # noqa: E402

ORCHESTRATOR_INIT = ROOT / 'orchestrator' / 'webdoo_orchestrator' / '__init__.py'


def full_version(series, version):
    """Same rule as ``odoo.modules.module.adapt_version``."""
    if version == series or version.startswith(series + '.'):
        return version
    return f'{series}.{version}'


def module_versions(series, root=ROOT):
    modules = {}
    for folder in ('addons', 'odoo/addons'):
        for manifest in sorted((root / folder).glob('*/__manifest__.py')):
            data = ast.literal_eval(manifest.read_text(encoding='utf-8'))
            if not data.get('installable', True):
                continue
            modules[manifest.parent.name] = full_version(series, str(data.get('version', '1.0')))
    return modules


def orchestrator_version():
    match = re.search(r"__version__ = '([^']+)'", ORCHESTRATOR_INIT.read_text(encoding='utf-8'))
    return match.group(1)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--version', required=True)
    parser.add_argument('--security', action='store_true')
    parser.add_argument('--upstream-commit', default='')
    parser.add_argument('--image', default='', help='pinned Webdoo image, repo@sha256:digest')
    parser.add_argument('--source-asset', default='', help='source tarball of the release (for its sha256)')
    parser.add_argument('--min-orchestrator', default='', help='default: the orchestrator in this tree')
    parser.add_argument('--previous', help='release.json of the previous release')
    parser.add_argument('--out', default='release.json')
    parser.add_argument('--write-version-file', action='store_true', help='also write WEBDOO_VERSION')
    args = parser.parse_args(argv)

    version = webdoo_version.check(args.version)
    series = webdoo_version.series_of(version)
    release_series = re.search(r"^version_info = \((\d+), (\d+)", (ROOT / 'odoo' / 'release.py').read_text(encoding='utf-8'), re.M)
    if f'{release_series.group(1)}.{release_series.group(2)}' != series:
        parser.error(f'{version} is not of the series of this tree ({release_series.group(1)}.{release_series.group(2)})')
    if args.image and not re.match(r'^[a-z0-9./_-]+@sha256:[0-9a-f]{64}$', args.image):
        parser.error('--image must be pinned by digest: repo@sha256:<64 hex>')

    modules = module_versions(series)
    data = {
        'format': 'webdoo-release',
        'format_version': 1,
        'version': version,
        'series': series,
        'date': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'security': args.security,
        'min_orchestrator': args.min_orchestrator or orchestrator_version(),
        'upstream': {'repository': 'odoo/odoo', 'branch': series, 'commit': args.upstream_commit},
        'image': args.image,
        'modules': modules,
    }
    if args.source_asset:
        asset = Path(args.source_asset)
        data['source'] = {'asset': asset.name, 'sha256': sha256_file(asset)}
    if args.previous:
        previous = json.loads(Path(args.previous).read_text(encoding='utf-8'))
        old = previous.get('modules') or {}
        data['previous'] = previous.get('version')
        data['changed'] = sorted(m for m, v in modules.items() if old.get(m) not in (None, v))
        data['added'] = sorted(set(modules) - set(old))
    Path(args.out).write_text(json.dumps(data, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    if args.write_version_file:
        (ROOT / 'WEBDOO_VERSION').write_text(version + '\n', encoding='utf-8')
    print(f'{args.out}: Webdoo {version}, {len(modules)} modules')  # noqa: T201
    return 0


if __name__ == '__main__':
    sys.exit(main())
