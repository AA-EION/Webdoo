# Deploying Webdoo

One deploy runs **one site** (one instance), isolated from anything else on
the server. Each instance has its own PostgreSQL by default; a dedicated
external PostgreSQL can be chosen at deploy time. The server's own PostgreSQL
is never used: the orchestrator refuses local sockets, loopback addresses,
the server's own addresses and the Docker host gateway as "external" servers.

Both deploy modes behave the same way: Webdoo never changes its own code.
The **Webdoo Orchestrator** of the instance installs and updates modules,
moves to new series with OpenUpgrade, backs up before every change and rolls
back automatically when the smoke test fails. Both modes tune Webdoo (workers,
memory limits, connections) and PostgreSQL to the CPU and RAM available on
every start, including container and systemd limits.

## Docker

The images are public on GitHub Container Registry, for `linux/amd64` and
`linux/arm64`; anyone can pull them without an account:

| Image | Contents |
| --- | --- |
| `ghcr.io/aa-eion/webdoo:20.0.N` | Webdoo, one image per release (never moves) |
| `ghcr.io/aa-eion/webdoo-orchestrator:latest` | Webdoo Orchestrator (always its latest release) |
| `ghcr.io/aa-eion/webdoo-upgrade:20.0` | Webdoo with OpenUpgrade, used by the orchestrator to migrate to this series |

`webdoo:20.0` follows the series branch and is only for development; there is
no `webdoo:latest`. Every image carries a signed build provenance and an SBOM:
`gh attestation verify oci://ghcr.io/aa-eion/webdoo:20.0.1 --owner aa-eion`.

Versions: Webdoo always runs a fixed release (`20.0.N`), because moving to a
new one means checking versions and running migrations. The orchestrator
always runs `latest`, updates itself once a day, and is the one that moves
Webdoo: within the series from Settings > Webdoo > Deployment (Update Webdoo),
to a new series with Upgrade Webdoo, always after a backup and with an
automatic rollback. Branches, tags and the update flow are in
[releases.md](releases.md).

### One-line installer

```
curl -fsSL https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.sh | sh     # Linux, macOS
irm https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.ps1 | iex          # Windows
```

`install.sh` and `install.ps1` check that Docker is installed and running
(they start Docker Desktop, and offer to install Docker when it is missing),
download the single-file compose of the release into `~/webdoo/<instance>`,
write its `.env` and start the site. Docker is required on macOS and Windows.
On Linux without Docker, `install.sh` can install Docker (get.docker.com) or
install Webdoo natively (`--native`, which runs `deploy/install.sh`; packages
are installed with apt on Debian and Ubuntu 24.04+). Inside a container
without access to Docker it stops and explains how to mount the socket.
Options: `--instance`, `--port`, `--version`, `--dir`, `--local`, `--yes`
(`-Instance`, `-Port`, `-Version`, `-Dir`, `-Public`, `-Yes` on Windows).

### Single-file compose (Docker Compose and Portainer)

`deploy/webdoo-compose.yaml` (attached to every release as
`webdoo-compose.yaml`, pinned to that release) needs no other file: a one-shot
`secrets` service creates the secrets in the `webdoo_<instance>_secrets`
volume on the first start, the orchestrator writes its configuration from the
variables, and PostgreSQL tunes itself inline. In Portainer, use Stacks > Add
stack with the web editor or with this repository and the compose path
`deploy/webdoo-compose.yaml`. Variables: `WEBDOO_INSTANCE` (letters and digits),
`WEBDOO_VERSION`, `WEBDOO_PORT`, `WEBDOO_BIND` (`0.0.0.0` by default; use
`127.0.0.1` behind a reverse proxy), `WEBDOO_MEMORY`, `WEBDOO_CPUS`,
`POSTGRES_MEMORY`. The first start gives the user `admin` a generated password
(also the master password of the server); there is no default one:
`docker run --rm -v webdoo_<instance>_secrets:/s:ro alpine cat /s/admin_password`.

Webdoo needs Docker 25 or newer (API 1.44): older versions cannot create a
container on several networks, which updates do.

### Deploy kit

With the deploy kit of the last release, every setting stays in plain files:

```
curl -fsSL https://github.com/AA-EION/Webdoo/releases/latest/download/webdoo-docker.tar.gz | tar xz
cd webdoo-docker
cp .env.example .env               # instance name, images, resources
./secrets.sh                       # database, master and orchestrator secrets
$EDITOR orchestrator.toml          # instance name, images per series
docker compose up -d
```

Services: `web` (Webdoo), `db` (PostgreSQL of the instance, internal network
only, from `compose.db.yaml`), `orchestrator` and `socket-proxy`.

Security:

- Every service runs with a read-only root filesystem, no Linux capabilities
  and `no-new-privileges` (PostgreSQL keeps the minimum it needs).
- The orchestrator never sees the Docker socket. It talks to a socket proxy
  that only allows container operations and image pulls (no exec, volumes,
  networks or build). On top of that it only pulls Webdoo's own images and only
  touches containers labelled `webdoo.instance=<instance>` and only mounts volumes named
  `webdoo_<instance>_*`; jobs run as the unprivileged Webdoo user.
