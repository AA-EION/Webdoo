# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""MCP tools of webdoo_aeo. The answer-engine checks of a page come with
``seo_analyze_page`` (group 'aeo'); a written llms.txt is set with
``website_set_robots``."""
from odoo.fields import Domain

from .models.website import ANSWER_BOTS, TRAINING_BOTS
from .tools.markdown import html_to_markdown
from odoo.addons.webdoo_mcp.tools import mcp_tool
from odoo.addons.webdoo_mcp.tools.website import WEBSITE_ID, _website

SETTINGS = ('webdoo_aeo_llms_auto', 'webdoo_aeo_summary', 'webdoo_aeo_markdown', 'webdoo_aeo_block_training',
            'webdoo_aeo_block_answer')


@mcp_tool('aeo_get_settings', module='webdoo_aeo', readonly=True, title="Get the AI answer settings",
          description="Settings > Website for AI search and assistants: automatic llms.txt and llms-full.txt, the "
                      "summary that opens llms.txt, Markdown versions of pages (address + .md), and whether AI "
                      "training crawlers and AI answer engines are asked to stay away in robots.txt. "
                      "'llms_txt_written' says whether a hand-written llms.txt replaces the automatic one.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def aeo_get_settings(env, website_id=None):
    website = _website(env, website_id)
    values = {name: website[name] for name in SETTINGS}
    values.update(website_id=website.id, llms_txt_written=bool((website.llms_txt or '').strip()),
                  llms_txt_url=f'{website.get_base_url()}/llms.txt',
                  llms_full_txt_url=f'{website.get_base_url()}/llms-full.txt')
    return values


@mcp_tool('aeo_set_settings', module='webdoo_aeo', title="Change the AI answer settings",
          description="Change the settings of aeo_get_settings, as the Settings screen does. Blocking only asks "
                      "crawlers (robots.txt); blocking answer engines means ChatGPT search, Claude, Perplexity and "
                      "others will not cite the site.",
          schema={'type': 'object', 'properties': {
              'website_id': WEBSITE_ID,
              'webdoo_aeo_llms_auto': {'type': 'boolean'},
              'webdoo_aeo_summary': {'type': 'string'},
              'webdoo_aeo_markdown': {'type': 'boolean'},
              'webdoo_aeo_block_training': {'type': 'boolean'},
              'webdoo_aeo_block_answer': {'type': 'boolean'},
          }})
def aeo_set_settings(env, website_id=None, **values):
    website = _website(env, website_id)
    unknown = set(values) - set(SETTINGS)
    if unknown:
        msg = f"unknown settings: {sorted(unknown)}"
        raise ValueError(msg)
    settings = env['res.config.settings'].with_context(website_id=website.id).create({'website_id': website.id})
    settings.write(values)
    settings.execute()
    return aeo_get_settings(env, website.id)


@mcp_tool('aeo_list_ai_crawlers', module='webdoo_aeo', readonly=True, title="List AI crawlers",
          description="The AI crawlers Webdoo knows, by kind (answer: cite and link pages in answers; training: "
                      "collect pages to train models), with their company, what they do and whether the site "
                      "blocks them in robots.txt.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def aeo_list_ai_crawlers(env, website_id=None):
    website = _website(env, website_id)
    blocked = set(website._webdoo_aeo_blocked_bots())
    return {'crawlers': [
        {'user_agent': ua, 'company': company, 'purpose': purpose, 'kind': kind, 'blocked': ua in blocked}
        for kind, bots in (('answer', ANSWER_BOTS), ('training', TRAINING_BOTS))
        for ua, company, purpose in bots]}


@mcp_tool('aeo_preview_llms_txt', module='webdoo_aeo', readonly=True, title="Preview llms.txt",
          description="The llms.txt the site serves now (the hand-written one, or the automatic one built from the "
                      "published pages, blog posts, products and events).",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def aeo_preview_llms_txt(env, website_id=None):
    website = _website(env, website_id)
    website = website.with_context(website_id=website.id)
    return {'llms_txt': website._webdoo_aeo_llms_txt(),
            'source': 'written' if (website.llms_txt or '').strip() else
                      ('automatic' if website.webdoo_aeo_llms_auto else 'none')}


@mcp_tool('aeo_get_page_markdown', module='webdoo_aeo', readonly=True, title="Get a page as Markdown",
          description="The Markdown that AI assistants get for a page (its address + .md), built from the page's "
                      "saved content. Dynamic blocks (latest posts, products...) are filled in only on the live "
                      "site.",
          schema={'type': 'object', 'properties': {
              'page_id': {'type': 'integer'}, 'url': {'type': 'string'}, 'website_id': WEBSITE_ID}})
def aeo_get_page_markdown(env, page_id=None, url=None, website_id=None):
    website = _website(env, website_id)
    Page = env['website.page'].with_context(website_id=website.id)
    if page_id:
        page = Page.browse(page_id).exists()
    elif url:
        page = Page.search(website.website_domain() & Domain('url', '=', url), limit=1)
    else:
        msg = "give page_id or url"
        raise ValueError(msg)
    if not page:
        msg = "page not found"
        raise ValueError(msg)
    page.check_access('read')
    base_url = website.get_base_url()
    return {'url': f"{base_url}{'/index' if page.url == '/' else page.url.rstrip('/')}.md",
            'markdown': html_to_markdown(page.view_id.sudo().arch_db or '', base_url,
                                         title=page.website_meta_title or page.name)}
