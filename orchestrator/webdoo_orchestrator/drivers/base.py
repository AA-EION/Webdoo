# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.


class Driver:
    """Lo único que el motor puede pedirle al sistema que corre Webdoo."""

    def __init__(self, config):
        self.config = config

    def stop_web(self):
        raise NotImplementedError

    def start_web(self):
        raise NotImplementedError

    def run_odoo(self, args, series=None, upgrade=False, timeout=6 * 3600, version=None, release=None,
                 command=None):
        """Corre ``odoo-bin <args> --stop-after-init`` con el código de ``series``.

        ``upgrade=True`` usa el código con OpenUpgrade de esa serie;
        ``version`` (20.0.N) usa el código de esa versión.
        ``command`` runs that ``odoo-bin`` command (``neutralize``) instead of the server.
        Devuelve la salida (texto); lanza ``RuntimeError`` si falla.
        """
        raise NotImplementedError

    def has_series(self, series, upgrade=False):
        raise NotImplementedError

    def switch_series(self, series):
        """Hace que el servicio web use el código de ``series`` (sin arrancarlo)."""
        raise NotImplementedError

    # Versiones dentro de una serie (20.0.N).
    def has_version(self, version, release=None):
        raise NotImplementedError

    def prepare_version(self, version, release=None):
        """Deja disponible el código de ``version`` (bajar la imagen o el tarball)."""
        raise NotImplementedError

    def switch_version(self, version, release=None):
        """Hace que el servicio web use ``version`` (sin arrancarlo)."""
        raise NotImplementedError

    def web_image(self):
        """Lo que corre ahora el servicio web (imagen o carpeta de versión)."""
        raise NotImplementedError

    def self_update(self, wait=90):
        return False

    def cleanup_self(self):
        return None

    def cleanup_jobs(self):
        """Stop the odoo-bin runs an interrupted orchestrator left behind."""

    def cleanup_versions(self, keep):
        """Borra el código de las versiones más viejas que todas las de ``keep``."""
        return

    def restart_self(self):
        """Tras cambiar de versión: el orquestador pasa al código nuevo si viaja con él."""
        return
