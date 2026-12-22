# Webdoo maintenance tools

Tools that keep Webdoo a reduced, rebranded Odoo that can still follow new
Odoo versions. Every change Webdoo makes to a file that comes from Odoo is
listed in [PATCHES.md](PATCHES.md).

| File | Purpose |
| --- | --- |
| `keep.txt` | Top-level Odoo modules that Webdoo keeps |
| `exclude.txt` | auto_install modules that are dropped even when their dependencies are kept |
| `removed_paths.txt` | Odoo files and folders outside `addons/` that Webdoo removes (Odoo's .deb/.rpm/Windows packaging) |
| `prune.py` | Computes what is kept and removes the rest (`--check`, `--apply`, `--list`) |
| `sync_upstream.sh` | Merges a branch of odoo/odoo, prunes again and reruns the scripts below |
| `rebrand.py` | "Odoo" to "Webdoo" in visible texts and translations, purple to black, Webdoo links in translations; idempotent |
| `strip_calls.py` | Removes calls, video calls, voice messages and GIFs from `mail` |
| `monochrome.py` | Turns the app icons and purple SVGs grey (needs Pillow) |
| `orchestrator_e2e.sh` | On a throwaway site (Docker or direct install): update, automatic rollback of a broken release and restore of a backup |
| `orchestrator_self_update_e2e.sh` | On a throwaway Docker site: the orchestrator replaces itself, and stays when the new image is broken |
| `smoke_test.sh` | Installs every kept module in a new database and fails on errors |
| `themes.py`, `theme_art.py` | Generate the Webdoo themes and their pictures (see `doc/webdoo/themes.md`) |
| `theme_previews.py`, `theme_screenshots.js`, `theme_qa.py`, `theme_qa.js` | Theme previews, screenshots and visual checks on real sites (WCAG AA contrast, text over pictures and shapes; desktop and phone) |
| `build_3d.sh` | Bundles three.js and the `webdoo_3d` scenes into `static/lib/webdoo_3d.min.js` |
| `PATCHES.md` | Webdoo's changes to Odoo files, reviewed at every merge |
| `check_patches.py` | Fails if a file of a kept Odoo module differs from Odoo without coming from the scripts above, `removed_paths.txt` or `PATCHES.md` (`--list-modules` prints the Odoo modules Webdoo changes in code) |
| `check_compat.py` | Fails if a Webdoo module does not declare `'webdoo': {'versions': ...}` or does not accept the release being built |
| `ci_test_groups.py` | Groups of modules for the test matrix of `.github/workflows/tests.yml` (`--leaf-first`: Webdoo modules in uninstall order) |
| `ci_test_report.py`, `ci_known_failures.txt` | Judge a CI test log: any failing test or error line fails the job, except the known failures listed with their reason (`WEBDOO:` to fix in Webdoo, `ODOO:` from Odoo's code) |
| `release_manifest.py` | Writes `release.json` and `WEBDOO_VERSION` for a release |

The Odoo design themes are downloaded by `odoo/tools/webdoo_themes.py`, not
kept in the repository (see `doc/webdoo/themes.md`).

## Following a new Odoo version

```
tools/webdoo/sync_upstream.sh 20.0     # or the next series, e.g. 21.0
tools/webdoo/smoke_test.sh
git commit
```

`sync_upstream.sh` adds the `odoo` remote with pushing disabled, deepens a
shallow clone when needed, merges without committing, resolves by itself the
conflicts of pruned modules, removed paths and translations, prunes again and
reruns `rebrand.py`, `strip_calls.py` and `monochrome.py`. The conflicts it
leaves are real ones in files listed in PATCHES.md. It never pushes anywhere.

## Adding an Odoo module to Webdoo

Add it to `keep.txt`, bring it back with
`git checkout odoo/<branch> -- addons/<module>`, then run `prune.py --check`
and `smoke_test.sh`.
