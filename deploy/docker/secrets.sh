#!/bin/sh
# Crea los secretos de la instancia (una sola vez).
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p secrets
for name in db_password admin_password orchestrator_secret; do
    [ -s "secrets/$name" ] || head -c 48 /dev/urandom | base64 | tr -d '/+=\n' > "secrets/$name"
done
# Docker Compose monta cada secreto con el dueño y los permisos del archivo, y los
# servicios corren como uid 1000 (no root): los archivos deben ser legibles. Quien
# protege los secretos en el servidor es la carpeta, que solo abre su dueño.
chmod 0700 secrets
chmod 0444 secrets/*
echo "Secrets in $(pwd)/secrets. Sign in as admin with the password in secrets/admin_password"
