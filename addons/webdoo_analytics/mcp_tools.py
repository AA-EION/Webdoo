# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('website_visit_stats', module='webdoo_analytics', readonly=True, title="Visit statistics",
          description="Page views and unique visitors of the last N days compared with the N days before, "
                      "top pages, sources and devices. Counted without cookies.",
          schema={'type': 'object', 'properties': {
              'days': {'type': 'integer', 'minimum': 1, 'maximum': 366, 'default': 7},
              'website_id': {'type': 'integer'}}})
def website_visit_stats(env, days=7, website_id=None):
    website = env['website'].browse(website_id) if website_id else (env.website or env['website'].search([], limit=1))
    return dict(env['webdoo.analytics.hit']._stats(website, days), website=website.name, days=days)
