# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import io
import json
import zipfile
from unittest.mock import patch

from odoo import release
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
            release_ = sources.best_release(sources.list_releases('github', 'acme/demo'), self.series)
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
            release_ = sources.best_release(sources.list_releases('pypi', 'odoo-addon-webdoo_demo'), self.series)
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

    def test_python_requirements_are_names_and_versions(self):
        """They reach pip in the orchestrator: options, URLs and paths are refused."""
        fine = ['requests', 'requests>=2', 'Pillow >= 9.0, <12', 'a[b,c]~=1.4', "x==1.*; python_version < '3.13'"]
        self.assertEqual(webdoo_package.requirement_problems(fine), [])
        for bad in ('--index-url=https://evil.example', '-r/etc/passwd', 'git+https://evil.example/x', './x', '/x',
                    'x @ https://evil.example/x.whl', 'x --no-binary=:all:', 'x\n--pre', '', 3):
            with self.subTest(requirement=bad):
                self.assertTrue(webdoo_package.requirement_problems([bad]))
