# Writing Webdoo modules

A Webdoo module is an Odoo module that follows a few more rules, so that it
can be installed from a zip, updated by itself, carried to the next Webdoo
series, used by AI agents through MCP and kept light. This guide lists every
rule; the pages it links explain the tooling.

Start a new module with the generator. It already follows this guide:

```
odoo-bin webdoo new my_module -d path/to/addons --title "My module" --source github:me/my_module
```

## 1. The Odoo rules that still apply

Webdoo is Odoo 20.0 reduced to a website builder, so Odoo's coding rules
apply as they are. Read the sections that match the files you touch:

* Python, ORM, fields, controllers, views, data, access rights, tests:
  [`skills/odoo-guidelines`](../../skills/odoo-guidelines/SKILL.md).
* JavaScript, Owl templates, SCSS, assets under `static/`:
  [`skills/odoo-web-guidelines`](../../skills/odoo-web-guidelines/SKILL.md).
* Security (access, `sudo`, SQL, domains, routes, XSS, files, `eval`):
  [`skills/odoo-security`](../../skills/odoo-security/SKILL.md).
* Commit messages: [`skills/odoo-git`](../../skills/odoo-git/SKILL.md).

What changes on Webdoo:

| Odoo habit | On Webdoo |
| --- | --- |
| Depend on any Odoo app | Depend only on modules Webdoo keeps (`tools/webdoo/keep.txt`): `website` and its builder, `portal`, `mail` for website emails, the optional `website_sale`, `website_blog`, `website_event`, `payment_*`... Never on Enterprise modules. |
| Call Odoo's online services (IAP, odoo.com accounts, OLG, partner autocomplete, SMS, Peppol) | Not available: Webdoo cut them. A feature that needs a service works without it, or lets the site owner bring their own (an API key in Settings, or the AI engine of `webdoo_ai`). |
| Discuss chat, calls, Studio, spreadsheets | Not in Webdoo. Use the website builder, collections (`webdoo_collections`) and forms (`webdoo_forms`). |
| "Odoo" in labels, emails, icons | Say Webdoo, or nothing. Keep technical names (`odoo.addons`, `odoo-bin`, `/odoo`). |
| Copy a module from Odoo Enterprise or the store | Never. Write your own or use an LGPL module (OCA, Cybrosys) and credit it. |

## 2. Manifest

```python
{
    'name': "My module",
    'version': '1.0.0',                 # the series is added: 20.0.1.0.0
    'category': 'Website',
    'summary': "One line about what it does for the site owner",
    'author': "Issen Software Group",   # or your name or company
    'website': 'https://github.com/me/my_module',
    'depends': ['website', 'webdoo_mcp'],
    'data': ['security/ir.access.csv', 'views/my_module_views.xml'],
    'assets': {'web.assets_frontend': ['my_module/static/src/**/*']},
    'webdoo': {
        'source': 'github:me/my_module',
        'versions': '>=20.0.0',         # Webdoo releases of the series it supports
    },
    'license': 'LGPL-3',
}
```

* **Version.** The first release is `1.0.0`. Raise the minor for a feature,
  the patch for a fix, the major when something stops working the same way.
  The full version is `<series>.<major>.<minor>.<patch>` (`20.0.1.2.0`); a
  manifest may write the short form and the package tool adds the series.
* **Source.** `'webdoo': {'source': ...}` says where releases are published:
  `github:owner/repo`, `gitlab:group/project`, `url:https://.../index.json` or
  `pypi:package`. See section 7.
* **Compatibility.** `'webdoo': {'versions': ...}` is required: the releases
  of the series that the module works with. The series (major version) comes
  from the module version (`20.0.1.2.0` is for Webdoo 20.0); `versions` names
  the intermediate releases (`20.0.N`) with comma-separated clauses that must
  all hold: `>=20.0.0`, `>=20.0.3,<20.0.9`, `>=20.0.3,!=20.0.5`. It needs a
  lower bound; a bare series means its release 0 (`<21.0`). Raise the lower
  bound when the module starts using something added in a newer release, and
  add an upper bound only when a known release breaks it. What Webdoo does
  with it: an upload or download that does not accept the running release is
  refused; the module sources pick the newest release of the module that
  accepts it; the orchestrator refuses to update the site past the range
  (the owner first uploads a compatible release of the module); a series
  upgrade needs a release of the module for the new series. A package without
  the key (a plain Odoo or OCA module) is taken as compatible with its whole
  series, but `odoo-bin webdoo package`, `inspect` and `check` refuse a
  Webdoo module without it, and this repository's CI checks every module
  against the release being built (`tools/webdoo/check_compat.py`).
