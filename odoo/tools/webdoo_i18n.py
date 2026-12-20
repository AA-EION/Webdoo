# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Compressed translations.

Webdoo ships every translation of every module, but compressed: the image build
turns each ``i18n/<lang>.po`` into ``<lang>.po.xz`` (``.pot`` files stay as they
are). When a language is used, the files it needs are decompressed once into
``<data_dir>/i18n`` and read from there. Nothing is downloaded: the data is in
the image.

A checkout of the repository keeps the plain ``.po`` files, which are always
preferred, so development and upstream syncs work as in Odoo.

Run as a script at build time (no Odoo import)::

    python3 odoo/tools/webdoo_i18n.py compress /opt/webdoo
"""
import lzma
import os
import sys
import tempfile
from pathlib import Path

SUFFIX = '.xz'
CACHE_DIRNAME = 'i18n'


def cache_root():
    from odoo.tools import config  # noqa: PLC0415
    return os.path.join(config['data_dir'], CACHE_DIRNAME)


def _stamp(src):
    st = os.stat(src)
    return f'{st.st_size:x}-{int(st.st_mtime):x}'


def unpack(compressed_path, rel_path):
    """Return the path of the decompressed copy of ``compressed_path``.

    ``rel_path`` is the path relative to the addons folder, e.g.
    ``website/i18n/es.po``. The copy lives in ``<cache>/<stamp>/<rel_path>``:
    the stamp changes when the image brings a new version of the file, so a
    stale copy is never used. The write is atomic (several workers may ask for
    the same file at once).
    """
    target = os.path.join(cache_root(), _stamp(compressed_path), rel_path)
    if os.path.exists(target):
        return target
    os.makedirs(os.path.dirname(target), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), prefix='.tmp-')
    try:
        with os.fdopen(fd, 'wb') as out, lzma.open(compressed_path, 'rb') as src:
            while chunk := src.read(1 << 20):
                out.write(chunk)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return target


def find_po(rel_path):
    """Resolve ``rel_path`` (``<module>/i18n/<lang>.po``) to a readable file.

    :raise FileNotFoundError: when neither the plain nor the compressed file exists
    """
    from odoo.tools.misc import file_path  # noqa: PLC0415
    try:
        return file_path(rel_path)
    except FileNotFoundError:
        compressed = file_path(rel_path + SUFFIX)
    return unpack(compressed, rel_path)


def module_pot(po_path):
    """The ``.pot`` of a decompressed ``.po``: it stays in the module folder."""
    path = Path(po_path)
    module, i18n_dir = path.parent.parent.name, path.parent.name
    from odoo.tools.misc import file_path  # noqa: PLC0415
    try:
        return file_path(f'{module}/{i18n_dir}/{module}.pot')
    except FileNotFoundError:
        return False


def compress(root):
    """Compress every ``i18n*/<lang>.po`` under ``root`` (build time)."""
    before = after = count = 0
    for base in ('addons', 'odoo/addons', 'themes'):
        for po in sorted(Path(root, base).glob('*/i18n*/*.po')):
            data = po.read_bytes()
            packed = lzma.compress(data, preset=6)
            out = po.with_name(po.name + SUFFIX)
            out.write_bytes(packed)
            po.unlink()
            before += len(data)
            after += len(packed)
            count += 1
    print(f'{count} translation files: {before / 1e6:.1f} MB -> {after / 1e6:.1f} MB')


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != 'compress':
        sys.exit(__doc__)
    compress(sys.argv[2])
