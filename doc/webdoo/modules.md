# Webdoo modules

A Webdoo module is an Odoo module. Anything that installs on Odoo 20.0 and only
depends on modules that Webdoo keeps installs on Webdoo. Webdoo adds a release
contract so that modules can be installed from a zip, kept up to date and
carried across major versions.

Every rule a module must follow (Odoo rules that still apply, MCP tools,
permissions, releases, translations, weight, licenses) is in
[module-guidelines.md](module-guidelines.md).

## Create a module

```
odoo-bin webdoo new my_module -d path/to/addons --title "My module" --source github:me/my_module
```

The new module installs as it is and follows the release contract below: a
model with its list, form and menu (Website > Content), a public page at
`/my-module`, two MCP tools, a test, the `upgrade/records` and `migrations`
folders, a README and a GitHub Actions workflow that tests the module with the
Webdoo image on every push and, on every `v*` tag, attaches the zip and
`webdoo-manifest.json` to the release. Options: `--summary`, `--author`,
`--website`, `--license` (LGPL-3 by default).

## Versions

A module version has five parts: `<series>.<major>.<minor>.<patch>`, for
example `20.0.1.2.0`. The series (`20.0`) is the Webdoo/Odoo series the module
is built for. `__manifest__.py` may use the short form (`1.2.0`); Webdoo adds
the series.

## Release contract (v1)

Every release publishes two files (as GitHub or GitLab release assets, on a
static URL, or as a PyPI wheel):

- `<module>-<version>.zip`: one root folder named like the module, with its
  `__manifest__.py`.
- `webdoo-manifest.json`:

```json
{
  "schemaVersion": 1,
  "module": "my_module",
  "version": "20.0.1.2.0",
  "series": "20.0",
  "zip": "my_module-20.0.1.2.0.zip",
  "sha256": "<sha256 of the zip>",
  "depends": ["website"],
  "python": ["requests>=2"],
  "versions": ">=20.0.0",
  "changelog": {"en": "…"}
}
```

Build both with:

```
odoo-bin webdoo package path/to/my_module -o dist
odoo-bin webdoo inspect dist/my_module-20.0.1.2.0.zip --series 20.0 --webdoo-version 20.0.3
```

### Several modules in one repository

A release may carry several modules: for each one, its zip and a manifest named
`webdoo-manifest-<module>.json` instead of `webdoo-manifest.json`. Every module
declares the same `source`. Build them together:

```
odoo-bin webdoo package path/to/module_a path/to/module_b -o dist
```

With a single folder, add `--per-module` to get that file name. Webdoo looks up
each module by its technical name and offers its newest compatible release, so
a release may carry only the modules that changed. It looks at the last 50
releases of the repository: publish a module again before its last release
leaves that window. A release that only has `webdoo-manifest.json` works as
always, for the module that the manifest names.

A static URL may also serve an index: `{"releases": [<manifest>, …]}`; a
relative `zip` is resolved against the index URL. The index may list several
modules.

Zips are checked statically before anything is stored: no absolute paths, no
`..`, no symlinks, a single root folder, size limits (100 MB zip, 500 MB
expanded, 20 000 files), a valid version for the target series, and an
installable manifest. Nothing in the zip runs during the check.

## Where Webdoo looks for updates

Declare the source in `__manifest__.py`:

```python
'webdoo': {
    'source': 'github:owner/repo',  # or gitlab:group/project, url:https://…, pypi:odoo-addon-my_module
},
```

Private sources take a token, which only administrators can see. Modules
without a source, or without a release for the target series, are updated by
uploading their zip (Settings > Webdoo > Upload a module).

Webdoo checks sources once a day, downloads new releases of the current
series and, ahead of a major upgrade, the releases of the next series.

## Database changes across versions

Every released version ships a snapshot of what the module adds to the
database, in `upgrade/records/<version>.json` (models, fields, XML ids):

```
odoo-bin webdoo snapshot -d DB -m my_module   # writes upgrade/records/<version>.json
odoo-bin webdoo diff upgrade/records/20.0.1.1.0.json upgrade/records/20.0.1.2.0.json
odoo-bin webdoo check path/to/my_module
```

Renames are declared by hand in the newer snapshot, and are kept when the
snapshot is regenerated:

```json
"renames": {"models": {}, "fields": {"my.model": {"old_name": "new_name"}}, "xmlids": {}}
```

A change that loses data (removing a model or a stored field, or changing a
field's type or relation) must come with a standard Odoo script in
`migrations/<version>/pre-*.py`, `post-*.py` or `end-*.py`. `webdoo check`
fails otherwise. With every snapshot and script in place, a database can move
from any released version of the module to any later one, across several
versions at once.

## How updates are applied

- **Development** (`odoo-bin` from a checkout): the module is extracted to the
  `webdoo_dev_addons_path` option and installed or upgraded in place.
- **Managed** (Docker or the systemd install): Webdoo never changes its own
  code. It hands the package to the Webdoo Orchestrator, which backs up the
  database, rebuilds the module volume, runs the upgrade and rolls back if the
  smoke test fails.

## MCP tools

Modules declare tools for the Webdoo MCP server and never serve an MCP server
of their own: `odoo-bin webdoo check`, the zip check and the routing map
refuse one. See [mcp.md](mcp.md).
