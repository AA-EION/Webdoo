# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Comprobaciones que impiden que el orquestador toque lo que no es suyo."""
import ipaddress
import re
import socket
from pathlib import Path

from .shared import versions

INSTANCE_RE = re.compile(r'^[a-z][a-z0-9-]{1,30}[a-z0-9]$')
SERIES_RE = re.compile(r'^\d{2}\.\d$')
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
LABEL_INSTANCE = 'webdoo.instance'
LABEL_ROLE = 'webdoo.role'


class GuardError(PermissionError):
    pass


def check_instance(name):
    if not INSTANCE_RE.match(name or ''):
        raise GuardError(f'invalid instance name {name!r}')
    return name


def check_series(series):
    if not SERIES_RE.match(series or ''):
        raise GuardError(f'invalid series {series!r}')
    return series


def check_version(version):
    if not versions.is_version(version):
        raise GuardError(f'invalid Webdoo version {version!r}')
    return version


def series_of(version):
    return versions.series_of(check_version(version))


IMAGE_TAG_RE = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$')
DIGEST_RE = re.compile(r'^sha256:[0-9a-f]{64}$')


def check_image(ref, repos):
    """``repo:tag`` or ``repo@sha256:…`` of one of ``repos``; nothing else may be pulled."""
    repo, sep, rest = ref.partition('@')
    if sep:
        if not DIGEST_RE.match(rest):
            raise GuardError(f'invalid image digest in {ref!r}')
        repo = repo.rsplit(':', 1)[0] if ':' in repo.rsplit('/', 1)[-1] else repo
    else:
        repo, _colon, tag = ref.rpartition(':')
        if not repo or '/' in tag or not IMAGE_TAG_RE.match(tag):
            raise GuardError(f'invalid image reference {ref!r}')
    if repo not in {r for r in repos if r}:
        raise GuardError(f'image {ref!r} is not a Webdoo image')
    return ref


def check_sha(sha):
    if not SHA256_RE.match(sha or ''):
        raise GuardError('invalid sha256')
    return sha


def inside(base, path):
    """``path`` resuelto, solo si queda dentro de ``base``."""
    base = Path(base).resolve()
    target = (base / path).resolve()
    if target != base and base not in target.parents:
        raise GuardError(f'{path} is outside {base}')
    return target


def volume_name(instance, purpose):
    return f'webdoo_{check_instance(instance).replace("-", "_")}_{purpose}'


def check_volume(instance, name):
    if not name.startswith(volume_name(instance, '')):
        raise GuardError(f'volume {name!r} does not belong to instance {instance!r}')
    return name


def check_labels(instance, labels, role=None):
    labels = labels or {}
    if labels.get(LABEL_INSTANCE) != instance:
        raise GuardError(f'container is not labelled {LABEL_INSTANCE}={instance}')
    if role and labels.get(LABEL_ROLE) != role:
        raise GuardError(f'container is not labelled {LABEL_ROLE}={role}')


def _host_addresses():
    addresses = {'127.0.0.1', '::1'}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            addresses.add(info[4][0])
    except OSError:
        pass
    return addresses


def check_external_postgres(host, port, allowed_hosts=()):
    """Un Postgres externo debe ser dedicado: nunca el del propio servidor.

    Se rechazan sockets locales, loopback, las IPs del propio equipo y la
    puerta de enlace de Docker (172.17.0.1), salvo que el host esté en
    ``allowed_hosts`` (por ejemplo el servicio ``db`` del propio compose).
    """
    if host in allowed_hosts:
        return host
    if not host or host.startswith('/') or host in ('localhost', 'host.docker.internal'):
        raise GuardError("refusing the server's own PostgreSQL; use the bundled one or a dedicated server")
    try:
        resolved = {info[4][0] for info in socket.getaddrinfo(host, port)}
    except OSError:
        resolved = {host}
    for address in resolved:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if ip.is_loopback or address in _host_addresses() or address == '172.17.0.1':
            raise GuardError(f"refusing {host}: it is this server's own PostgreSQL")
    return host
