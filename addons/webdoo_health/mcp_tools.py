# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('website_health_check', module='webdoo_health', readonly=True, title="Check the site health",
          description="What to fix on the website: SEO, image descriptions, heavy images, content loaded from "
                      "other servers, email and domain setup, default passwords, backups and updates. Each issue "
                      "has a level (error, warning, info), a category and, when it is about a page, its URL.",
          schema={'type': 'object', 'properties': {'website_id': {'type': 'integer'}}})
def website_health_check(env, website_id=None):
    website = env['website'].browse(website_id) if website_id else (env.website or env['website'].search([], limit=1))
    issues = env['webdoo.health']._run(website)
    env['webdoo.health']._store_summary(website, issues)
    return {'website': website.name, 'issues': issues,
            'errors': sum(i['level'] == 'error' for i in issues),
            'warnings': sum(i['level'] == 'warning' for i in issues)}
