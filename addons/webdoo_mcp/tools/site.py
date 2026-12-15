# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas del sitio: idiomas, traducciones, redirecciones, medios, robots.txt y llms.txt."""
from odoo.fields import Domain

from . import mcp_tool
from .website import WEBSITE_ID, _website

REWRITE_FIELDS = ['name', 'url_from', 'url_to', 'redirect_type', 'active', 'website_id', 'sequence']
MEDIA_FIELDS = ['name', 'mimetype', 'file_size', 'image_width', 'image_height', 'description',
                'public', 'create_date', 'res_model']


# -- Idiomas ---------------------------------------------------------------

@mcp_tool('website_list_languages', readonly=True, title="Languages",
          description="Languages of the website, the default one, and every language that can be added "
                      "(all of them ship with Webdoo; nothing is downloaded).",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID,
                                                   'available': {'type': 'boolean', 'default': False,
                                                                 'description': 'Also list languages not installed'}}})
def website_list_languages(env, website_id=None, available=False):
    website = _website(env, website_id)
    result = {
        'default': website.default_lang_id.code,
        'website': website.language_ids.read(['code', 'name', 'url_code', 'direction']),
        'installed': [code for code, _name in env['res.lang'].get_installed()],
    }
    if available:
        result['available'] = env['res.lang'].with_context(active_test=False).search_read(
            [('active', '=', False)], ['code', 'name'])
    return result


@mcp_tool('website_add_language', title="Add a language",
          description="Install a language (its translations come with Webdoo) and add it to the website, "
                      "optionally as the default language.",
          schema={'type': 'object', 'required': ['code'], 'properties': {
              'code': {'type': 'string', 'description': 'e.g. es_CO, fr_FR, pt_BR'},
              'default': {'type': 'boolean', 'default': False}, 'website_id': WEBSITE_ID}})
def website_add_language(env, code, default=False, website_id=None):
    website = _website(env, website_id)
    lang = env['res.lang'].with_context(active_test=False).search([('code', '=', code)], limit=1)
    if not lang:
        raise ValueError(f"unknown language {code!r}")
    if not lang.active:
        env['base.language.install'].create({'lang_ids': [(6, 0, lang.ids)], 'overwrite': False}).lang_install()
    values = {'language_ids': [(4, lang.id)]}
    if default:
        values['default_lang_id'] = lang.id
    website.write(values)
    return website_list_languages(env, website.id)


@mcp_tool('website_remove_language', title="Remove a language from the website",
          description="Stop offering a language on the website (its translations are kept).",
          schema={'type': 'object', 'required': ['code'], 'properties': {'code': {'type': 'string'},
                                                                          'website_id': WEBSITE_ID}})
def website_remove_language(env, code, website_id=None):
    website = _website(env, website_id)
    lang = website.language_ids.filtered(lambda l: l.code == code)
    if not lang:
        raise ValueError(f"{code!r} is not a language of this website")
    if lang == website.default_lang_id:
        raise ValueError("this is the default language; choose another default first")
    website.write({'language_ids': [(3, lang.id)]})
    return website_list_languages(env, website.id)


# -- Traducciones ------------------------------------------------------------

def _translatable(env, page_id=None, model=None, record_id=None, field=None):
    if page_id:
        page = env['website.page'].browse(page_id).exists()
        if not page:
            raise ValueError(f"page {page_id} not found")
        return page.view_id, 'arch_db'
    if not (model and record_id and field):
        raise ValueError("give page_id, or model, record_id and field")
    record = env[model].browse(record_id).exists()
    if not record or field not in record._fields or not record._fields[field].translate:
        raise ValueError(f"{model}.{field} is not a translatable field of an existing record")
    return record, field


@mcp_tool('website_get_translations', readonly=True, title="Get translations",
          description="Every text of a page (or of a translatable field of any record, like a product name or a "
                      "blog post) with its translation in each language. Untranslated terms have value equal to "
                      "the source.",
          schema={'type': 'object', 'properties': {
              'page_id': {'type': 'integer'}, 'model': {'type': 'string'}, 'record_id': {'type': 'integer'},
              'field': {'type': 'string'},
              'langs': {'type': 'array', 'items': {'type': 'string'}}}})
