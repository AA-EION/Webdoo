#!/bin/sh
# Webdoo installer for Linux and macOS (Windows: install.ps1).
#
#   curl -fsSL https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/AA-EION/Webdoo/20.0/install.sh | sh -s -- --native
#
# With Docker (required on macOS, preferred on Linux) it deploys the single-file
# compose (deploy/webdoo-compose.yaml) with every image from ghcr.io. On Linux
# without Docker it can install Docker, or install Webdoo natively with systemd
# (deploy/install.sh). One run installs one site.
#
# Options:
#   --docker | --native   force a mode (default: Docker when it is available)
#   --instance NAME       name of the site: lowercase letters and digits (webdoo)
#   --port PORT           published port (8069)
#   --version VERSION     Webdoo release to install, e.g. 20.0.1 (last release)
#   --dir DIR             Docker: folder for the compose file (~/webdoo/NAME)
#   --local               Docker: publish on 127.0.0.1 only (default on macOS)
#   --yes                 answer yes to every question
#   --compose FILE        Docker: use this compose file instead of downloading it
#   --no-pull             Docker: use local images only (tests)
#
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
set -eu

REPO="AA-EION/Webdoo"
SERIES="20.0"
MODE=""
INSTANCE="webdoo"
PORT="8069"
VERSION=""
DIR=""
LOCAL=""
YES=""
COMPOSE_SRC=""
PULL="always"

if [ -t 1 ]; then B="$(printf '\033[1m')"; D="$(printf '\033[2m')"; R="$(printf '\033[0m')"; else B=""; D=""; R=""; fi
step() { printf '\n%s==>%s %s%s%s\n' "$B" "$R" "$B" "$*" "$R"; }
info() { printf '    %s\n' "$*"; }
die() { printf '\n%serror:%s %s\n' "$B" "$R" "$*" >&2; exit 1; }
ask() {
    # ask "question" -> 0 for yes. Reads from the terminal even when piped.
    [ -n "$YES" ] && return 0
    [ -r /dev/tty ] || return 1
    printf '%s?%s %s [y/N] ' "$B" "$R" "$1" > /dev/tty
    read -r answer < /dev/tty || return 1
    case "$answer" in y|Y|yes|YES|s|S|si|SI) return 0 ;; *) return 1 ;; esac
}

usage() {
    cat <<USAGE
Webdoo installer for Linux and macOS.

  install.sh [--docker | --native] [--instance NAME] [--port PORT] [--version VERSION]
             [--dir DIR] [--local] [--yes] [--compose FILE] [--no-pull]

  --docker | --native   force a mode (default: Docker when it is available)
  --instance NAME       name of the site: lowercase letters and digits (webdoo)
  --port PORT           published port (8069)
  --version VERSION     Webdoo release to install, e.g. 20.0.1 (last release)
  --dir DIR             Docker: folder for the compose file (~/webdoo/NAME)
  --local               Docker: publish on 127.0.0.1 only (default on macOS)
  --yes                 answer yes to every question
USAGE
}

while [ $# -gt 0 ]; do
    case "$1" in
        --docker) MODE=docker; shift ;;
        --native) MODE=native; shift ;;
        --instance) INSTANCE="$2"; shift 2 ;;
        --port) PORT="$2"; shift 2 ;;
        --version) VERSION="$2"; shift 2 ;;
        --dir) DIR="$2"; shift 2 ;;
        --local) LOCAL=1; shift ;;
        --yes|-y) YES=1; shift ;;
        --compose) COMPOSE_SRC="$2"; shift 2 ;;
        --no-pull) PULL="never"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "unknown option $1 (see --help)" ;;
    esac
done

echo "$INSTANCE" | grep -Eq '^[a-z][a-z0-9]{2,30}$' || die "--instance: lowercase letters and digits, 3 to 31 characters"
echo "$PORT" | grep -Eq '^[0-9]{2,5}$' || die "--port: a number"

printf '%s\n' "${B}Webdoo installer${R} ${D}· the lightweight, self-hosted website builder${R}"

# -- where are we ----------------------------------------------------------
OS="$(uname -s)"
case "$OS" in
    Linux) PLATFORM=linux ;;
    Darwin) PLATFORM=macos ;;
    MINGW*|MSYS*|CYGWIN*) die "on Windows, run in PowerShell: irm https://raw.githubusercontent.com/$REPO/$SERIES/install.ps1 | iex" ;;
    *) die "unsupported system $OS (Linux, macOS or Windows)" ;;
esac

IN_CONTAINER=""
if [ -f /.dockerenv ] || [ -f /run/.containerenv ] || grep -qE 'docker|containerd|kubepods|libpod' /proc/1/cgroup 2>/dev/null; then
    IN_CONTAINER=1
fi

need() { command -v "$1" >/dev/null 2>&1; }
need curl || die "curl is required"

