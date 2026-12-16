# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('usage_report', module='webdoo_usage', readonly=True, title="Usage report",
          description="What this site uses (database, files, pages, users, visitors, page views) and its limits.")
def usage_report(env):
    if not env.user.has_group('base.group_system'):
        raise PermissionError("only administrators can see the usage report")
    return env['webdoo.usage']._report()


@mcp_tool('usage_set_limit', module='webdoo_usage', gates=('users',), title="Set a usage limit",
          description="Limit what this site may use: db_mb, filestore_mb, pages, internal_users, portal_users, "
                      "visitors_30d, pageviews_30d or modules. value 0 removes the limit. A hard limit refuses "
                      "new pages, users or files past it; otherwise administrators are only warned.",
          schema={'type': 'object', 'required': ['metric', 'value'], 'properties': {
              'metric': {'type': 'string', 'enum': ['db_mb', 'filestore_mb', 'pages', 'internal_users',
                                                    'portal_users', 'visitors_30d', 'pageviews_30d', 'modules']},
              'value': {'type': 'number', 'minimum': 0}, 'hard': {'type': 'boolean', 'default': False}}})
def usage_set_limit(env, metric, value, hard=False):
    Limit = env['webdoo.usage.limit']
    limit = Limit.search([('metric', '=', metric)], limit=1)
    if limit:
        limit.write({'value': value, 'hard': hard})
    else:
        Limit.create({'metric': metric, 'value': value, 'hard': hard})
    return env['webdoo.usage']._report()
