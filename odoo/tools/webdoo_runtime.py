# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Cómo corre esta instancia de Webdoo y cómo llegar a su orquestador.

Variables de entorno (las fija el orquestador al arrancar la instancia):

``WEBDOO_RUNTIME``
    ``docker``, ``local`` (servicio systemd) o ``dev`` (desarrollo, sin
    orquestador). Si falta, se detecta un contenedor por ``/.dockerenv`` o
    ``/run/.containerenv``; si no, ``dev``.
``WEBDOO_INSTANCE``
    Nombre de la instancia en el orquestador.
``WEBDOO_ORCHESTRATOR_URL`` / ``WEBDOO_ORCHESTRATOR_TOKEN``
    Dirección del orquestador y secreto compartido para firmar las peticiones.
``WEBDOO_OUTBOX``
    Carpeta donde Webdoo deja los paquetes y respaldos para el orquestador
    (por defecto ``/var/lib/webdoo/outbox``). Es la única carpeta compartida
    en la que Webdoo escribe y el orquestador lee.

En ``docker`` y ``local`` Webdoo nunca escribe sobre su propio código ni sobre
sus módulos: todo cambio de código lo aplica el orquestador.
"""
import os

RUNTIMES = ('docker', 'local', 'dev')


def runtime():
    value = os.environ.get('WEBDOO_RUNTIME', '').strip().lower()
    if value in RUNTIMES:
        return value
    if os.path.exists('/.dockerenv') or os.path.exists('/run/.containerenv'):
        return 'docker'
    return 'dev'


def is_managed():
    """True si un orquestador gestiona el código de esta instancia."""
    return runtime() in ('docker', 'local')


def instance_name():
    return os.environ.get('WEBDOO_INSTANCE', '')


def orchestrator_url():
    return os.environ.get('WEBDOO_ORCHESTRATOR_URL', '').rstrip('/')


def orchestrator_token():
    return os.environ.get('WEBDOO_ORCHESTRATOR_TOKEN', '')


def outbox_path():
    return os.environ.get('WEBDOO_OUTBOX', '/var/lib/webdoo/outbox')