* **Dependencies.** Direct ones only, never `base`. Python libraries go in
  `external_dependencies` as a name with versions (`requests>=2`; URLs, paths
  and pip options are refused) and must be small, pure Python if possible, and
  installed in the Webdoo image or by the orchestrator's rebuild; prefer the
  standard library.
* **`auto_install`** only for link modules. A link to an optional app (a blog
  feature for your module) is a separate small module that depends on both.
* **License.** `LGPL-3` (the default for Webdoo and its modules) or a
  proprietary one (`OPL-1`, `Other proprietary`). See section 12.

## 3. MCP: declare tools, never serve them

Every feature a person can use in the backend or the website editor must
also be usable by an AI agent through the Webdoo MCP server. A module does
not run its own server: it **declares tools** and `webdoo_mcp` serves them,
with OAuth, per-group permission policies, sensitive-permission gates and the
call log.

```python
# my_module/mcp_tools.py
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('my_module_list_items', module='my_module', readonly=True, title="List items",
          description="Items of My module, newest first.",
          schema={'type': 'object', 'properties': {'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}})
def my_module_list_items(env, limit=50):
    return {'items': env['my_module.item'].search_read([], ['name', 'is_published'], limit=limit)}
```

Rules:

* **Coverage.** One tool for each thing the module lets people do: list,
  read, create, change, publish, delete, and each setting. Name tools
  `<area>_<verb>_<thing>`; write descriptions for an agent that has never
  seen the module (what it does, what the arguments mean, what comes back).
* **Run as the user.** The function gets the caller's `env`: access rights
  and record rules apply. Use `sudo()` only for what the user may do anyway
  and never on ids or domains they passed.
