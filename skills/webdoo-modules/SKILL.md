---
name: webdoo-modules
description: >-
  Rules for writing or reviewing a Webdoo module: what still comes from the
  Odoo guidelines, MCP tools (declared, never served), Webdoo roles, database
  snapshots from v1, releases as zip plus webdoo-manifest.json, translations,
  monochrome look, weight, no outside services and licensing. Use when
  creating a module, adding a feature to one, or preparing a release.
---

# Webdoo modules

Read [doc/webdoo/module-guidelines.md](../../doc/webdoo/module-guidelines.md)
first; it links the Odoo skills (`odoo-guidelines`, `odoo-web-guidelines`,
`odoo-security`) for everything that is plain Odoo code.

Before you finish:

- every feature and setting of the module has an `@mcp_tool`, with gates;
- the module serves no MCP server of its own;
- the manifest declares the releases it supports, `'webdoo': {'versions': '>=20.0.0'}`;
- a module that talks to an outside service ships `data/neutralize.sql`;
- `odoo-bin webdoo check path/to/module` passes;
- `i18n/<module>.pot` is up to date (`odoo-bin i18n export -d DB <module>`).
