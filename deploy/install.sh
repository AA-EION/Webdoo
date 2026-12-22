#!/bin/sh
# Instalación directa de Webdoo (sin Docker), una instancia por ejecución.
#
#   sudo deploy/install.sh --instance acme [--version 20.0.N | --series 20.0] [--port 8069]
#                          [--external-db HOST:PORT:USER:DBNAME]
#
# Crea:
#   usuario      webdoo-<instancia> (sin shell)
#   código       /opt/webdoo/<instancia>/releases/<serie> (+ venv), current -> releases/<serie>
#   datos        /var/lib/webdoo/<instancia>/{data,outbox,modules,pydeps,pg}
#   config       /etc/webdoo/<instancia>/ (secretos 0640 root:webdoo-<instancia>)
#   servicios    webdoo-db@<i> (Postgres propio, solo socket), webdoo@<i>, webdoo-orchestrator@<i>
#
# Nunca usa el Postgres del servidor: el Postgres de la instancia es un clúster
# propio que solo escucha en un socket Unix; o uno externo dedicado.
# Requisitos: systemd, python3 (3.12 o 3.13) con venv, PostgreSQL 16 (binarios en
# /usr/lib/postgresql/16/bin, sin necesidad de que el servicio del sistema esté activo).
set -eu

INSTANCE=""
SERIES="20.0"
VERSION=""
PORT="8069"
EXTERNAL_DB=""
PG_BIN="/usr/lib/postgresql/16/bin"
SOURCE="$(cd "$(dirname "$0")/.." && pwd)"

while [ $# -gt 0 ]; do
    case "$1" in
        --instance) INSTANCE="$2"; shift 2 ;;
        --series) SERIES="$2"; shift 2 ;;
        --version) VERSION="$2"; shift 2 ;;
        --port) PORT="$2"; shift 2 ;;
        --external-db) EXTERNAL_DB="$2"; shift 2 ;;
        --pg-bin) PG_BIN="$2"; shift 2 ;;
        *) echo "unknown option $1" >&2; exit 2 ;;
    esac
done