SUDO=""
if [ "$(id -u)" != 0 ]; then need sudo && SUDO="sudo"; fi

docker_ok() { need docker && docker info >/dev/null 2>&1; }
compose_ok() { docker compose version >/dev/null 2>&1; }

# -- release ---------------------------------------------------------------
if [ -z "$VERSION" ]; then
    tag="$(curl -fsSIL -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest" 2>/dev/null | sed -n 's|.*/tag/v\{0,1\}||p')"
    VERSION="${tag:-$SERIES}"
fi
echo "$VERSION" | grep -Eq '^[0-9]+\.[0-9]+(\.[0-9]+)*$' || die "--version: like 20.0 or 20.0.1"
if [ "$VERSION" = "$SERIES" ] || [ "$(echo "$VERSION" | cut -d. -f1-2)" = "$VERSION" ]; then REF="$VERSION"; else REF="v$VERSION"; fi
case "$VERSION" in
    *.*.*) ;;
    *) info "Webdoo $VERSION is a development build (the moving image of the series): it gets no updates from the orchestrator. Use --version 20.0.N for a site." ;;
esac

# -- choose the mode -------------------------------------------------------
step "Checking this $PLATFORM system${IN_CONTAINER:+ (inside a container)}"
if docker_ok; then info "Docker: $(docker version --format '{{.Server.Version}}' 2>/dev/null) running"
elif need docker; then info "Docker: installed but not running"
else info "Docker: not installed"; fi

if [ "$PLATFORM" = macos ]; then
    [ "$MODE" = native ] && die "the native install needs Linux with systemd; on macOS Webdoo runs in Docker"
    MODE=docker
    if ! docker_ok; then
        if [ -d /Applications/Docker.app ] || need docker; then
            step "Starting Docker Desktop"
            open -a Docker 2>/dev/null || true
            i=0; until docker_ok; do i=$((i + 1)); [ $i -gt 90 ] && die "Docker did not start; open Docker Desktop and run this again"; sleep 2; done
        else
            die "Docker is required on macOS. Install Docker Desktop (https://docs.docker.com/desktop/setup/install/mac-install/) or OrbStack, start it and run this again"
        fi
    fi
fi

if [ "$PLATFORM" = linux ] && [ -z "$MODE" ]; then
    if docker_ok; then
        MODE=docker
    elif need docker; then
        step "Starting Docker"
        $SUDO systemctl start docker 2>/dev/null || true
        docker_ok && MODE=docker
        [ -z "$MODE" ] && [ -n "$SUDO" ] && $SUDO docker info >/dev/null 2>&1 && \
            die "Docker runs, but your user cannot use it: sudo usermod -aG docker \$USER, log in again and run this again"
    fi
    if [ -z "$MODE" ] && [ -n "$IN_CONTAINER" ]; then
        die "this is a container without access to Docker. Mount the Docker socket (-v /var/run/docker.sock:/var/run/docker.sock) or run the installer on the host"
    fi
    if [ -z "$MODE" ]; then
        if ask "Docker is not available. Install Docker now (official script from get.docker.com)?"; then
            step "Installing Docker"
            curl -fsSL https://get.docker.com | $SUDO sh
            $SUDO systemctl enable --now docker 2>/dev/null || true
            if [ -n "$SUDO" ]; then $SUDO usermod -aG docker "$(id -un)" 2>/dev/null || true; DOCKER="$SUDO docker"; fi
            MODE=docker
        elif ask "Install Webdoo natively instead (systemd, no Docker)?"; then
            MODE=native
        else
            die "nothing installed. Run again with --docker or --native"
        fi
    fi
fi
DOCKER="${DOCKER:-docker}"

# -- Docker ----------------------------------------------------------------
install_docker() {
    $DOCKER compose version >/dev/null 2>&1 || die "Docker Compose v2 is required (docker compose)"
    # Updates recreate containers on several networks, which Docker allows since version 25.
    docker_major="$($DOCKER version --format '{{.Server.Version}}' 2>/dev/null | cut -d. -f1)"
    case "$docker_major" in ''|*[!0-9]*) docker_major=25 ;; esac
    [ "$docker_major" -ge 25 ] || die "Docker 25 or newer is required (this one is $docker_major): https://docs.docker.com/engine/install/"
    DIR="${DIR:-$HOME/webdoo/$INSTANCE}"
    BIND="0.0.0.0"
    { [ -n "$LOCAL" ] || [ "$PLATFORM" = macos ]; } && BIND="127.0.0.1"

    step "Preparing $DIR"
    mkdir -p "$DIR"
    if [ -n "$COMPOSE_SRC" ]; then
        cp "$COMPOSE_SRC" "$DIR/compose.yaml"
    else
        curl -fsSL "https://raw.githubusercontent.com/$REPO/$REF/deploy/webdoo-compose.yaml" -o "$DIR/compose.yaml" \
            || die "could not download the compose file for $REF"
    fi
    umask 077
    cat > "$DIR/.env" <<ENV