* **Gates.** Mark what is sensitive: `code` (QWeb, assets, server actions,
  installing modules), `secrets` (keys, tokens, passwords), `irreversible`
  (delete, uninstall, restore), `files` (upload or download), `users` (users,
  groups, permissions), `money` (refund, charge, capture or void payments, pay out).
  A module can add its own ([mcp.md](mcp.md#a-permission-of-the-modules-own)).
  Use `dynamic_gates=` when it depends on the
  arguments, and `readonly=True` when the tool only reads.
* **Secrets out.** Never return a key, token or password; return whether it
  is set.
* **Builder changes: like the user, never around the editor.** A tool does
  what the user does in the UI, through the same server code the UI calls,
  and writes the database directly only when there is no other way. Tools
  that edit pages, shared areas or HTML fields of records take the area
  arguments `**AREA` and use the helpers of `webdoo_mcp.tools.blocks`
  (`_doc`, `set_attributes`, `set_classes`...): they save with
  `ir.ui.view.save`, as the editor's Save button, respect protected parts
  (`o_not_editable`) and the classes and attributes the editor manages, and
  refuse QWeb, scripts and event handlers. Never take free HTML for a page or
  write `arch` or an editor HTML field (`html_translate`) yourself: blocks come
  from the catalog and own HTML goes in the Embed Code block. A module that
  adds an animation effect registers it with `register_animation_effect`.
* **Wiring.** Import `mcp_tools` from the module's `__init__.py`, with
  `webdoo_mcp` in `depends`; or, if the module must also work without it,
  inside `try: ... except ImportError: pass`.
* **One server.** Webdoo refuses, at three points, a module that serves MCP
  itself (an MCP library such as `mcp` or `fastmcp`, a route on `/mcp` or on
  the OAuth metadata paths, or a controller that answers `tools/list` or
  `tools/call`): `odoo-bin webdoo check` and the zip check report it, and the
  routing map drops such routes at runtime. The rule is in
  `odoo/tools/webdoo_mcp_policy.py`.
* Webdoo's own modules are checked by `webdoo_mcp/tests/test_coverage.py`:
  a `webdoo_*` module without tools fails the tests.

Prompts (ready-made tasks for the agent) are declared the same way with
`@mcp_prompt` (`webdoo_mcp/prompts.py`). Details: [mcp.md](mcp.md).

## 4. Permissions (RBAC)

* Give access through groups in `security/ir.access.csv` and record rules,
  following Webdoo's roles: **admin** (`base.group_system`), **designer**
  (`website.group_website_designer`: the whole website, theme and code),
  **editor** (`website.group_website_restricted_editor`: page contents) and
  **portal** (`base.group_portal`: visitor accounts). Add your own groups
  only when these do not fit, and imply the closest role.
* Visitor accounts (portal users) are available to every module: member
  pages, downloads, orders. Check ownership in record rules, not in
  controllers.
* What the MCP may do follows the same rights, plus the policies of
  Settings > Webdoo > MCP. Do not add a second permission system.
* Public routes (`auth='public'`) only read published data; anything that
  writes takes POST with CSRF, or a signed token.

## 5. Database changes, from the first version

Every released version ships `upgrade/records/<version>.json`, a snapshot of
the models, fields and XML ids the module adds, starting with `1.0.0`.
Changes that lose data (removing a model or a stored field, changing a
field's type or relation) come with a standard migration script in
`migrations/<version>/`; renames are declared in the snapshot. With that, a
site can jump from any released version to any later one, and the module can
be carried to the next Webdoo series with OpenUpgrade.

```
odoo-bin webdoo snapshot -d DB -m my_module
odoo-bin webdoo check path/to/my_module
```

Details: [modules.md](modules.md#database-changes-across-versions).

## 6. Releases: a zip and a manifest

A release is two files attached to a git release (GitHub or GitLab), a
static URL or a PyPI wheel: `<module>-<version>.zip` and
`webdoo-manifest.json`. Build them with `odoo-bin webdoo package`, or let
the workflow the generator writes publish them on every `v*` tag. A repository
with several modules publishes `webdoo-manifest-<module>.json` for each one
([modules.md](modules.md#several-modules-in-one-repository)). Never
publish a release without its snapshot.

## 7. Installing and updating

* **By zip**: Settings > Webdoo > Upload a module, or the MCP tool
  `modules_upload`. The zip is checked without running anything from it.
* **From its source**: Webdoo checks sources once a day, downloads releases
  of the current series and, before a major upgrade, of the next one.
* **Private modules**: a private repository or storage takes a token, which
  only administrators see. A module published without source code (free or
  paid, precompiled) points its `source` to its own repository, link or
  storage with the built zip. A module without a release for a new series is
  updated by uploading its compatible zip; Webdoo asks for it.
* **Never update yourself.** On Docker and the direct install, the Webdoo
  Orchestrator applies updates (backup, upgrade, smoke test, rollback). A
  module never writes into the addons path, runs `pip`, or restarts the
  server. Development mode extracts packages to `webdoo_dev_addons_path`.

Details: [modules.md](modules.md), [deploy.md](deploy.md).

## 8. Translations

* Write every user-facing string in English, in `_()` / `self.env._()` in
  Python and as plain text in XML; translate whole sentences with
  placeholders, never pieces.
* Ship `i18n/<module>.pot` and add `.po` files for the languages you
  support. Webdoo keeps every language Odoo has and compresses the `.po`
  files in its image; nothing is downloaded at runtime.

```
odoo-bin i18n export -d DB my_module    # writes my_module/i18n/my_module.pot
```

## 9. Look and the website builder

* **Monochrome.** The app icon (`static/description/icon.png` or `.svg`) is
  black or gray on a light background, like the rest of Webdoo
  (`tools/webdoo/monochrome.py` turns colored icons gray). The backend uses
  the theme's black or its contrast in dark mode; do not add brand colors.
* **Builder first.** Add website features as blocks (snippets with a
  thumbnail and a group), builder options, or properties of existing blocks,
  in the same way `webdoo_3d` and `webdoo_motion` do. Store choices as
  attributes and classes on the HTML so that a page still shows correctly
  without the module.
* **Themes never depend on modules.** A theme may use a module's attributes,
  but must look right when the module is not installed.
* **Backend screens** follow Odoo's list, form and kanban views and the
  existing menus (Website > Content, Website > Configuration, Settings >
  Webdoo). Porting a website module from Odoo should need only its manifest
  and its own code.

## 10. Weight

Webdoo aims at the smallest footprint:

* Load heavy JavaScript only on pages that use it, with a lazy import (see
  `webdoo_motion`, 31 KB, and `webdoo_3d`); what every page carries stays a
  few KB.
* No front-end framework or icon font beyond what the website already loads.
  Prefer CSS, SVG and canvas.
* Optimize images (WebP or SVG) and keep `static/` small; the zip limit is
  100 MB, but a module should rarely pass 1 MB.
* Respect reduced motion, pause animations off screen, and never block the
  first paint.
* No cron that runs more often than it needs, no polling from the browser.

## 11. No dependence on outside services

A module must work on a site with no account anywhere: no service that the
site owner (or Webdoo's maintainers) would depend on to keep the feature
running, no telemetry, no call home, no license server. Free, standard
services the website already uses (Google Fonts, Google Maps) may stay
optional. When a feature needs a provider (payments, e-invoicing, accounting,
AI), the site owner configures their own account, as a module of its own
(`payment_wompi`), behind settings that are off by default.

A module that talks to an outside service ships `data/neutralize.sql` (not
listed in the manifest): plain SQL that turns the connection off and deletes
its keys. Webdoo runs it, for every installed module, on a test copy of a site
before the copy starts. The columns and tables it names must exist in the
module or its dependencies. A module that has to do more than that can read
`webdoo.import.mode` (`move` or `copy`) from the system parameters; see
[deploy.md](deploy.md#restoring-and-moving-sites).

## 12. Licenses and credits

* Webdoo's core is LGPL-3 (it is Odoo's code); modules by Issen Software Group
  are LGPL-3 unless said otherwise. Third-party modules may be LGPL-3 or
  proprietary.
* **Never copy code** whose license LGPL-3 cannot take: Odoo Enterprise
  (OEEL), the Odoo store, GPL-only or AGPL projects into a proprietary module,
  CC BY-NC, the Hippocratic License, custom "free for personal use" licenses.
  Write your own code from published techniques, and list what you studied
  and its license in a `SOURCES.md` (see `webdoo_motion/SOURCES.md`).
* A proprietary module only uses Odoo and Webdoo through their public APIs
  (inheriting models and views, as the LGPL allows) and must not include
  copied LGPL code.
* Files written for Webdoo start with
  `# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and
  licensing details.`; a third-party module uses its own copyright line.
  Photos, fonts and icons need a license that allows redistribution.

## 13. Tests and checks before a release

* Tests in `tests/`, tagged `post_install` and `-at_install` when they need
  the website, asserting only on the records they create. Test the MCP tools
  by calling them as a restricted user.
* `odoo-bin webdoo check path/to/my_module` (snapshots, migration scripts,
  MCP rule) and `odoo-bin webdoo inspect dist/<zip> --series 20.0` must pass.

## Checklist

- [ ] Depends only on modules Webdoo keeps; no Enterprise, IAP or outside service.
- [ ] `version` starts at `1.0.0`; `webdoo.source` and `webdoo.versions` set; license set on purpose.
- [ ] An MCP tool for every feature and setting, with gates; no MCP server of its own.
- [ ] `data/neutralize.sql` when it talks to an outside service.
- [ ] Access rights for the Webdoo roles; secrets never returned.
- [ ] `upgrade/records/<version>.json` for every release; migration scripts where data changes.
- [ ] Release publishes the zip and `webdoo-manifest.json`.
- [ ] `i18n/<module>.pot` shipped; English source strings.
- [ ] Monochrome icon; builder blocks and options degrade without the module.
- [ ] Heavy assets lazy-loaded; no polling; images optimized.
- [ ] No copied code under an incompatible license; `SOURCES.md` when techniques were studied.
- [ ] Tests, `webdoo check` and `webdoo inspect` pass.