def website_get_translations(env, page_id=None, model=None, record_id=None, field=None, langs=None):
    record, field_name = _translatable(env, page_id, model, record_id, field)
    record.check_access('read')
    translations, context = record.get_field_translations(field_name, langs=langs)
    return {'model': record._name, 'id': record.id, 'field': field_name, 'translations': translations,
            'type': context.get('translation_type')}


@mcp_tool('website_set_translations', title="Translate",
          description="Write translations. For a page or an HTML field, give {lang: {source term: translated "
                      "term}} with the source terms from website_get_translations; for a plain field, "
                      "{lang: translated value}.",
          schema={'type': 'object', 'required': ['translations'], 'properties': {
              'page_id': {'type': 'integer'}, 'model': {'type': 'string'}, 'record_id': {'type': 'integer'},
              'field': {'type': 'string'}, 'translations': {'type': 'object'}}})
def website_set_translations(env, translations, page_id=None, model=None, record_id=None, field=None):
    record, field_name = _translatable(env, page_id, model, record_id, field)
    record.check_access('write')
    installed = {code for code, _name in env['res.lang'].get_installed()}
    unknown = set(translations) - installed
    if unknown:
        raise ValueError(f"languages not installed: {sorted(unknown)}")
    record.update_field_translations(field_name, translations)
    return {'model': record._name, 'id': record.id, 'field': field_name, 'langs': sorted(translations)}


# -- Redirecciones -------------------------------------------------------------

@mcp_tool('website_list_redirects', readonly=True, title="Redirects",
          description="URL redirects and rewrites (301, 302, 308) and URLs answered with 404.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def website_list_redirects(env, website_id=None):
    website = _website(env, website_id)
    rewrites = env['website.rewrite'].with_context(active_test=False).search(
        ['|', ('website_id', '=', False), ('website_id', '=', website.id)], order='sequence, id')
    return {'redirects': rewrites.read(REWRITE_FIELDS)}


@mcp_tool('website_save_redirect', title="Create or change a redirect",
          description="Send visitors of one URL to another. 301 permanent, 302 temporary, 308 rename a route "
                      "(both answer), 404 hide a URL.",
          schema={'type': 'object', 'required': ['url_from'], 'properties': {
              'redirect_id': {'type': 'integer'}, 'url_from': {'type': 'string'}, 'url_to': {'type': 'string'},
              'redirect_type': {'type': 'string', 'enum': ['301', '302', '308', '404'], 'default': '301'},
              'name': {'type': 'string'}, 'active': {'type': 'boolean'}, 'website_id': WEBSITE_ID}})
def website_save_redirect(env, url_from, url_to=None, redirect_type='301', name=None, active=None,
                          redirect_id=None, website_id=None):
    website = _website(env, website_id)
    values = {'url_from': url_from, 'url_to': url_to or False, 'redirect_type': redirect_type,
              'name': name or url_from, 'website_id': website.id}
    if active is not None:
        values['active'] = active
    if redirect_id:
        record = env['website.rewrite'].browse(redirect_id).exists()
        if not record:
            raise ValueError(f"redirect {redirect_id} not found")
        record.write(values)
    else:
        record = env['website.rewrite'].create(values)
    return record.read(REWRITE_FIELDS)[0]


@mcp_tool('website_delete_redirect', gates=('irreversible',), title="Delete a redirect",
          description="Delete a redirect.",
          schema={'type': 'object', 'required': ['redirect_id'], 'properties': {'redirect_id': {'type': 'integer'}}})
def website_delete_redirect(env, redirect_id):
    record = env['website.rewrite'].browse(redirect_id).exists()
    record.unlink()
    return {'deleted': redirect_id}


# -- Medios ------------------------------------------------------------------

@mcp_tool('website_list_media', readonly=True, title="Media library",
          description="Images, documents and videos uploaded to the website, newest first.",
          schema={'type': 'object', 'properties': {
              'search': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['image', 'document', 'all'],
                                                     'default': 'image'},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200, 'default': 50},
              'offset': {'type': 'integer', 'minimum': 0}, 'website_id': WEBSITE_ID}})