# Webdoo $INSTANCE. Change WEBDOO_VERSION only through the orchestrator
# (Settings > Webdoo), which checks versions and migrations first.
WEBDOO_INSTANCE=$INSTANCE
WEBDOO_VERSION=$VERSION
WEBDOO_PORT=$PORT
WEBDOO_BIND=$BIND
ENV
    info "compose.yaml and .env ready (Webdoo $VERSION, orchestrator latest)"

    step "Starting Webdoo (first start installs the site: a few minutes)"
    (cd "$DIR" && $DOCKER compose up -d --pull "$PULL" --wait --wait-timeout 900) \
        || { (cd "$DIR" && $DOCKER compose ps -a && $DOCKER compose logs --tail 80) >&2 || true; die "Webdoo did not start"; }

    MASTER="$($DOCKER run --rm -v "webdoo_${INSTANCE}_secrets:/s:ro" --network none --entrypoint cat postgres:16-alpine /s/admin_password 2>/dev/null || true)"
    HOST="localhost"; [ "$BIND" = 0.0.0.0 ] && [ "$PLATFORM" = linux ] && HOST="$(hostname -I 2>/dev/null | awk '{print $1}')"
    done_msg "http://${HOST:-localhost}:$PORT" \
        "Files:            $DIR (cd there for docker compose ps, logs, down)" \
        "User:             admin" \
        "Password:         ${MASTER:-docker run --rm -v webdoo_${INSTANCE}_secrets:/s:ro alpine cat /s/admin_password}"
}

# -- native (systemd) ------------------------------------------------------
install_native() {
    [ "$PLATFORM" = linux ] || die "the native install needs Linux"
    [ -d /run/systemd/system ] || die "the native install needs systemd (or use --docker)"
    step "Checking the native requirements"
    PG_BIN=/usr/lib/postgresql/16/bin
    missing=""
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null || missing="$missing python3.12+"
    python3 -c 'import venv, ensurepip' 2>/dev/null || missing="$missing python3-venv"
    [ -x "$PG_BIN/initdb" ] || missing="$missing postgresql-16"
    need git || missing="$missing git"
    if [ -n "$missing" ]; then
        info "missing:$missing"
        need apt-get || die "install$missing and run this again (Debian or Ubuntu 24.04+ are automatic)"
        ask "Install them with apt-get?" || die "install$missing and run this again"
        # A PostgreSQL that this server already runs for something else is never touched.
        had_postgres=""
        { [ -d /etc/postgresql ] && [ -n "$(ls -A /etc/postgresql)" ]; } && had_postgres=1
        $SUDO apt-get update
        $SUDO apt-get install -y --no-install-recommends git python3-venv python3-dev build-essential \
            libpq-dev libldap2-dev libsasl2-dev postgresql-16 || die "could not install the packages"
        # Each Webdoo instance runs its own PostgreSQL: the service that the package
        # starts by itself is not needed.
        [ -n "$had_postgres" ] || $SUDO systemctl disable --now postgresql 2>/dev/null || true
    fi
    SRC="$(mktemp -d)/webdoo"
    step "Downloading Webdoo $VERSION"
    git clone --quiet --depth 1 --branch "$REF" "https://github.com/$REPO.git" "$SRC" || die "could not download $REF"
    step "Installing (user webdoo-$INSTANCE, systemd services)"
    case "$VERSION" in
        *.*.*) release_opt="--version $VERSION" ;;
        *) release_opt="--series $VERSION" ;;
    esac
    $SUDO sh "$SRC/deploy/install.sh" --instance "$INSTANCE" --port "$PORT" $release_opt
    done_msg "http://127.0.0.1:$PORT" \
        "Services:         webdoo@$INSTANCE, webdoo-db@$INSTANCE, webdoo-orchestrator@$INSTANCE" \
        "User:             admin" \
        "Password:         sudo cat /etc/webdoo/$INSTANCE/admin_password"
}

done_msg() {
    url="$1"; shift
    printf '\n%s  Webdoo is ready  %s\n\n' "$B" "$R"
    printf '    Open:             %s%s%s\n' "$B" "$url" "$R"
    for line in "$@"; do printf '    %s\n' "$line"; done
    printf '\n    %sPut a reverse proxy with TLS in front before publishing the site.%s\n' "$D" "$R"
    printf '    %sDocs: https://github.com/%s/blob/%s/doc/webdoo/deploy.md%s\n\n' "$D" "$REPO" "$SERIES" "$R"
}

case "$MODE" in
    docker) install_docker ;;
    native) install_native ;;
    *) die "no install mode" ;;
esac
