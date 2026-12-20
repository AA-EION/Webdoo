# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""MCP tools of webdoo_seo.

Meta titles, descriptions, keywords and indexing are set with
``website_set_page_properties`` (webdoo_mcp), redirects with
``website_save_redirect`` and site checks with ``website_health_check``:
these tools only cover what this module adds.
"""
from odoo.fields import Domain

from .models.website import ORGANIZATION_TYPES
from odoo.addons.webdoo_mcp.tools import mcp_tool
from odoo.addons.webdoo_mcp.tools.website import WEBSITE_ID, _website

SETTINGS = ('webdoo_seo_auto_description', 'webdoo_seo_faq_schema', 'webdoo_seo_organization_type',
            'webdoo_seo_organization_description', 'webdoo_seo_same_as', 'webdoo_seo_indexnow')
RECORD = {
    'page_id': {'type': 'integer', 'description': "A page (website.page id), as website_list_pages returns it"},
    'url': {'type': 'string', 'description': "Or the page's URL, e.g. /about-us"},
    'model': {'type': 'string', 'description': "Or any record with SEO fields: blog.post, product.template, "
                                               "event.event..."},
    'record_id': {'type': 'integer'},
    'website_id': WEBSITE_ID,
}


def _record(env, page_id=None, url=None, model=None, record_id=None, website_id=None):
    website = _website(env, website_id)
    env = env(context=dict(env.context, website_id=website.id))
    if model:
        if model not in env or 'website_meta_title' not in env[model]._fields:
            msg = f"{model} has no SEO fields"
            raise ValueError(msg)
        record = env[model].browse(record_id or 0).exists()
    elif page_id:
        record = env['website.page'].browse(page_id).exists()
    elif url:
        record = env['website.page'].search(website.website_domain() & Domain('url', '=', url), limit=1)
    else:
        msg = "give page_id, url, or model and record_id"
        raise ValueError(msg)
    if not record:
        msg = "record not found"
        raise ValueError(msg)
    record.check_access('read')
    return website, record


@mcp_tool('seo_analyze_page', module='webdoo_seo', readonly=True, title="Analyze a page for SEO",
          description="The content analysis of the Optimize SEO dialog for a page or any record with SEO fields: "
                      "focus keyphrase (in URL, first paragraph, image descriptions, density), title and "
                      "description length, readability (length, sentences, paragraphs, sections, heading order), "
                      "links and, with webdoo_aeo, answer-engine checks. Each check has a status (good, improve, "
                      "problem), a group and a message; the score is 0-100. 'structured_data' lists the Schema.org "
                      "types the page gives search engines. The keyphrase defaults to the first meta keyword.",
          schema={'type': 'object', 'properties': dict(RECORD, keyphrase={'type': 'string'})})
def seo_analyze_page(env, keyphrase=None, **where):
    website, record = _record(env, **where)
    return dict(env['webdoo.seo.analysis'].with_context(website_id=website.id)._analyze(record, keyphrase=keyphrase),
                model=record._name, record_id=record.id)


@mcp_tool('seo_get_structured_data', module='webdoo_seo', readonly=True, title="Get the structured data of a page",
          description="The Schema.org JSON-LD that a page gives search and answer engines (organization, website, "
                      "page, FAQ, breadcrumb, and product, post or event schemas of those apps).",
          schema={'type': 'object', 'properties': RECORD})
def seo_get_structured_data(env, **where):
    website, record = _record(env, **where)
    record = record.with_context(website_id=website.id)
    return {'model': record._name, 'record_id': record.id,
            'schemas': record._get_jsonld_dict(is_detail_page=True) if hasattr(record, '_get_jsonld_dict') else []}


@mcp_tool('seo_get_settings', module='webdoo_seo', readonly=True, title="Get the SEO settings",
          description="Settings > Website > SEO of this module: automatic descriptions, FAQ blocks as FAQPage, who "
                      "publishes the site (type, presentation, other profiles; the company's social links are "
                      "added) and IndexNow. Also the profiles search engines get (same_as) and the organization "
                      "types allowed.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def seo_get_settings(env, website_id=None):
    website = _website(env, website_id)
    values = {name: website[name] for name in SETTINGS}
    values.update(website_id=website.id, same_as=website._webdoo_seo_same_as(),
                  organization_types=[code for code, _label in ORGANIZATION_TYPES],
                  indexnow_ready=bool(website._webdoo_seo_indexnow_host()))
    return values


@mcp_tool('seo_set_settings', module='webdoo_seo', title="Change the SEO settings",
          description="Change the settings of seo_get_settings, as the Settings screen does. Turning IndexNow on "
                      "creates the site's key; it needs the website domain.",
          schema={'type': 'object', 'properties': {
              'website_id': WEBSITE_ID,
              'webdoo_seo_auto_description': {'type': 'boolean'},
              'webdoo_seo_faq_schema': {'type': 'boolean'},
              'webdoo_seo_organization_type': {'type': 'string', 'enum': [c for c, _l in ORGANIZATION_TYPES]},
              'webdoo_seo_organization_description': {'type': 'string'},
              'webdoo_seo_same_as': {'type': 'string', 'description': "One URL per line"},
              'webdoo_seo_indexnow': {'type': 'boolean'},
          }})
def seo_set_settings(env, website_id=None, **values):
    website = _website(env, website_id)
    unknown = set(values) - set(SETTINGS)
    if unknown:
        msg = f"unknown settings: {sorted(unknown)}"
        raise ValueError(msg)
    settings = env['res.config.settings'].with_context(website_id=website.id).create({'website_id': website.id})
    settings.write(values)
    settings.execute()
    return seo_get_settings(env, website.id)


@mcp_tool('seo_list_not_found', module='webdoo_seo', readonly=True, title="List pages not found",
          description="Addresses that visitors or search engines asked for and that do not exist (Website > "
                      "Configuration > Pages not found), most visited first, with the site that linked to them. "
                      "Redirect them with seo_redirect_not_found.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID,
                                                   'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500}}})
def seo_list_not_found(env, website_id=None, limit=100):
    website = _website(env, website_id)
    rows = env['webdoo.seo.not_found'].search([('website_id', '=', website.id)], limit=limit)
    return {'website_id': website.id,
            'not_found': rows.read(['url', 'hits', 'referrer', 'first_seen', 'last_seen'])}


@mcp_tool('seo_redirect_not_found', module='webdoo_seo', title="Redirect a page not found",
          description="Create the redirect for a missing address, as the Redirect button of Pages not found does "
                      "(a website.rewrite). The address then leaves the list.",
          schema={'type': 'object', 'required': ['not_found_id', 'url_to'], 'properties': {
              'not_found_id': {'type': 'integer'},
              'url_to': {'type': 'string', 'description': "Where to send visitors, e.g. /contactus"},
              'redirect_type': {'type': 'string', 'enum': ['301', '302'], 'default': '301',
                                'description': "301 permanent (default), 302 temporary"},
          }})
def seo_redirect_not_found(env, not_found_id, url_to, redirect_type='301'):
    row = env['webdoo.seo.not_found'].browse(not_found_id).exists()
    if not row:
        msg = "not found entry not found"
        raise ValueError(msg)
    rewrite = row._create_redirect(url_to, redirect_type)
    return {'redirect_id': rewrite.id, 'url_from': rewrite.url_from, 'url_to': rewrite.url_to}


@mcp_tool('seo_dismiss_not_found', module='webdoo_seo', gates=('irreversible',), title="Dismiss pages not found",
          description="Remove entries from Pages not found without redirecting them (e.g. bots probing old "
                      "software). They come back if they are visited again.",
          schema={'type': 'object', 'required': ['not_found_ids'], 'properties': {
              'not_found_ids': {'type': 'array', 'items': {'type': 'integer'}}}})
def seo_dismiss_not_found(env, not_found_ids):
    rows = env['webdoo.seo.not_found'].browse(not_found_ids).exists()
    count = len(rows)
    rows.unlink()
    return {'removed': count}


@mcp_tool('seo_indexnow_submit', module='webdoo_seo', title="Notify search engines (IndexNow)",
          description="Tell IndexNow engines (Bing, Yandex, Naver, Seznam...) that pages changed, e.g. after "
                      "editing an already published page. Publishing a page notifies them already. Needs IndexNow "
                      "on (seo_set_settings) and the website domain.",
          schema={'type': 'object', 'required': ['urls'], 'properties': {
              'urls': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 10000,
                       'description': "Paths (/about-us) or full URLs of this site"},
              'website_id': WEBSITE_ID}})
def seo_indexnow_submit(env, urls, website_id=None):
    website = _website(env, website_id)
    website.check_access('write')
    host = website._webdoo_seo_indexnow_host()
    if not website.webdoo_seo_indexnow or not host:
        msg = "IndexNow is off, or the website has no domain"
        raise ValueError(msg)
    paths = [u for u in urls if u.startswith(('/', f'https://{host}/'))]
    payload = website._webdoo_seo_indexnow_submit(paths)
    return {'submitted': len(payload['urlList']) if payload else 0, 'host': host}
