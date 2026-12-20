# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('website_list_form_submissions', module='webdoo_forms', readonly=True,
          title="List form submissions",
          description="Messages sent through the website forms, newest first, with every answer.",
          schema={'type': 'object', 'properties': {
              'unread_only': {'type': 'boolean', 'default': False},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200, 'default': 20}}})
def website_list_form_submissions(env, unread_only=False, limit=20):
    domain = [('is_read', '=', False)] if unread_only else []
    subs = env['webdoo.form.submission'].search(domain, limit=limit)
    return {'submissions': [s._as_dict() for s in subs],
            'unread': env['webdoo.form.submission'].search_count([('is_read', '=', False)])}


@mcp_tool('website_mark_form_submissions_read', module='webdoo_forms', title="Mark form submissions as read",
          description="Mark form submissions as read once they were handled.",
          schema={'type': 'object', 'properties': {'ids': {'type': 'array', 'items': {'type': 'integer'}}},
                  'required': ['ids']})
def website_mark_form_submissions_read(env, ids):
    subs = env['webdoo.form.submission'].browse(ids).exists()
    subs.action_mark_read()
    return {'marked': subs.ids}
