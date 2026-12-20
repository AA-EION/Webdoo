# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Free photos and icons for the image dialog, without an account or a key.

Odoo's image dialog searches Odoo's own media library (``media-api.odoo.com``),
a service of Odoo S.A. that also receives the database id. Webdoo searches open
APIs instead, all usable anonymously and free:

* Photos: Openverse (``api.openverse.org``), the open index of openly licensed
  images run by WordPress.org, which already includes Wikimedia Commons,
  Flickr and museums. Only images whose license allows commercial use and
  changes are asked for. When Openverse cannot answer (its anonymous quota is
  small), Wikimedia Commons is searched directly.
* Icons: Iconify (``api.iconify.design``), over 200 000 open source icons. Its
  API is open source too, so a site can point to its own copy.

A site that has a Pexels key (set with the AI engine, ``webdoo_ai``) gets its
photos from Pexels first.

Every image keeps its author, license and original page, on the attachment
and inside the file's metadata (``credit_metadata.py``), also listed on the
``/media-credits`` page. The addresses of the three APIs are system parameters
(``webdoo_media.*_endpoint``) only to allow a self-hosted copy; nothing needs to
be configured.
"""
import logging
import re
import uuid
from urllib.parse import quote, urlparse

import requests
from lxml import etree
from lxml import html as lxml_html

from odoo import SUPERUSER_ID, _, api, models, release
from odoo.exceptions import AccessError, UserError

from .credit_metadata import read_credit

_logger = logging.getLogger(__name__)

OPENVERSE = 'https://api.openverse.org'
WIKIMEDIA = 'https://commons.wikimedia.org'
ICONIFY = 'https://api.iconify.design'
PEXELS = 'https://api.pexels.com/v1'
PEXELS_KEY = 'webdoo_ai.pexels_api_key'
PAGE = 10            # the image dialog shows 10 results per page
TIMEOUT = 10
MAX_BYTES = 25 * 1024 * 1024
# Open source licenses of icon sets that need no more than a credit
ICON_LICENSES = {
    'MIT', 'Apache-2.0', 'ISC', 'BSD-2-Clause', 'BSD-3-Clause', 'CC0-1.0', 'CC-BY-3.0', 'CC-BY-4.0',
    'CC-BY-SA-3.0', 'CC-BY-SA-4.0', 'OFL-1.1', 'Unlicense', 'MPL-2.0',
}
# The image dialog makes an SVG follow the theme when it uses these colors
# (DEFAULT_PALETTE of html_editor): icons are drawn in the theme's first color.
ICON_COLOR = '#3AADAA'
ICON_SIZE = 256
SVG_UNSAFE_TAGS = {'script', 'foreignObject', 'iframe', 'object', 'embed', 'use'}


class WebdooMedia(models.AbstractModel):
    _name = 'webdoo.media'
    _description = "Free photos and icons"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _endpoint(self, name, default):
        url = self.env['ir.config_parameter'].sudo().get_str(f'webdoo_media.{name}_endpoint') or default
        return url.rstrip('/')

    @api.model
    def _http_get(self, url, params=None, stream=False, headers=None):
        """GET with Webdoo's User-Agent (Wikimedia asks for one) and a timeout."""
        headers = {'User-Agent': f'Webdoo/{release.version} (+https://issensoftware.com)', **(headers or {})}
        response = requests.get(url, params=params, headers=headers, timeout=TIMEOUT, stream=stream)
        response.raise_for_status()
        return response

    def _check_rights(self):
        if not self.env.user._is_internal():
            raise AccessError(_("Only internal users can add free photos and icons."))
        self.env['ir.attachment'].check_access('create')

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    @api.model
    def search_media(self, query, kind='photos', offset=0):
        """Search free photos or icons.

        :returns: ``{'results': total or None, 'media': [...]}`` in the shape of
            Odoo's media library: each item has ``id``, ``thumbnail_url``,
            ``tooltip``, ``author``, ``author_link`` and ``license``.
        """
        self._check_rights()
        query = (query or '').strip()[:200]
        offset = max(0, int(offset or 0))
        if not query:
            return {'results': 0, 'media': []}
        if kind == 'icons':
            return self._search_iconify(query, offset)
        if self._pexels_key():
            try:
                return self._search_pexels(query, offset)
            except (requests.RequestException, ValueError, KeyError) as e:
                _logger.info("Pexels unavailable (%s), searching Openverse", e)
        try:
            return self._search_openverse(query, offset)
        except (requests.RequestException, ValueError, KeyError) as e:
            _logger.info("Openverse unavailable (%s), searching Wikimedia Commons", e)
            return self._search_wikimedia(query, offset)

    def _pexels_key(self):
        return self.env['ir.config_parameter'].sudo().get_str(PEXELS_KEY)

    def _search_pexels(self, query, offset):
        data = self._http_get(f'{PEXELS}/search', params={
            'query': query, 'per_page': PAGE, 'page': offset // PAGE + 1,
        }, headers={'Authorization': self._pexels_key()}).json()
        media = [{
            'id': f"pexels:{photo['id']}",
            'thumbnail_url': photo['src'].get('medium') or photo['src'].get('small'),
            'tooltip': photo.get('alt') or query,
            'author': photo.get('photographer') or '',
            'author_link': photo.get('photographer_url') or '',
            'license': 'Pexels License',
        } for photo in data.get('photos', [])]
        return {'results': data.get('total_results'), 'media': media}

    def _search_openverse(self, query, offset):
        data = self._http_get(f"{self._endpoint('openverse', OPENVERSE)}/v1/images/", params={
            'q': query, 'page': offset // PAGE + 1, 'page_size': PAGE,
            'license_type': 'commercial,modification', 'mature': 'false',
        }).json()
        media = [{
            'id': f"openverse:{item['id']}",
            'thumbnail_url': item.get('thumbnail') or item['url'],
            'tooltip': item.get('title') or query,
            'author': item.get('creator') or '',
            'author_link': item.get('creator_url') or item.get('foreign_landing_url') or '',
            'license': _license_label(item.get('license'), item.get('license_version')),
        } for item in data.get('results', [])]
        return {'results': data.get('result_count'), 'media': media}

    def _search_wikimedia(self, query, offset):
        data = self._http_get(f"{self._endpoint('wikimedia', WIKIMEDIA)}/w/api.php", params={
            'action': 'query', 'format': 'json', 'formatversion': 2,
            'generator': 'search', 'gsrnamespace': 6, 'gsrsearch': f'{query} filetype:bitmap',
            'gsrlimit': PAGE, 'gsroffset': offset,
            'prop': 'imageinfo', 'iiprop': 'url|extmetadata|mime', 'iiurlwidth': 400,
        }).json()
        pages = sorted((data.get('query') or {}).get('pages', []), key=lambda p: p.get('index', 0))
        media = []
        for page in pages:
            info = (page.get('imageinfo') or [{}])[0]
            if not info.get('thumburl'):
                continue
            meta = info.get('extmetadata') or {}
            media.append({
                'id': f"wikimedia:{page['pageid']}",
                'thumbnail_url': info['thumburl'],
                'tooltip': _meta(meta, 'ObjectName') or page.get('title', '').removeprefix('File:'),
                'author': _meta(meta, 'Artist'),
                'author_link': info.get('descriptionurl', ''),
                'license': _meta(meta, 'LicenseShortName'),
            })
        more = PAGE if 'continue' in data else 0
        return {'results': offset + len(media) + more, 'media': media}

    def _search_iconify(self, query, offset):
        # Ask from the start every time and filter by license, so that pages
        # do not repeat or skip icons; monotone icons only, to take the theme
        # color.
        data = self._http_get(f"{self._endpoint('iconify', ICONIFY)}/search", params={
            'query': query, 'limit': min(999, max(64, offset + 4 * PAGE)), 'palette': 'false',
        }).json()
        collections = data.get('collections') or {}
        icons = [name for name in data.get('icons', [])
                 if _icon_license_ok(collections.get(name.partition(':')[0]))]
        base = self._endpoint('iconify', ICONIFY)
        media = []
        for name in icons[offset:offset + PAGE]:
            prefix, _sep, icon = name.partition(':')
            collection = collections.get(prefix) or {}
            media.append({
                'id': f'iconify:{name}',
                'thumbnail_url': _iconify_svg_url(base, prefix, icon),
                'tooltip': f"{icon.replace('-', ' ')} ({collection.get('name', prefix)})",
                'author': (collection.get('author') or {}).get('name', ''),
                'author_link': (collection.get('author') or {}).get('url', ''),
                'license': (collection.get('license') or {}).get('spdx', ''),
            })
        total = len(icons) if len(icons) < data.get('limit', len(icons)) else len(icons) + PAGE
        return {'results': total, 'media': media}

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    @api.model
    def save_media(self, media):
        """Download free media as public attachments, with their credit.

        :param dict media: ``{media_id: {'query': str, 'is_dynamic_svg': bool,
            'dynamic_colors': {...}}}`` as the image dialog sends it. Only the
            id is used to find the file: addresses always come from the
            providers, never from the browser.
        :returns: the attachments' media info, as Odoo's media library does
        """
        self._check_rights()
        result = []
        slug = self.env['ir.http']._slug
        # Like Odoo's media library: SVG attachments need the superuser, and
        # the files only come from the providers above.
        Attachment = self.env['ir.attachment'].with_user(SUPERUSER_ID)
        for media_id, options in (media or {}).items():
            options = options or {}
            item = self._fetch(media_id)
            query = re.sub(r'[^\w\- ]+', '', options.get('query') or '').strip()[:60]
            values = {
                'name': '_'.join(filter(None, [query, item.pop('filename')])),
                'mimetype': item.pop('mimetype'),
                'raw': item.pop('raw'),
                'public': True,
                'res_model': 'ir.ui.view',
                'res_id': 0,
                **{f'webdoo_media_{key}': value for key, value in item.items()},
            }
            attachment = Attachment.search([
                ('webdoo_media_source_url', '=', values['webdoo_media_source_url']),
                ('res_model', '=', 'ir.ui.view'), ('res_id', '=', 0), ('public', '=', True),
            ], limit=1)
            if not attachment:
                attachment = Attachment.create(values)
            elif not read_credit(attachment.raw.content):
                # saved before the credit was written in the files
                attachment.write({'raw': attachment.raw.content, 'mimetype': attachment.mimetype})
            if options.get('is_dynamic_svg') and attachment.mimetype == 'image/svg+xml':
                colors = {k: v for k, v in (options.get('dynamic_colors') or {}).items()
                          if re.fullmatch(r'c[1-5]', k) and isinstance(v, str)}
                query_string = '&'.join(f'{k}={quote(v)}' for k, v in sorted(colors.items()))
                attachment.url = f'/html_editor/shape/illustration/{slug(attachment)}?{query_string}'
            result.append(attachment.with_env(self.env)._get_media_info())
        return result

    def _fetch(self, media_id):
        provider, _sep, ref = (media_id or '').partition(':')
        if provider == 'pexels' and ref.isdigit() and self._pexels_key():
            return self._fetch_pexels(ref)
        if provider == 'openverse':
            return self._fetch_openverse(ref)
        if provider == 'wikimedia':
            return self._fetch_wikimedia(ref)
        if provider == 'iconify':
            return self._fetch_iconify(ref)
        raise UserError(_("Unknown free media: %s", media_id))

    def _fetch_pexels(self, ref):
        photo = self._http_get(f'{PEXELS}/photos/{ref}', headers={'Authorization': self._pexels_key()}).json()
        url = photo['src'].get('large2x') or photo['src']['original']
        raw, mimetype = self._download(url)
        return {
            'raw': raw, 'mimetype': mimetype, 'filename': _filename(url),
            'provider': 'Pexels',
            'title': photo.get('alt') or '',
            'author': photo.get('photographer') or '',
            'author_url': photo.get('photographer_url') or '',
            'license': 'Pexels License',
            'license_url': 'https://www.pexels.com/license/',
            'source_url': photo.get('url') or url,
        }

    def _fetch_openverse(self, ref):
        try:
            ref = str(uuid.UUID(ref))
        except ValueError:
            raise UserError(_("Unknown free media: %s", ref)) from None
        item = self._http_get(f"{self._endpoint('openverse', OPENVERSE)}/v1/images/{ref}/").json()
        raw, mimetype = self._download(item['url'])
        return {
            'raw': raw, 'mimetype': mimetype, 'filename': _filename(item['url']),
            'provider': f"Openverse ({item.get('source') or item.get('provider') or ''})".replace(' ()', ''),
            'title': item.get('title') or '',
            'author': item.get('creator') or '',
            'author_url': item.get('creator_url') or '',
            'license': _license_label(item.get('license'), item.get('license_version')),
            'license_url': item.get('license_url') or '',
            'source_url': item.get('foreign_landing_url') or item['url'],
        }

    def _fetch_wikimedia(self, ref):
        if not ref.isdigit():
            raise UserError(_("Unknown free media: %s", ref))
        data = self._http_get(f"{self._endpoint('wikimedia', WIKIMEDIA)}/w/api.php", params={
            'action': 'query', 'format': 'json', 'formatversion': 2, 'pageids': ref,
            'prop': 'imageinfo', 'iiprop': 'url|extmetadata|mime', 'iiurlwidth': 1920,
        }).json()
        page = data['query']['pages'][0]
        info = page['imageinfo'][0]
        meta = info.get('extmetadata') or {}
        url = info.get('thumburl') or info['url']
        raw, mimetype = self._download(url)
        return {
            'raw': raw, 'mimetype': mimetype, 'filename': _filename(url),
            'provider': 'Wikimedia Commons',
            'title': _meta(meta, 'ObjectName') or page.get('title', '').removeprefix('File:'),
            'author': _meta(meta, 'Artist'),
            'author_url': '',
            'license': _meta(meta, 'LicenseShortName'),
            'license_url': _meta(meta, 'LicenseUrl'),
            'source_url': info.get('descriptionurl') or url,
        }

    def _fetch_iconify(self, ref):
        prefix, _sep, icon = ref.partition(':')
        if not (re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', prefix) and re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', icon)):
            raise UserError(_("Unknown free media: %s", ref))
        base = self._endpoint('iconify', ICONIFY)
        collection = (self._http_get(f'{base}/collections', params={'prefixes': prefix}).json() or {}).get(prefix) or {}
        if not _icon_license_ok(collection):
            raise UserError(_("The license of this icon set does not allow using it here."))
        url = _iconify_svg_url(base, prefix, icon)
        raw = _clean_svg(self._http_get(url).content)
        return {
            'raw': raw, 'mimetype': 'image/svg+xml', 'filename': f'{prefix}-{icon}.svg',
            'provider': 'Iconify',
            'title': f"{icon.replace('-', ' ')} ({collection.get('name', prefix)})",
            'author': (collection.get('author') or {}).get('name', ''),
            'author_url': (collection.get('author') or {}).get('url', ''),
            'license': (collection.get('license') or {}).get('title', ''),
            'license_url': (collection.get('license') or {}).get('url', ''),
            'source_url': f'https://icon-sets.iconify.design/{prefix}/{icon}/',
        }

    def _download(self, url):
        if urlparse(url).scheme != 'https':
            raise UserError(_("Free media must come from a secure address."))
        response = self._http_get(url, stream=True)
        mimetype = (response.headers.get('Content-Type') or '').split(';')[0].strip()
        if mimetype not in ('image/jpeg', 'image/png', 'image/webp', 'image/gif'):
            raise UserError(_("This file is not a picture the website can use (%s).", mimetype or '?'))
        chunks, size = [], 0
        for chunk in response.iter_content(64 * 1024):
            size += len(chunk)
            if size > MAX_BYTES:
                raise UserError(_("This picture is too large."))
            chunks.append(chunk)
        return b''.join(chunks), mimetype


