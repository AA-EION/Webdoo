#!/bin/sh
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
#
# Real test of the orchestrator replacing itself on a running Docker deployment:
# a new image that cannot start leaves the current one working, and a good one
# takes over and removes the old container.
#
#   tools/webdoo/orchestrator_self_update_e2e.sh INSTANCE REPO
#
# REPO is a throwaway repository this machine can push to, such as
# localhost:5000/webdoo-orchestrator. Only for throwaway sites.
set -eu
INSTANCE="$1" REPO="$2"
ORCH="webdoo-$INSTANCE-orchestrator"

fail() { echo "FAILED: $*" >&2; docker ps -a >&2; docker logs --tail 60 "$ORCH" >&2; exit 1; }
id() { docker inspect -f '{{.Id}}' "$ORCH"; }
health() { docker inspect -f '{{.State.Health.Status}}' "$ORCH"; }
base="$(docker inspect -f '{{.Image}}' "$ORCH")"
docker tag "$base" webdoo-orchestrator:self-update-base

publish() {
    printf 'FROM webdoo-orchestrator:self-update-base\n%s\n' "$1" | docker build -q -t "$REPO:latest" - > /dev/null
    docker push -q "$REPO:latest" > /dev/null
}
self_update() {
    docker exec -i "$ORCH" python3 - "$REPO" <<'PY'
import dataclasses, sys
from webdoo_orchestrator import config
from webdoo_orchestrator.drivers import make_driver
cfg = config.load()
cfg = dataclasses.replace(cfg, docker=dataclasses.replace(cfg.docker, orchestrator_repo=sys.argv[1]))
make_driver(cfg).self_update()
PY
}

before="$(id)"
echo "== a new orchestrator that cannot start changes nothing"
publish 'USER root
RUN rm "$(python3 -c "import webdoo_orchestrator as w; print(w.__path__[0])")/api.py"
USER webdoo'
if self_update; then fail "a broken orchestrator was accepted"; fi
[ "$(id)" = "$before" ] && [ "$(health)" = healthy ] || fail "the current orchestrator did not stay"

echo "== a good one takes over"
publish 'LABEL webdoo.self-update=1'
self_update || true    # the call ends with the container it runs in
[ "$(id)" != "$before" ] || fail "the orchestrator was not replaced"
i=0
until [ "$(health)" = healthy ] && ! docker inspect "$before" > /dev/null 2>&1; do
    i=$((i + 1)); [ $i -gt 60 ] && fail "the old orchestrator is still there or the new one is not healthy"
    sleep 2
done
docker exec "$ORCH" python3 -m webdoo_orchestrator status > /dev/null || fail "the new orchestrator does not answer"
echo "orchestrator: replaces itself, and keeps running when the new image is broken"
