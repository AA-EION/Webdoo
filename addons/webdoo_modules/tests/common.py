# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import io
import zipfile

from odoo import release


def make_zip(module='webdoo_demo', version=None, depends=('base',), extra=None, manifest_extra=''):
    version = version or f'{release.serie}.1.0.0'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr(f'{module}/__init__.py', '')
        archive.writestr(f'{module}/__manifest__.py',
                         "{'name': 'Demo', 'version': %r, 'depends': %r, 'license': 'LGPL-3'%s}"
                         % (version, list(depends), manifest_extra))
        for name, content in (extra or {}).items():
            archive.writestr(name, content)
    return buffer.getvalue()
