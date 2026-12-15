# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas del constructor de sitios."""
import base64
import binascii

from odoo.fields import Domain
from odoo.tools.binary import BinaryBytes

from . import mcp_tool

PAGE_FIELDS = ['name', 'url', 'is_published', 'website_id', 'view_id', 'website_indexed',
               'website_meta_title', 'website_meta_description', 'website_meta_keywords',
               'visibility', 'write_date']
PAGE_PROPERTIES = {'name', 'url', 'is_published', 'website_indexed',
                   'website_meta_title', 'website_meta_description', 'website_meta_keywords',
                   'website_meta_og_img', 'visibility'}
WEBSITE_SETTINGS = {'name', 'domain', 'default_lang_id', 'language_ids', 'company_id',
                    'social_facebook', 'social_twitter', 'social_linkedin', 'social_youtube',
                    'social_instagram', 'social_github', 'social_tiktok', 'cookies_bar',
                    'auth_signup_uninvited', 'homepage_url', 'auto_redirect_lang', 'cookie_policy_id',
                    'block_third_party_domains', 'custom_blocked_third_party_domains',
                    'google_analytics_key', 'google_search_console', 'google_maps_api_key',
                    'plausible_shared_key', 'plausible_site', 'cdn_activated', 'cdn_url', 'cdn_filters',
                    'header_search_type', 'header_search_order_by', 'header_search_limit',
                    'specific_user_account'}
