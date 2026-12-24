# AGENTS.md

Instructions for AI coding agents (and humans) working on Webdoo. This file is
the single source of truth for how to work in this repository; `CLAUDE.md`
only imports it and adds Claude Code specifics. If another file disagrees
with this one, say so in your change and fix whichever is wrong.

## How to read this file

It has three kinds of content, and they deserve different treatment:

1. **Hard rules** (section 2). Decisions the maintainer has made. Follow them.
   If you believe one is wrong, harmful, illegal or impossible, do not work
   around it silently: keep to it, and explain the problem and a proposal in
   your pull request or reply.
2. **Current design choices** (section 5). How things are built *today*. They
   were reasonable when made, but nobody should assume they are right. You
   are expected to look for bugs, weak spots and better approaches in them,
   and to propose changes with evidence (a failing test, a measurement, a
   reference). Do not copy a pattern from this repository just because it is
   here.
3. **Facts and procedures** (sections 3, 4, 6, 7). Where things are and how to
   run them. They can go stale: verify against the code before relying on
   them, and update this file when they change.

Docs in this repository (including this one) were written quickly during an
intense first build. Prefer the code over the docs when they disagree, and
treat any number in the docs (module counts, sizes, tool counts) as
approximate until you check it.

---

## 1. What Webdoo is

Webdoo is a fork of Odoo (currently series **20.0**, default branch `20.0`)
reduced to a **website builder**: light, self-deployed, with modules like
Odoo, easy to carry to new Odoo versions, and fully usable by AI agents
through a built-in MCP server. It is developed by Issen Software Group and is
based on Odoo; the core stays under Odoo's LGPL-3.

Goals, in rough order of how often they decide a trade-off:

- **Website builder first.** Everything else in Odoo is removed unless the
  website needs it.
- **Lightest possible weight** (code, image size, page weight, RAM).
- **Follow upstream easily.** Every new Odoo version must be mergeable with
  tooling, not by hand.
- **No dependence on anyone's account or service** (see 2.4).
- **Everything is reachable by AI agents** through one MCP server, with the
  same permissions a person has.
- **Modules as the unit of extension**, installable from a zip, with
  migrations declared from their first version.
- **Two deployment paths** with the same behavior: Docker and a native
  (systemd) install, both driven by the Webdoo Orchestrator.

## 2. Hard rules

### 2.1 Repository, git and contributions

- **Branches follow Odoo: one per series** (`20.0`, later `21.0`), no
  `main`. Every change on a series branch ships as a release `v<series>.<n>`
  (Release workflow); only a new Odoo series is a major version. Never merge
  `odoo/master` into a series branch. See `doc/webdoo/releases.md`.
- **Never open pull requests, issues or pushes against `odoo/odoo`** or any
  other upstream. Work goes to `AA-EION/Webdoo` only. `sync_upstream.sh`
  adds the `odoo` remote with pushing disabled; keep it that way.
