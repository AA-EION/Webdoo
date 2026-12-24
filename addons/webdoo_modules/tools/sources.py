# Part of Webdoo. See LICENSE file for full copyright and licensing details.
"""Dónde buscar las versiones de un módulo.

Cada fuente devuelve una lista de ``Release`` (manifest validado + URL del zip)
y sabe descargar el zip. Formatos de ``location``:

* ``github``: ``owner/repo``
* ``gitlab``: ``group/repo`` (gitlab.com) o ``https://gitlab.ejemplo.com/group/repo``
* ``url``: URL de un ``webdoo-manifest.json`` o de un índice ``{"releases": [manifest, ...]}``;
  un ``zip`` relativo se resuelve contra esa URL.
* ``pypi``: nombre del paquete, p. ej. ``odoo-addon-website_sale_require_legal``
  (formato de la OCA). El wheel se convierte en zip de módulo.

One place may publish several modules. The fetchers take the technical name of
the module that is looked for: in a GitHub or GitLab release they read
``webdoo-manifest-<module>.json`` and, when it is missing,
``webdoo-manifest.json``. A manifest always names its module, and
``best_release`` only takes the releases of the module it is asked for.
"""
import io
import re
import zipfile
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlsplit

import requests

from odoo.tools import webdoo_package

TIMEOUT = 30
MAX_RELEASES = 50
MAX_REDIRECTS = 6
TOKEN_HEADERS = {'Authorization', 'PRIVATE-TOKEN'}


@dataclass
class Release:
    manifest: dict
    zip_url: str
    headers: dict

    @property
    def version(self):
        return self.manifest['version']

    @property
    def series(self):
        return self.manifest['series']


class SourceError(Exception):
    pass


def _origin(url):
    parts = urlsplit(url)
    return parts.scheme, parts.netloc.lower()


def _own_headers(url, headers, home):
    """``headers`` without the token when ``url`` is not at ``home``, the address
    the token was given for: a release can link to a file anywhere."""
    if _origin(url) == _origin(home):
        return headers
    return {k: v for k, v in headers.items() if k not in TOKEN_HEADERS}


def _get(url, headers=None):
    """GET that never takes the token to another host, not even in a redirect."""
    headers = headers or {}
    for _hop in range(MAX_REDIRECTS):
        try:
            response = requests.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=False)
        except requests.RequestException as e:
            raise SourceError(f'{url}: {e}') from e
        location = response.headers.get('Location') if response.status_code in (301, 302, 303, 307, 308) else None
        if not location:
            break
        target = urljoin(url, location)
        headers, url = _own_headers(target, headers, url), target
    else:
        raise SourceError(f'{url}: too many redirects')
    if response.status_code >= 400:
        raise SourceError(f'{url}: HTTP {response.status_code}')
    return response


def _json(url, headers=None):
    try:
        return _get(url, headers).json()
    except ValueError as e:
        raise SourceError(f'{url}: invalid JSON') from e


def _manifest(data, zip_url, headers):
    try:
        manifest = webdoo_package.validate_release_manifest(data)
    except webdoo_package.PackageError:
        return None
    return Release(manifest, zip_url, headers)


def _manifest_file(files, module):
    """The manifest of ``module`` among the ``files`` (by name) of a release."""
    return (module and files.get(webdoo_package.manifest_name(module))) or files.get(webdoo_package.MANIFEST_NAME)


