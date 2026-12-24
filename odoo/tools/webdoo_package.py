# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Paquetes de módulos de Webdoo: zip del módulo + ``webdoo-manifest.json``.

Contrato (versión 1)
--------------------
Cada release de un módulo publica dos archivos:

* ``<modulo>-<version>.zip``: una sola carpeta raíz con el nombre del módulo y
  su ``__manifest__.py`` dentro.
* ``webdoo-manifest.json``, o ``webdoo-manifest-<modulo>.json`` cuando el
  release lleva varios módulos (un par de archivos por módulo)::

    {
      "schemaVersion": 1,
      "module": "mi_modulo",
      "version": "20.0.1.2.0",          # serie de Webdoo + versión del módulo
      "series": "20.0",
      "zip": "mi_modulo-20.0.1.2.0.zip", # nombre o URL del zip
      "sha256": "…64 hex…",
      "depends": ["website"],
      "python": ["requests>=2"],         # external_dependencies.python
      "versions": ">=20.0.0",            # releases of the series it supports
      "changelog": {"es": "…", "en": "…"}   # opcional
    }

Todo el análisis es estático: el ``__manifest__.py`` se lee con
``ast.literal_eval`` y nada del paquete se ejecuta. Solo usa la biblioteca
estándar, para que lo puedan usar la CLI, los módulos y el orquestador.
"""
import ast
import hashlib
import importlib
import importlib.util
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
# A name with versions, extras and markers. No URLs, paths, "git+" or options:
# these strings reach pip in the orchestrator.
_PY_VERSION = r'(?:===|~=|==|!=|<=|>=|<|>)\s*[A-Za-z0-9.*+!_-]+'
REQUIREMENT_RE = re.compile(
    r'[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?'
    r'(?: *\[[A-Za-z0-9._, -]+\])?'
    rf'(?: *\(?{_PY_VERSION}(?: *, *{_PY_VERSION})*\)?)?'
    r'(?: *;[A-Za-z0-9_.\'"<>=!~ (),-]+)?')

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
    versions: str = ''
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
        if self.versions:
            data['versions'] = self.versions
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


def requirement_problems(requirements):
    """Why ``external_dependencies['python']`` cannot be given to pip (empty if it can)."""
    if not isinstance(requirements, (list, tuple)):
        return ["external_dependencies['python'] must be a list"]
    return [f'invalid Python requirement {req!r}: only a package name and its versions are allowed, e.g. "requests>=2"'
            for req in requirements if not isinstance(req, str) or not REQUIREMENT_RE.fullmatch(req)]


def _load_shared(name):
    """``odoo.tools.<name>`` inside Webdoo, or the copy next to this file (orchestrator image)."""
    try:
        return importlib.import_module(f'odoo.tools.{name}')
    except ImportError:
        path = Path(__file__).with_name(f'{name}.py')
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def compat_problems(versions, series, webdoo_version=None, required=False):
    """Problems with a module's ``webdoo.versions`` spec (empty list if fine).

    ``series`` is the module's series; ``webdoo_version`` the release that will
    run it (``None`` for a development build: only the spec is checked). A
    module without a spec (a plain Odoo or OCA module) is taken as compatible
    with its whole series, unless ``required``: Webdoo modules must declare it,
    and ``build_package`` and the CI refuse them without it.
    """
    if series is None:
        return []
    if not versions:
        if required:
            example = f"'webdoo': {{'versions': '>={series}.1'}}"
            return [f"the manifest must declare the Webdoo releases it supports, e.g. {example}"]
        return []
    webdoo_version_lib = _load_shared('webdoo_version')
    try:
        webdoo_version_lib.check_spec(versions, series)
    except ValueError as e:
        return [str(e)]
    if webdoo_version and not webdoo_version_lib.matches(versions, webdoo_version, series):
        return [f'module supports Webdoo {versions}, this instance runs {webdoo_version}']
    return []


def module_dir_compat_problems(module_dir, webdoo_version=None, series=None):
    """``compat_problems`` for a module folder (``odoo-bin webdoo check``, CI).

    A module of this repository has a plain version (``1.0.0``) and takes the
    series of the code it ships with (``series``, by default the running one).
    """
    module_dir = Path(module_dir)
    try:
        manifest = parse_manifest((module_dir / '__manifest__.py').read_text('utf-8'))
    except (OSError, PackageError) as e:
        return [str(e)]
    webdoo = manifest.get('webdoo') or {}
    versions = webdoo.get('versions', '') if isinstance(webdoo, dict) else ''
    module_series = series_of(manifest.get('version', ''))
    if not module_series:
        if series is None:
            try:
                from odoo import release  # noqa: PLC0415
                series = release.serie
            except ImportError:
                return [f"version {manifest.get('version')!r} must look like <series>.x.y.z"]
        module_series = series
    if not isinstance(versions, str):
        return ["'versions' in the 'webdoo' key of the manifest must be a string"]
    return compat_problems(versions, module_series, webdoo_version, required=True)


def _mcp_problems(archive, root, python):
    """Un módulo no puede servir su propio servidor MCP (ver ``webdoo_mcp_policy``)."""
    webdoo_mcp_policy = _load_shared('webdoo_mcp_policy')
    files = []
    for name in archive.namelist():
        parts = PurePosixPath(name).parts
        if name.endswith('.py') and 'tests' not in parts[1:]:
            files.append((name, archive.read(name).decode('utf-8', errors='replace')))
    return webdoo_mcp_policy.check_requirements(python) + webdoo_mcp_policy.check_files(root, files)


def inspect_zip(source, series=None, module=None, webdoo_version=None, require_versions=False):
    """Valida un zip de módulo y devuelve su ``PackageInfo``.

    :param source: ruta o bytes del zip.
    :param series: serie de Webdoo que debe declarar (``'20.0'``), o None.
    :param module: nombre de módulo esperado, o None.
    :param webdoo_version: release de Webdoo que lo va a correr (``20.0.3``),
        o None; el módulo debe declararlo compatible en ``webdoo.versions``.
    :param require_versions: rechazar el paquete si no declara ``webdoo.versions``.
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
        external = manifest.get('external_dependencies') or {}
        python = external.get('python') or [] if isinstance(external, dict) else None
        if problems := requirement_problems(python):
            errors += problems
            python = []
        errors += _mcp_problems(archive, root, python)
        webdoo = manifest.get('webdoo') or {}
        if not isinstance(webdoo, dict):
            errors.append("the 'webdoo' key of the manifest must be a dict")
            webdoo = {}
        versions = webdoo.get('versions', '')
        if not isinstance(versions, str):
            errors.append("'versions' in the 'webdoo' key of the manifest must be a string")
            versions = ''
        else:
            errors += compat_problems(versions, pkg_series, webdoo_version, required=require_versions)
        if errors:
            raise PackageError(errors)
        return PackageInfo(
            module=root, version=version, series=pkg_series, sha256=sha256_of(data),
            depends=list(depends), python=list(python), name=manifest.get('name', root),
            license=manifest.get('license', ''), webdoo=webdoo, versions=versions,
            files=len(members), size=len(data),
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
        elif key == 'python':
            errors += requirement_problems(data.get(key, []))
    if series and 'versions' in data:
        errors += compat_problems(data['versions'], series)
    if errors:
        raise PackageError(errors)
    return dict(data, series=series, depends=data.get('depends', []), python=data.get('python', []))


def manifest_name(module):
    """Name of the manifest of ``module`` in a release shared by several modules."""
    return f'webdoo-manifest-{module}.json'


def _included(relative):
    return not (set(relative.parts) & EXCLUDED_PARTS) and relative.suffix not in EXCLUDED_SUFFIXES


def build_package(module_dir, out_dir, changelog=None, per_module=False):
    """Empaqueta una carpeta de módulo en ``out_dir``.

    Escribe ``<modulo>-<version>.zip`` (determinista: orden fijo y fechas fijas)
    y ``webdoo-manifest.json`` (``webdoo-manifest-<modulo>.json`` con
    ``per_module``). Devuelve ``(zip_path, manifest_path, info)``.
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
    info = inspect_zip(data, module=module_dir.name, require_versions=True)
    zip_name = f'{module_dir.name}-{version}.zip'
    zip_path = out_dir / zip_name
    zip_path.write_bytes(data)
    manifest_path = out_dir / (manifest_name(module_dir.name) if per_module else MANIFEST_NAME)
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