- **One branch, one pull request during the initial build.** All Webdoo work
  lands in the single open pull request towards `20.0` (PR #1), on its
  branch. Do not open separate pull requests for parts of it. Other agents
  push to the same branch: fetch and merge before pushing, never force-push,
  never rewrite its history.
- **Developer Certificate of Origin.** Every commit is signed off
  (`git commit -s`) with a `Signed-off-by:` that matches the author. The
  `DCO` workflow enforces it for commits from 2026-12-17 on. There is no CLA
  (`doc/cla/` is Odoo's and does not apply).
- **Authorship.** Agents working for the maintainer commit as
  `AA-EION <31860825+AA-EION@users.noreply.github.com>` and add no AI
  co-author trailers. External contributors use their own identity.
- **Every change to a file that comes from Odoo is listed in
  `tools/webdoo/PATCHES.md`**, or made by one of the re-runnable scripts that
  PATCHES.md describes. An unlisted patch will be lost or cause a silent
  conflict at the next merge.

### 2.2 What may and may not be in this public repository

- Webdoo is a **generic** product. No code, configuration, names, URLs or
  business logic of any hosted service, store or private product built on
  top of it goes here. Those live in separate private repositories and talk
  to Webdoo only through its public interfaces (modules, MCP, orchestrator
  API).
- No secrets, tokens, customer data or personal data, in code, tests,
  fixtures or docs.
- No personal names in copyright lines or notices: new work is
  "Issen Software Group".

### 2.3 License, credit and brand

- The core is Odoo's code under **LGPL-3**; Odoo S.A. keeps the copyright of
  its code. New files written for Webdoo start with
  `# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.`
- **Credit Odoo clearly** in the README and legal files. In the product
  itself (UI, emails, icons, sample texts) remove references to Odoo that
  could cause trademark trouble, but keep the original `author` fields and
  copyright headers of Odoo files.
- **Never copy** code or assets whose license LGPL-3 cannot take: Odoo
  Enterprise (OEEL), the Odoo app store, CC BY-NC, Hippocratic, custom
  "personal use" licenses, GPL/AGPL into anything that must stay LGPL or
  proprietary. Write your own code from published techniques and list what
  you studied in a `SOURCES.md`. Third-party code and assets go in
  `THIRD_PARTY_NOTICES.md`.
- The Odoo design themes (`odoo/design-themes`) are **downloaded at install
  time, not kept in the repository** (their LICENSE file and manifests
  disagree). Do not commit them or their photos.
- **Monochrome brand.** No Odoo purple and no brand colors: black, or its
  contrast in dark mode. App icons are gray.
- Webdoo's public URLs (website, homepage, contact, metadata) point to
  `https://issensoftware.com`; contact `contactus@issensoftware.com`.
  Functional GitHub URLs (install script, ghcr images, releases, issues,
  security advisories) stay on GitHub.

### 2.4 No dependence on outside services

- Webdoo must work with **no account anywhere**: no service that the site
  owner or Webdoo's maintainers would depend on to keep a feature running
  (Odoo IAP, odoo.com accounts, Odoo's AI/translation/media/configurator
  APIs, telemetry, license servers, call-home).
- **Nothing is downloaded at runtime to make the core work**, languages
  included: translations ship inside the image.
- Free, standard services the website already uses (Google Fonts, the Google
  map on the contact page) may stay, as long as nothing breaks without them.
- When a feature needs a provider (payments, AI, e-invoicing, accounting),
  the site owner brings their own account, through a module, behind settings
  that are off by default.

### 2.5 Product scope

- **Keep every language and localization** Odoo has.
- **Keep every email feature the website uses** (forms, sign-up, password
  reset, order and event emails...).
- **Visitor accounts (portal) stay** and are available to modules.
- **Keep Odoo's backend screens**, integrated with the website, so that a
  website module from Odoo can be ported with little more than its manifest.
- **Discuss chat, calls and video calls are removed.** The first screen of
  the backend is the website dashboard (web console), not Discuss.
- **The shop is optional** and uses Odoo's full `website_sale` with
  accounting in invoicing mode and **no inventory**. Accounting packages
  (external ERPs, e-invoicing) integrate through modules over their APIs.
  Payment providers are modules.
- **Only Webdoo backups are accepted** for restore or migration; plain Odoo
  backups are refused.
- **First run starts by choosing the AI engine**: an agent connected over
  MCP, OAuth with a provider that allows it, or an API key (main providers
  plus OpenRouter, with an automatic model list). Never use a provider's
  consumer-subscription OAuth where its terms forbid third-party use.

### 2.6 MCP

- **One MCP server**, served by `webdoo_mcp`. Modules **declare** tools
  (`@mcp_tool`) and prompts; a module must **never serve its own MCP
  server**. This is enforced in `odoo/tools/webdoo_mcp_policy.py` (zip check,
  `odoo-bin webdoo check`, routing map).
- **Total coverage**: every feature, setting and field a person can use in
  the backend or the editor has a tool. `webdoo_mcp/tests/test_coverage.py`
  fails for a `webdoo_*` module without tools.
- **Same rights as the user**: tools run as the caller, with access rights,
  record rules, per-role and per-account policies and sensitive gates. A
  tool never bypasses a mechanism the user would go through.
- **Do what the user would do**: tools use the code path behind the UI (the
  official editor's operations, blocks inserted the way a person would, the
  module's own methods), not shortcuts. Direct SQL or raw writes only when
  strictly necessary, and then justified in a comment.
- Never return a secret; return whether it is set.

### 2.7 Modules

- Rules for modules are in `doc/webdoo/module-guidelines.md` (also packaged
  as the skill `skills/webdoo-modules`). In short: depend only on kept
  modules, version from `1.0.0`, declare a release `source` and the
  releases they support (`'webdoo': {'versions': '>=20.0.0'}`), ship
  `upgrade/records/<version>.json` from the first release and migration
  scripts for data-losing changes, publish a zip plus `webdoo-manifest.json`
  in releases, ship a `.pot`, use the Webdoo roles, stay light.
- Modules are installable **by zip**. Private modules, or modules without a
  release for a new series, are updated by asking the site owner to upload a
  compatible zip. Modules published without source point their `source` to
  their own repository, link or storage with the built zip.
- **A module never updates itself**: it never writes into the addons path,
  runs `pip`, or restarts the server.

### 2.8 Deployment

- **One site per deployment** (isolation).
- **PostgreSQL is never the server's own.** Each instance gets its own
  PostgreSQL, or a dedicated external one chosen at deploy time.
- **The orchestrator lives in this repository**, does only what Webdoo
  needs (run, update, back up, migrate) and holds the **minimum
  privileges** possible.
- **Webdoo detects how it runs** and never updates its own code when managed
  (Docker or the systemd install); the orchestrator does it.
- **Versions**: the orchestrator image always runs `latest` (it has its own
  version and `orchestrator-v*` tags, and updates itself); Webdoo always runs
  a **fixed** release `20.0.N` (never `latest` or the moving series tag),
  because moving it means checking versions and running migrations. The
  orchestrator pins it and is the only one that changes it.
- **Install paths, in this order in docs**: one-line script (Linux, macOS,
  Windows; Docker is required on macOS and Windows and is detected), a single
  compose file pulling images from ghcr.io (works in Portainer), then the
  native install. Keep the native install working alongside Docker.

---

## 3. Repository map

| Path | What it is |
| --- | --- |
| `odoo/`, `odoo-bin` | Odoo's server (kept with its technical names) plus Webdoo helpers `odoo/tools/webdoo_*.py` and the CLI `odoo/cli/webdoo.py` |
| `addons/` | The Odoo modules Webdoo keeps (pruned by `tools/webdoo/keep.txt`) and Webdoo's own `webdoo_*` modules, `payment_wompi*` and `wompi_payouts` |
| `addons/webdoo_mcp` | The MCP server, OAuth, policies, call log, and the tool registry (`tools/`) |
| `addons/webdoo_modules`, `webdoo_upgrade`, `webdoo_orchestrator`, `webdoo_usage` | Module sources and zip install, series upgrades, the bridge to the orchestrator, usage metrics |
| `addons/webdoo_ai`, `webdoo_backend`, `webdoo_page_versions`, `webdoo_preview`, `webdoo_forms`, `webdoo_collections`, `webdoo_health`, `webdoo_seo`, `webdoo_aeo`, `webdoo_analytics`, `webdoo_performance`, `webdoo_3d`, `webdoo_motion`, `webdoo_media` | Product features (see each manifest's description) |
| `orchestrator/` | The Webdoo Orchestrator (separate Python package and image) |
| `deploy/` | Docker kit, single-file compose, systemd install |
| `install.sh`, `install.ps1`, `Dockerfile` | One-line installers and the Webdoo image |
| `themes/` | Webdoo themes (generated) and the list of Odoo theme photos to download |
| `tools/webdoo/` | Maintenance tooling: pruning, upstream sync, rebrand, themes and their QA (see its README) |
| `doc/webdoo/` | Product and developer docs: `modules.md`, `module-guidelines.md`, `mcp.md`, `seo.md`, `deploy.md`, `releases.md`, `themes.md`, `motion.md`, `3d.md`, `media.md`, `wompi.md` |
| `skills/` | Odoo's agent skills plus `webdoo-modules`; copy into `.agents/skills/` or `.claude/skills/` to use them |
| `.github/workflows/` | `dco.yml`, `docker.yml` (build, compose smoke test, publish to ghcr), `install.yml`, `orchestrator.yml` (unit tests), `release.yml` (cut `v20.0.N`), `orchestrator-release.yml` (tag `orchestrator-vX.Y.Z` and publish the orchestrator), `sync-upstream.yml` (Odoo fixes every two weeks), `tests.yml` (check_patches, check_compat, `webdoo check`, Odoo's test_lint, tests of Webdoo modules and of the Odoo modules Webdoo changes, install/uninstall/reinstall) |

## 4. Working in the repository

### Setup and local testing

- Python 3.12 (`ruff.toml` targets py312). Create a venv from
  `requirements.txt`; in containers without build tools use
  `psycopg2-binary` instead of `psycopg2` and skip `python-ldap`.
- Use a throwaway PostgreSQL for tests, never a shared one.
- Smoke test (installs every kept module in a new database):
  `tools/webdoo/smoke_test.sh [odoo-bin connection options]`.
- Module tests: `./odoo-bin -d <db> --addons-path addons -i <module> --test-tags /<module> --stop-after-init`.
  Tests of `webdoo_*` modules assert only on records they create (clean up
  in `setUp`), because local databases often hold real data.
- After changing SCSS in a running database, delete the asset bundles
  (`ir_attachment` rows with url like `/web/assets/%`) or you will see the
  old CSS.
- Orchestrator: `python -m unittest` in `orchestrator/`, and
  `tools/webdoo/orchestrator_e2e.sh` against a real Docker site (update,
  automatic rollback, restore; also the direct install, with `systemd`) and
  `tools/webdoo/orchestrator_self_update_e2e.sh`; CI runs them all.
- Python libraries: `requirements.txt` raises the ones with known
  vulnerabilities over Odoo's pins; run `pip-audit` after a merge.
- Docker: CI builds the image and runs the whole compose stack on every pull
  request that touches deployment or code. Prefer CI over local Docker when
  registries are rate-limited.

### The `odoo-bin webdoo` CLI

`new` (module skeleton that already follows the guidelines), `package`,
`inspect`, `snapshot`, `diff`, `check` (snapshots, migrations, MCP rule) and
`runtime` (how this Webdoo is deployed).

### Following upstream

```
tools/webdoo/sync_upstream.sh 20.0     # or the next series
tools/webdoo/smoke_test.sh
```

The clone may be shallow; the script deepens it when needed. It merges
without committing, resolves pruned modules, removed paths and translations
by itself, prunes again and reruns `rebrand.py`, `strip_calls.py` and
`monochrome.py`. What remains are real conflicts in files listed in
PATCHES.md. To bring back an Odoo module: add it to `keep.txt`,
`git checkout odoo/<branch> -- addons/<module>`, then `prune.py --check` and
the smoke test.

### Themes

Webdoo themes are generated by `tools/webdoo/themes.py` and
`theme_art.py`. `tools/webdoo/theme_qa.py` builds real sites for every theme
and measures contrast and text over pictures and shapes on desktop and
phone; it must report **zero problems** before theme work is considered done.
Screenshots for review come from real sites, not from the preview page
(which compiles with a different palette).

### Code navigation (graphify)

The repository supports a local knowledge graph:
`pip install graphifyy` then `graphify update .` (AST only, no LLM, about
30 s). It writes `graphify-out/`, which is **not** committed
(`.gitignore`). When `graphify-out/graph.json` exists, prefer
`graphify def|callers|callees|importers|tests|outline NAME` and
`graphify query "<question>"` over broad greps, and run `graphify update .`
after changing code.

### Before you finish a change

- [ ] Hard rules in section 2 still hold.
- [ ] Odoo files you touched are in PATCHES.md (or covered by a script):
      `tools/webdoo/check_patches.py` reports nothing unexplained.
- [ ] Webdoo modules declare the releases they support
      (`tools/webdoo/check_compat.py`).
- [ ] New or changed features have MCP tools, with gates, and tests that call
      them as a restricted user.
- [ ] Module manifests, snapshots and migrations updated (`odoo-bin webdoo check`).
- [ ] Smoke test or the relevant module tests pass; for themes, `theme_qa.py`
      reports zero problems.
- [ ] Docs updated where behavior changed, in English. If a project rule
      changed, update this file and `doc/webdoo/module-guidelines.md`.
- [ ] Commits signed off.

---

## 5. Current design choices (open to challenge)

Each item says what was chosen and why, and where it may be weak. Treat the
"why" as an argument to test, not as settled truth. Improvements here are
welcome; bring evidence.

### Reduction and upstream

- **Pruning by dependency closure** of `website` plus kept optional apps,
  driven by `keep.txt` and `exclude.txt`, applied by `prune.py`.
  *Question:* the kept set still includes modules pulled in by `website_sale`
  and `account`; is invoicing mode really the lightest way to sell, and is
  every auto-installed module needed?
- **Patching Odoo files plus re-runnable scripts** (rebrand, strip calls,
  monochrome) instead of overriding from separate modules. Keeps the diff
  reviewable at merge time. *Weak spots:* text replacement in `.po` files and
  templates can produce wrong translations or break strings; scripts are
  heuristic and should be checked on each merge.
- **Technical identifiers stay Odoo's** (`odoo` package, `odoo-bin`, `/odoo`
  routes, `odoo.addons`) for upgradeability and module portability.
  *Trade-off:* visible "odoo" in URLs and the trademark question.
- **IAP replaced by a shim** (`odoo/tools/webdoo_rpc.py`) with the same
  interface, instead of rewriting callers.
- **`utm` kept**, `digest` moved out of `website` into `website_digest`.

### MCP

- Streamable HTTP, stateless JSON-RPC at `/mcp`: the 2026-07-28 protocol
  (`server/discover`, version and client in `_meta`) and the older ones that
  start with `initialize`; OAuth 2.1 with dynamic
  client registration and PKCE S256, rotating refresh tokens; API keys with
  an `mcp` scope for scripts. *Weak spot:* 2026-07-28 deprecates dynamic
  registration in favor of client ID metadata documents, not supported yet.
- **Policies per group or user** with sensitive **gates** (`code`,
  `secrets`, `irreversible`, `files`, `users`, `money`, and those modules add)
  on top of Odoo access rights.
  *Question:* is the union of policies the right composition, and are the
  defaults (internal users read-only) right?
- **Generic record tools** (`search_read`, `create_record`,
  `update_records`, `call_method`...) exist next to feature tools. *Tension
  with 2.6:* they can reach model methods without the UI's flow. Check
  whether they are properly gated and whether feature tools should replace
  them for common tasks.
- **Block tools address blocks by index** under `#wrap` and elements by
  simple CSS selector or XPath, writing static HTML only. *Weak spot:*
  indexes shift between calls; concurrent edits; fidelity to what the
  editor would produce.
- **AI over MCP is a task queue** that the connected agent picks up
  (MCP sampling was deprecated in the 2026-07-28 spec). Re-check the current
  MCP spec before changing this.

### Product modules

- **Page cache** (`webdoo_performance`) in worker memory for anonymous
  visitors, with a placeholder for CSRF tokens replaced per request. The
  key holds website, language, path, host, cookie bar, GeoIP country and the
  frontend translations hash; unpublished pages are never served from it
  (publishing is stored on the page, so it does not clear the template
  cache). Odoo's `website` tests (`test_page.py`, `test_lang_url.py`) check
  these cases. *Security-sensitive:* review cache keys, what counts as "anonymous", and
  the token substitution for leaks between visitors.
- **Analytics without cookies** (`webdoo_analytics`), **page versions** with
  drafts and browser `localStorage` autosave (`webdoo_page_versions`),
  **collections** on top of `website.controller.page`
  (`webdoo_collections`), **forms**, **health**.
- **SEO and AI answers** (`webdoo_seo`, `webdoo_aeo`) extend Odoo's own SEO
  pieces by inheritance only (the Optimize SEO dialog through a template
  extension and a component, `website.seo.metadata` defaults, the
  structured-data mixin, `website.rewrite`, robots.txt and llms.txt
  templates and Site Health), so upstream files stay untouched. *Weak
  spots:* the analysis reads the saved page arch, not the rendered page, so
  dynamic blocks are not analyzed; the 404 counter writes in its own
  transaction on every missing address (rows are capped by autovacuum);
  the automatic llms.txt of `webdoo_aeo` is off by default so that an
  empty llms.txt keeps Odoo's 404; Site Health suggests turning it on.
- **Free photos and icons** (`webdoo_media`) answer Odoo's own media-library
  routes, so the image dialog is unchanged apart from two filters: photos from
  Openverse (Wikimedia Commons when Openverse fails; Pexels first with a
  key), icons from Iconify recolored like Odoo's illustrations. Nothing to set
  up; endpoints are system parameters only for self-hosted copies. Every file
  keeps its credit on the attachment, listed on `/media-credits`. *Weak
  spots:* Openverse's anonymous quota is small (hence the fallback); these are
  outside services, so the dialog shows no results when they are down; the
  credits page is not linked from the footer by default.
- **Viewing links** (`webdoo_preview`) show one unpublished record to a
  session that has no account. *Security-sensitive:* pages are let through in
  `website.page` and `ir.ui.view`; other models by adding the record to their
  read access domain for that request only (`ir.access` context, so the cached
  domains of other visitors do not change). *Weak spot:* blog posts are not
  supported, because their controller searches for published posts itself.
- **3D and motion effects** (`webdoo_3d` with bundled three.js,
  `webdoo_motion` with canvas 2D generators) load only on pages that use
  them; choices are stored as attributes and classes so pages degrade
  without the modules.

### Themes

- Themes only choose among what the builder already has (palettes, website
  values, standard snippets): no theme-specific code, so sites can switch
  theme or move to plain Odoo. *Question:* this limits how distinct themes
  can be; each Webdoo theme must still have its own identity (layout, cover,
  images), not just another palette.
- Odoo design themes are downloaded by `odoo/tools/webdoo_themes.py`.

### Modules, upgrades and deployment

- **Snapshot format** `upgrade/records/<version>.json` plus standard Odoo
  migration scripts; OpenUpgrade for series upgrades, run by the
  orchestrator with a per-series upgrade image. *Question:* is the snapshot
  enough to generate or check migrations, and does skipping several versions
  really work in practice? Test it.
- **Module sources**: GitHub, GitLab, static URL index, PyPI; checked daily.
- **Orchestrator** with a closed set of signed actions, backups before every
  change and automatic rollback on a failed smoke test; on Docker it reaches
  the engine through a docker-socket-proxy and filters by labels.
  *Known residual risk:* the proxy still allows container creation (POST)
  and image pulls, so a compromised orchestrator is powerful; look for a
  narrower design.
- **Releases and minor updates**: a release is a tag `v20.0.N` with a
  `release.json` listing every module version; the orchestrator runs `-u`
  only for installed modules whose version differs, which lets a site skip
  releases. *Weak spots:* a new auto-install module added by a sync is not
  installed by `-u`; a fix that changes data without raising the module
  version is not picked up (Odoo raises it when it ships a migration). The
  orchestrator needs the socket proxy's `IMAGES` permission (pull; the proxy
  cannot limit it to one repository, the orchestrator's code does), and it
  recreates its own container to update itself.
- **Autotuning** of Odoo workers, memory limits and PostgreSQL on every
  start from CPU and RAM, including container and systemd limits.
- **Backups** in `webdoo-backup` v1 format (`db.dump`, `filestore.tar.gz`,
  `manifest.json` with hashes). A backup of another installation is restored
  as a move or as a test copy; a copy runs every module's
  `data/neutralize.sql` before it starts. *Weak spot:* a third-party module
  without that file keeps its connections in the copy.
- **Images on ghcr.io**, multi-arch, with provenance and SBOM. *Tension with
  the weight goal:* the Webdoo image is large (over 1 GB uncompressed);
  measure and propose reductions.

## 6. Known gotchas (Odoo 20 and this repo)

- `payment.provider` has `active` and `is_live` (no `state`).
- Blog posts use `published_date`. `ir.config_parameter` uses `get_str`.
- Binary fields take `BinaryBytes`; a custom attachment's `.raw` is a
  `LocalBinaryFile`: use `.content`.
- `event.event` create needs a request (fails in `odoo-bin shell`).
- `html_editor` and `website` used `iap` without declaring it; that is why
  the shim exists.
- Odoo code names apps by string (settings `module_*` checkboxes, the
  website's "New" menu, suggested links, `t-install` snippets). A pruned app
  there fails silently or in the browser; `webdoo_backend` filters them. Look
  for these when pruning more modules.
- To change a record that another module loads as `noupdate` (crons, for
  example), use a `<function>` in data, not a `<record>`: the record is
  skipped on update.
- Snapshots (`upgrade/records`) list `ir.model.inherit` xmlids that exist only
  when optional apps are installed; generate them in a database with only the
  module's dependencies, or the diff between versions gets noise.
- In a dark palette, `o_cc5` is the light band.
- Canvas trails with `destination-out` at low alpha leave ghost lines in
  8-bit; initialize particle positions or the first frame draws from (0,0).
- Some comments, scripts and workflow messages are still in Spanish; new
  docs and comments are in English.

## 7. Open questions and known risks

Useful places to look for errors or better ideas:

- Trademark similarity of the name "Webdoo" with "Odoo" (not yet checked by
  a lawyer).
- License of the Odoo design themes (LICENSE file vs. manifest).
- The size of the single pull request makes review hard; look for
  regressions in Odoo files that PATCHES.md does not mention.
- Whether invoicing-mode accounting is the right base for the shop, and how
  past sales sync when inventory or full accounting is enabled later.
- Coverage of the MCP versus the UI: features reachable in the UI but not
  through tools, or tools that skip a UI safeguard.
- Image size, cold start time and memory per instance against the weight
  goal.
- Doc drift: numbers and lists in `doc/webdoo/` and here.

## 8. Related files

- `CLAUDE.md`: imports this file; Claude Code specifics only.
- `CONTRIBUTING.md`, `SECURITY.md`: for human contributors and reporters.
- `doc/webdoo/module-guidelines.md`: the full module rules.
- `tools/webdoo/README.md`, `tools/webdoo/PATCHES.md`: maintenance tooling
  and the list of Odoo patches.
- `THIRD_PARTY_NOTICES.md`, `LICENSE`, `COPYRIGHT`: licensing.
