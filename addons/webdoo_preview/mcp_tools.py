# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.prompts import mcp_prompt
from odoo.addons.webdoo_mcp.tools import mcp_tool

HOW_TO_LOOK = (
    "Open the address in your own browser, first 1440 x 900 and then 390 x 844. Wait until it finishes loading and "
    "scroll to the end, because images and effects load on the way. Look at the whole page and then at each block you "
    "changed: text over images, cut text, sideways scrolling, and errors in the browser console. Repeat in each "
    "language. If you have no browser, or it cannot reach the site, say so to the person and check the page with the "
    "other website tools; never say that you have looked at a page when you have not.")
LINK_FIELDS = ['name', 'res_model', 'res_id', 'lang', 'user_id', 'create_date', 'expires', 'openings', 'last_opening',
               'state']


@mcp_tool('website_view_page', module='webdoo_preview', title="Look at a page",
          description="An address to look at a page in your own browser as a visitor sees it, and how to review it. "
                      "Published pages get their normal address; drafts and unpublished ones a temporary link (15 "
                      "minutes, 10 openings) that opens only that page. Needs permission to edit the page.",
          schema={'type': 'object', 'properties': {
              'page_id': {'type': 'integer', 'description': "website.page id"},
              'model': {'type': 'string', 'description': "Instead of page_id: product.template, or another model a module adds"},
              'record_id': {'type': 'integer', 'description': "Id of the record of that model"},
              'language': {'type': 'string', 'description': "e.g. es_CO; the website's default if omitted"}}})
def website_view_page(env, page_id=None, model=None, record_id=None, language=None):
    if bool(page_id) == bool(model and record_id):
        raise ValueError("give page_id, or model and record_id")
    if page_id:
        model, record_id = 'website.page', page_id
    return {**env['webdoo.preview.link'].share(model, record_id, language), 'how_to_look': HOW_TO_LOOK}


@mcp_tool('website_list_view_links', module='webdoo_preview', readonly=True, title="List viewing links",
          description="Temporary links created to see unpublished pages: who made them, when, and how often they were "
                      "opened. The address itself is only given when a link is created.",
          schema={'type': 'object', 'properties': {
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 20}}})
def website_list_view_links(env, limit=20):
    return {'links': env['webdoo.preview.link'].search([], limit=limit).read(LINK_FIELDS)}


@mcp_tool('website_cancel_view_links', module='webdoo_preview', title="Cancel viewing links",
          description="Stop temporary links at once: the given ones, or every active one you can see when no id is given.",
          schema={'type': 'object', 'properties': {'link_ids': {'type': 'array', 'items': {'type': 'integer'}}}})
def website_cancel_view_links(env, link_ids=None):
    Link = env['webdoo.preview.link']
    if link_ids is None:
        Link.action_cancel_all()
    else:
        Link.browse(link_ids).exists().action_cancel()
    return {'cancelled': link_ids if link_ids is not None else 'all'}


@mcp_prompt('webdoo_review_website', module='webdoo_preview', title="Review the website",
            description="Look at the pages in a browser, on desktop and phone, and report what is wrong.",
            arguments=[{'name': 'pages', 'description': "Which pages (optional, all if empty)", 'required': False}])
def prompt_review_website(env, pages=''):
    return (f"Review {pages or 'every page of this Webdoo website, drafts included'}. Find the pages with "
            f"website_list_pages and get the address of each one with website_view_page. {HOW_TO_LOOK} "
            "Finish with a list of what is wrong, page by page, and what you propose. Change nothing before the "
            "person agrees.")
