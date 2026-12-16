# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from . import controllers, models, tools


def _post_init_hook(env):
    env['webdoo.mcp.tool']._sync()
