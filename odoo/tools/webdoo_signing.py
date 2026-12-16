# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Firma HMAC de las peticiones entre Webdoo y su orquestador.

Solo usa la biblioteca estándar: la comparten el módulo ``webdoo_orchestrator``
y el servicio ``orchestrator/``.

Mensaje firmado (versión 1)::

    v1\\n<timestamp>\\n<nonce>\\n<MÉTODO>\\n<ruta>\\n<sha256 hex del cuerpo>

Cabeceras: ``X-Webdoo-Timestamp``, ``X-Webdoo-Nonce`` y
``X-Webdoo-Signature: v1=<hmac-sha256 hex>``. El receptor rechaza firmas de
más de ``MAX_SKEW`` segundos y nonces repetidos.
"""
import hashlib
import hmac
import secrets
import time

MAX_SKEW = 300
MIN_SECRET_BYTES = 32


def _message(timestamp, nonce, method, path, body):
    digest = hashlib.sha256(body or b'').hexdigest()
    return f'v1\n{timestamp}\n{nonce}\n{method.upper()}\n{path}\n{digest}'.encode()


def _key(secret):
    key = secret.encode() if isinstance(secret, str) else secret
    if len(key) < MIN_SECRET_BYTES:
        raise ValueError(f'the shared secret must have at least {MIN_SECRET_BYTES} bytes')
    return key


def sign(secret, method, path, body=b'', timestamp=None, nonce=None):
    """Cabeceras que firman la petición."""
    timestamp = str(int(timestamp if timestamp is not None else time.time()))
    nonce = nonce or secrets.token_hex(16)
    signature = hmac.new(_key(secret), _message(timestamp, nonce, method, path, body), hashlib.sha256).hexdigest()
    return {
        'X-Webdoo-Timestamp': timestamp,
        'X-Webdoo-Nonce': nonce,
        'X-Webdoo-Signature': f'v1={signature}',
    }


def verify(secret, method, path, body, headers, now=None, remember_nonce=None):
    """True si la firma es válida, reciente y su nonce no se ha visto.

    ``remember_nonce(nonce, expires)`` debe devolver False si el nonce ya se usó.
    """
    try:
        timestamp = int(headers.get('X-Webdoo-Timestamp', ''))
    except ValueError:
        return False
    nonce = headers.get('X-Webdoo-Nonce', '')
    signature = headers.get('X-Webdoo-Signature', '')
    now = int(now if now is not None else time.time())
    if abs(now - timestamp) > MAX_SKEW or not (16 <= len(nonce) <= 64) or not signature.startswith('v1='):
        return False
    expected = hmac.new(_key(secret), _message(str(timestamp), nonce, method, path, body), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature[3:]):
        return False
    if remember_nonce is not None and not remember_nonce(nonce, timestamp + MAX_SKEW):
        return False
    return True