def _license_label(code, version):
    if not code:
        return ''
    code = code.lower()
    if code in ('cc0', 'pdm'):
        return {'cc0': 'CC0', 'pdm': _("Public domain")}[code]
    return f"CC {code.upper()} {version or ''}".strip()


def _meta(meta, key):
    value = (meta.get(key) or {}).get('value') or ''
    return lxml_html.fromstring(f'<div>{value}</div>').text_content().strip() if '<' in value else value.strip()


def _filename(url):
    name = urlparse(url).path.rsplit('/', 1)[-1] or 'image'
    return re.sub(r'[^\w.\-]+', '_', name)[-80:]


def _icon_license_ok(collection):
    return bool(collection) and (collection.get('license') or {}).get('spdx') in ICON_LICENSES


def _iconify_svg_url(base, prefix, icon):
    return f"{base}/{prefix}/{icon}.svg?height={ICON_SIZE}&color={quote(ICON_COLOR)}"


def _clean_svg(data):
    """Keep only drawing: Iconify's SVGs are clean, but an SVG served from the
    site must never carry scripts, event handlers or outside references."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True,
                             remove_pis=True, huge_tree=False)
    try:
        root = etree.fromstring(data, parser)
    except etree.XMLSyntaxError:
        raise UserError(_("This icon is not a valid SVG.")) from None
    if etree.QName(root).localname != 'svg':
        raise UserError(_("This icon is not a valid SVG."))
    for el in list(root.iter()):
        if not isinstance(el.tag, str):
            continue
        if etree.QName(el).localname in SVG_UNSAFE_TAGS:
            el.getparent().remove(el)
            continue
        for attr in list(el.attrib):
            name = etree.QName(attr).localname.lower()
            value = el.attrib[attr].strip().lower()
            if name.startswith('on') or (name == 'href' and not value.startswith('#')) \
                    or 'javascript:' in value or 'url(http' in value:
                del el.attrib[attr]
    return etree.tostring(root, xml_declaration=False, encoding='utf-8')
