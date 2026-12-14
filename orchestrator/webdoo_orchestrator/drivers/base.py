# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.


class Driver:
    """Lo único que el motor puede pedirle al sistema que corre Webdoo."""

    def __init__(self, config):
        self.config = config

    def stop_web(self):
        raise NotImplementedError

    def start_web(self):
        raise NotImplementedError

    def run_odoo(self, args, series=None, upgrade=False, timeout=6 * 3600):
        """Corre ``odoo-bin <args> --stop-after-init`` con el código de ``series``.

        ``upgrade=True`` usa el código con OpenUpgrade de esa serie.
        Devuelve la salida (texto); lanza ``RuntimeError`` si falla.
        """
        raise NotImplementedError


    def has_series(self, series, upgrade=False):
        raise NotImplementedError

    def switch_series(self, series):
        """Hace que el servicio web use el código de ``series`` (sin arrancarlo)."""
        raise NotImplementedError
