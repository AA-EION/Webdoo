# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import ast
import tempfile
from pathlib import Path

from lxml import etree

from odoo.tests import BaseCase, tagged
from odoo.tools.webdoo_package import build_package, inspect_zip
from odoo.tools.webdoo_scaffold import ScaffoldError, new_module


@tagged('post_install', '-at_install')
class TestScaffold(BaseCase):

    def test_new_module_is_ready_to_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = new_module('shop_notes', tmp, title='Shop & Notes', source='github:acme/shop_notes')
            for py in path.rglob('*.py'):
                ast.parse(py.read_text())
            for xml in path.rglob('*.xml'):
                etree.parse(str(xml))
            manifest = ast.literal_eval((path / '__manifest__.py').read_text())
            self.assertEqual(manifest['version'], '20.0.1.0.0')
            self.assertEqual(manifest['webdoo']['source'], 'github:acme/shop_notes')
            self.assertTrue((path / '.github/workflows/release.yml').exists())
            self.assertIn('${{ github.token }}', (path / '.github/workflows/release.yml').read_text())
            zip_path, _manifest, info = build_package(path, Path(tmp) / 'dist')
            self.assertEqual(inspect_zip(zip_path, series='20.0').module, 'shop_notes')
            with self.assertRaises(ScaffoldError):
                new_module('shop_notes', tmp)

    def test_packages_of_several_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('shop_notes', 'shop_labels'):
                path = new_module(name, tmp)
                _zip, manifest, _info = build_package(path, Path(tmp) / 'dist', per_module=True)
                self.assertEqual(manifest.name, f'webdoo-manifest-{name}.json')
            self.assertEqual(len(list((Path(tmp) / 'dist').iterdir())), 4)

    def test_bad_names_and_sources(self):
        for name in ('Bad-Name', 'class', '1abc', 'a__b'):
            with self.assertRaises(ScaffoldError):
                new_module(name, '/nonexistent')
        with self.assertRaises(ScaffoldError):
            new_module('good_name', '/nonexistent', source='ftp://x')
