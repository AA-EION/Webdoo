# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Generaciones de módulos y dependencias, y respaldos de la instancia.

Generaciones: ``<dir>/gen-000N/`` y un enlace relativo ``current`` hacia la
activa. Cambiar de generación es atómico (``os.replace`` del enlace) y volver
atrás es apuntar de nuevo a la anterior. Webdoo monta estas carpetas en solo
lectura.

Respaldos (formato ``webdoo-backup`` v1), en ``backups/<id>/``:

* ``db.dump``: ``pg_dump --format=custom`` de la base de la instancia.
* ``filestore.tar.gz``: archivos adjuntos.
* ``manifest.json``: instancia, serie, módulos instalados con su versión,
  generaciones activas y sha256 de cada archivo. ``installation`` says which
  installation made it (``installation_id``).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
import uuid
from pathlib import Path

from . import guards
from .shared import package as webdoo_package

BACKUP_FORMAT = 'webdoo-backup'
BACKUP_SCHEMA = 1
GEN_RE = re.compile(r'^gen-(\d{4,})$')
KEEP_GENERATIONS = 3


def run(argv, env=None, timeout=3600, input_data=None):
    """Ejecuta un programa (lista de argumentos, nunca shell). Devuelve stdout."""
    result = subprocess.run(argv, env=env, timeout=timeout, capture_output=True, input=input_data, check=False)
    if result.returncode:
        raise RuntimeError(f'{argv[0]} failed ({result.returncode}): {result.stderr.decode(errors="replace")[-2000:]}')
    return result.stdout


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def installation_id(config):
    """Random name of this installation, made once. It is not in any backup, so a
    backup that carries another one comes from somewhere else, even when both
    instances have the same name."""
    path = Path(config.state_dir) / 'installation'
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f'.installation-{os.getpid()}')
        tmp.write_text(uuid.uuid4().hex)
        os.replace(tmp, path)
    return path.read_text().strip()


class Generations:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _all(self):
        return sorted((p for p in self.root.iterdir() if GEN_RE.match(p.name) and p.is_dir()), key=lambda p: p.name)

    def current(self):
        link = self.root / 'current'
        if link.is_symlink():
            return self.root / os.readlink(link)
        return None

    def current_name(self):
        current = self.current()
        return current.name if current else None

    def create(self, copy_current=True):
        existing = self._all()
        number = int(GEN_RE.match(existing[-1].name).group(1)) + 1 if existing else 1
        target = self.root / f'gen-{number:04d}'
        current = self.current()
        if copy_current and current and current.is_dir():
            shutil.copytree(current, target, symlinks=False)
        else:
            target.mkdir()
        return target

    def activate(self, name):
        target = guards.inside(self.root, name)
        if not GEN_RE.match(target.name) or not target.is_dir():
            raise guards.GuardError(f'unknown generation {name!r}')
        tmp = self.root / f'.current-{os.getpid()}'
        if tmp.is_symlink() or tmp.exists():
            tmp.unlink()
        os.symlink(target.name, tmp)
        os.replace(tmp, self.root / 'current')

    def prune(self, keep=KEEP_GENERATIONS, protect=()):
        current = self.current_name()
        for path in self._all()[:-keep]:
            if path.name != current and path.name not in protect:
                shutil.rmtree(path)

    def read_meta(self, gen=None):
        gen = gen or self.current()
        path = Path(gen) / '.webdoo-generation.json' if gen else None
        return json.loads(path.read_text()) if path and path.exists() else {'modules': {}, 'python': []}

    def write_meta(self, gen, meta):
        (Path(gen) / '.webdoo-generation.json').write_text(json.dumps(meta, indent=1, sort_keys=True))


