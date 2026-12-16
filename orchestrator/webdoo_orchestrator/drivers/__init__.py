# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from .base import Driver


def make_driver(config):
    if config.mode == 'docker':
        from .docker import DockerDriver  # noqa: PLC0415
        return DockerDriver(config)
    from .systemd import SystemdDriver  # noqa: PLC0415
    return SystemdDriver(config)


__all__ = ['Driver', 'make_driver']