- Webdoo mounts its modules and Python dependencies read-only; it only writes
  its data and an *outbox* folder, from which the orchestrator reads packages
  and backups after checking their sha256 and contents.
- Requests from Webdoo to the orchestrator are signed (HMAC-SHA256 with a
  timestamp and a one-time nonce).
- Residual risk: the socket proxy cannot filter by label, so a compromised
  orchestrator could act on other containers of the same Docker host. Run
  Webdoo on a dedicated host, or with rootless Docker, if that matters.

External PostgreSQL: set `COMPOSE_FILE=compose.yaml`, `DB_HOST`, `DB_PORT`,
`WEBDOO_EXTERNAL_DB=1` in `.env` and `[postgres] mode = "external"` in
`orchestrator.toml`.

The kit is the `deploy/docker` folder of the repository, with the images of
that release in `.env.example`. From a clone, use `deploy/docker` the same way.

The images are built and published by `.github/workflows/docker.yml`: every
pull request builds them and deploys the whole stack with `docker compose` as a
smoke test; the series branch and `v*` tags publish them. To build them yourself:

```
docker build -t webdoo:20.0 .
docker build -f orchestrator/Dockerfile -t webdoo-orchestrator:20.0 .
docker build -t webdoo-upgrade:21.0 --build-arg OPENUPGRADE_BRANCH=21.0 .   # on the 21.0 code
```

### Languages

The image carries every translation of every module, compressed with xz (about
66 MB instead of 500 MB). When a language is activated, the files it needs are
decompressed once into `<data_dir>/i18n` (the `webdoo-data` volume). Nothing is
downloaded, so activating a language works offline.

## Direct install (systemd)

```
sudo deploy/install.sh --instance acme --port 8069
```

It creates the user `webdoo-acme`, the code in `/opt/webdoo/acme`, the data in
`/var/lib/webdoo/acme`, the configuration and secrets in `/etc/webdoo/acme`,
and three services:

- `webdoo-db@acme`: a PostgreSQL cluster for the instance, listening only on
  a Unix socket.
- `webdoo@acme`: Webdoo, sandboxed (read-only system, read-only code and
  modules).
- `webdoo-orchestrator@acme`: the orchestrator, listening on 127.0.0.1.

Use `--external-db HOST:PORT:USER:DBNAME` for a dedicated PostgreSQL. New
versions are installed side by side in `/opt/webdoo/<instance>/releases/<version>`
(`--version 20.0.N`; the orchestrator downloads newer ones from the release's
source tarball and builds their venv) and OpenUpgrade in `upgrade/<series>`;
the orchestrator switches the `current` link.

## Visitors' country

