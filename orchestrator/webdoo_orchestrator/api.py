# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""API HTTP del orquestador: un conjunto cerrado de acciones firmadas con HMAC.

    GET  /v1/health                 sin firma; solo "ok"
    GET  /v1/status
    GET  /v1/jobs/<id>
    POST /v1/plan        {"packages": [{"sha256": …}], "series"?: "21.0"}
    POST /v1/apply       {"plan_id": …}
    POST /v1/upgrade     {"series": "21.0", "plan_id"?: …}
    POST /v1/backup      {}
    POST /v1/rollback    {"backup_id": …}
    POST /v1/import      {"sha256": …}     respaldo .tar de Webdoo dejado en el outbox
    POST /v1/autotune    {}                recalcula la configuración (se aplica al reiniciar)
"""
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import autotune, guards
from .shared import package as webdoo_package
from .shared import signing

_logger = logging.getLogger(__name__)
MAX_BODY = 1024 * 1024
SCHEDULER_DELAY = 20     # let the ``docker compose up`` that started this finish with the web container
SCHEDULER_SECONDS = 60   # reconcile each minute; backups and update checks gate themselves


class NonceCache:
    def __init__(self):
        self.seen = {}
        self.lock = threading.Lock()

    def remember(self, nonce, expires):
        now = time.time()
        with self.lock:
            for key in [k for k, exp in self.seen.items() if exp < now]:
                del self.seen[key]
            if nonce in self.seen:
                return False
            self.seen[nonce] = expires
            return True


def make_handler(engine, secret):
    nonces = NonceCache()

    class Handler(BaseHTTPRequestHandler):
        server_version = 'webdoo-orchestrator'
        sys_version = ''

        def log_message(self, fmt, *args):
            _logger.info('%s %s', self.address_string(), fmt % args)

        def _send(self, status, data):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self, body):
            return signing.verify(secret, self.command, self.path, body, self.headers,
                                  remember_nonce=nonces.remember)

        def _body(self):
            length = int(self.headers.get('Content-Length') or 0)
            if not 0 <= length <= MAX_BODY:
                raise guards.GuardError('request too large')
            return self.rfile.read(length) if length else b''

        def _handle(self):
            try:
                body = self._body()
            except (guards.GuardError, ValueError) as e:
                return self._send(413, {'error': str(e)})
            if self.command == 'GET' and self.path == '/v1/health':
                return self._send(200, {'status': 'ok'})
            if not self._authorized(body):
                return self._send(401, {'error': 'invalid signature'})
            try:
                data = json.loads(body or b'{}')
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, {'error': 'body must be a JSON object'})
            try:
                return self._send(200, self._route(data))
            except (guards.GuardError, webdoo_package.PackageError, KeyError, FileNotFoundError) as e:
                return self._send(400, {'error': str(e)})
            except Exception:
                _logger.exception('orchestrator request failed')
                return self._send(500, {'error': 'internal error'})

        def _route(self, data):
            path, method = self.path, self.command
            if method == 'GET' and path == '/v1/status':
                return engine.status()
            if method == 'GET' and path.startswith('/v1/jobs/'):
                return engine.jobs.get(path.rsplit('/', 1)[1])
            if method != 'POST':
                raise KeyError('unknown action')
            if path == '/v1/plan':
                return engine.plan(data.get('packages') or [], data.get('series'))
            if path == '/v1/apply':
                return engine.apply(data.get('plan_id'))
            if path == '/v1/upgrade':
                return engine.upgrade(data.get('version') or data.get('series'), data.get('plan_id'))
            if path == '/v1/check':
                return engine.check_updates()
            if path == '/v1/update':
                return engine.update(data.get('version'))
            if path == '/v1/backup':
                return engine.backup()
            if path == '/v1/rollback':
                return engine.rollback(data.get('backup_id') or '')
            if path == '/v1/import':
                return engine.import_backup(data.get('sha256'), data.get('mode'))
            if path == '/v1/autotune':
                tuning = autotune.compute(autotune.detect(), engine.config.reserve_mb,
                                          engine.config.postgres.mode == 'bundled')
                return tuning.to_dict()
            raise KeyError('unknown action')

        do_GET = _handle
        do_POST = _handle

    return Handler


def serve(engine, secret, listen):
    host, _sep, port = listen.rpartition(':')
    server = ThreadingHTTPServer((host or '0.0.0.0', int(port)), make_handler(engine, secret))
    server.daemon_threads = True
    _logger.info('webdoo-orchestrator for %s listening on %s', engine.config.instance, listen)

    def scheduler():
        time.sleep(SCHEDULER_DELAY)
        while True:
            try:
                engine.scheduled_tasks()
            except Exception:  # noqa: BLE001  el servidor sigue aunque falle una tarea
                _logger.exception('scheduled tasks failed')
            time.sleep(SCHEDULER_SECONDS)
    threading.Thread(target=scheduler, name='scheduler', daemon=True).start()
    server.serve_forever()
