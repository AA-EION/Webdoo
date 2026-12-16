# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Carga los módulos compartidos con Webdoo (solo biblioteca estándar).

En la imagen del orquestador se copian a ``webdoo_orchestrator/_shared``;
desde una copia de la repo se leen de ``odoo/tools``.
"""
import importlib.util
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_CANDIDATES = (_HERE / '_shared', _HERE.parent.parent / 'odoo' / 'tools')


def _load(name):
    for folder in _CANDIDATES:
        path = folder / f'{name}.py'
        if path.is_file():
            spec = importlib.util.spec_from_file_location(f'webdoo_orchestrator._{name}', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise ImportError(f'{name}.py not found in {", ".join(map(str, _CANDIDATES))}')


package = _load('webdoo_package')
signing = _load('webdoo_signing')
versions = _load('webdoo_version')
