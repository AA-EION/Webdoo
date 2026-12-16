# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Configuración del orquestador (TOML). Ver ``deploy/orchestrator.example.toml``."""
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import guards

DEFAULT_PATH = '/etc/webdoo/orchestrator.toml'


@dataclass
class Postgres:
    mode: str = 'bundled'          # bundled (uno propio por instancia) | external (dedicado)
    host: str = 'db'
    port: int = 5432
    user: str = 'webdoo'
    password_file: str = ''
    database: str = 'webdoo'
    allowed_hosts: tuple = ('db',)  # nombres del Postgres propio de la instancia

    def password(self):
        if self.password_file and os.path.exists(self.password_file):
            return Path(self.password_file).read_text(encoding='utf-8').strip()
        return ''


@dataclass
class Docker:
    host: str = 'tcp://socket-proxy:2375'
    web_container: str = ''
    images: dict = field(default_factory=dict)          # serie -> imagen (solo builds de desarrollo sin versión)
    upgrade_images: dict = field(default_factory=dict)  # serie -> imagen con OpenUpgrade
    pip_image: str = ''                                  # imagen para instalar dependencias de Python
    # Repositorios de imágenes: Webdoo <repo>:<versión> (fijada por digest al bajarla),
    # OpenUpgrade <repo>:<serie> y el propio orquestador <repo>:latest.
    image_repo: str = 'ghcr.io/aa-eion/webdoo'
    upgrade_repo: str = 'ghcr.io/aa-eion/webdoo-upgrade'
    orchestrator_repo: str = 'ghcr.io/aa-eion/webdoo-orchestrator'
    orchestrator_container: str = ''     # su propio contenedor, para actualizarse a sí mismo
    allow_pull: bool = True              # bajar solo imágenes de los tres repositorios de arriba
    self_update: bool = True             # seguir siempre la última versión del orquestador


@dataclass
class Systemd:
    unit: str = ''
    user: str = ''
    root: str = ''           # /opt/webdoo/<instancia>: releases/<serie>, current -> releases/<serie>
    odoo_config: str = ''
    upgrade_roots: dict = field(default_factory=dict)  # serie -> carpeta con OpenUpgrade


@dataclass
class Config:
    instance: str
    mode: str = 'docker'                 # docker | systemd
    series: str = '20.0'
    version: str = ''                    # versión instalada al desplegar (20.0.N); el estado manda después
    releases_url: str = 'https://api.github.com/repos/AA-EION/Webdoo/releases?per_page=50'
    check_updates_hours: int = 24        # buscar versiones nuevas (0 = nunca)
    auto_update: str = 'off'             # off | security | minor: aplicar solas las de la serie
    listen: str = '0.0.0.0:8070'
    secret_file: str = '/run/secrets/webdoo_orchestrator_secret'
    state_dir: str = '/var/lib/webdoo-orchestrator'
    modules_dir: str = '/var/lib/webdoo/modules'     # generaciones de módulos (solo lectura para Webdoo)
    pydeps_dir: str = '/var/lib/webdoo/pydeps'       # dependencias Python de los módulos
    outbox_dir: str = '/var/lib/webdoo/outbox'       # lo que Webdoo deja para el orquestador
    filestore_dir: str = '/var/lib/webdoo/data/filestore'
    backups_dir: str = '/var/lib/webdoo-orchestrator/backups'
    keep_backups: int = 10
    backup_every_hours: int = 24         # respaldo programado (0 = sin respaldos programados)
    health_url: str = 'http://web:8069/web/health'
    reserve_mb: int = 512                # memoria que se deja a otras aplicaciones
    pip_only_binary: bool = True
    postgres: Postgres = field(default_factory=Postgres)
    docker: Docker = field(default_factory=Docker)
    systemd: Systemd = field(default_factory=Systemd)

    def secret(self):
        value = os.environ.get('WEBDOO_ORCHESTRATOR_SECRET') or Path(self.secret_file).read_text(encoding='utf-8').strip()
        if len(value) < 32:
            raise ValueError('the orchestrator secret must have at least 32 characters')
        return value

    def validate(self):
        guards.check_instance(self.instance)
        guards.check_series(self.series)
        if self.version:
            guards.check_version(self.version)
            if guards.series_of(self.version) != self.series:
                raise ValueError(f'version {self.version} is not of series {self.series}')
        if self.auto_update not in ('off', 'security', 'minor'):
            raise ValueError(f'unknown auto_update {self.auto_update!r}')
        if self.releases_url and not self.releases_url.startswith('https://'):
            raise ValueError('releases_url must use https')
        if self.mode not in ('docker', 'systemd'):
            raise ValueError(f'unknown mode {self.mode!r}')
        if self.postgres.mode not in ('bundled', 'external'):
            raise ValueError(f'unknown postgres mode {self.postgres.mode!r}')
        if self.postgres.mode == 'external':
            guards.check_external_postgres(self.postgres.host, self.postgres.port)
        elif self.mode == 'docker' and self.postgres.host not in self.postgres.allowed_hosts:
            raise ValueError('the bundled PostgreSQL must be one of postgres.allowed_hosts')
        return self


def load(path=None):
    path = path or os.environ.get('WEBDOO_ORCHESTRATOR_CONFIG', DEFAULT_PATH)
    with open(path, 'rb') as f:
        data = tomllib.load(f)
    pg = data.pop('postgres', {})
    if 'allowed_hosts' in pg:
        pg['allowed_hosts'] = tuple(pg['allowed_hosts'])
    return Config(
        postgres=Postgres(**pg),
        docker=Docker(**data.pop('docker', {})),
        systemd=Systemd(**data.pop('systemd', {})),
        **data,
    ).validate()
