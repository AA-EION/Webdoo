# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Kit para crear módulos de Webdoo: ``odoo-bin webdoo new``.

Genera un módulo que ya cumple el contrato de publicación (doc/webdoo/modules.md):
manifiesto con versión y fuente, modelo con vistas y permisos, página pública,
herramienta MCP, pruebas, carpetas de instantáneas y migraciones, y un flujo de
GitHub Actions que prueba el módulo con la imagen de Webdoo y publica el zip y
``webdoo-manifest.json`` en cada etiqueta ``v*``.
"""
import keyword
import re
import shutil
from pathlib import Path

NAME_RE = re.compile(r'^[a-z][a-z0-9_]{1,62}$')
LICENSES = ('LGPL-3', 'AGPL-3', 'GPL-3', 'MIT', 'Apache-2.0', 'OPL-1', 'Other proprietary')

FILES = {
    '__init__.py': '''\
from . import controllers, mcp_tools, models
''',
    '__manifest__.py': '''\
{{
    'name': {title!r},
    'version': '20.0.1.0.0',
    'category': 'Website',
    'summary': {summary!r},
    'author': {author!r},
    'website': {website!r},
    'depends': ['website', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'views/{name}_views.xml',
        'views/templates.xml',
    ],
    'webdoo': {{
        # Where Webdoo looks for new releases: github:owner/repo, gitlab:group/project,
        # url:https://.../index.json or pypi:package. Without a source, updates are uploaded as a zip.
        'source': {source!r},
        # Webdoo releases of the series (20.0) this module works with: '>=20.0.1',
        # '>=20.0.3,<20.0.9'... Raise the lower bound when the module needs a newer
        # release; Webdoo refuses to install it, or to update past the range, otherwise.
        'versions': '>=20.0.1',
    }},
    'license': {license!r},
}}
''',
    'models/__init__.py': '''\
from . import {name}_item
''',
    'models/{name}_item.py': '''\
from odoo import fields, models


class {class_name}Item(models.Model):
    _name = '{name}.item'
    _description = {title_item!r}
    _inherit = ['website.published.mixin']
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    description = fields.Html(translate=True)
    is_published = fields.Boolean(default=True)

    def _compute_website_url(self):
        super()._compute_website_url()
        for item in self:
            item.website_url = '/{url}'
''',
    'controllers/__init__.py': '''\
from . import main
''',
    'controllers/main.py': '''\
from odoo.http import Controller, request, route


class {class_name}Controller(Controller):

    @route('/{url}', type='http', auth='public', website=True, sitemap=True, readonly=True)
    def items(self, **kwargs):
        items = request.env['{name}.item'].search([])
        return request.render('{name}.items_page', {{'items': items}})
''',
    'mcp_tools.py': '''\
"""Tools that agents connected to the Webdoo MCP server can use (see doc/webdoo/mcp.md)."""
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('{name}_list_items', module='{name}', readonly=True, title="List {title} items",
          description="Items of {title}, in the order they are shown on the website.",
          schema={{'type': 'object', 'properties': {{'limit': {{'type': 'integer', 'minimum': 1, 'default': 50}}}}}})
def {name}_list_items(env, limit=50):
    items = env['{name}.item'].search([], limit=limit)
    return {{'items': [{{'id': i.id, 'name': i.name, 'published': i.is_published}} for i in items]}}


@mcp_tool('{name}_save_item', module='{name}', title="Create or update a {title} item",
          description="Create an item (give name) or update one (give item_id).",
          schema={{'type': 'object', 'properties': {{
              'item_id': {{'type': 'integer'}}, 'name': {{'type': 'string'}},
              'description': {{'type': 'string', 'description': 'HTML'}},
              'is_published': {{'type': 'boolean'}}}}}})
def {name}_save_item(env, item_id=None, **values):
    vals = {{k: v for k, v in values.items() if k in ('name', 'description', 'is_published') and v is not None}}
    Item = env['{name}.item']
    item = Item.browse(item_id).exists() if item_id else Item.create(vals)
    if not item:
        raise ValueError(f"item {{item_id}} not found")
    if item_id:
        item.write(vals)
    return {{'id': item.id, 'name': item.name}}
''',
    'security/ir.access.csv': '''\
id,name,model_id,group_id/id,operation,domain
access_{name}_item_designer,{name}.item designer,{name}.item,website.group_website_designer,crud,
access_{name}_item_public,{name}.item public: published,{name}.item,base.group_everyone,r,"[('website_published', '=', True)]"
''',
    'views/{name}_views.xml': '''\
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="{name}_item_view_list" model="ir.ui.view">
        <field name="name">{name}.item.list</field>
        <field name="model">{name}.item</field>
        <field name="arch" type="xml">
            <list>
                <field name="sequence" widget="handle"/>
                <field name="name"/>
                <field name="is_published" widget="boolean_toggle"/>
            </list>
        </field>
    </record>

    <record id="{name}_item_view_form" model="ir.ui.view">
        <field name="name">{name}.item.form</field>
        <field name="model">{name}.item</field>
        <field name="arch" type="xml">
            <form>
                <sheet>
                    <div class="oe_title">
                        <h1><field name="name" placeholder="Name"/></h1>
                    </div>
                    <group>
                        <field name="is_published" widget="boolean_toggle"/>
                    </group>
                    <field name="description"/>
                </sheet>
            </form>
        </field>
    </record>

    <record id="{name}_item_action" model="ir.actions.act_window">
        <field name="name">{title_xml}</field>
        <field name="res_model">{name}.item</field>
        <field name="view_mode">list,form</field>
    </record>

    <menuitem id="{name}_menu" name={title_attr} action="{name}_item_action"
        parent="website.menu_content" sequence="90"/>
</odoo>
''',
    'views/templates.xml': '''\
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <template id="items_page" name={title_attr}>
        <t t-call="website.layout">
            <div id="wrap">
                <div class="oe_structure"/>
                <section class="pt48 pb48">
                    <div class="container">
                        <h1>{title_xml}</h1>
                        <p t-if="not items" class="text-muted">Nothing here yet.</p>
                        <div t-foreach="items" t-as="item" class="mb-4">
                            <h2 class="h4" t-field="item.name"/>
                            <div t-field="item.description"/>
                        </div>
                    </div>
                </section>
                <div class="oe_structure"/>
            </div>
        </t>
    </template>
</odoo>
''',
    'tests/__init__.py': '''\
from . import test_{name}
''',
    'tests/test_{name}.py': '''\
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class Test{class_name}(HttpCase):

    def test_public_page_lists_published_items(self):
        Item = self.env['{name}.item']
        Item.create({{'name': 'Shown item'}})
        Item.create({{'name': 'Hidden item', 'is_published': False}})
        res = self.url_open('/{url}')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Shown item', res.text)
        self.assertNotIn('Hidden item', res.text)
''',
    'upgrade/records/README.md': '''\
Snapshots of what this module adds to the database, one per released version.
Write the snapshot of a version before releasing it:

    odoo-bin webdoo snapshot -d DB -m {name}
    odoo-bin webdoo check path/to/{name}
''',
    'migrations/README.md': '''\
Standard Odoo migration scripts: migrations/<version>/pre-*.py, post-*.py or
end-*.py, each with `def migrate(cr, version):`. A change that loses data
(removing a model or a stored field, changing a field type or relation) needs
one; `odoo-bin webdoo check` fails without it.
''',
    'README.md': '''\
# {title}

A module for [Webdoo](https://issensoftware.com). It also installs on
Odoo 20.0 with the `webdoo_mcp` module.

## Develop

Put this folder in an addons path of a Webdoo checkout and run:

    odoo-bin -d dev -i {name} --dev xml,reload
    odoo-bin -d dev -u {name} --test-tags /{name} --stop-after-init

The public page is at `/{url}`; the items are under Website > Content.

## Release

1. Raise `version` in `__manifest__.py` (`20.0.1.0.0` → `20.0.1.1.0`).
2. Write the database snapshot: `odoo-bin webdoo snapshot -d dev -m {name}`
   and check it with `odoo-bin webdoo check .`.
3. Commit, then tag: `git tag v20.0.1.1.0 && git push --tags`.

The workflow in `.github/workflows/release.yml` tests the module with the
Webdoo image and attaches `{name}-<version>.zip` and
`webdoo-manifest.json` to the GitHub release. Webdoo sites that installed the
module see the update within a day.

To build the package by hand: `odoo-bin webdoo package . -o dist`.
''',
    '.github/workflows/release.yml': '''\
name: Test and release

on:
  push:
    branches: [main]
    tags: ['v*']
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_USER: webdoo
          POSTGRES_PASSWORD: webdoo
        ports: ['5432:5432']
        options: --health-cmd pg_isready --health-interval 5s --health-retries 10
    steps:
      - uses: actions/checkout@v4
        with:
          path: addons/{name}
      - name: Install and test with the Webdoo image
        run: |
          docker run --rm --network host -v "$PWD/addons:/mnt/extra:ro" --entrypoint python3 \\
            ghcr.io/aa-eion/webdoo:20.0 /opt/webdoo/odoo-bin \\
            --db_host 127.0.0.1 --db_user webdoo --db_password webdoo -d test \\
            --addons-path /opt/webdoo/addons,/opt/webdoo/odoo/addons,/mnt/extra \\
            -i {name} --test-tags /{name} --stop-after-init --log-level test

  release:
    if: startsWith(github.ref, 'refs/tags/v')
    needs: test
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v4
        with:
          path: {name}
      - name: Build the package
        run: |
          docker run --rm -v "$PWD:/src" -w /src --user "$(id -u)" --entrypoint python3 \\
            ghcr.io/aa-eion/webdoo:20.0 /opt/webdoo/odoo-bin webdoo package /src/{name} -o /src/dist
      - name: Publish the release
        env:
          GH_TOKEN: ${{{{ github.token }}}}
        run: |
          gh release view "$GITHUB_REF_NAME" -R "$GITHUB_REPOSITORY" >/dev/null 2>&1 \\
            || gh release create "$GITHUB_REF_NAME" -R "$GITHUB_REPOSITORY" --generate-notes
          gh release upload "$GITHUB_REF_NAME" dist/* -R "$GITHUB_REPOSITORY" --clobber
''',
    '.gitignore': '''\
__pycache__/
*.pyc
dist/
''',
}


class ScaffoldError(ValueError):
    pass


def _title(name):
    return ' '.join(part.capitalize() for part in name.split('_'))


def new_module(name, dest='.', *, title=None, summary=None, author=None, website=None,
               source=None, license='LGPL-3'):
    """Escribe el módulo ``name`` dentro de ``dest`` y devuelve su ruta."""
    if not NAME_RE.match(name or '') or keyword.iskeyword(name) or '__' in name:
        raise ScaffoldError("the module name must be lowercase letters, digits and _ (e.g. my_module)")
    if license not in LICENSES:
        raise ScaffoldError(f"license must be one of: {', '.join(LICENSES)}")
    if source and not re.match(r'^(github|gitlab):[\w.-]+/[\w./-]+$|^url:https://\S+$|^pypi:[\w.-]+$', source):
        raise ScaffoldError("source must look like github:owner/repo, gitlab:group/project, url:https://... or pypi:name")
    target = Path(dest) / name
    if target.exists():
        raise ScaffoldError(f"{target} already exists")
    title = title or _title(name)
    values = {
        'name': name,
        'class_name': ''.join(part.capitalize() for part in name.split('_')),
        'title': title,
        'title_attr': '"%s"' % title.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;'),
        'title_xml': title.replace('&', '&amp;').replace('<', '&lt;'),
        'title_item': f"{title} item",
        'summary': summary or title,
        'author': author or 'Me',
        'website': website or '',
        'source': source or '',
        'license': license,
        'url': name.replace('_', '-'),
    }
    for rel, template in FILES.items():
        path = target / rel.format(**values)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(template.format(**values), encoding='utf-8')
    icon = Path(__file__).resolve().parents[2] / 'addons' / 'website' / 'static' / 'description' / 'icon.png'
    if icon.exists():
        (target / 'static' / 'description').mkdir(parents=True, exist_ok=True)
        shutil.copyfile(icon, target / 'static' / 'description' / 'icon.png')
    return target
