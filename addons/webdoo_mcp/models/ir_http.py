# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging

from odoo import models
from odoo.tools.webdoo_mcp_policy import OWNER, is_reserved_path

_logger = logging.getLogger(__name__)


def _endpoint_module(endpoint):
    func = getattr(getattr(endpoint, 'func', endpoint), '__func__', None) or getattr(endpoint, 'func', endpoint)
    parts = (getattr(func, '__module__', '') or '').split('.')
    return parts[2] if parts[:2] == ['odoo', 'addons'] and len(parts) > 2 else ''


def only_webdoo_mcp(rules):
    """Drop the MCP routes that a module other than webdoo_mcp serves or overrides."""
    for url, endpoint in rules:
        if is_reserved_path(url) and _endpoint_module(endpoint) != OWNER:
            _logger.error("Route %s of module %s ignored: only the Webdoo MCP server (webdoo_mcp) serves "
                          "MCP; declare tools with @mcp_tool instead", url, _endpoint_module(endpoint))
            continue
        yield url, endpoint


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def _generate_routing_rules(self, modules, converters):
        # Webdoo has one MCP server: a module cannot serve or override its routes.
        return only_webdoo_mcp(super()._generate_routing_rules(modules, converters))