def install_packages(gen, packages):
    """Extrae paquetes validados en una generación nueva, reemplazando versiones previas."""
    gen = Path(gen)
    meta = json.loads((gen / '.webdoo-generation.json').read_text()) if (gen / '.webdoo-generation.json').exists() \
        else {'modules': {}, 'python': []}
    for data, info in packages:
        target = guards.inside(gen, info.module)
        if target.exists():
            shutil.rmtree(target)
        webdoo_package.safe_extract(data, gen, module=info.module)
        meta['modules'][info.module] = {'version': info.version, 'sha256': info.sha256}
        if info.versions:
            meta['modules'][info.module]['versions'] = info.versions
        meta['python'] = sorted(set(meta['python']) | set(info.python))
    (gen / '.webdoo-generation.json').write_text(json.dumps(meta, indent=1, sort_keys=True))
    return meta


# Each table on its own, then what is left (views, sequences, functions).
EMPTY_SCHEMA = b"""SET client_min_messages = warning;
SELECT format('DROP TABLE IF EXISTS public.%I CASCADE', tablename) FROM pg_tables WHERE schemaname = 'public'
\\gexec
DROP SCHEMA IF EXISTS public CASCADE;
CREATE SCHEMA public;
"""


class Postgres:
    """pg_dump / pg_restore / psql contra la base de la instancia."""

    def __init__(self, config, runner=run):
        self.config = config.postgres
        self.runner = runner

    def env(self):
        env = {
            'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
            'PGHOST': self.config.host, 'PGPORT': str(self.config.port),
            'PGUSER': self.config.user, 'PGDATABASE': self.config.database,
            'PGAPPNAME': 'webdoo-orchestrator', 'PGCONNECT_TIMEOUT': '10',
        }
        if password := self.config.password():
            env['PGPASSWORD'] = password
        return env

    def query(self, sql):
        out = self.runner(['psql', '-X', '-At', '-v', 'ON_ERROR_STOP=1', '-c', sql], env=self.env(), timeout=60)
        return [line.split('|') for line in out.decode().splitlines() if line]

    def installed_modules(self):
        return dict(self.query("SELECT name, latest_version FROM ir_module_module WHERE state = 'installed'"))

    def check_owned(self, instance):
        """La base debe ser una Webdoo de esta instancia (o estar vacía)."""
        rows = self.query("SELECT to_regclass('ir_config_parameter') IS NOT NULL")
        if rows and rows[0][0] == 't':
            marker = self.query("SELECT value FROM ir_config_parameter WHERE key = 'webdoo.instance'")
            if marker and marker[0][0] != instance:
                raise guards.GuardError(f'database belongs to instance {marker[0][0]!r}, not {instance!r}')

    def mark(self, instance):
        guards.check_instance(instance)
        self.query("INSERT INTO ir_config_parameter (key, value, create_date, write_date) "
                   f"VALUES ('webdoo.instance', '{instance}', now(), now()) "
                   "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value")

    def set_parameters(self, values):
        rows = ', '.join("('%s', '%s', now(), now())" % (key.replace("'", "''"), str(value).replace("'", "''"))
                         for key, value in values.items())
        self.query("INSERT INTO ir_config_parameter (key, value, create_date, write_date) "
                   f"VALUES {rows} ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value")

    def stop_crons(self):
        """No scheduled action runs in this database, whoever starts Webdoo."""
        self.query('UPDATE ir_cron SET active = false')

    def start_housekeeping(self):
        """The only scheduled action that ``neutralize`` leaves on."""
        self.query("UPDATE ir_cron SET active = true WHERE id IN (SELECT res_id FROM ir_model_data "
                   "WHERE model = 'ir.cron' AND module = 'base' AND name = 'autovacuum_job')")

    def dump(self, path):
        self.runner(['pg_dump', '--format=custom', '--no-owner', '--no-acl', f'--file={path}'],
                    env=self.env(), timeout=6 * 3600)

    def restore(self, path):
        """Vacía el esquema ``public`` de la base de la instancia y carga el volcado.

        No usa ``pg_restore --clean`` (falla con dependencias entre tablas) ni
        necesita permiso para crear bases: sirve también con un Postgres
        externo donde la instancia solo es dueña de su base.

        Not in one transaction: that locks thousands of tables and indexes at once,
        more than ``max_locks_per_transaction`` allows on a small server. A restore
        cut halfway is started again from the backup.
        """
        self.runner(['psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-f', '-'], env=self.env(), timeout=1800,
                    input_data=EMPTY_SCHEMA)
        self.runner(['pg_restore', '--no-owner', '--no-acl', '--exit-on-error',
                     f'--dbname={self.config.database}', str(path)], env=self.env(), timeout=6 * 3600)


