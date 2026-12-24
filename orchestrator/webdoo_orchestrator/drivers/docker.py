# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Driver de Docker: habla con la API de Docker Engine a través de un proxy.

El orquestador no monta ``/var/run/docker.sock``. Habla con un proxy del
socket (``docker-socket-proxy``) que solo deja pasar contenedores e imágenes
(sin exec, volúmenes, redes ni builds). Encima de eso, este driver:

* solo opera sobre contenedores con ``webdoo.instance=<instancia>``;
* solo baja imágenes de los repositorios de Webdoo (``guards.check_image``);
* solo monta volúmenes ``webdoo_<instancia>_*`` (copiados del contenedor web);
* crea los contenedores de trabajo sin privilegios: ``CapDrop: ALL``,
  ``no-new-privileges``, raíz de solo lectura, el mismo usuario sin root.
"""
import http.client
import json
import socket
import struct
import time
from urllib.parse import quote, urlsplit

from .. import guards
from .base import Driver

# 1.44 (Docker 25) is the first API that creates a container on several networks,
# which the web container and the orchestrator itself need.
API = '/v1.44'
MIN_DOCKER = '25'


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__('localhost', timeout=timeout)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


class DockerAPI:
    def __init__(self, host):
        self.host = host

    def _connection(self, timeout):
        url = urlsplit(self.host)
        if url.scheme == 'unix':
            return _UnixConnection(url.path, timeout)
        if url.scheme in ('tcp', 'http'):
            return http.client.HTTPConnection(url.hostname, url.port or 2375, timeout=timeout)
        raise ValueError(f'unsupported docker host {self.host!r}')

    def request(self, method, path, body=None, timeout=60, raw=False, ok=(200, 201, 204, 304)):
        conn = self._connection(timeout)
        try:
            payload = json.dumps(body).encode() if body is not None else None
            headers = {'Content-Type': 'application/json'} if payload is not None else {}
            conn.request(method, API + path, body=payload, headers=headers)
            response = conn.getresponse()
            data = response.read()
        finally:
            conn.close()
        if response.status == 400 and b'is too new' in data:
            raise RuntimeError(f'Webdoo needs Docker {MIN_DOCKER} or newer: {data[:300].decode(errors="replace")}')
        if response.status not in ok:
            raise RuntimeError(f'docker {method} {path}: {response.status} {data[:500].decode(errors="replace")}')
        if raw:
            return data
        return json.loads(data) if data else None


def demux(data):
    """Salida de ``/logs`` (flujo multiplexado de Docker) a texto."""
    out, i = [], 0
    while i + 8 <= len(data):
        size = struct.unpack('>I', data[i + 4:i + 8])[0]
        out.append(data[i + 8:i + 8 + size])
        i += 8 + size
    return b''.join(out).decode(errors='replace') if out else data.decode(errors='replace')


class DockerDriver(Driver):

    def __init__(self, config, api=None):
        super().__init__(config)
        self.api = api or DockerAPI(config.docker.host)
        self.instance = config.instance

    # -- contenedores de la instancia ----------------------------------
    def _labelled(self, role):
        filters = json.dumps({'label': [f'{guards.LABEL_INSTANCE}={self.instance}', f'{guards.LABEL_ROLE}={role}']})
        return self.api.request('GET', f'/containers/json?all=1&filters={quote(filters)}')

    def _web(self):
        name = self.config.docker.web_container
        matches = [c for c in self._labelled('web') if f'/{name}' in c.get('Names', [])]
        if len(matches) != 1:
            raise guards.GuardError(f'expected one web container named {name!r} for instance {self.instance!r}')
        inspect = self.api.request('GET', f'/containers/{matches[0]["Id"]}/json')
        guards.check_labels(self.instance, inspect['Config'].get('Labels'), 'web')
        for mount in inspect.get('Mounts', []):
            if mount.get('Type') == 'volume':
                guards.check_volume(self.instance, mount['Name'])
            elif mount.get('Type') == 'bind' and not mount.get('Destination', '').startswith('/run/secrets/'):
                raise guards.GuardError(f'web container has a bind mount ({mount.get("Source")}); only volumes are allowed')
        return inspect

    def stop_web(self):
        web = self._web()
        self.api.request('POST', f'/containers/{web["Id"]}/stop?t=60', timeout=120)

    def start_web(self):
        web = self._web()
        self.api.request('POST', f'/containers/{web["Id"]}/start')

    # -- contenedores de trabajo ---------------------------------------
    def _image(self, series, upgrade=False):
        images = self.config.docker.upgrade_images if upgrade else self.config.docker.images
        image = images.get(guards.check_series(series))
        if not image and upgrade and self.config.docker.upgrade_repo:
            image = f'{self.config.docker.upgrade_repo}:{series}'
        if not image:
            raise guards.GuardError(f'no {"upgrade " if upgrade else ""}image configured for series {series}')
        return image

    def has_series(self, series, upgrade=False):
        images = self.config.docker.upgrade_images if upgrade else self.config.docker.images
        if series in images:
            return True
        if upgrade and self.config.docker.upgrade_repo:
            ref = self._image(series, upgrade=True)
            if not self._image_exists(ref) and self.config.docker.allow_pull:
                try:
                    self.pull(ref)
                except RuntimeError:
                    return False
            return self._image_exists(ref)
        return False

    def _job_spec(self, web, image, cmd, env_extra=()):
        mounts = []
        for mount in web.get('Mounts', []):
            if mount.get('Type') == 'volume':
                mounts.append({'Type': 'volume', 'Source': guards.check_volume(self.instance, mount['Name']),
                               'Target': mount['Destination'], 'ReadOnly': not mount.get('RW', False)})
            elif mount.get('Destination', '').startswith('/run/secrets/'):
                # The deploy kit mounts each secret as a file; without them the job cannot open the database.
                mounts.append({'Type': 'bind', 'Source': mount['Source'], 'Target': mount['Destination'],
                               'ReadOnly': True})
        # Every network of the web container: the database is on one of them (the
        # internal one, or the outgoing one for a dedicated external server).
        networks = list((web.get('NetworkSettings') or {}).get('Networks') or {})
        return {
            'Image': image,
            'Cmd': cmd,
            'Entrypoint': web['Config'].get('Entrypoint'),
            'Env': [e for e in web['Config'].get('Env') or [] if not e.startswith('WEBDOO_JOB=')]
                   + ['WEBDOO_JOB=1', *env_extra],
            'User': web['Config'].get('User') or '1000:1000',
            'Labels': {guards.LABEL_INSTANCE: self.instance, guards.LABEL_ROLE: 'job'},
            'HostConfig': {
                'Mounts': mounts,
                'NetworkMode': networks[0] if networks else 'none',
                'ReadonlyRootfs': True,
                'CapDrop': ['ALL'],
                'SecurityOpt': ['no-new-privileges:true'],
                'Tmpfs': {'/tmp': 'rw,noexec,nosuid,size=512m'},
                'Privileged': False,
                'AutoRemove': False,
            },
            'NetworkingConfig': {'EndpointsConfig': {name: {} for name in networks}},
        }

    def run_odoo(self, args, series=None, upgrade=False, timeout=6 * 3600, version=None, release=None,
                 command=None):
        web = self._web()
        if version and not upgrade:
            image = self.image_for(version, release)
        else:
            image = self._image(series, upgrade) if (series or upgrade) else web['Config']['Image']
        cmd = [command, *args] if command else [*args, '--stop-after-init', '--no-http']
        spec = self._job_spec(web, image, cmd,
                              ['WEBDOO_OPENUPGRADE=1'] if upgrade else [])
        name = f'webdoo-{self.instance}-job-{int(time.time())}'
        created = self.api.request('POST', f'/containers/create?name={name}', spec)
        container = created['Id']
        try:
            self.api.request('POST', f'/containers/{container}/start')
            result = self.api.request('POST', f'/containers/{container}/wait', timeout=timeout)
            logs = demux(self.api.request('GET', f'/containers/{container}/logs?stdout=1&stderr=1&tail=400', raw=True))
        finally:
            self.api.request('DELETE', f'/containers/{container}?force=1', ok=(204, 404))
        if result.get('StatusCode'):
            raise RuntimeError(f'odoo-bin exited with {result["StatusCode"]}:\n{logs[-4000:]}')
        if 'Traceback' in logs or ' CRITICAL ' in logs:
            raise RuntimeError(f'odoo-bin reported errors:\n{logs[-4000:]}')
        return logs

    def cleanup_jobs(self):
        for container in self._labelled('job'):
            self.api.request('DELETE', f'/containers/{container["Id"]}?force=1', ok=(204, 404))

    def switch_series(self, series):
        """Recrea el contenedor web con la imagen de ``series`` (builds de desarrollo)."""
        self._recreate_web(self._image(series))

    # -- versiones (20.0.N) ------------------------------------------------
    def _repos(self):
        d = self.config.docker
        return (d.image_repo, d.upgrade_repo, d.orchestrator_repo)

    def image_for(self, version, release=None):
        """Imagen de una versión: ``repo:versión@digest`` si el release trae el digest."""
        guards.check_version(version)
        ref = f'{self.config.docker.image_repo}:{version}'
        pinned = (release or {}).get('image') or ''
        if '@' in pinned:
            digest = pinned.rsplit('@', 1)[1]
            if pinned.split('@', 1)[0] != self.config.docker.image_repo:
                raise guards.GuardError('the release image is not from the Webdoo repository')
            ref = f'{ref}@{digest}'
        return guards.check_image(ref, self._repos())

    def _image_exists(self, ref):
        try:
            self.api.request('GET', f'/images/{quote(ref, safe="")}/json')
            return True
        except RuntimeError:
            return False

    def pull(self, ref):
        """Baja una imagen de Webdoo (y nada más: ``guards.check_image``)."""
        guards.check_image(ref, self._repos())
        if not self.config.docker.allow_pull:
            raise guards.GuardError('pulling images is turned off (docker.allow_pull)')
        name, sep, digest = ref.partition('@')
        repo, _colon, tag = name.rpartition(':') if ':' in name.rsplit('/', 1)[-1] else (name, '', 'latest')
        query = f'fromImage={quote(repo, safe="")}&tag={quote(digest if sep else tag, safe="")}'
        data = self.api.request('POST', f'/images/create?{query}', timeout=1800, raw=True)
        for line in data.decode(errors='replace').splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get('error'):
                raise RuntimeError(f'pull {ref}: {event["error"]}')
        if sep:
            # Se bajó por digest: se le pone también su etiqueta para que se lea en `docker ps`.
            by_digest = quote(f'{repo}@{digest}', safe='')
            self.api.request('POST', f'/images/{by_digest}/tag?repo={quote(repo, safe="")}&tag={quote(tag, safe="")}',
                             ok=(200, 201))
        return ref

    def has_version(self, version, release=None):
        return self._image_exists(self.image_for(version, release))

    def prepare_version(self, version, release=None):
        ref = self.image_for(version, release)
        if not self._image_exists(ref):
            self.pull(ref)
        return ref

    def switch_version(self, version, release=None):
        self._recreate_web(self.image_for(version, release))

    def web_image(self):
        return self._web()['Config']['Image']

    # -- recrear contenedores ------------------------------------------------
    def _clone_spec(self, container, image):
        """Same container with another image.

        What the old image set (environment, command, health check...) is left
        out, so that the new image brings its own; what the deployment set stays.
        """
        try:
            old = self.api.request('GET', f'/images/{quote(container["Image"], safe="")}/json').get('Config') or {}
        except RuntimeError:       # the old image is gone: copy everything
            old = {}
        config = {}
        for key in ('Cmd', 'Entrypoint', 'User', 'ExposedPorts', 'WorkingDir', 'Healthcheck'):
            value = container['Config'].get(key)
            if value and value != old.get(key):
                config[key] = value
        # Setting an entrypoint drops the command of the image: keep the one that runs now.
        if 'Entrypoint' in config and container['Config'].get('Cmd'):
            config['Cmd'] = container['Config']['Cmd']
        config['Env'] = [e for e in container['Config'].get('Env') or [] if e not in (old.get('Env') or [])]
        config['Labels'] = {k: v for k, v in (container['Config'].get('Labels') or {}).items()
                            if (old.get('Labels') or {}).get(k) != v}
        config['Image'] = image
        config['HostConfig'] = container['HostConfig']
        config['NetworkingConfig'] = {'EndpointsConfig': {
            net: {'Aliases': (data or {}).get('Aliases') or []}
            for net, data in ((container.get('NetworkSettings') or {}).get('Networks') or {}).items()}}
        return config

    def _drop_prev(self, role, name, running=True):
        for old in self._labelled(role):
            if f'/{name}-prev' in old.get('Names', []) and (running or old.get('State') != 'running'):
                self.api.request('DELETE', f'/containers/{old["Id"]}?force=1', ok=(204, 404))

    def _recreate_web(self, image):
        """Recrea el contenedor web con ``image``; el anterior queda como ``<nombre>-prev``."""
        web = self._web()
        if web['Config']['Image'] == image:
            return
        name = self.config.docker.web_container
        self._drop_prev('web', name)
        self.api.request('POST', f'/containers/{web["Id"]}/rename?name={name}-prev')
        try:
            self.api.request('POST', f'/containers/create?name={name}', self._clone_spec(web, image))
        except Exception:
            self.api.request('POST', f'/containers/{web["Id"]}/rename?name={name}')
            raise

    # -- el propio orquestador -----------------------------------------------
    def _self(self):
        name = self.config.docker.orchestrator_container
        if not name:
            raise guards.GuardError('docker.orchestrator_container is not set')
        matches = [c for c in self._labelled('orchestrator') if f'/{name}' in c.get('Names', [])]
        if len(matches) != 1:
            raise guards.GuardError(f'expected one orchestrator container named {name!r}')
        inspect = self.api.request('GET', f'/containers/{matches[0]["Id"]}/json')
        guards.check_labels(self.instance, inspect['Config'].get('Labels'), 'orchestrator')
        return inspect

    def cleanup_self(self):
        """Borra el orquestador anterior que dejó una autoactualización.

        Solo si ya se detuvo: mientras corre está comprobando que este arranque
        bien, y es quien vuelve atrás si no lo hace.
        """
        if self.config.docker.orchestrator_container:
            self._drop_prev('orchestrator', self.config.docker.orchestrator_container, running=False)

    def cleanup_versions(self, keep):
        """Después de un cambio de versión que salió bien: borra el contenedor web anterior y las
        imágenes de Webdoo más viejas que todas las de ``keep`` (más de 1 GB cada una).
        """
        oldest = min(map(guards.versions.key, keep))
        self._drop_prev('web', self.config.docker.web_container)
        repo = self.config.docker.image_repo
        for image in self.api.request('GET', '/images/json') or []:
            for ref in image.get('RepoTags') or []:
                name, _colon, tag = ref.rpartition(':')
                if name == repo and guards.versions.is_version(tag) and guards.versions.key(tag) < oldest:
                    # 409: another site on this server uses it.
                    self.api.request('DELETE', f'/images/{quote(ref, safe="")}', ok=(200, 404, 409))

    def self_update(self, wait=90):
        """Baja ``<repo>:latest`` y, si cambió, se recrea con esa imagen.

        El contenedor nuevo arranca antes de que este se detenga; si no queda
        corriendo en ``wait`` segundos, se borra y este sigue como estaba.
        Devuelve ``True`` si se reemplazó (este proceso se detendrá).
        """
        if not self.config.docker.self_update:
            return False
        current = self._self()
        ref = f'{self.config.docker.orchestrator_repo}:latest'
        self.pull(ref)
        image = self.api.request('GET', f'/images/{quote(ref, safe="")}/json')
        if image['Id'] == current['Image']:
            return False
        name = self.config.docker.orchestrator_container
        self._drop_prev('orchestrator', name)
        self.api.request('POST', f'/containers/{current["Id"]}/rename?name={name}-prev')
        try:
            created = self.api.request('POST', f'/containers/create?name={name}', self._clone_spec(current, ref))
            self.api.request('POST', f'/containers/{created["Id"]}/start')
            deadline = time.time() + wait
            healthy = False
            while time.time() < deadline:
                state = self.api.request('GET', f'/containers/{created["Id"]}/json')['State']
                status = (state.get('Health') or {}).get('Status')
                if state.get('Running') and status in (None, 'healthy'):
                    healthy = True
                    break
                if not state.get('Running') and state.get('Status') in ('exited', 'dead'):
                    break
                time.sleep(3)
            if not healthy:
                raise RuntimeError('the new orchestrator did not become healthy')
        except Exception:
            try:
                if 'created' in locals():
                    self.api.request('DELETE', f'/containers/{created["Id"]}?force=1', ok=(204, 404))
            finally:
                self.api.request('POST', f'/containers/{current["Id"]}/rename?name={name}')
            raise
        # El nuevo borra a este (``cleanup_self``) en la siguiente vuelta de su programador.
        self.api.request('POST', f'/containers/{current["Id"]}/stop?t=10', timeout=60)
        return True
