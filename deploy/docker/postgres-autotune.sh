#!/bin/sh
# Postgres propio de la instancia: ajusta la memoria al límite del contenedor
# en cada arranque y delega en el entrypoint oficial de la imagen.
set -eu
limit=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo max)
if [ "$limit" = "max" ]; then
    limit=$(awk '/MemTotal/ {print $2 * 1024}' /proc/meminfo)
fi
mb=$((limit / 1024 / 1024))
shared=$((mb / 4)); [ "$shared" -lt 32 ] && shared=32
cache=$((mb * 3 / 4)); [ "$cache" -lt 64 ] && cache=64
maint=$((mb / 16)); [ "$maint" -lt 32 ] && maint=32
work=$((mb / 300)); [ "$work" -lt 4 ] && work=4
exec docker-entrypoint.sh postgres \
    -c shared_buffers="${shared}MB" -c effective_cache_size="${cache}MB" \
    -c maintenance_work_mem="${maint}MB" -c work_mem="${work}MB" \
    -c max_connections="${PG_MAX_CONNECTIONS:-100}" -c max_locks_per_transaction=256 -c listen_addresses='*' "$@"
