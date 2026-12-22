# Branches, releases and updates

Webdoo follows Odoo's model: **one branch per series** (`20.0`, later `21.0`),
and every change that lands on a series branch ships as a **release** of that
series, `<series>.<n>` (`20.0.1`, `20.0.2`...). A new series is a **major
version**. There is no `main` branch that changes series.

## How Odoo does it (what Webdoo follows)

- `odoo/odoo` has no release tags. `master` is the development of the next
  version and is never used in production. `saas-X.Y` branches are cuts of
  `master` for Odoo Online only.
- `X.0` branches are the stable series, one a year. They only get fixes, often
  several a day. A fix may raise a module's version with a migration script
  (`addons/account/migrations/1.6`), which only runs when the module is
  updated (`-u`).
- Odoo's "releases" are dated builds of a series: nightly packages
  `odoo_20.0.YYYYMMDD` and the Docker image `odoo:20.0-YYYYMMDD` (immutable),
  next to the moving tags `20.0`, `20` and `latest`. They come every one to
  three weeks.
- Moving to another series needs a database migration (Odoo's upgrade service,
  or OpenUpgrade in Community).

Webdoo never merges Odoo's `master` into a series branch. When Odoo publishes
`21.0`, Webdoo creates its `21.0` branch from it with
`tools/webdoo/sync_upstream.sh 21.0` (prune, rebrand, Webdoo modules). Early
porting work may follow `odoo/master` on a temporary branch that is never
tagged.

## Release, security release, major version

| Kind | Trigger | Number | Database | Applied by |
| --- | --- | --- | --- | --- |
| Release | Sync of `odoo/20.0`, a fix or improvement of a Webdoo module | `20.0.N` -> `20.0.N+1` | `-u` of the modules whose version changed | Orchestrator, with backup and rollback |
| Security release | A vulnerability fixed in Odoo or Webdoo | same, tagged `[security]` | same | Orchestrator; automatic with `auto_update = "security"` |
| Major version | Odoo publishes `21.0`, OpenUpgrade has `21.0`, Webdoo modules are ported | `21.0.0` | OpenUpgrade, one series at a time | Orchestrator upgrade, never automatic |

The number of a build is in the `WEBDOO_VERSION` file at the root of the code
(`odoo/tools/webdoo_version.py` reads it). It is written by the release
workflow, never committed: a checkout without it is a development build,
which gets no updates from the orchestrator.

## Cutting a release

1. `Sync from Odoo` (`.github/workflows/sync-upstream.yml`) runs on the 1st
   and 15th of each month: it merges `odoo/<series>`, runs the smoke test and
   opens a pull request (or an issue when there are real conflicts).
2. Merge it (and any Webdoo fix) into the series branch.
3. Run `Release` (`.github/workflows/release.yml`) on the series branch, with
   `security` checked if it fixes a vulnerability. It runs the checks and
   tests of `tests.yml` (see below), computes the next number, checks that
   every Webdoo module accepts it (`check_compat.py`), runs the orchestrator
   tests, **updates a database of the previous release
   to this code** (`-u all`, then the site must answer), creates the annotated
   tag `v20.0.N` and calls `docker.yml`, which publishes:
   - `ghcr.io/aa-eion/webdoo:20.0.N` (and `webdoo-full`, `webdoo-upgrade`),
     with `WEBDOO_VERSION` inside;
   - the GitHub release with `release.json`, `webdoo-20.0.N.tar.gz` (source for
     the native install), `webdoo-compose.yaml` and `webdoo-docker.tar.gz`
     pinned to that version, and the installers. It is marked "latest" only
     when it is the highest version of all series.

Pushing a tag `v20.0.N` by hand publishes the same way.

Before Webdoo's public launch, the newest release can be cut again over itself:
run `Release` with `version` set to it (for example `20.0.0`) and `replace`
checked. The workflow deletes that release and its tag, tags the current
commit and publishes the images, assets and release again under the same
version. Never use it once sites run that release: they pin images by digest,
and `release.json` would no longer describe what they run.

`release.json` (written by `tools/webdoo/release_manifest.py`):

```json
{
 "format": "webdoo-release", "format_version": 1,
 "version": "20.0.4", "series": "20.0", "date": "2026-12-20T10:00:00Z",
 "security": false, "min_orchestrator": "1.0.0",
 "upstream": {"repository": "odoo/odoo", "branch": "20.0", "commit": "<sha>"},
 "image": "ghcr.io/aa-eion/webdoo@sha256:<digest>",
 "source": {"asset": "webdoo-20.0.4.tar.gz", "sha256": "<sha256>"},
 "modules": {"account": "20.0.1.6", "website": "20.0.1.1", "...": "..."},
 "previous": "20.0.3", "changed": ["account"], "added": []
}
```

## Checks and tests (CI)

`.github/workflows/tests.yml` runs on every pull request, on pushes to a
series branch, every night and before each release. Modeled on Odoo's
runbot, it checks:

- **Every change to Odoo is explained** (`tools/webdoo/check_patches.py`):
  each file of a kept Odoo module that differs from the Odoo commit last
  merged comes from the re-runnable scripts, `removed_paths.txt` or a line of
  `PATCHES.md`. `prune.py --check` keeps pruned modules out.