# Ajustes que son claves de servicios de terceros.
SECRET_SETTINGS = {'google_maps_api_key', 'plausible_shared_key'}
MAX_IMAGE_BYTES = 20 * 1024 * 1024
IMAGE_TYPES = {'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'image/svg+xml'}


def _website(env, website_id=None):
    if website_id:
        website = env['website'].browse(website_id).exists()
    else:
        website = env.website or env['website'].search([], limit=1)
    if not website:
        raise ValueError("website not found")
    website.check_access('read')
    return website


WEBSITE_ID = {'type': 'integer', 'description': 'Website id; the default website if omitted'}


@mcp_tool('website_list_pages', readonly=True, title="List pages",
          description="Pages of the website with their URL, publication and SEO fields.",
          schema={'type': 'object', 'properties': {
              'website_id': WEBSITE_ID,
              'search': {'type': 'string'},
          }})
def website_list_pages(env, website_id=None, search=None):
    website = _website(env, website_id)
    domain = website.website_domain()
    if search:
        domain &= Domain('name', 'ilike', search) | Domain('url', 'ilike', search)
    pages = env['website.page'].search(domain, order='url')
    return {'website_id': website.id, 'pages': pages.read(PAGE_FIELDS)}


@mcp_tool('website_get_page', readonly=True, title="Get a page",
          description="A page with its QWeb architecture (the HTML the editor changes).",
          schema={'type': 'object', 'required': ['page_id'], 'properties': {
              'page_id': {'type': 'integer'},
          }})
def website_get_page(env, page_id):
    page = env['website.page'].browse(page_id)
    data = page.read(PAGE_FIELDS)[0]
    data['arch'] = page.view_id.arch
    data['menus'] = page.menu_ids.read(['name', 'url', 'parent_id', 'sequence'])
    return data


@mcp_tool('website_create_page', title="Create a page",
          description="Create an empty page, optionally with HTML sections and a menu entry.",
          schema={'type': 'object', 'required': ['name'], 'properties': {
              'name': {'type': 'string'},
              'add_menu': {'type': 'boolean'},
              'sections_html': {'type': 'string', 'description': '<section> elements placed in the page body'},
              'website_id': WEBSITE_ID,
          }}, dynamic_gates=lambda env, args: {'code'} if args.get('sections_html') else set())
def website_create_page(env, name, add_menu=False, sections_html=None, website_id=None):
    website = _website(env, website_id)
    result = website.with_context(website_id=website.id).new_page(
        name=name, add_menu=add_menu, sections_arch=sections_html or None)
    return {'page_id': result.get('page_id'), 'view_id': result.get('view_id'), 'url': result['url']}


@mcp_tool('website_set_page_content', gates=('code',), title="Replace a page's content",
          description="Replace the QWeb architecture of a page. QWeb is rendered on the server, "
                      "so this needs the 'code' permission.",
          schema={'type': 'object', 'required': ['page_id', 'arch'], 'properties': {
              'page_id': {'type': 'integer'},
              'arch': {'type': 'string'},
          }})
def website_set_page_content(env, page_id, arch):
    page = env['website.page'].browse(page_id)
    page.view_id.with_context(website_id=page.website_id.id).write({'arch': arch})
    return {'page_id': page.id, 'view_id': page.view_id.id}


@mcp_tool('website_set_page_properties', title="Set page properties",
          description="Name, URL, publication, indexing and SEO metadata of a page.",
          schema={'type': 'object', 'required': ['page_id', 'values'], 'properties': {
              'page_id': {'type': 'integer'},
              'values': {'type': 'object', 'description': ', '.join(sorted(PAGE_PROPERTIES))},
          }})
def website_set_page_properties(env, page_id, values):
    unknown = set(values) - PAGE_PROPERTIES
    if unknown:
        raise ValueError(f"not page properties: {sorted(unknown)}")
    page = env['website.page'].browse(page_id)
    page.write(values)
    return page.read(PAGE_FIELDS)[0]


@mcp_tool('website_delete_page', gates=('irreversible',), title="Delete a page",
          description="Delete a page, its view and its menu entries.",
          schema={'type': 'object', 'required': ['page_id'], 'properties': {'page_id': {'type': 'integer'}}})
def website_delete_page(env, page_id):
    page = env['website.page'].browse(page_id).exists()
    url = page.url
    page.menu_ids.unlink()
    page.unlink()
    return {'deleted': page_id, 'url': url}


@mcp_tool('website_list_menus', readonly=True, title="List menus",
          description="The website's menu tree.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def website_list_menus(env, website_id=None):
    website = _website(env, website_id)
    menus = env['website.menu'].search([('website_id', '=', website.id)], order='parent_path, sequence')
    return {'menus': menus.read(['name', 'url', 'parent_id', 'sequence', 'new_window', 'page_id'])}


@mcp_tool('website_save_menu', title="Create or update a menu entry",
          description="Create a menu entry (no menu_id) or update one.",
          schema={'type': 'object', 'required': ['name'], 'properties': {
              'menu_id': {'type': 'integer'},
              'name': {'type': 'string'},
              'url': {'type': 'string'},
              'parent_id': {'type': 'integer'},
              'sequence': {'type': 'integer'},
              'new_window': {'type': 'boolean'},
              'website_id': WEBSITE_ID,
          }})
def website_save_menu(env, name, menu_id=None, url=None, parent_id=None, sequence=None, new_window=None, website_id=None):
    website = _website(env, website_id)
    values = {'name': name}
    for key, value in (('url', url), ('parent_id', parent_id), ('sequence', sequence), ('new_window', new_window)):
        if value is not None:
            values[key] = value
    if menu_id:
        menu = env['website.menu'].browse(menu_id)
        menu.write(values)
    else:
        values.setdefault('parent_id', website.menu_id.id)
        menu = env['website.menu'].create(dict(values, website_id=website.id))
    return menu.read(['name', 'url', 'parent_id', 'sequence', 'new_window'])[0]


@mcp_tool('website_upload_image', gates=('files',), title="Upload an image",
          description="Upload an image to the media library. Returns its public URL.",
          schema={'type': 'object', 'required': ['name', 'data_base64', 'mimetype'], 'properties': {
              'name': {'type': 'string'},
              'data_base64': {'type': 'string'},
              'mimetype': {'type': 'string', 'enum': sorted(IMAGE_TYPES)},
          }})
def website_upload_image(env, name, data_base64, mimetype):
    try:
        data = base64.b64decode(data_base64, validate=True)
    except binascii.Error as e:
        raise ValueError("data_base64 is not valid base64") from e
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("image larger than 20 MB")
    attachment = env['ir.attachment'].create({
        'name': name, 'raw': BinaryBytes(data), 'mimetype': mimetype, 'public': True,
        'res_model': 'ir.ui.view', 'res_id': 0,
    })
    attachment.generate_access_token()
    return {'id': attachment.id, 'url': attachment.image_src or f'/web/image/{attachment.id}'}


@mcp_tool('website_get_settings', readonly=True, title="Get website settings",
          description="Name, domain, languages, social links and other settings of a website.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def website_get_settings(env, website_id=None):
    website = _website(env, website_id)
    names = [name for name in sorted(WEBSITE_SETTINGS - SECRET_SETTINGS) if name in website._fields]
    data = website.read(names)[0]
    for name in SECRET_SETTINGS & set(website._fields):
        data[name + '_set'] = bool(website[name])
    return data


@mcp_tool('website_set_settings', title="Change website settings",
          dynamic_gates=lambda env, args: {'secrets'} if set((args.get('values') or {})) & SECRET_SETTINGS else set(),
          description="Change name, domain, languages, social links, cookie bar, blocking of third-party "
                      "embeds, analytics, CDN, header search and other settings of a website.",
          schema={'type': 'object', 'required': ['values'], 'properties': {
              'values': {'type': 'object', 'description': ', '.join(sorted(WEBSITE_SETTINGS))},
              'website_id': WEBSITE_ID,
          }})
def website_set_settings(env, values, website_id=None):
    unknown = set(values) - WEBSITE_SETTINGS
    if unknown:
        raise ValueError(f"not website settings: {sorted(unknown)}")
    website = _website(env, website_id)
    website.write(values)
    return website_get_settings(env, website.id)


@mcp_tool('website_get_custom_code', readonly=True, title="Get custom code",
          description="Custom <head> and end-of-body code of a website.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def website_get_custom_code(env, website_id=None):
    website = _website(env, website_id)
    return {'head': website.custom_code_head or '', 'footer': website.custom_code_footer or ''}


@mcp_tool('website_set_custom_code', gates=('code',), title="Set custom code",
          description="Replace the custom <head> and/or end-of-body code (scripts, analytics).",
          schema={'type': 'object', 'properties': {
              'head': {'type': 'string'},
              'footer': {'type': 'string'},
              'website_id': WEBSITE_ID,
          }})
def website_set_custom_code(env, head=None, footer=None, website_id=None):
    website = _website(env, website_id)
    values = {}
    if head is not None:
        values['custom_code_head'] = head
    if footer is not None:
        values['custom_code_footer'] = footer
    website.write(values)
    return website_get_custom_code(env, website.id)
