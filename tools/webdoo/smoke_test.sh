#!/usr/bin/env bash
# Prueba de humo: instala en una base nueva todos los módulos que Webdoo conserva
# (sin localizaciones ni módulos de prueba) y falla si el registro tiene ERROR o CRITICAL.
#
#   tools/webdoo/smoke_test.sh [opciones de conexión de odoo-bin, p. ej. --db_host localhost]
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
PYTHON="${PYTHON:-python3}"
DB="webdoo_smoke_$(date +%s)"
MODULES="$(python3 tools/webdoo/prune.py --check --list 2>/dev/null | grep -vE '^(l10n_|test_|base$)' | paste -sd, -)"
LOG="$(mktemp)"

"$PYTHON" odoo-bin -d "$DB" --addons-path addons -i "$MODULES" \
    --without-demo=all --stop-after-init --log-level=warn "$@" >"$LOG" 2>&1 || true

if grep -qE ' (ERROR|CRITICAL) |^Traceback' "$LOG"; then
    grep -nE ' (ERROR|CRITICAL) |^Traceback' "$LOG" | head -20
    echo "Prueba de humo fallida; registro completo en $LOG (base $DB)" >&2
    exit 1
fi
echo "Prueba de humo correcta: $(tr ',' '\n' <<<"$MODULES" | wc -l) módulos instalados en $DB"
