# Webdoo

Webdoo is a lightweight, self-hostable website builder for developers. It is
a reduced fork of [Odoo Community Edition](https://github.com/odoo/odoo) that
keeps only the website engine and what it needs, so it can be dropped into web
projects and extended with modules.

Webdoo is developed by Issen Software Group.

## License

Webdoo is free software, published under the GNU Lesser General Public License
v3 (LGPL-3.0). See [LICENSE](LICENSE) and [COPYRIGHT](COPYRIGHT).

Webdoo is based on Odoo Community Edition, copyright (c) 2004-2015 Odoo S.A.,
also published under the LGPL-3.0. The original copyright notices are kept in
the files that come from Odoo.

## Modifications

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
  payment provider (`payment_wompi`).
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

The full list of changes is in the version control history of this repository.

## Quick start with Docker

Public images for amd64 and arm64 are on GitHub Container Registry
(`ghcr.io/aa-eion/webdoo`, `ghcr.io/aa-eion/webdoo-orchestrator`):

```
curl -fsSL https://github.com/AA-EION/Webdoo/releases/latest/download/webdoo-docker.tar.gz | tar xz
cd webdoo-docker && cp .env.example .env && ./secrets.sh && docker compose up -d
```

See [Deploying Webdoo](doc/webdoo/deploy.md) before going to production.

## Documentation

- [Deploying Webdoo](doc/webdoo/deploy.md): Docker, direct install, orchestrator, backups and upgrades.
- [Webdoo modules](doc/webdoo/modules.md): release contract, sources, database changes across versions.
- [MCP server](doc/webdoo/mcp.md): connecting agents, permissions, declaring tools.
- [Themes](doc/webdoo/themes.md): the themes that ship with Webdoo and how they are built.
- [Reduction tools](tools/webdoo/README.md): pruning, upstream sync and the list of patches to Odoo files.

## Trademarks

"Odoo" and the Odoo logo are trademarks of Odoo S.A. Webdoo is not affiliated
with, sponsored by or endorsed by Odoo S.A. Technical identifiers inherited
from Odoo (such as the `odoo` Python package) are kept so that Webdoo can
follow new Odoo versions; they do not indicate any affiliation.