Webdoo can tell the country of a visitor from their address, with
[Odoo's GeoIP](https://www.odoo.com/documentation/master/administration/on_premise/geo_ip.html):
price lists per country, blocks shown per country, the country in the visitor
list and the phone prefix of forms use it. It needs a database file, which
Webdoo does not include. Without one, nothing changes: no country is known.

Webdoo reads `/usr/share/GeoIP/GeoLite2-City.mmdb`. It must be a *city*
database: with a country one alone, Odoo finds no country, because it looks for
the city first and keeps that empty answer. Two are free:

| Database | Account | Updates |
| --- | --- | --- |
| [MaxMind GeoLite2 City](https://dev.maxmind.com/geoip/geolite2-free-geolocation-data) | free account | automatic, with MaxMind's own tool |
| [DB-IP City Lite](https://db-ip.com/db/download/ip-to-city-lite) (MMDB) | none | monthly, by hand |

Both have a license that asks to credit them on the site; read it before using
the file.

**Docker.** The file goes in the volume `webdoo_<instance>_geoip`, which the
orchestrator keeps when it updates the site. A site deployed before this volume
existed needs it added to its compose file, as in the current one, and
`docker compose up -d`. Do not mount a folder of the server instead: the
orchestrator refuses those and stops updating the site. To copy a file that you
downloaded and decompressed:

```
docker run --rm -i -v webdoo_<instance>_geoip:/geo alpine \
    sh -c 'cat > /geo/new && chmod 644 /geo/new && mv /geo/new /geo/GeoLite2-City.mmdb' \
    < downloaded-file.mmdb
docker restart webdoo-<instance>-web
```

Or let [MaxMind's updater](https://github.com/maxmind/geoipupdate/blob/main/doc/docker.md)
keep it up to date, with the account number and license key of your account in
`geoip.env` (`GEOIPUPDATE_ACCOUNT_ID=...` and `GEOIPUPDATE_LICENSE_KEY=...`):

```
docker run -d --name webdoo-<instance>-geoip --restart unless-stopped \
    --env-file geoip.env -e GEOIPUPDATE_EDITION_IDS=GeoLite2-City -e GEOIPUPDATE_FREQUENCY=72 \
    -v webdoo_<instance>_geoip:/usr/share/GeoIP ghcr.io/maxmind/geoipupdate
```

**Direct install.** Put the file in `/usr/share/GeoIP/`, readable by everyone,
and restart `webdoo@<instance>`. For another place, such as the folder where
the `geoipupdate` package of your system writes it, set `geoip_city_db` in
`/etc/webdoo/<instance>/odoo.conf`.

Webdoo opens the file once per process, so restart it to use a new one at once.
To check the file with Docker:

```
docker exec webdoo-<instance>-web python3 -c "import geoip2.database as d; \
print(d.Reader('/usr/share/GeoIP/GeoLite2-City.mmdb').city('8.8.8.8').country.iso_code)"
```

Local addresses have no country. Behind a reverse proxy, the proxy must send
`X-Forwarded-For` and `X-Forwarded-Host`; otherwise Webdoo sees the address of
the proxy instead of the visitor's. A country found this way is a good guess,
not a proof: a VPN changes it.

## Orchestrator API

`python -m webdoo_orchestrator` (`serve`, `status`, `backup`, `import`, `rollback`,
`plan`, `apply`, `check`, `update`, `upgrade`, `autotune`). The HTTP API is a
closed set of signed actions: `status`, `jobs/<id>`, `plan`, `apply`, `check`,
`update`, `upgrade`, `backup`, `rollback`, `import` and `autotune`. In Webdoo, administrators use Settings >
Webdoo > Deployment and Deployment jobs.

## Backups

Format `webdoo-backup` v1: `db.dump` (pg_dump custom format),
`filestore.tar.gz` and `manifest.json` (instance, series, installed modules
and versions, sha256 of each file). Only Webdoo backups are accepted.

The orchestrator backs up the site every `backup_every_hours` (24 by default,
0 turns it off), before every update or upgrade, and when an administrator asks
(Webdoo > Backups > Back up now). It keeps the last `keep_backups` (10). Each
backup in Webdoo > Backups has a Restore button: the orchestrator backs up the
current state, stops the site, restores the database, files and module
generation of that backup, and starts the site again. If the backup is from
another release of the series, the database is updated to the one that runs; if
anything fails, the site goes back to how it was.

If the server or the orchestrator stops in the middle of a change, the
orchestrator restores the backup taken before that change when it starts again.
After a successful update it removes the images of releases older than the
previous one.

## Moving to a new series

Settings > Webdoo > Upgrade Webdoo lists the modules that do not come with
Webdoo. Each one needs a package for the new series: Webdoo downloads it from
the module's source (prepared in advance by the daily check) or asks for its
zip. The list also shows whether each module declares its database changes
(`upgrade/records/`, see [modules.md](modules.md)). When everything is ready,
the orchestrator backs up, runs OpenUpgrade one series at a time with the
upgrade image (or release) of each series, switches the code and checks the
site; on any failure it puts the previous code and the backup back.

The server must already have the new series: the images in
`[docker.images]` and `[docker.upgrade_images]` of `orchestrator.toml`, or
`releases/<series>` and `upgrade/<series>` for the direct install.

## Restoring and moving sites

Settings > Webdoo > Restore a backup takes a Webdoo backup (`.tar` with
`manifest.json`, `db.dump` and `filestore.tar.gz`) from this or another
instance. Backups from older series are migrated on the way in. Odoo backups
are refused.

A backup made by another installation (or made before Webdoo recorded which
one, orchestrator 1.1.0) asks what the restored site will be. A backup of the
same installation is restored as it is, without asking.

- **The real site** (`move`): everything stays as in the backup. Turn the
  original off first, or both would send emails and take payments.
- **A test copy** (`copy`): the orchestrator stops the scheduled actions as
  soon as the database is restored and runs `odoo-bin neutralize` before the
  site starts. Payment providers, outgoing emails, scheduled actions, the AI
  provider, the form webhook, IndexNow and the agents connected over MCP are
  switched off, their keys are deleted from the copy, it gets its own database
  identity and search engines are told not to index it. If any of this
  fails, the previous site comes back. A copy can only be made when the modules
  of the backup are available here (checked for backups of the
  same series), because each module switches off its own connections.

The answer is kept with the imported backup, so restoring it again from the
list of backups does the same. To turn a copy into the real site, restore the
original backup again and choose the real site.

From the command line, with the file in the outbox as `<sha256>.tar`:

```
python -m webdoo_orchestrator import <sha256> --mode copy     # or move; prints the backup id
python -m webdoo_orchestrator rollback <backup id>
```

Modules can read the answer in these system parameters, which exist only in a
site restored from another installation:

| Parameter | Value |
| --- | --- |
| `webdoo.import.mode` | `move` or `copy` |
| `webdoo.import.id` | Identifier of the imported backup |
| `webdoo.import.date` | When it was imported (UTC) |
| `webdoo.import.instance` | Name of the instance it came from |

A module that talks to an outside service must ship `data/neutralize.sql`
(see `module-guidelines.md`).
