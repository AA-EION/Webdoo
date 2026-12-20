#!/usr/bin/env bash
# Trae una rama de Odoo (por ejemplo 20.0 con sus correcciones, o 21.0) a Webdoo.
#
#   tools/webdoo/sync_upstream.sh 20.0
#
# 1. Fusiona odoo/odoo:<rama> sin hacer commit.
# 2. Resuelve solos los conflictos de módulos podados (Odoo los cambió, Webdoo los borró).
# 3. Vuelve a podar: los módulos nuevos de Odoo que no estén en keep.txt se borran.
# 4. Toma de Odoo las traducciones en conflicto y vuelve a correr rebrand.py,
#    strip_calls.py y monochrome.py.
# 5. Deja para revisión humana solo los conflictos reales, en los archivos de PATCHES.md.
#
# Nunca empuja a Odoo: el remoto `odoo` queda con la URL de push desactivada.
set -euo pipefail

BRANCH="${1:?Uso: sync_upstream.sh <rama de odoo/odoo, p. ej. 20.0>}"
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

if ! git diff --quiet || ! git diff --cached --quiet; then
    echo "Hay cambios sin commit; guárdalos antes de sincronizar." >&2
    exit 1
fi

if ! git remote get-url odoo >/dev/null 2>&1; then
    git remote add odoo https://github.com/odoo/odoo.git
fi
git remote set-url --push odoo DISABLED-webdoo-never-pushes-upstream

# Un clon superficial (git clone --depth) no tiene el ancestro común con Odoo y la
# fusión fallaría: se profundiza solo hasta la fecha de la última fusión con Odoo.
if [ "$(git rev-parse --is-shallow-repository)" = "true" ]; then
    base_date="$(git log -1 --format=%cI --grep='^\[MERGE\] odoo/' || true)"
    [ -n "$base_date" ] || base_date="$(git log -1 --format=%cI "$(git rev-list --max-parents=0 HEAD | tail -1)")"
    since="$(date -u -d "$base_date - 30 days" +%Y-%m-%d 2>/dev/null || echo "${base_date%%T*}")"
    echo "Clon superficial: trayendo historia de Odoo desde $since"
    git fetch --shallow-since="$since" odoo "$BRANCH"
    git fetch --shallow-since="$since" origin "$(git rev-parse --abbrev-ref HEAD)" 2>/dev/null || true
else
    git fetch odoo "$BRANCH"
fi
set +e
git merge --no-commit --no-ff "odoo/$BRANCH" -m "[MERGE] odoo/$BRANCH en Webdoo"
set -e

# Lista de módulos conservados según la poda actual (antes de la fusión).
KEEP="$(python3 tools/webdoo/prune.py --check --list 2>/dev/null || true)"

auto=0
while IFS= read -r path; do
    [ -z "$path" ] && continue
    case "$path" in
        addons/*|odoo/addons/*)
            module="$(echo "$path" | sed -E 's#^(odoo/)?addons/([^/]+)/.*#\2#')"
            if ! grep -qx "$module" <<<"$KEEP"; then
                git rm -q --cached -- "$path" 2>/dev/null || true
                rm -f -- "$path"
                auto=$((auto + 1))
            fi
            ;;
    esac
done < <(git diff --name-only --diff-filter=U)

# Rutas de Odoo fuera de addons/ que Webdoo borra (tools/webdoo/removed_paths.txt):
# sus conflictos se resuelven borrando, y lo que Odoo agregue ahí se vuelve a borrar abajo.
REMOVED="$(sed -e 's/#.*//' -e 's/[[:space:]]*$//' -e '/^$/d' tools/webdoo/removed_paths.txt)"
removed_hit() { for r in $REMOVED; do case "$1" in "$r"*|"${r%/}") return 0 ;; esac; done; return 1; }
while IFS= read -r path; do
    [ -z "$path" ] && continue
    if removed_hit "$path"; then
        git rm -q --cached -- "$path" 2>/dev/null || true
        rm -f -- "$path"
        auto=$((auto + 1))
    fi
done < <(git diff --name-only --diff-filter=U)
for r in $REMOVED; do
    [ -e "$r" ] && { git rm -r -q --cached -- "$r" 2>/dev/null || true; rm -rf -- "$r"; }
done

# Traducciones (.po/.pot) de módulos conservados: chocan porque el rebrand cambió
# sus textos. Se toma la versión de Odoo y abajo se vuelve a aplicar el rebrand
# (tools/webdoo/PATCHES.md, "Rebrand from Odoo to Webdoo").
po=0
while IFS= read -r path; do
    case "$path" in
        *.po|*.pot)
            git checkout -q --theirs -- "$path" && git add -- "$path"
            po=$((po + 1))
            ;;
    esac
done < <(git diff --name-only --diff-filter=U)

# Archivos nuevos de Odoo dentro de módulos podados entran sin conflicto y dejan
# carpetas sin manifest: también se quitan.
for dir in addons/*/; do
    [ -f "$dir/__manifest__.py" ] || { git rm -r -q --cached -- "$dir" 2>/dev/null || true; rm -rf -- "$dir"; }
done

python3 tools/webdoo/prune.py --apply || true
python3 tools/webdoo/prune.py --check

# Cambios de Webdoo que se rehacen por script después de cada fusión.
python3 tools/webdoo/rebrand.py .
python3 tools/webdoo/strip_calls.py
if python3 -c 'import PIL' 2>/dev/null; then
    python3 tools/webdoo/monochrome.py
else
    echo "Aviso: sin Pillow no se corrió tools/webdoo/monochrome.py (íconos de apps nuevos quedan en color)."
fi

echo "Conflictos resueltos solos (módulos podados): $auto"
echo "Traducciones tomadas de Odoo y rebrandeadas de nuevo: $po"
remaining="$(git diff --name-only --diff-filter=U)"
if [ -n "$remaining" ]; then
    echo "Conflictos por revisar a mano (compáralos con tools/webdoo/PATCHES.md):"
    echo "$remaining" | sed 's/^/  /'
    exit 3
fi
echo "Sin conflictos. Corre la prueba de humo (tools/webdoo/smoke_test.sh) y luego: git commit"