die() { echo "error: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run as root"
echo "$INSTANCE" | grep -Eq '^[a-z][a-z0-9-]{1,30}[a-z0-9]$' || die "--instance: lowercase letters, digits and dashes"
if [ -n "$VERSION" ]; then
    # A release (20.0.N): the orchestrator pins it and updates it inside its series.
    echo "$VERSION" | grep -Eq '^[0-9]{2}\.[0-9]\.[0-9]+$' || die "--version like 20.0.3"
    SERIES="${VERSION%.*}"
fi
echo "$SERIES" | grep -Eq '^[0-9]{2}\.[0-9]$' || die "--series like 20.0"
command -v systemctl >/dev/null || die "systemd is required"
command -v wkhtmltopdf >/dev/null || echo "warning: wkhtmltopdf not found; PDF reports (invoices, tickets) will not work. Install 0.12.6.1-3 from https://github.com/wkhtmltopdf/packaging/releases" >&2
[ -x "$PG_BIN/initdb" ] || [ -n "$EXTERNAL_DB" ] || die "PostgreSQL 16 binaries not found in $PG_BIN (or use --external-db)"

USER_NAME="webdoo-$INSTANCE"
ROOT="/opt/webdoo/$INSTANCE"
RELEASE="$ROOT/releases/${VERSION:-$SERIES}"
DATA="/var/lib/webdoo/$INSTANCE"
ETC="/etc/webdoo/$INSTANCE"
STATE="/var/lib/webdoo-orchestrator/$INSTANCE"
ORCH_PORT=$((PORT + 1000))

echo "== user"
id "$USER_NAME" >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin "$USER_NAME"

echo "== code ($RELEASE)"
mkdir -p "$ROOT/releases"
if [ ! -d "$RELEASE" ]; then
    mkdir -p "$RELEASE"
    (cd "$SOURCE" && tar --exclude=.git --exclude=graphify-out --exclude='__pycache__' -cf - .) | tar -xf - -C "$RELEASE"
    [ -n "$VERSION" ] && echo "$VERSION" > "$RELEASE/WEBDOO_VERSION"
    python3 -m venv "$RELEASE/venv"
    "$RELEASE/venv/bin/pip" install --no-cache-dir --upgrade pip wheel
    "$RELEASE/venv/bin/pip" install --no-cache-dir -r "$RELEASE/requirements.txt"
fi
# Fotos de los temas de Webdoo (y, con WEBDOO_THEMES=all, los temas de Odoo):
# se descargan de github.com/odoo/design-themes; no hace nada si ya están.
"$RELEASE/venv/bin/python" "$RELEASE/odoo/tools/webdoo_themes.py" fetch "$RELEASE" \
    $([ "${WEBDOO_THEMES:-webdoo}" = "all" ] && echo --odoo-themes)
chown -R root:root "$ROOT"
chmod -R go-w "$ROOT"
[ -e "$ROOT/current" ] || ln -s "releases/${VERSION:-$SERIES}" "$ROOT/current"

echo "== data"
mkdir -p "$DATA/data" "$DATA/outbox" "$DATA/modules" "$DATA/pydeps" "$STATE" "$ETC"
chown "$USER_NAME:$USER_NAME" "$DATA" "$DATA/data" "$DATA/outbox"
chown root:"$USER_NAME" "$DATA/modules" "$DATA/pydeps"
chmod 0755 "$DATA/modules" "$DATA/pydeps"
chmod 0700 "$STATE"

echo "== secrets"
umask 027
for name in db_password admin_password orchestrator_secret; do
    [ -s "$ETC/$name" ] || head -c 48 /dev/urandom | base64 | tr -d '/+=\n' > "$ETC/$name"
done
chown root:"$USER_NAME" "$ETC" "$ETC"/*
chmod 0750 "$ETC"
chmod 0640 "$ETC"/*

if [ -n "$EXTERNAL_DB" ]; then
    DB_HOST=$(echo "$EXTERNAL_DB" | cut -d: -f1); DB_PORT=$(echo "$EXTERNAL_DB" | cut -d: -f2)
    DB_USER=$(echo "$EXTERNAL_DB" | cut -d: -f3); DB_NAME=$(echo "$EXTERNAL_DB" | cut -d: -f4)
    PG_MODE=external
    echo "== external PostgreSQL $DB_HOST:$DB_PORT (password in $ETC/db_password)"
else
    DB_HOST="/run/webdoo-$INSTANCE"; DB_PORT=5432; DB_USER=webdoo; DB_NAME=webdoo; PG_MODE=bundled
    if [ ! -s "$DATA/pg/PG_VERSION" ]; then
        echo "== own PostgreSQL cluster ($DATA/pg, socket only)"
        install -d -o "$USER_NAME" -g "$USER_NAME" -m 0700 "$DATA/pg"
        install -o "$USER_NAME" -m 0600 "$ETC/db_password" "$DATA/pg.pwfile"
        runuser -u "$USER_NAME" -- "$PG_BIN/initdb" -D "$DATA/pg" --username=webdoo --pwfile="$DATA/pg.pwfile" \
            --auth-local=scram-sha-256 --auth-host=reject --encoding=UTF8 --locale=C.UTF-8
        rm -f "$DATA/pg.pwfile"
        printf "\nunix_socket_directories = '/run/webdoo-%s'\ninclude_if_exists = 'webdoo-autotune.conf'\n" \
            "$INSTANCE" >> "$DATA/pg/postgresql.conf"
    fi
fi

echo "== configuration"
cat > "$ETC/odoo.conf" <<CONF
[options]
db_host = $DB_HOST
db_port = $DB_PORT
db_user = $DB_USER
db_password = $(cat "$ETC/db_password")
db_name = $DB_NAME
dbfilter = ^$DB_NAME\$
list_db = False
admin_passwd = $(cat "$ETC/admin_password")
data_dir = $DATA/data
addons_path = $ROOT/current/addons,$ROOT/current/odoo/addons,$DATA/modules/current
http_interface = 127.0.0.1
http_port = $PORT
proxy_mode = True
without_demo = all
CONF
cat > "$ETC/webdoo.env" <<CONF
WEBDOO_ORCHESTRATOR_URL=http://127.0.0.1:$ORCH_PORT
WEBDOO_ORCHESTRATOR_TOKEN=$(cat "$ETC/orchestrator_secret")
CONF
cat > "$ETC/orchestrator.toml" <<CONF
instance = "$INSTANCE"
mode = "systemd"
series = "$SERIES"
version = "$VERSION"
listen = "127.0.0.1:$ORCH_PORT"
secret_file = "$ETC/orchestrator_secret"
state_dir = "$STATE"
modules_dir = "$DATA/modules"
pydeps_dir = "$DATA/pydeps"
outbox_dir = "$DATA/outbox"
filestore_dir = "$DATA/data/filestore"
backups_dir = "$STATE/backups"
health_url = "http://127.0.0.1:$PORT/web/health"

[postgres]
mode = "$PG_MODE"
host = "$DB_HOST"
port = $DB_PORT
user = "$DB_USER"
database = "$DB_NAME"
password_file = "$ETC/db_password"

[systemd]
unit = "webdoo@$INSTANCE.service"
user = "$USER_NAME"
root = "$ROOT"
odoo_config = "/run/webdoo-$INSTANCE-web/odoo.conf"
CONF
chown root:"$USER_NAME" "$ETC"/*
chmod 0640 "$ETC"/*

echo "== services"
install -m 0644 "$SOURCE/deploy/systemd/webdoo@.service" "$SOURCE/deploy/systemd/webdoo-orchestrator@.service" /etc/systemd/system/
if [ "$PG_MODE" = bundled ]; then
    install -m 0644 "$SOURCE/deploy/systemd/webdoo-db@.service" /etc/systemd/system/
else
    mkdir -p "/etc/systemd/system/webdoo@$INSTANCE.service.d"
    printf '[Unit]\nRequires=\nAfter=network-online.target\n' > "/etc/systemd/system/webdoo@$INSTANCE.service.d/external-db.conf"
fi
systemctl daemon-reload
[ "$PG_MODE" = bundled ] && systemctl enable --now "webdoo-db@$INSTANCE.service"
systemctl enable --now "webdoo-orchestrator@$INSTANCE.service"

echo "== database"
i=0; until [ -L "$DATA/modules/current" ] && [ -L "$DATA/pydeps/current" ]; do
    i=$((i + 1)); [ $i -gt 30 ] && die "the orchestrator did not start (journalctl -u webdoo-orchestrator@$INSTANCE)"; sleep 1
done
if [ "$PG_MODE" = bundled ]; then
    i=0; until [ -S "/run/webdoo-$INSTANCE/.s.PGSQL.5432" ]; do
        i=$((i + 1)); [ $i -gt 30 ] && die "PostgreSQL did not start"; sleep 1
    done
    PGPASSWORD="$(cat "$ETC/db_password")" runuser -u "$USER_NAME" --preserve-environment -- \
        "$PG_BIN/psql" -h "/run/webdoo-$INSTANCE" -U webdoo -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = 'webdoo'" \
        | grep -q 1 || PGPASSWORD="$(cat "$ETC/db_password")" runuser -u "$USER_NAME" --preserve-environment -- \
        "$PG_BIN/createdb" -h "/run/webdoo-$INSTANCE" -U webdoo webdoo
fi
RUN_CONF="/run/webdoo-$INSTANCE-web/odoo.conf"
install -d -o "$USER_NAME" -g "$USER_NAME" -m 0750 "/run/webdoo-$INSTANCE-web"
PYTHONPATH="$ROOT/current/orchestrator" "$ROOT/current/venv/bin/python" -m webdoo_orchestrator autotune \
    --base "$ETC/odoo.conf" --odoo-conf "$RUN_CONF" ${EXTERNAL_DB:+--external-postgres} >/dev/null
chown "$USER_NAME" "$RUN_CONF"
runuser -u "$USER_NAME" -- env WEBDOO_INSTANCE="$INSTANCE" WEBDOO_RUNTIME=local \
    "$ROOT/current/venv/bin/python" "$ROOT/current/deploy/docker/init_db.py" "$RUN_CONF"

systemctl enable --now "webdoo@$INSTANCE.service"
echo
echo "Webdoo $INSTANCE runs on http://127.0.0.1:$PORT (put a TLS reverse proxy in front)."
echo "Sign in as admin with the password in $ETC/admin_password (also the master password)"
