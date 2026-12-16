# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from . import controllers, models

try:  # MCP tools, when webdoo_mcp is in the addons path
    from . import mcp_tools  # noqa: F401
except ImportError:
    pass