class Backups:
    def __init__(self, config, postgres, runner=run):
        self.config = config
        self.root = Path(config.backups_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.postgres = postgres
        self.runner = runner

    def _filestore(self):
        return Path(self.config.filestore_dir) / self.config.postgres.database

    def list(self):
        result = []
        for path in sorted(self.root.iterdir(), reverse=True):
            manifest = path / 'manifest.json'
            if manifest.exists():
                result.append(json.loads(manifest.read_text()))
        return result

    def new_id(self, label):
        stamp = time.strftime('%Y%m%dT%H%M%S')
        backup_id, n = f'{stamp}-{label}', 1
        while (self.root / backup_id).exists():  # dos respaldos en el mismo segundo
            n += 1
            backup_id = f'{stamp}-{label}-{n}'
        return backup_id

    def create(self, label, series, generations, version=None, protect=()):
        backup_id = self.new_id(label)
        folder = guards.inside(self.root, backup_id)
        folder.mkdir()
        try:
            self.postgres.dump(folder / 'db.dump')
            filestore = self._filestore()
            with tarfile.open(folder / 'filestore.tar.gz', 'w:gz') as tar:
                if filestore.is_dir():
                    tar.add(filestore, arcname='filestore')
            manifest = {
                'format': BACKUP_FORMAT, 'schemaVersion': BACKUP_SCHEMA, 'id': backup_id,
                'instance': self.config.instance, 'installation': installation_id(self.config),
                'series': series, 'version': version, 'label': label,
                'database': self.config.postgres.database, 'created': int(time.time()),
                'modules': self.postgres.installed_modules(),
                'generations': generations,
                'files': {name: sha256_file(folder / name) for name in ('db.dump', 'filestore.tar.gz')},
            }
            (folder / 'manifest.json').write_text(json.dumps(manifest, indent=1, sort_keys=True))
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        self.prune(protect={backup_id, *protect})
        return manifest

    def get(self, backup_id):
        folder = guards.inside(self.root, backup_id)
        manifest = json.loads((folder / 'manifest.json').read_text())
        if manifest.get('format') != BACKUP_FORMAT:
            raise guards.GuardError('not a Webdoo backup')
        for name, sha in manifest['files'].items():
            if sha256_file(folder / name) != sha:
                raise guards.GuardError(f'backup file {name} is corrupted')
        return folder, manifest

    def restore(self, backup_id):
        folder, manifest = self.get(backup_id)
        if manifest['instance'] != self.config.instance:
            raise guards.GuardError('backup of another instance')
        self.postgres.restore(folder / 'db.dump')
        self.postgres.mark(self.config.instance)
        filestore = self._filestore()
        staging = filestore.with_name(filestore.name + '.restore')
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        with tarfile.open(folder / 'filestore.tar.gz') as tar:
            tar.extractall(staging, filter='data')
        old = filestore.with_name(filestore.name + '.old')
        shutil.rmtree(old, ignore_errors=True)
        if filestore.exists():
            filestore.rename(old)
        if (staging / 'filestore').exists():
            (staging / 'filestore').rename(filestore)
        else:
            filestore.mkdir()
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)
        if os.geteuid() == 0:
            # Instalación directa: los archivos son del usuario de la instancia, no de root.
            owner = filestore.parent.stat()
            for path in [filestore, *filestore.rglob('*')]:
                os.chown(path, owner.st_uid, owner.st_gid, follow_symlinks=False)
        return manifest

    def prune(self, protect=()):
        backups = sorted(p for p in self.root.iterdir() if (p / 'manifest.json').exists())
        for path in backups[:-self.config.keep_backups]:
            if path.name not in protect:
                shutil.rmtree(path)
