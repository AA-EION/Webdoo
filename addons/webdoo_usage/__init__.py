# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from . import models
from . import controllers

try:  # herramienta MCP, si webdoo_mcp está en el addons path
    from . import mcp_tools  # noqa: F401
except ImportError:
    pass
