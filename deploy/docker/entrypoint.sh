#!/bin/sh
# Webdoo en Docker. Arma la configuración (ajustada a CPU/RAM en cada arranque),
# inicializa la base la primera vez y arranca Webdoo. Los argumentos extra van
# a odoo-bin (el orquestador los usa para sus trabajos de actualización).
set -eu

secret() { [ -f "/run/secrets/$1" ] && cat "/run/secrets/$1" || printf '%s' "${2:-}"; }

DB_NAME="${DB_NAME:-webdoo}"
BASE=/tmp/webdoo.base.conf
CONF=/tmp/webdoo.conf
ADDONS=/opt/webdoo/addons,/opt/webdoo/odoo/addons,/var/lib/webdoo/modules/current
if [ "${WEBDOO_OPENUPGRADE:-0}" = "1" ]; then
    ADDONS="/opt/openupgrade,$ADDONS"
fi

umask 077
cat > "$BASE" <<CONF
[options]
db_host = ${DB_HOST:-db}
db_port = ${DB_PORT:-5432}
db_user = ${DB_USER:-webdoo}
db_password = $(secret db_password "${DB_PASSWORD:-}")
db_name = ${DB_NAME}
dbfilter = ^${DB_NAME}\$
list_db = False
admin_passwd = $(secret admin_password "")
proxy_mode = True
data_dir = /var/lib/webdoo/data
addons_path = ${ADDONS}
without_demo = all
http_interface = 0.0.0.0
CONF
python3 -m webdoo_orchestrator autotune --base "$BASE" --odoo-conf "$CONF" \
    --reserve-mb "${WEBDOO_RESERVE_MB:-256}" ${WEBDOO_EXTERNAL_DB:+--external-postgres} > /dev/null
rm -f "$BASE"

export WEBDOO_RUNTIME=docker
export WEBDOO_ORCHESTRATOR_TOKEN="$(secret orchestrator_secret "${WEBDOO_ORCHESTRATOR_TOKEN:-}")"
export PYTHONPATH="/var/lib/webdoo/pydeps/current:${PYTHONPATH:-}"

if [ -z "${WEBDOO_JOB:-}" ]; then
    # The orchestrator pins the version this site runs. A container of another
    # version (for example after "docker compose up" with an old WEBDOO_VERSION
    # in .env) must not open a database migrated by a newer one: it waits until
    # the orchestrator recreates it with the pinned image.
    PIN=/var/lib/webdoo/modules/webdoo-version
    if [ -f "$PIN" ] && [ -f /opt/webdoo/WEBDOO_VERSION ]; then
        pinned="$(cat "$PIN")"; mine="$(cat /opt/webdoo/WEBDOO_VERSION)"
        if [ "$pinned" != "$mine" ]; then
            echo "This container has Webdoo $mine, but the site runs Webdoo $pinned." >&2
            echo "Versions change only through the orchestrator; it will put the web container back on $pinned." >&2
            sleep 30
            exit 1
        fi
    fi
    python3 /opt/webdoo/deploy/docker/init_db.py "$CONF"
fi
if [ "${WEBDOO_OPENUPGRADE:-0}" = "1" ]; then
    exec python3 /opt/webdoo/odoo-bin -c "$CONF" \
        --upgrade-path=/opt/openupgrade/openupgrade_scripts/scripts --load=base,web,openupgrade_framework "$@"
fi
if [ "${1:-}" = "neutralize" ]; then      # a command of odoo-bin goes before its options
    shift
    exec python3 /opt/webdoo/odoo-bin neutralize -c "$CONF" "$@"
fi
exec python3 /opt/webdoo/odoo-bin -c "$CONF" "$@"
