# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from . import tools
from . import models
from . import controllers


def _post_init_hook(env):
    env['webdoo.mcp.tool']._sync()
