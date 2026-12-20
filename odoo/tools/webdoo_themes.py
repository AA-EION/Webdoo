# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
# ruff: noqa: T201 (a command-line script)
"""Odoo design themes, downloaded instead of shipped.

Webdoo does not keep the design themes of Odoo (github.com/odoo/design-themes)
in its repository. This script downloads them at a pinned commit and:

* writes the photographs that Webdoo themes take from them, cropped to each
  picture key as listed in ``themes/odoo_photos.json`` (always: without them
  those themes show empty pictures);
* with ``--odoo-themes``, also copies the Odoo design themes into ``themes/``.

Usage::

    python3 odoo/tools/webdoo_themes.py fetch [ROOT] [--odoo-themes] [--source DIR]
    python3 odoo/tools/webdoo_themes.py check [ROOT]

``ROOT`` is the Webdoo tree (default: the one holding this file). ``--source``
uses a local checkout of design-themes instead of downloading it (offline
builds). Running ``fetch`` again does nothing if the same commit and mode are
already in place. Needs Pillow (in requirements.txt).
"""
import sys

# Run as a script, this folder (odoo/tools, with its own json.py, ...) must not
# shadow the standard library.
_here = __import__('os').path.realpath(__import__('os').path.dirname(__file__))
sys.path[:] = [p for p in sys.path if __import__('os').path.realpath(p or '.') != _here]

import argparse  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tarfile  # noqa: E402
import tempfile  # noqa: E402
import urllib.request  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = 'https://github.com/odoo/design-themes'
COMMIT = '32cf5657e2ffbb63b0f534d85f04b9ebec8af802'  # branch 20.0
ODOO_THEMES = (
    'theme_anelusia', 'theme_artists', 'theme_avantgarde', 'theme_aviato', 'theme_beauty',
    'theme_bewise', 'theme_bistro', 'theme_bookstore', 'theme_brutalist', 'theme_buzzy',
    'theme_care', 'theme_clean', 'theme_cobalt', 'theme_eclipse', 'theme_enark',
    'theme_graphene', 'theme_kea', 'theme_kiddo', 'theme_linea', 'theme_loftspace',
    'theme_monglia', 'theme_muse', 'theme_nano', 'theme_notes', 'theme_orchid',
    'theme_paptic', 'theme_pawtastic', 'theme_real_estate', 'theme_treehouse',
    'theme_vehicle', 'theme_yes', 'theme_zap', 'theme_zenith',
)
STAMP = '.design-themes'
PHOTOS = 'odoo_photos.json'


def _download(dest):
    """Extract design-themes at COMMIT into ``dest``; return the checkout folder."""
    url = f'https://codeload.github.com/odoo/design-themes/tar.gz/{COMMIT}'
    try:
        with urllib.request.urlopen(url, timeout=120) as resp:  # noqa: S310 (fixed https URL)
            data = resp.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tar:
            members = [m for m in tar.getmembers()
                       if m.name.split('/')[1:2] and m.name.split('/')[1] in ODOO_THEMES
                       and (m.isfile() or m.isdir())]
            tar.extractall(dest, members=members, filter='data')
        return next(Path(dest).iterdir())
    except OSError as e:
        if not shutil.which('git'):
            raise SystemExit(f"cannot download {url}: {e}") from e
        print(f"tarball download failed ({e}), trying git", file=sys.stderr)
    checkout = Path(dest) / 'design-themes'
    subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
    subprocess.run(['git', '-C', str(checkout), 'fetch', '-q', '--depth', '1', REPO, COMMIT], check=True)
    subprocess.run(['git', '-C', str(checkout), '-c', 'advice.detachedHead=false', 'checkout', '-q', 'FETCH_HEAD'], check=True)
    return checkout


def _photos(root):
    return json.loads((root / 'themes' / PHOTOS).read_text(encoding='utf-8'))


def fetch(root, odoo_themes=False, source=None):
    from PIL import Image, ImageOps  # noqa: PLC0415 (only this command needs Pillow)

    themes = root / 'themes'
    stamp = themes / STAMP
    mode = f"{COMMIT} {'all' if odoo_themes else 'photos'}\n"
    if stamp.is_file() and stamp.read_text() == mode and not check(root, quiet=True):
        print("design-themes already in place")
        return
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(source) if source else _download(tmp)
        missing = [t for t in ODOO_THEMES if not (src / t / '__manifest__.py').is_file()]
        if missing:
            raise SystemExit(f"{src} lacks {', '.join(missing)}")
        photos = _photos(root)
        for dest, origin, w, h in photos:
            out = themes / dest
            out.parent.mkdir(parents=True, exist_ok=True)
            im = ImageOps.fit(Image.open(src / origin).convert('RGB'), (w, h), Image.LANCZOS)
            im.save(out, 'WEBP', quality=78, method=6)
        print(f"{len(photos)} photographs written for Webdoo themes")
        if odoo_themes:
            for name in ODOO_THEMES:
                shutil.rmtree(themes / name, ignore_errors=True)
                shutil.copytree(src / name, themes / name)
            print(f"{len(ODOO_THEMES)} Odoo design themes copied to themes/")
    stamp.write_text(mode)


def check(root, quiet=False):
    """Return the photographs listed in odoo_photos.json that are missing."""
    missing = [dest for dest, *_ in _photos(root) if not (root / 'themes' / dest).is_file()]
    if not quiet:
        print(f"{len(missing)} missing photographs" + (": run `webdoo_themes.py fetch`" if missing else ""))
    return missing


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('fetch', 'check'))
    parser.add_argument('root', nargs='?', default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument('--odoo-themes', action='store_true', help="also copy the Odoo design themes into themes/")
    parser.add_argument('--source', help="local checkout of odoo/design-themes (no download)")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if args.command == 'fetch':
        fetch(root, args.odoo_themes, args.source)
        return 0
    return 1 if check(root) else 0


if __name__ == '__main__':
    sys.exit(main())
