# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import os
import tempfile

from odoo.tests import TransactionCase, tagged
from odoo.tools import webdoo_records


def _snap(version, fields, renames=None, xmlids=()):
    data = {
        'schemaVersion': 1, 'module': 'demo', 'version': version,
        'models': {'demo.thing': {'transient': False, 'fields': fields}},
        'xmlids': {x: {'model': 'ir.ui.view', 'noupdate': False} for x in xmlids},
    }
    if renames:
        data['renames'] = renames
    return data


@tagged('post_install', '-at_install')
class TestWebdooRecords(TransactionCase):

    def test_snapshot_of_installed_module(self):
        data = webdoo_records.snapshot(self.env, 'webdoo_modules')
        self.assertEqual(data['module'], 'webdoo_modules')
        fields = data['models']['webdoo.module.package']['fields']
        self.assertEqual(fields['source_id']['relation'], 'webdoo.module.source')
        self.assertIn('webdoo_modules.menu_webdoo_root', data['xmlids'])

    def test_diff_and_renames(self):
        old = _snap('20.0.1.0.0', {'name': {'type': 'char', 'store': True},
                                   'old_code': {'type': 'char', 'store': True}}, xmlids=['demo.a'])
        new = _snap('20.0.1.1.0', {'name': {'type': 'text', 'store': True},
                                   'code': {'type': 'char', 'store': True},
                                   'extra': {'type': 'integer', 'store': True}},
                    renames={'fields': {'demo.thing': {'old_code': 'code'}}}, xmlids=['demo.b'])
        change = webdoo_records.diff(old, new)
        self.assertEqual(change['fields_added'], {'demo.thing': ['extra']})
        self.assertEqual(change['fields_removed'], {})
        self.assertEqual(change['fields_changed'], {'demo.thing': {'name': {'type': ['char', 'text']}}})
        self.assertEqual(change['xmlids_added'], ['demo.b'])
        self.assertEqual(change['xmlids_removed'], ['demo.a'])
        self.assertTrue(webdoo_records.needs_migration_script(change))
        only_added = webdoo_records.diff(old, _snap('20.0.1.1.0', dict(old['models']['demo.thing']['fields'], x={'type': 'char', 'store': True}), xmlids=['demo.a']))
        self.assertFalse(webdoo_records.needs_migration_script(only_added))

    def test_check_chain_requires_scripts(self):
        with tempfile.TemporaryDirectory() as module_dir:
            folder = webdoo_records.records_dir(module_dir)
            folder.mkdir(parents=True)
            for snap in (_snap('20.0.1.0.0', {'a': {'type': 'char', 'store': True}}),
                         _snap('20.0.1.1.0', {})):
                (folder / f"{snap['version']}.json").write_text(json.dumps(snap))
            self.assertEqual(webdoo_records.available_versions(module_dir), ['20.0.1.0.0', '20.0.1.1.0'])
            self.assertEqual(len(webdoo_records.check_chain(module_dir)), 1)
            os.makedirs(os.path.join(module_dir, 'migrations', '1.1.0'))
            with open(os.path.join(module_dir, 'migrations', '1.1.0', 'pre-migrate.py'), 'w', encoding='utf-8') as f:
                f.write('def migrate(cr, version):\n    pass\n')
            self.assertEqual(webdoo_records.check_chain(module_dir), [])