- **Module compatibility** (`tools/webdoo/check_compat.py`): every Webdoo
  module declares the releases of the series it supports and accepts the
  release being built; `odoo-bin webdoo check` passes for each one
  (snapshots, migrations, MCP rule).
- **Odoo's `test_lint`** with pylint and ESLint 8 (gettext, icons, manifests,
  docstrings, override signatures, translations, test holes...). Python 3.12,
  like the image.
- **Tests**: every Webdoo module (without demo data, as sites run), and every
  Odoo module that Webdoo changes in code, with demo data, in groups
  (`core`, `website`, `shop`, `l10n`) from `tools/webdoo/ci_test_groups.py`.
- **Known failures**: a test group fails on any failing test or error line
  except those in `tools/webdoo/ci_known_failures.txt`, each with its reason
  (`WEBDOO:` still to fix in Webdoo, `ODOO:` from Odoo's own code). The list
  should only shrink.
- **Install, uninstall, reinstall** of every Webdoo module
  (`odoo/tests/test_module_operations.py`, as Odoo's runbot does).

`docker.yml` (image build and the whole compose stack), `install.yml` (the
installers) and `orchestrator.yml` (orchestrator unit tests) run alongside.

## Module compatibility

Modules declare the releases they support in their manifest,
`'webdoo': {'versions': '>=20.0.0'}` (see `doc/webdoo/module-guidelines.md`).
The series is the major version; the spec names the intermediate releases.
The orchestrator refuses a module package that does not accept the running
release, and refuses to update the site to a release that an installed
module does not accept, naming the modules: the owner uploads a compatible
release of each one first. Module sources pick the newest release of a module
that accepts the running release.

## Image tags

| Tag | Moves | Used by |
| --- | --- | --- |
| `webdoo:20.0.N` | never | sites (compose, installers, orchestrator, pinned by digest) |
| `webdoo:20.0` | every push to the branch | development and CI only |
| `webdoo-upgrade:20.0` | every release of the series | the orchestrator, to migrate into 20.0 |
| `webdoo-orchestrator:latest`, `:X.Y.Z` | tags `orchestrator-vX.Y.Z` | every site |
| `webdoo-orchestrator:edge` | every push to a series branch | testing |

There is no `webdoo:latest`. The orchestrator has its own version
(`orchestrator/webdoo_orchestrator/__init__.py`) and its own tags
`orchestrator-vX.Y.Z`; one orchestrator serves every series, so a fix release
of an old series never moves its `latest` back. To release it, raise
`__version__`, merge, then run **Actions > Orchestrator release > Run
workflow** on the newest series branch (`orchestrator-release.yml`). It checks
that the version equals `__version__` and is newer than every earlier
`orchestrator-v*` tag, runs the orchestrator's unit tests, creates the tag
`orchestrator-vX.Y.Z` and publishes `webdoo-orchestrator:X.Y.Z` and `:latest`
in the same run (a tag pushed by a workflow starts no other workflow). Pushing
the tag by hand still publishes too. Before the public launch, `replace` cuts the newest
orchestrator version again over itself, like `Release`.

## How the orchestrator updates a site

The orchestrator keeps the version the site runs in its state
(`state.json`) and in `webdoo-version` in the modules volume. It decides by the
first two numbers: same series is a minor update, another series is a major
upgrade.

- **Check** (once a day, `check_updates_hours`, or Settings > Webdoo >
  Deployment > Check for updates, or the MCP tool `deploy_check_updates`):
  reads the GitHub releases of `AA-EION/Webdoo` and the `release.json` of each
  newer one; keeps the latest of the series, whether any pending one is a
  security release, and newer series.
- **Update** (button Update Webdoo, MCP `deploy_update`, or automatic with
  `auto_update = "security"` or `"minor"`): download the image (by digest) or
  the source tarball (sha256 checked), back up, stop the site, run
  `odoo-bin -u <modules whose version in the database differs from release.json>`
  with the new code, switch the web container (or the `current` link), start
  and check the site. On any failure it restores the backup and the previous
  version. Several releases can be skipped at once.
- **Major upgrade** (Settings > Webdoo > Upgrade Webdoo): the existing flow,
  with OpenUpgrade one series at a time, to the newest known release of the
  target series.
- **Pinning**: if the web container runs another version (for example after
  `docker compose up` with an old `WEBDOO_VERSION` in `.env`), it refuses to
  start and the orchestrator puts it back on the pinned version within a
  minute. Change versions only through the orchestrator.
- **Itself**: once a day it pulls `webdoo-orchestrator:latest` and, if it
  changed, starts a copy of itself with the new image, waits for it to be
  healthy and stops; if the new one fails, it stays as it was. A release that
  needs a newer orchestrator (`min_orchestrator`) waits until it has updated.
  In the native install the orchestrator travels with each Webdoo version.

Pulling images needs the `IMAGES` permission of the docker socket proxy. The
orchestrator only pulls from `image_repo`, `upgrade_repo` and
`orchestrator_repo` (`guards.check_image`); `docker.allow_pull = false` turns
pulls off (then pull the images yourself and the orchestrator only migrates).
