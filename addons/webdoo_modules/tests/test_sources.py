# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import io
import json
import zipfile
from unittest.mock import patch

from odoo import release
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import webdoo_package

from ..tools import sources
from .common import make_zip


class FakeResponse:
    def __init__(self, payload=None, content=b'', status=200, headers=None):
        self.headers = headers or {}
        self._payload = payload
        self.content = content if payload is None else json.dumps(payload).encode()
        self.status_code = status

    def json(self):
        return self._payload if self._payload is not None else json.loads(self.content)


@tagged('post_install', '-at_install')
class TestWebdooSources(TransactionCase):

    def setUp(self):
        super().setUp()
        self.series = release.serie
        self.zip = make_zip(version=f'{self.series}.1.2.0')
        self.manifest = {
            'schemaVersion': 1, 'module': 'webdoo_demo', 'version': f'{self.series}.1.2.0',
            'series': self.series, 'zip': 'webdoo_demo.zip', 'sha256': hashlib.sha256(self.zip).hexdigest(),
            'depends': ['base'], 'python': [],
        }

    def _github(self, url, headers=None, timeout=None, allow_redirects=True):
        if url.startswith('https://api.github.com/repos/acme/demo/releases'):
            return FakeResponse([{'draft': False, 'assets': [
                {'name': 'webdoo-manifest.json', 'url': 'https://gh/manifest'},
                {'name': 'webdoo_demo.zip', 'url': 'https://gh/zip'},
            ]}])
        if url == 'https://gh/manifest':
            return FakeResponse(self.manifest)
        if url == 'https://gh/zip':
            return FakeResponse(content=self.zip)
        return FakeResponse(status=404)

    def test_github_check_and_download(self):
        source = self.env['webdoo.module.source'].create({'module': 'webdoo_demo', 'kind': 'github', 'location': 'acme/demo'})
        with patch('requests.get', side_effect=self._github):
            source.action_check()
            self.assertEqual(source.latest_version, f'{self.series}.1.2.0')
            package = source.action_download()
        self.assertEqual(package.version, f'{self.series}.1.2.0')
        self.assertEqual(package.source_id, source)

    def test_sha_mismatch_is_rejected(self):
        self.manifest['sha256'] = '0' * 64
        with patch('requests.get', side_effect=self._github):
            release_ = sources.best_release(sources.list_releases('github', 'acme/demo'), 'webdoo_demo', self.series)
            with self.assertRaisesRegex(sources.SourceError, 'sha256'):
                sources.download(release_)

    def test_url_index_with_relative_zip(self):
        def fake(url, headers=None, timeout=None, allow_redirects=True):
            if url == 'https://cdn.example.com/mods/index.json':
                return FakeResponse({'releases': [self.manifest]})
            if url == 'https://cdn.example.com/mods/webdoo_demo.zip':
                return FakeResponse(content=self.zip)
            return FakeResponse(status=404)
        with patch('requests.get', side_effect=fake):
            releases = sources.list_releases('url', 'https://cdn.example.com/mods/index.json')
            self.assertEqual(releases[0].zip_url, 'https://cdn.example.com/mods/webdoo_demo.zip')
            self.assertEqual(sources.download(releases[0]), self.zip)

    def test_pypi_wheel_conversion(self):
        wheel = io.BytesIO()
        with zipfile.ZipFile(wheel, 'w') as archive:
            archive.writestr('odoo/addons/webdoo_demo/__init__.py', '')
            archive.writestr('odoo/addons/webdoo_demo/__manifest__.py',
                             "{'name': 'Demo', 'version': '%s.1.0.0', 'depends': ['base']}" % self.series)
            archive.writestr('odoo_addon_webdoo_demo-1.dist-info/METADATA', 'x')
        wheel = wheel.getvalue()
        version = f'{self.series}.1.0.0.3'

        def fake(url, headers=None, timeout=None, allow_redirects=True):
            if url == 'https://pypi.org/pypi/odoo-addon-webdoo_demo/json':
                return FakeResponse({'info': {'name': 'odoo-addon-webdoo_demo'}, 'releases': {version: [{
                    'packagetype': 'bdist_wheel', 'filename': 'w.whl', 'url': 'https://files/w.whl',
                    'digests': {'sha256': hashlib.sha256(wheel).hexdigest()}}]}})
            return FakeResponse(content=wheel)
        with patch('requests.get', side_effect=fake):
            release_ = sources.best_release(sources.list_releases('pypi', 'odoo-addon-webdoo_demo'),
                                            'webdoo_demo', self.series)
            data = sources.download(release_)
        package = self.env['webdoo.module.package']._store(data, origin='download')
        self.assertEqual(package.module, 'webdoo_demo')

    def test_token_stays_with_its_host(self):
        """The token of a source never travels to another address."""
        seen = {}

        def fake(url, headers=None, timeout=None, allow_redirects=True):
            seen[url] = headers
            if url == 'https://git.example.com/index.json':
                return FakeResponse({'releases': [dict(self.manifest, zip='https://cdn.other.com/m.zip'),
                                                  dict(self.manifest, zip='own.zip')]})
            if url == 'https://git.example.com/own.zip':
                return FakeResponse(status=302, headers={'Location': 'https://storage.other.com/own.zip'})
            return FakeResponse(content=self.zip)
        with patch('requests.get', side_effect=fake):
            for release_ in sources.list_releases('url', 'https://git.example.com/index.json', 'T0KEN'):
                self.assertEqual(sources.download(release_), self.zip)
        self.assertIn('Authorization', seen['https://git.example.com/index.json'])
        self.assertIn('Authorization', seen['https://git.example.com/own.zip'])
        self.assertNotIn('Authorization', seen['https://cdn.other.com/m.zip'])
        self.assertNotIn('Authorization', seen['https://storage.other.com/own.zip'])

    def _shared_repository(self, *releases, kind='github'):
        """``requests.get`` of a repository where each release is ``{manifest file: (module, version)}``."""
        listing, files = [], {}
        for number, published in enumerate(releases):
            assets = []
            for manifest_file, (module, version) in published.items():
                version = f'{self.series}.{version}'
                data = make_zip(module, version)
                zip_name = f'{module}-{version}.zip'
                base = f'https://git.example.com/{number}/'
                files[base + manifest_file] = json.dumps({
                    'schemaVersion': 1, 'module': module, 'version': version, 'series': self.series,
                    'zip': zip_name, 'sha256': hashlib.sha256(data).hexdigest(), 'depends': ['base'], 'python': [],
                }).encode()
                files[base + zip_name] = data
                assets += [{'name': name, 'url': base + name} for name in (manifest_file, zip_name)]
            listing.append({'assets': assets if kind == 'github' else {'links': assets}})

        def fake(url, headers=None, timeout=None, allow_redirects=True):
            if '/releases?' in url:
                return FakeResponse(listing)
            return FakeResponse(content=files[url]) if url in files else FakeResponse(status=404)
        return patch('requests.get', side_effect=fake)

    def _source(self, module, kind='github', location='acme/suite'):
        return self.env['webdoo.module.source'].create({'module': module, 'kind': kind, 'location': location})

    def test_shared_repository(self):
        """Each module gets its own newest release, also when the newest release of the
        repository does not carry it."""
        releases = [
            {'webdoo-manifest-webdoo_demo_b.json': ('webdoo_demo_b', '3.0.0')},
            {'webdoo-manifest-webdoo_demo_a.json': ('webdoo_demo_a', '1.1.0'),
             'webdoo-manifest-webdoo_demo_b.json': ('webdoo_demo_b', '2.0.0')},
            {'webdoo-manifest-webdoo_demo_a.json': ('webdoo_demo_a', '1.0.0')},
        ]
        for kind in ('github', 'gitlab'):
            with self.subTest(kind=kind), self._shared_repository(*releases, kind=kind), self.env.cr.savepoint() as savepoint:
                a, b = self._source('webdoo_demo_a', kind), self._source('webdoo_demo_b', kind)
                (a | b).action_check()
                self.assertEqual(a.latest_version, f'{self.series}.1.1.0')
                self.assertEqual(b.latest_version, f'{self.series}.3.0.0')
                packages = (a | b).action_download()
                self.assertEqual(packages.mapped('module'), ['webdoo_demo_a', 'webdoo_demo_b'])
                self.assertEqual(packages.mapped('version'), [f'{self.series}.1.1.0', f'{self.series}.3.0.0'])
                savepoint.rollback()

    def test_package_of_another_module_is_not_offered(self):
        source = self._source('webdoo_demo_a')
        source.latest_version = f'{self.series}.9.0.0'
        with self._shared_repository({'webdoo-manifest.json': ('webdoo_demo_b', '9.0.0')}):
            source.action_check()
            self.assertFalse(source.latest_version)
            self.assertIn('webdoo_demo_b', source.last_error)
            with self.assertRaises(UserError):
                source.action_download()

    def test_zip_must_hold_the_module_of_its_source(self):
        """A manifest that lies about its zip does not bring in another module."""
        with self.assertRaisesRegex(UserError, 'expected'):
            self.env['webdoo.module.package']._store(make_zip('webdoo_demo_b'), origin='download',
                                                     source=self._source('webdoo_demo_a'))

    def test_index_limit_counts_one_module(self):
        others = [dict(self.manifest, module='webdoo_demo_b') for _n in range(sources.MAX_RELEASES)]
        with patch('requests.get', return_value=FakeResponse({'releases': others + [self.manifest]})):
            source = self._source('webdoo_demo', 'url', 'https://cdn.example.com/index.json')
            source.action_check()
        self.assertEqual(source.latest_version, f'{self.series}.1.2.0')

    def test_public_manifests_do_not_use_the_github_api(self):
        assets = [{'name': 'webdoo-manifest.json', 'url': 'https://api/manifest', 'browser_download_url': 'https://gh/manifest'},
                  {'name': 'webdoo_demo.zip', 'url': 'https://api/zip', 'browser_download_url': 'https://gh/zip'}]
        for token, expected in ((None, 'https://gh/manifest'), ('T0KEN', 'https://api/manifest')):
            seen = []

            def fake(url, headers=None, timeout=None, allow_redirects=True):
                seen.append(url)
                return FakeResponse([{'assets': assets}] if '/releases?' in url else self.manifest)
            with self.subTest(token=token), patch('requests.get', side_effect=fake):
                self.assertEqual(len(sources.list_releases('github', 'acme/demo', token)), 1)
                self.assertEqual(seen[1:], [expected])

    def test_python_requirements_are_names_and_versions(self):
        """They reach pip in the orchestrator: options, URLs and paths are refused."""
        fine = ['requests', 'requests>=2', 'Pillow >= 9.0, <12', 'a[b,c]~=1.4', "x==1.*; python_version < '3.13'"]
        self.assertEqual(webdoo_package.requirement_problems(fine), [])
        for bad in ('--index-url=https://evil.example', '-r/etc/passwd', 'git+https://evil.example/x', './x', '/x',
                    'x @ https://evil.example/x.whl', 'x --no-binary=:all:', 'x\n--pre', '', 3):
            with self.subTest(requirement=bad):
                self.assertTrue(webdoo_package.requirement_problems([bad]))
