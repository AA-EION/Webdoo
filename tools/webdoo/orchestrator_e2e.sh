#!/bin/sh
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
#
# Real test of the orchestrator on a running deployment:
# a minor update, a failed update that must roll back, and going back to a backup.
#
#   tools/webdoo/orchestrator_e2e.sh INSTANCE PORT FROM TO BROKEN [systemd]
#
# FROM is the release that runs now; TO and BROKEN are local images
# ghcr.io/aa-eion/webdoo:<release> (BROKEN is one that cannot start). With
# "systemd" (direct install, run as root) they are folders of
# /opt/webdoo/INSTANCE/releases.
# It writes in the deployment: only for throwaway sites.
set -eu
INSTANCE="$1" PORT="$2" FROM="$3" TO="$4" BROKEN="$5"
ORCH="webdoo-$INSTANCE-orchestrator" WEB="webdoo-$INSTANCE-web"

if [ "${6:-docker}" = systemd ]; then
    logs() { journalctl --no-pager -n 60 -u "webdoo-orchestrator@$INSTANCE" -u "webdoo@$INSTANCE"; }
    image() { echo "webdoo:$(basename "$(readlink "/opt/webdoo/$INSTANCE/current")")"; }
    python() {
        WEBDOO_ORCHESTRATOR_CONFIG="/etc/webdoo/$INSTANCE/orchestrator.toml" \
            PYTHONPATH="/opt/webdoo/$INSTANCE/current/orchestrator" "/opt/webdoo/$INSTANCE/current/venv/bin/python" "$@"
    }
    admin_password() { cat "/etc/webdoo/$INSTANCE/admin_password"; }
else
    logs() { docker logs --tail 60 "$ORCH"; }
    image() { docker inspect -f '{{.Config.Image}}' "$WEB"; }
    python() { docker exec -i "$ORCH" python3 "$@"; }
    admin_password() { docker exec "$WEB" cat /run/secrets/admin_password; }
fi
fail() { echo "FAILED: $*" >&2; logs >&2; exit 1; }
orch() { python -m webdoo_orchestrator "$@"; }
healthy() { curl -fsS -o /dev/null "http://127.0.0.1:$PORT/web/health" && curl -fsS -o /dev/null "http://127.0.0.1:$PORT/web/login"; }

# A release known to the orchestrator, with one module that changed since the installed one.
known() {
    python - "$1" <<'PY'
import json, os, sys, time
from webdoo_orchestrator import config
from webdoo_orchestrator.storage import Postgres
cfg = config.load()
modules = Postgres(cfg).installed_modules()
modules['web_tour'] = 'changed'
release = {'format': 'webdoo-release', 'version': sys.argv[1], 'series': cfg.series, 'modules': modules}
with open(os.path.join(cfg.state_dir, 'updates.json'), 'w') as f:
    json.dump({'checked': int(time.time()), 'latest': sys.argv[1], 'releases': [release], 'major': {}}, f)
PY
}

echo "== the generated password works and admin/admin does not"
login() {
    jar="$(mktemp)"
    token="$(curl -fsS -c "$jar" "http://127.0.0.1:$PORT/web/login" | sed -n 's/.*name="csrf_token" value="\([^"]*\)".*/\1/p' | head -1)"
    curl -sS -b "$jar" -o /dev/null -w '%{http_code}' --data-urlencode "csrf_token=$token" \
        --data-urlencode login=admin --data-urlencode "password=$1" "http://127.0.0.1:$PORT/web/login"
    rm -f "$jar"
}
password="$(admin_password)"
[ "$(login admin)" = 200 ] || fail "admin/admin can sign in"
[ "$(login "$password")" = 303 ] || fail "the generated password cannot sign in"

echo "== update $FROM -> $TO"
known "$TO"
orch update "$TO" > /dev/null || fail "update to $TO"
image | grep -q ":$TO" || fail "the site runs $(image)"
healthy || fail "the site is down after the update"

echo "== a release that does not start is rolled back"
known "$BROKEN"
if orch update "$BROKEN" > /dev/null; then fail "a broken release was accepted"; fi
image | grep -q ":$TO" || fail "after the rollback the site runs $(image)"
healthy || fail "the site is down after the rollback"

echo "== restore the backup taken before the first update"
backup="$(orch status | python3 -c "import json, sys; print(next(b['id'] for b in json.load(sys.stdin)['backups'] if b['label'] == 'before-$TO'))")"
orch rollback "$backup" > /dev/null || fail "restore of $backup"
healthy || fail "the site is down after restoring"
echo "orchestrator: update, automatic rollback and restore work"
