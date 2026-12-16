# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Paquetes de módulos de Webdoo: zip del módulo + ``webdoo-manifest.json``.

Contrato (versión 1)
--------------------
Cada release de un módulo publica dos archivos:

* ``<modulo>-<version>.zip``: una sola carpeta raíz con el nombre del módulo y
  su ``__manifest__.py`` dentro.
* ``webdoo-manifest.json``::

    {
      "schemaVersion": 1,
      "module": "mi_modulo",
      "version": "20.0.1.2.0",          # serie de Webdoo + versión del módulo
      "series": "20.0",
      "zip": "mi_modulo-20.0.1.2.0.zip", # nombre o URL del zip
      "sha256": "…64 hex…",
      "depends": ["website"],
      "python": ["requests>=2"],         # external_dependencies.python
      "changelog": {"es": "…", "en": "…"}   # opcional
    }

Todo el análisis es estático: el ``__manifest__.py`` se lee con
``ast.literal_eval`` y nada del paquete se ejecuta. Solo usa la biblioteca
estándar, para que lo puedan usar la CLI, los módulos y el orquestador.
"""
import ast
import hashlib
import io
import json
import re
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

SCHEMA_VERSION = 1
MANIFEST_NAME = 'webdoo-manifest.json'
MODULE_RE = re.compile(r'^[a-z][a-z0-9_]{1,63}$')
VERSION_RE = re.compile(r'^(\d+\.\d+)\.\d+\.\d+\.\d+$')
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')

MAX_ZIP_BYTES = 100 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
MAX_FILES = 20000
EXCLUDED_PARTS = {'__pycache__', '.git', '.github', '.idea', '.vscode', 'node_modules'}
EXCLUDED_SUFFIXES = {'.pyc', '.pyo'}


class PackageError(ValueError):
    """El paquete no cumple el contrato. ``errors`` lista cada motivo."""

    def __init__(self, errors):
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        super().__init__('; '.join(self.errors))


@dataclass
class PackageInfo:
    module: str
    version: str
    series: str
    sha256: str
    depends: list = field(default_factory=list)
    python: list = field(default_factory=list)
    name: str = ''
    license: str = ''
    webdoo: dict = field(default_factory=dict)
    files: int = 0
    size: int = 0

    def to_release_manifest(self, zip_name, changelog=None):
        data = {
            'schemaVersion': SCHEMA_VERSION,
            'module': self.module,
            'version': self.version,
            'series': self.series,
            'zip': zip_name,
            'sha256': self.sha256,
            'depends': sorted(self.depends),
            'python': sorted(self.python),
        }
        if changelog:
            data['changelog'] = changelog
        return data


def parse_manifest(text):
    try:
        manifest = ast.literal_eval(text)
    except (ValueError, SyntaxError) as e:
        raise PackageError(f'__manifest__.py is not a literal dict: {e}') from e
    if not isinstance(manifest, dict):
        raise PackageError('__manifest__.py must be a dict')
    return manifest


def series_of(version):
    match = VERSION_RE.match(version or '')
    return match.group(1) if match else None


def version_key(version):
    return tuple(int(part) for part in re.findall(r'\d+', version or ''))


def sha256_of(data_or_path):
    digest = hashlib.sha256()
    if isinstance(data_or_path, (bytes, bytearray)):
        digest.update(data_or_path)
    else:
        with open(data_or_path, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''):
                digest.update(chunk)
    return digest.hexdigest()


def _check_member(info, errors):
    path = PurePosixPath(info.filename)
    if info.filename.startswith('/') or '\\' in info.filename or '..' in path.parts:
        errors.append(f'unsafe path in zip: {info.filename}')
    mode = info.external_attr >> 16
    if mode and stat.S_ISLNK(mode):
        errors.append(f'symbolic links are not allowed: {info.filename}')


def _mcp_policy():
    """``webdoo_mcp_policy`` inside Webdoo, or the copy next to this file (orchestrator image)."""
    try:
        from odoo.tools import webdoo_mcp_policy  # noqa: PLC0415
    except ImportError:
        import importlib.util  # noqa: PLC0415
        path = Path(__file__).with_name('webdoo_mcp_policy.py')
        spec = importlib.util.spec_from_file_location('webdoo_mcp_policy', path)
        webdoo_mcp_policy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(webdoo_mcp_policy)
    return webdoo_mcp_policy


def _mcp_problems(archive, root, python):
    """Un módulo no puede servir su propio servidor MCP (ver ``webdoo_mcp_policy``)."""
    webdoo_mcp_policy = _mcp_policy()
    files = []
    for name in archive.namelist():
        parts = PurePosixPath(name).parts
        if name.endswith('.py') and 'tests' not in parts[1:]:
            files.append((name, archive.read(name).decode('utf-8', errors='replace')))
    return webdoo_mcp_policy.check_requirements(python) + webdoo_mcp_policy.check_files(root, files)


def inspect_zip(source, series=None, module=None):
    """Valida un zip de módulo y devuelve su ``PackageInfo``.

    :param source: ruta o bytes del zip.
    :param series: serie de Webdoo que debe declarar (``'20.0'``), o None.
    :param module: nombre de módulo esperado, o None.
    """
    data = source if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    errors = []
    if len(data) > MAX_ZIP_BYTES:
        raise PackageError(f'zip is larger than {MAX_ZIP_BYTES // (1024 * 1024)} MB')
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise PackageError('not a valid zip file') from e
    with archive:
        members = archive.infolist()
        if len(members) > MAX_FILES:
            errors.append(f'zip has more than {MAX_FILES} files')
        total = 0
        roots = set()
        for info in members:
            _check_member(info, errors)
            total += info.file_size
            parts = PurePosixPath(info.filename).parts
            if parts:
                roots.add(parts[0])
        if total > MAX_UNCOMPRESSED_BYTES:
            errors.append('zip expands to more than %d MB' % (MAX_UNCOMPRESSED_BYTES // (1024 * 1024)))
        if len(roots) != 1:
            errors.append('zip must contain exactly one top-level folder named after the module')
            raise PackageError(errors)
        root = roots.pop()
        if not MODULE_RE.match(root):
            errors.append(f'invalid module name: {root!r}')
        if module and root != module:
            errors.append(f'zip contains module {root!r}, expected {module!r}')
        try:
            manifest = parse_manifest(archive.read(f'{root}/__manifest__.py').decode('utf-8'))
        except KeyError:
            errors.append(f'{root}/__manifest__.py is missing')
            raise PackageError(errors) from None
        version = manifest.get('version', '')
        pkg_series = series_of(version)
        if not pkg_series:
            errors.append(f'version {version!r} must look like <series>.x.y.z, e.g. 20.0.1.0.0')
        elif series and pkg_series != series:
            errors.append(f'module is for Webdoo {pkg_series}, this instance needs {series}')
        if manifest.get('installable') is False:
            errors.append('module is not installable')
        depends = manifest.get('depends', [])
        if not isinstance(depends, list) or not all(isinstance(d, str) for d in depends):
            errors.append('depends must be a list of module names')
            depends = []
        python = (manifest.get('external_dependencies') or {}).get('python', [])
        errors += _mcp_problems(archive, root, python)
        webdoo = manifest.get('webdoo') or {}
        if not isinstance(webdoo, dict):
            errors.append("the 'webdoo' key of the manifest must be a dict")
            webdoo = {}
        if errors:
            raise PackageError(errors)
        return PackageInfo(
            module=root, version=version, series=pkg_series, sha256=sha256_of(data),
            depends=list(depends), python=list(python), name=manifest.get('name', root),
            license=manifest.get('license', ''), webdoo=webdoo, files=len(members), size=len(data),
        )


def validate_release_manifest(data):
    """Valida un ``webdoo-manifest.json`` ya decodificado y lo devuelve normalizado."""
    errors = []
    if not isinstance(data, dict):
        raise PackageError('release manifest must be a JSON object')
    if data.get('schemaVersion') != SCHEMA_VERSION:
        errors.append(f'schemaVersion must be {SCHEMA_VERSION}')
    if not MODULE_RE.match(str(data.get('module', ''))):
        errors.append('module is missing or invalid')
    series = series_of(data.get('version'))
    if not series:
        errors.append('version must look like <series>.x.y.z')
    elif data.get('series') not in (None, series):
        errors.append('series does not match version')
    if not isinstance(data.get('zip'), str) or not data['zip']:
        errors.append('zip is required')
    if not SHA256_RE.match(str(data.get('sha256', ''))):
        errors.append('sha256 must be 64 lowercase hex characters')
    for key in ('depends', 'python'):
        if not isinstance(data.get(key, []), list):
            errors.append(f'{key} must be a list')
    if errors:
        raise PackageError(errors)
    return dict(data, series=series, depends=data.get('depends', []), python=data.get('python', []))


def _included(relative):
    return not (set(relative.parts) & EXCLUDED_PARTS) and relative.suffix not in EXCLUDED_SUFFIXES


def build_package(module_dir, out_dir, changelog=None):
    """Empaqueta una carpeta de módulo en ``out_dir``.

    Escribe ``<modulo>-<version>.zip`` (determinista: orden fijo y fechas fijas)
    y ``webdoo-manifest.json``. Devuelve ``(zip_path, manifest_path, info)``.
    """
    module_dir = Path(module_dir).resolve()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = parse_manifest((module_dir / '__manifest__.py').read_text('utf-8'))
    version = manifest.get('version', '')
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in module_dir.rglob('*') if p.is_file() and not p.is_symlink()):
            relative = path.relative_to(module_dir)
            if not _included(relative):
                continue
            info = zipfile.ZipInfo(f'{module_dir.name}/{relative.as_posix()}', date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    data = buffer.getvalue()
    info = inspect_zip(data, module=module_dir.name)
    zip_name = f'{module_dir.name}-{version}.zip'
    zip_path = out_dir / zip_name
    zip_path.write_bytes(data)
    manifest_path = out_dir / MANIFEST_NAME
    manifest_path.write_text(json.dumps(info.to_release_manifest(zip_name, changelog), indent=2) + '\n')
    return zip_path, manifest_path, info


def safe_extract(source, dest_dir, module=None):
    """Extrae un zip ya validado en ``dest_dir/<modulo>`` sin seguir rutas externas."""
    data = source if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    info = inspect_zip(data, module=module)
    dest_dir = Path(dest_dir).resolve()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.infolist():
            target = (dest_dir / member.filename).resolve()
            if dest_dir not in target.parents and target != dest_dir:
                raise PackageError(f'unsafe path in zip: {member.filename}')
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
    return info
