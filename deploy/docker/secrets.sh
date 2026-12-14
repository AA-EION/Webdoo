#!/bin/sh
# Crea los secretos de la instancia (una sola vez).
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p secrets
for name in db_password admin_password orchestrator_secret; do
    [ -s "secrets/$name" ] || head -c 48 /dev/urandom | base64 | tr -d '/+=\n' > "secrets/$name"
done
echo "Secrets in $(pwd)/secrets"