def github_releases(location, token=None, module=None):
    owner_repo = location.strip().strip('/')
    if not re.match(r'^[\w.-]+/[\w.-]+$', owner_repo):
        raise SourceError('GitHub location must be owner/repo')
    api = f'https://api.github.com/repos/{owner_repo}/releases?per_page={MAX_RELEASES}'
    headers = {'Accept': 'application/vnd.github+json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    releases = []
    for release in _json(api, headers):
        if release.get('draft'):
            continue
        assets = {a['name']: a for a in release.get('assets', [])}
        manifest_asset = _manifest_file(assets, module)
        if not manifest_asset:
            continue
        download_headers = dict(headers, Accept='application/octet-stream')
        # Without a token, the public address: GitHub's API allows few anonymous
        # requests per hour, and each module of a shared repository makes its own.
        public_url = not token and manifest_asset.get('browser_download_url')
        data = _json(public_url or manifest_asset['url'], download_headers)
        zip_asset = assets.get(data.get('zip')) if isinstance(data, dict) else None
        if zip_asset and (rel := _manifest(data, zip_asset['url'], download_headers)):
            releases.append(rel)
    return releases


def gitlab_releases(location, token=None, module=None):
    location = location.strip().rstrip('/')
    if location.startswith('http'):
        match = re.match(r'^(https?://[^/]+)/(.+)$', location)
        if not match:
            raise SourceError('invalid GitLab URL')
        host, project = match.groups()
    else:
        host, project = 'https://gitlab.com', location
    headers = {'PRIVATE-TOKEN': token} if token else {}
    api = f'{host}/api/v4/projects/{quote(project, safe="")}/releases?per_page={MAX_RELEASES}'
    releases = []
    for release in _json(api, headers):
        links = {link['name']: link for link in release.get('assets', {}).get('links', [])}
        manifest_link = _manifest_file(links, module)
        if not manifest_link:
            continue
        manifest_url = manifest_link.get('direct_asset_url') or manifest_link['url']
        data = _json(manifest_url, _own_headers(manifest_url, headers, host))
        zip_link = links.get(data.get('zip')) if isinstance(data, dict) else None
        if zip_link:
            zip_url = zip_link.get('direct_asset_url') or zip_link['url']
            if rel := _manifest(data, zip_url, _own_headers(zip_url, headers, host)):
                releases.append(rel)
    return releases


def url_releases(location, token=None, module=None):
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    data = _json(location, headers)
    entries = data.get('releases', []) if isinstance(data, dict) and 'releases' in data else [data]
    # The limit counts the releases of this module, not those of its neighbours.
    entries = [e for e in entries if isinstance(e, dict) and e.get('module') == module] or entries
    releases = []
    for entry in entries[:MAX_RELEASES]:
        if isinstance(entry, dict) and isinstance(entry.get('zip'), str):
            zip_url = urljoin(location, entry['zip'])
            if rel := _manifest(entry, zip_url, _own_headers(zip_url, headers, location)):
                releases.append(rel)
    return releases


def pypi_releases(location, token=None, module=None):
    package = location.strip()
    if not re.match(r'^[A-Za-z0-9_.-]+$', package):
        raise SourceError('invalid PyPI package name')
    data = _json(f'https://pypi.org/pypi/{package}/json')
    published = re.sub(r'^odoo\d*-addon-', '', data['info']['name']).replace('-', '_')
    releases = []
    for version, files in data.get('releases', {}).items():
        wheel = next((f for f in files if f.get('packagetype') == 'bdist_wheel' and not f.get('yanked')), None)
        series = webdoo_package.series_of('.'.join(version.split('.')[:5]))
        if not wheel or not series:
            continue
        manifest = {
            'schemaVersion': webdoo_package.SCHEMA_VERSION,
            'module': published,
            'version': '.'.join(version.split('.')[:5]),
            'series': series,
            'zip': wheel['filename'],
            # El sha256 del wheel se verifica al descargar; el del zip resultante se calcula después.
            'sha256': wheel['digests']['sha256'],
            'depends': [],
            'python': [],
            'pypi': True,
        }
        releases.append(Release(manifest, wheel['url'], {}))
    return releases


FETCHERS = {
    'github': github_releases,
    'gitlab': gitlab_releases,
    'url': url_releases,
    'pypi': pypi_releases,
}


def list_releases(kind, location, token=None, module=None):
    """Releases found at ``location``, newest first. ``module`` says which manifest
    to read where several modules are published; the result can still hold other
    modules, when that is all there is."""
    if kind not in FETCHERS:
        raise SourceError(f'source kind {kind!r} cannot be queried')
    releases = FETCHERS[kind](location, token, module)
    return sorted(releases, key=lambda r: webdoo_package.version_key(r.version), reverse=True)


def best_release(releases, module, series, webdoo_version=None):
    """Newest release of ``module`` for ``series`` that declares itself compatible with ``webdoo_version``.

    ``webdoo_version`` is the Webdoo release that will run the module (``None``
    for a development build, or when the target release is not known yet).
    """
    for release in releases:
        if release.manifest['module'] != module or release.series != series:
            continue
        spec = release.manifest.get('versions')
        if webdoo_version and spec and webdoo_package.compat_problems(spec, series, webdoo_version):
            continue
        return release
    return None


def wheel_to_module_zip(wheel_bytes, module):
    """Convierte un wheel de la OCA (``odoo/addons/<modulo>/...``) en un zip de módulo."""
    prefix = f'odoo/addons/{module}/'
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as wheel, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as target:
        names = [n for n in wheel.namelist() if n.startswith(prefix) and not n.endswith('/')]
        if not names:
            raise SourceError(f'wheel does not contain {prefix}')
        for name in sorted(names):
            info = zipfile.ZipInfo(f'{module}/{name[len(prefix):]}', date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            target.writestr(info, wheel.read(name))
    return out.getvalue()


def download(release):
    """Descarga el zip de ``release`` y verifica su sha256. Devuelve los bytes del zip de módulo."""
    data = _get(release.zip_url, release.headers).content
    if webdoo_package.sha256_of(data) != release.manifest['sha256']:
        raise SourceError(f'{release.manifest["module"]} {release.version}: sha256 does not match the release manifest')
    if release.manifest.get('pypi'):
        data = wheel_to_module_zip(data, release.manifest['module'])
    return data
