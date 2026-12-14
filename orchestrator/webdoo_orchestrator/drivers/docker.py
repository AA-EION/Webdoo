# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Driver de Docker: habla con la API de Docker Engine a través de un proxy.

El orquestador no monta ``/var/run/docker.sock``. Habla con un proxy del
socket (``docker-socket-proxy``) que solo deja pasar contenedores, imágenes
y redes. Encima de eso, este driver:

* solo opera sobre contenedores con ``webdoo.instance=<instancia>``;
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

API = '/v1.43'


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
        image = images.get(series)
        if not image:
            raise guards.GuardError(f'no {"upgrade " if upgrade else ""}image configured for series {series}')
        return image

    def has_series(self, series, upgrade=False):
        images = self.config.docker.upgrade_images if upgrade else self.config.docker.images
        return series in images

    def _job_spec(self, web, image, cmd, env_extra=()):
        mounts = []
        for mount in web.get('Mounts', []):
            if mount.get('Type') == 'volume':
                mounts.append({'Type': 'volume', 'Source': guards.check_volume(self.instance, mount['Name']),
                               'Target': mount['Destination'], 'ReadOnly': not mount.get('RW', False)})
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
        }

    def run_odoo(self, args, series=None, upgrade=False, timeout=6 * 3600):
        web = self._web()
        image = self._image(series, upgrade) if (series or upgrade) else web['Config']['Image']
        spec = self._job_spec(web, image, [*args, '--stop-after-init', '--no-http'],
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

    def switch_series(self, series):
        """Recrea el contenedor web con la imagen de ``series``; el anterior queda como ``<nombre>-prev``."""
        web = self._web()
        image = self._image(series)
        if web['Config']['Image'] == image:
            return
        name = self.config.docker.web_container
        for old in self._labelled('web'):
            if f'/{name}-prev' in old.get('Names', []):
                self.api.request('DELETE', f'/containers/{old["Id"]}?force=1', ok=(204, 404))
        self.api.request('POST', f'/containers/{web["Id"]}/rename?name={name}-prev')
        config = {k: web['Config'].get(k) for k in ('Env', 'Cmd', 'Entrypoint', 'User', 'Labels',
                                                     'ExposedPorts', 'WorkingDir', 'Healthcheck')}
        config['Image'] = image
        config['HostConfig'] = web['HostConfig']
        config['NetworkingConfig'] = {'EndpointsConfig': {
            net: {'Aliases': (data or {}).get('Aliases') or []}
            for net, data in ((web.get('NetworkSettings') or {}).get('Networks') or {}).items()}}
        try:
            self.api.request('POST', f'/containers/create?name={name}', config)
        except Exception:
            self.api.request('POST', f'/containers/{web["Id"]}/rename?name={name}')
            raise

