<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
  <img alt="Webdoo, the lightweight, self-hosted website builder" src=".github/assets/banner-light.svg" width="100%">
</picture>

<br>

[![License: LGPL-3.0](https://img.shields.io/badge/license-LGPL--3.0-000000?style=for-the-badge)](LICENSE)
[![Based on Odoo 20.0](https://img.shields.io/badge/based_on-Odoo_20.0-000000?style=for-the-badge)](https://github.com/odoo/odoo)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-000000?style=for-the-badge&logo=python&logoColor=white)](requirements.txt)
[![PostgreSQL 16](https://img.shields.io/badge/postgresql-16-000000?style=for-the-badge&logo=postgresql&logoColor=white)](doc/webdoo/deploy.md)
[![Docker images](https://img.shields.io/badge/ghcr.io-amd64_·_arm64-000000?style=for-the-badge&logo=docker&logoColor=white)](https://github.com/AA-EION/Webdoo/pkgs/container/webdoo)

[![Stars](https://img.shields.io/github/stars/AA-EION/Webdoo?style=flat-square&color=000000&labelColor=333333&logo=github)](https://github.com/AA-EION/Webdoo/stargazers)
[![Forks](https://img.shields.io/github/forks/AA-EION/Webdoo?style=flat-square&color=000000&labelColor=333333)](https://github.com/AA-EION/Webdoo/network/members)
[![Issues](https://img.shields.io/github/issues/AA-EION/Webdoo?style=flat-square&color=000000&labelColor=333333)](https://github.com/AA-EION/Webdoo/issues)
[![Last commit](https://img.shields.io/github/last-commit/AA-EION/Webdoo?style=flat-square&color=000000&labelColor=333333)](https://github.com/AA-EION/Webdoo/commits)
[![Docker build](https://img.shields.io/github/actions/workflow/status/AA-EION/Webdoo/docker.yml?style=flat-square&label=docker&labelColor=333333)](.github/workflows/docker.yml)
[![Direct install](https://img.shields.io/github/actions/workflow/status/AA-EION/Webdoo/install.yml?style=flat-square&label=direct%20install&labelColor=333333)](.github/workflows/install.yml)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-000000?style=flat-square&labelColor=333333)](CONTRIBUTING.md)
[![Website](https://img.shields.io/badge/web-issensoftware.com-000000?style=flat-square&labelColor=333333)](https://issensoftware.com)

**[Quick start](#-quick-start)** ·
**[Features](#-features)** ·
**[Screenshots](#-screenshots)** ·
**[How it works](#-how-it-works)** ·
**[Modules](#-modules)** ·
**[Docs](#-documentation)** ·
**[Contributing](#-contributing)** ·
**[License](#-license-and-credits)**

</div>

<br>

<p align="center">
  <img alt="The Webdoo editor with a 3D hero block" src=".github/assets/editor.jpg" width="100%">
</p>

**Webdoo** is a lightweight, self-hostable website builder for developers and
agencies. It is a reduced fork of [Odoo Community Edition](https://github.com/odoo/odoo)
that keeps only the website engine and what it needs: the drag and drop
editor, themes, the backend screens and the module system. Everything else is
pruned, so a site starts small, runs on modest hardware and follows new Odoo
versions without a rewrite.

> [!NOTE]
> Webdoo is built on Odoo's code and would not exist without it. It is an
> independent project, not affiliated with or endorsed by Odoo S.A.
> See [License and credits](#-license-and-credits).

## ✦ Features

<table>
<tr>
<td width="33%" valign="top">

### 🪶 Lightweight
233 modules instead of more than 600. No chat, calls or video. Translations
ship compressed and are unpacked only for the languages you turn on. Every
start tunes workers and memory to the CPU and RAM of the machine.

</td>
<td width="33%" valign="top">

### 🧩 Modules like Odoo
Same manifest, same ORM, same views: Odoo website modules port with little
work. Install from a zip, GitHub, GitLab, a URL or PyPI. Modules declare
their database changes so sites can jump across versions.

</td>
<td width="33%" valign="top">

### 🤖 AI-ready
A built-in [MCP](https://modelcontextprotocol.io) server with OAuth 2.1 and
per-group permissions, so any agent can build and edit the site. Modules
declare their own MCP tools. The AI engine of the site is yours to pick:
your own agent, an AI account or an API key.

</td>
</tr>
<tr>
<td valign="top">

### 🔁 Easy updates
The Webdoo Orchestrator plans, backs up, applies, tests and rolls back.
Moving to a new Odoo series runs OpenUpgrade from the admin UI: upload a
backup, press migrate.

</td>
<td valign="top">

### 🔒 One site, one deploy
Each instance has its own PostgreSQL (never the server's), read-only code,
no Linux capabilities and signed requests between Webdoo and its
orchestrator.

</td>
<td valign="top">

### 🎨 66 themes, motion and 3D
33 new themes with their own identity, animated backgrounds, text and image
effects, and 3D backgrounds for any block, with three.js shipped locally and
loaded only where it is used.

</td>
</tr>
<tr>
<td valign="top">

### 🛒 Optional shop
Odoo's full online shop, with accounting in invoicing mode and payment
providers as modules (Wompi included). External accounting connects through
modules.

</td>
<td valign="top">

### 🧰 Website tools
Page versions and autosave, form inbox with anti-spam and webhooks, site
health check, cookie-free analytics, page cache, content collections and
scheduled backups.

</td>
<td valign="top">

### 🌗 Monochrome, light and dark
A clean black and white interface with a real dark mode, in every language
Odoo ships.

</td>
</tr>
</table>

## ⚡ Quick start

Four ways to install, from the easiest to the most hands-on. Each one installs
one site with its own PostgreSQL and its own orchestrator.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/install-script-dark.svg">
  <img alt="One command: run the installer, it checks Docker, open your site" src=".github/assets/install-script-light.svg" width="100%">
</picture>

**Linux and macOS**

```bash
curl -fsSL https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.sh | sh
```

**Windows** (PowerShell)

```powershell
irm https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.ps1 | iex
```

The installer looks for Docker, starts it when it is stopped and offers to
install it when it is missing. Docker is required on macOS and Windows. On
Linux without Docker it can install Docker or install Webdoo natively with
systemd (`| sh -s -- --native`). Inside a container it uses the Docker of the
host when its socket is mounted. Options: `--instance`, `--port`, `--version`,
`--local` (`-Instance`, `-Port`, `-Version`, `-Public` on Windows).

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/install-compose-dark.svg">
  <img alt="One compose file: get it, deploy it with Docker Compose or Portainer, open your site" src=".github/assets/install-compose-light.svg" width="100%">
</picture>

```bash
curl -fsSLO https://github.com/AA-EION/Webdoo/releases/latest/download/webdoo-compose.yaml
docker compose -f webdoo-compose.yaml up -d
```

One file, no other setup: the secrets are created on the first start, and
every image is pulled from `ghcr.io`. In **Portainer**, add a stack with the
web editor (paste the file) or from this repository (compose path
`deploy/webdoo-compose.yaml`). Variables: `WEBDOO_INSTANCE`, `WEBDOO_PORT`,
`WEBDOO_BIND`, `WEBDOO_MEMORY`.

> [!NOTE]
> Webdoo runs a **fixed version** (`WEBDOO_VERSION`), because moving to a new
> one means checking versions and running migrations. The **orchestrator always
> runs the latest release** and is the one that moves the site forward, from
> Settings > Webdoo, with a backup and an automatic rollback.

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/install-docker-dark.svg">
  <img alt="Deploy kit: download, configure, launch, build" src=".github/assets/install-docker-light.svg" width="100%">
</picture>

```bash
curl -fsSL https://github.com/AA-EION/Webdoo/releases/latest/download/webdoo-docker.tar.gz | tar xz
cd webdoo-docker
cp .env.example .env      # instance name, images, resources
./secrets.sh              # database, master and orchestrator secrets
docker compose up -d      # web, db, orchestrator, socket-proxy
```

The kit keeps every setting in plain files (`.env`, `orchestrator.toml`,
`secrets/`) and supports a dedicated external PostgreSQL. Images are public for
`linux/amd64` and `linux/arm64`, signed, and carry an SBOM.

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/install-direct-dark.svg">
  <img alt="Native install: clone, install, check" src=".github/assets/install-direct-light.svg" width="100%">
</picture>

```bash
git clone https://github.com/AA-EION/Webdoo.git && cd Webdoo
sudo deploy/install.sh --instance acme --port 8069
```

Linux with systemd, Python 3.12+ and PostgreSQL 16 binaries (Ubuntu 24.04 has
them). The installer creates the user `webdoo-acme` and three sandboxed
services: `webdoo-db@acme` (PostgreSQL on a Unix socket only), `webdoo@acme`
and `webdoo-orchestrator@acme`. Use `--external-db HOST:PORT:USER:DBNAME` for
a dedicated PostgreSQL.

> [!IMPORTANT]
> Put a reverse proxy with TLS in front, and read
> [Deploying Webdoo](doc/webdoo/deploy.md), before going to production.

<details>
<summary><b>For developers: run from source and make a module</b></summary>
<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/develop-dark.svg">
  <img alt="Development: get the code, run, make a module" src=".github/assets/develop-light.svg" width="100%">
</picture>

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python3 odoo/tools/webdoo_themes.py fetch   # photos of the themes, from odoo/design-themes
./odoo-bin -d webdoo -i website --dev=all
./odoo-bin webdoo new my_module -d path/to/addons --title "My module"
```

The module kit creates a module ready to publish: manifest, release workflow,
MCP tool declarations and the folder for its database changes. See
[Webdoo modules](doc/webdoo/modules.md).

</details>

## 📸 Screenshots

<table>
<tr>
<td width="50%"><img alt="New Webdoo themes" src=".github/assets/themes.jpg"></td>
<td width="50%"><img alt="A 3D hero block" src=".github/assets/hero-3d.jpg"></td>
</tr>
<tr>
<td align="center"><sub><b>Themes</b> with their own identity, photos and palettes</sub></td>
<td align="center"><sub><b>3D Hero</b> block with a glass scene</sub></td>
</tr>
<tr>
<td width="50%"><img alt="3D backgrounds" src=".github/assets/backgrounds-3d.jpg"></td>
<td width="50%"><img alt="Animated themes" src=".github/assets/motion-themes.jpg"></td>
</tr>
<tr>
<td align="center"><sub><b>3D backgrounds</b> for any block</sub></td>
<td align="center"><sub><b>Motion</b>: animated backgrounds and text effects</sub></td>
</tr>
</table>

## 🧭 How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/architecture-dark.svg">
  <img alt="Architecture: visitors, Webdoo, PostgreSQL, orchestrator, socket proxy and module sources" src=".github/assets/architecture-light.svg" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/updates-dark.svg">
  <img alt="Update flow: plan, back up, apply, smoke test, live, with automatic rollback" src=".github/assets/updates-light.svg" width="100%">
</picture>

Webdoo never changes its own code. When it runs in Docker it never updates
itself: the orchestrator of the instance does, in both modes, after a backup
and with an automatic rollback if the site does not answer.

## 🧩 Modules

Webdoo keeps Odoo's website, editor, portal, mail and backend, and adds:

| Module | What it does |
| --- | --- |
| `webdoo_ai` | AI engine of the site: your own agent (MCP), an AI account (OAuth) or an API key |
| `webdoo_mcp` | MCP server with OAuth 2.1 and per-group tool permissions |
| `webdoo_modules` | Install and update modules from a zip, GitHub, GitLab, a URL or PyPI |
| `webdoo_orchestrator` | Module updates and upgrades through the Webdoo Orchestrator |
| `webdoo_upgrade` | Restore Webdoo backups and move to new series with OpenUpgrade |
| `webdoo_backend` | Website dashboard as the first screen, no chat or calls |
| `webdoo_page_versions` | Version history, drafts and autosave of pages |
| `webdoo_preview` | Temporary links to see a page or product before it is published, for people and AI assistants |
| `webdoo_forms` | Form inbox, owner email, webhooks and local anti-spam |
| `webdoo_health` | SEO, accessibility, weight, external services and setup checks |
| `webdoo_seo` | Content analysis in Optimize SEO, structured data, automatic descriptions, pages not found, IndexNow |
| `webdoo_aeo` | AI search and assistants: automatic llms.txt, Markdown pages, AI crawler control, answer checks |
| `webdoo_analytics` | Visits, pages, sources and devices without cookies |
| `webdoo_performance` | Page cache for visitors |
| `webdoo_collections` | Lists of items with their own pages (team, portfolio, services) |
| `webdoo_usage` | Usage metrics and optional limits |
| `webdoo_3d` | Animated 3D backgrounds for any block |
| `webdoo_motion` | Generative backgrounds (code rain, rose, tribal, flow, tiles, circuit), text and image effects |
| `webdoo_media` | Free photos (Openverse, Wikimedia Commons) and icons (Iconify) in the image dialog, with no key, and their credits |
| `payment_wompi` | Wompi payments (cards, PSE, Nequi, Bancolombia) |
| `payment_wompi_advanced` | Wompi refunds, saved methods, charges, reserve and capture, and search of lost payments |
| `payment_wompi_link` | Wompi payment links, without an order |
| `wompi_payouts` | Payouts to bank accounts and Bre-B keys with Wompi, with approval by a second person |

## 📚 Documentation

| Guide | Covers |
| --- | --- |
| [Deploying Webdoo](doc/webdoo/deploy.md) | Docker, direct install, orchestrator, backups, languages and upgrades |
| [Webdoo modules](doc/webdoo/modules.md) | Release contract, sources, database changes across versions |
| [MCP server](doc/webdoo/mcp.md) | Connecting agents, permissions, declaring tools |
| [Themes](doc/webdoo/themes.md) | The themes that ship with Webdoo and how they are built |
| [3D backgrounds](doc/webdoo/3d.md) | Scenes, options and performance |
| [Reduction tools](tools/webdoo/README.md) | Pruning, upstream sync and the list of patches to Odoo files |

### Following Odoo

Webdoo keeps Odoo's technical names (the `odoo` package, `odoo-bin`, module
names) so that new Odoo versions can be merged. `tools/webdoo/sync_upstream.sh`
brings in Odoo's changes, `prune.py` removes what Webdoo does not ship,
`rebrand.py` reapplies the branding, and every change to a file that comes
from Odoo is listed in [PATCHES.md](tools/webdoo/PATCHES.md).

## 🤝 Contributing

Pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first; bugs
that also exist in Odoo are better fixed [upstream](https://github.com/odoo/odoo).
Every commit is signed off under the
[Developer Certificate of Origin](https://developercertificate.org)
(`git commit -s`); the `DCO` check tells which commits are missing it.
Report vulnerabilities privately as explained in [SECURITY.md](SECURITY.md).

### Maintainers

<table>
<tr>
<td align="center" width="200">
<a href="https://github.com/AA-EION"><img src="https://github.com/AA-EION.png?size=120" width="80" alt=""><br><b>Issen Software Group</b></a><br>
@AA-EION<br>
Lead maintainer<br>
<a href="https://issensoftware.com">issensoftware.com</a>
</td>
</tr>
</table>

### Contributors

<a href="https://github.com/AA-EION/Webdoo/graphs/contributors">
  <img alt="Contributors" src="https://contrib.rocks/image?repo=AA-EION/Webdoo&max=24">
</a>

### Star history

<a href="https://star-history.com/#AA-EION/Webdoo&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=AA-EION/Webdoo&type=Date&theme=dark">
    <img alt="Star history of Webdoo" src="https://api.star-history.com/svg?repos=AA-EION/Webdoo&type=Date" width="600">
  </picture>
</a>

If Webdoo is useful to you, a ⭐ helps others find it.

## ⚖ License and credits

Webdoo is free software under the **GNU Lesser General Public License v3**
([LICENSE](LICENSE), [COPYRIGHT](COPYRIGHT)). Copyright © Issen Software Group
for the changes and new modules.

**Webdoo is based on [Odoo Community Edition](https://github.com/odoo/odoo)**,
copyright © Odoo S.A., also under the LGPL-3.0. The original copyright
notices are kept in every file that comes from Odoo.

### Modifications

Webdoo modifies the original Odoo source code. The main changes are:

- Rebranding: the Odoo name, logos and purple color scheme are replaced by the
  Webdoo name, logos and a monochrome color scheme (2026).
- Reduction: business applications that the website builder does not need are
  removed (in progress, 2026).
- Removal of Odoo Enterprise and Odoo services advertisements (2026).
- Dark mode with an inverted monochrome palette (2026).
- Additions (2026): module packages and installer (`webdoo_modules`), MCP
  server with OAuth 2.1 and per-group permissions (`webdoo_mcp`), the Webdoo
  Orchestrator for Docker and direct installs (`orchestrator/`,
  `webdoo_orchestrator`), backups and series upgrades with OpenUpgrade
  (`webdoo_upgrade`), usage metrics and limits (`webdoo_usage`) and the Wompi
  payment provider (`payment_wompi`, `payment_wompi_advanced`,
  `payment_wompi_link`) with payouts (`wompi_payouts`).
- No dependency on Odoo's online services (2026): the AI engine of the site
  (`webdoo_ai`: your own agent through MCP, an AI account or an API key)
  writes, translates and configures; translations ship compressed in the
  image; calls, chat and video calls are removed and the backend opens on a
  website dashboard (`webdoo_backend`).
- Website tools (2026): page versions, drafts and autosave
  (`webdoo_page_versions`), form inbox with anti-spam and webhooks
  (`webdoo_forms`), site health check (`webdoo_health`), analytics without
  cookies (`webdoo_analytics`), page cache (`webdoo_performance`), content
  collections (`webdoo_collections`), scheduled backups with one-click
  restore, 33 new themes, 3D backgrounds for any block (`webdoo_3d`,
  three.js shipped locally and loaded only where used), generative
  backgrounds, text and image effects (`webdoo_motion`) and the module kit
  (`odoo-bin webdoo new`).

The full list of changes is in the version control history of this repository
and in [PATCHES.md](tools/webdoo/PATCHES.md).

Webdoo also builds on [OpenUpgrade](https://github.com/OCA/OpenUpgrade) (OCA,
used as a separate upgrade image) and [three.js](https://threejs.org) (MIT,
see `addons/webdoo_3d/static/lib/THREE_LICENSE`), among the other libraries
Odoo already ships. Every bundled library, font and image, with its license,
is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### Trademarks

"Odoo" and the Odoo logo are trademarks of Odoo S.A. Webdoo is not
affiliated with, sponsored by or endorsed by Odoo S.A. Technical identifiers
inherited from Odoo (such as the `odoo` Python package) are kept so that
Webdoo can follow new Odoo versions; they do not indicate any affiliation.

<div align="center">
<br>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="addons/web/static/img/webdoo_logo_dark.svg">
  <img alt="Webdoo" src="addons/web/static/img/webdoo_logo.svg" width="140">
</picture>
<p>Made by <a href="https://issensoftware.com">Issen Software Group</a> · <a href="mailto:contactus@issensoftware.com">contactus@issensoftware.com</a></p>
</div>