def website_list_media(env, search=None, kind='image', limit=50, offset=0, website_id=None):
    website = _website(env, website_id)
    domain = Domain('res_model', 'in', ['ir.ui.view', False]) & Domain('url', 'not like', '/_custom/') \
        & (Domain('website_id', '=', False) | Domain('website_id', '=', website.id)) \
        & Domain('name', 'not like', '.scss') & Domain('type', '=', 'binary')
    if kind == 'image':
        domain &= Domain('mimetype', '=like', 'image/%')
    elif kind == 'document':
        domain &= Domain('mimetype', 'not like', 'image/')
    if search:
        domain &= Domain('name', 'ilike', search) | Domain('description', 'ilike', search)
    Attachment = env['ir.attachment']
    records = Attachment.search(domain, limit=limit, offset=offset, order='id desc')
    media = []
    for att in records:
        data = att.read(MEDIA_FIELDS)[0]
        data['url'] = att.image_src or f'/web/content/{att.id}'
        media.append(data)
    return {'total': Attachment.search_count(domain), 'media': media}


@mcp_tool('website_set_media_details', title="Describe a media file",
          description="Rename a media file or set its description (used as default alternative text).",
          schema={'type': 'object', 'required': ['attachment_id'], 'properties': {
              'attachment_id': {'type': 'integer'}, 'name': {'type': 'string'}, 'description': {'type': 'string'}}})
def website_set_media_details(env, attachment_id, name=None, description=None):
    attachment = env['ir.attachment'].browse(attachment_id).exists()
    values = {k: v for k, v in (('name', name), ('description', description)) if v is not None}
    attachment.write(values)
    return attachment.read(MEDIA_FIELDS)[0]


@mcp_tool('website_delete_media', gates=('irreversible', 'files'), title="Delete a media file",
          description="Delete a file of the media library. Pages that still show it will show a broken image.",
          schema={'type': 'object', 'required': ['attachment_id'], 'properties': {'attachment_id': {'type': 'integer'}}})
def website_delete_media(env, attachment_id):
    attachment = env['ir.attachment'].browse(attachment_id).exists()
    if attachment.res_model not in ('ir.ui.view', False):
        raise ValueError("this file belongs to a record, not to the media library")
    attachment.unlink()
    return {'deleted': attachment_id}


# -- robots.txt y llms.txt -----------------------------------------------------

@mcp_tool('website_get_robots', readonly=True, title="Get robots.txt and llms.txt",
          description="The robots.txt (search engines) and llms.txt (AI crawlers) of the website. The sitemap is "
                      "/sitemap.xml and is built automatically from published, indexed pages.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def website_get_robots(env, website_id=None):
    website = _website(env, website_id)
    return {'robots_txt': website.robots_txt or '', 'llms_txt': website.llms_txt or '',
            'sitemap': f'{website.get_base_url()}/sitemap.xml'}


@mcp_tool('website_set_robots', gates=('code',), title="Set robots.txt and llms.txt",
          description="Replace the robots.txt and/or llms.txt of the website.",
          schema={'type': 'object', 'properties': {'robots_txt': {'type': 'string'}, 'llms_txt': {'type': 'string'},
                                                   'website_id': WEBSITE_ID}})
def website_set_robots(env, robots_txt=None, llms_txt=None, website_id=None):
    website = _website(env, website_id)
    values = {}
    if robots_txt is not None:
        values['robots_txt'] = robots_txt
    if llms_txt is not None:
        values['llms_txt'] = llms_txt
    website.write(values)
    return website_get_robots(env, website.id)
