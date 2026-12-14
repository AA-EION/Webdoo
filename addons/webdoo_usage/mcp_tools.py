# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('usage_report', module='webdoo_usage', readonly=True, title="Usage report",
          description="What this site uses (database, files, pages, users, visitors, page views) and its limits.")
def usage_report(env):
    if not env.user.has_group('base.group_system'):
        raise PermissionError("only administrators can see the usage report")
    return env['webdoo.usage']._report()
