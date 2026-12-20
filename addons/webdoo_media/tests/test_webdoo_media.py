# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import io
from unittest.mock import patch

import requests
from PIL import Image

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.webdoo_media.models.credit_metadata import embed_credit, read_credit
from odoo.addons.webdoo_media.models.webdoo_media import _clean_svg

OV_ID = '0aff3595-8168-440b-83ff-7a80b65fea56'
SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 24 24" '
       b'width="256" height="256" onload="alert(1)"><script>alert(1)</script><a xlink:href="javascript:x">'
       b'<path fill="#3AADAA" d="M2 21h18v-2H2z"/></a><use href="https://evil.example/x.svg#a"/></svg>')


# 20x15 WebP files made by libwebp (lossy and lossless with alpha)
WEBP_LOSSY = bytes.fromhex(
    '5249464630000000574542505650382024000000b002009d012a14000f003e6d2c9145a422a19804004006c4b480003d900000fefb78c000')
WEBP_LOSSLESS = bytes.fromhex('5249464620000000574542505650384c140000002f13800310075081540820000a9a92c58888fe07')


def _jpeg():
    out = io.BytesIO()
    Image.new('RGB', (40, 30), (200, 100, 50)).save(out, 'JPEG')
    return out.getvalue()


class FakeResponse:
    def __init__(self, json=None, content=b'', content_type='application/json', status=200):
        self._json, self.content, self.status_code = json, content, status
        self.headers = {'Content-Type': content_type}

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f'{self.status_code}')

    def iter_content(self, size):
        yield self.content


def fake_get(url, params=None, headers=None, timeout=None, stream=False):
    params = params or {}
    if url == 'https://api.openverse.org/v1/images/':
        if params.get('q') == 'busy':
            return FakeResponse(status=429)
        return FakeResponse({'result_count': 1, 'results': [{
            'id': OV_ID, 'title': 'Coffee cup', 'url': 'https://live.staticflickr.com/1/coffee.jpg',
            'thumbnail': f'https://api.openverse.org/v1/images/{OV_ID}/thumb/', 'creator': 'Ana',
            'creator_url': 'https://www.flickr.com/people/ana', 'license': 'by', 'license_version': '2.0',
        }]})
    if url == f'https://api.openverse.org/v1/images/{OV_ID}/':
        return FakeResponse({
            'id': OV_ID, 'title': 'Coffee cup', 'url': 'https://live.staticflickr.com/1/coffee.jpg',
            'creator': 'Ana', 'creator_url': 'https://www.flickr.com/people/ana', 'license': 'by',
            'license_version': '2.0', 'license_url': 'https://creativecommons.org/licenses/by/2.0/',
            'foreign_landing_url': 'https://www.flickr.com/photos/ana/1', 'source': 'flickr'})
    if url == 'https://live.staticflickr.com/1/coffee.jpg':
        return FakeResponse(content=_jpeg(), content_type='image/jpeg')
    if url == 'https://commons.wikimedia.org/w/api.php':
        return FakeResponse({'query': {'pages': [{
            'pageid': 42, 'index': 1, 'title': 'File:Busy street.jpg', 'imageinfo': [{
                'thumburl': 'https://upload.wikimedia.org/thumb/street.jpg', 'url': 'https://upload.wikimedia.org/street.jpg',
                'descriptionurl': 'https://commons.wikimedia.org/wiki/File:Busy_street.jpg',
                'extmetadata': {'Artist': {'value': '<a href="https://x">Luis</a>'},
                                'LicenseShortName': {'value': 'CC BY-SA 4.0'}}}]}]}})
    if url == 'https://api.iconify.design/search':
        return FakeResponse({'icons': ['mdi:coffee', 'gplset:coffee', 'tabler:coffee'], 'total': 3, 'limit': 64,
                             'collections': {
                                 'mdi': {'name': 'Material Design Icons', 'author': {'name': 'Pictogrammers'},
                                         'license': {'title': 'Apache 2.0', 'spdx': 'Apache-2.0'}},
                                 'gplset': {'name': 'GPL icons', 'license': {'title': 'GPL', 'spdx': 'GPL-3.0'}},
                                 'tabler': {'name': 'Tabler Icons', 'author': {'name': 'Paweł Kuna'},
                                            'license': {'title': 'MIT', 'spdx': 'MIT'}}}})
    if url == 'https://api.iconify.design/collections':
        return FakeResponse({'mdi': {'name': 'Material Design Icons', 'author': {'name': 'Pictogrammers'},
                                     'license': {'title': 'Apache 2.0', 'spdx': 'Apache-2.0',
                                                 'url': 'https://www.apache.org/licenses/LICENSE-2.0'}}})
    if url.startswith('https://api.iconify.design/mdi/coffee.svg'):
        return FakeResponse(content=SVG, content_type='image/svg+xml')
    return FakeResponse(status=404)


@tagged('post_install', '-at_install')
class TestWebdooMedia(HttpCase):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_str('webdoo_ai.pexels_api_key', '')
        patcher = patch('odoo.addons.webdoo_media.models.webdoo_media.requests.get', side_effect=fake_get)
        self.get = patcher.start()
        self.addCleanup(patcher.stop)
        self.designer = new_test_user(self.env, 'media_designer', groups='base.group_user,website.group_website_designer')

    def test_search_photos_openverse(self):
        result = self.env['webdoo.media'].with_user(self.designer).search_media('coffee')
        self.assertEqual(result['results'], 1)
        item = result['media'][0]
        self.assertEqual(item['id'], f'openverse:{OV_ID}')
        self.assertEqual(item['author'], 'Ana')
        self.assertEqual(item['license'], 'CC BY 2.0')
        # only licenses that allow commercial use and changes are asked for
        params = self.get.call_args_list[0].kwargs['params']
        self.assertEqual(params['license_type'], 'commercial,modification')
        # Webdoo identifies itself, as Wikimedia asks
        self.assertIn('Webdoo/', self.get.call_args_list[0].kwargs['headers']['User-Agent'])

    def test_photos_fall_back_to_wikimedia(self):
        result = self.env['webdoo.media'].with_user(self.designer).search_media('busy')
        item = result['media'][0]
        self.assertEqual(item['id'], 'wikimedia:42')
        self.assertEqual(item['author'], 'Luis')
        self.assertEqual(item['license'], 'CC BY-SA 4.0')

    def test_icons_only_with_open_licenses(self):
        result = self.env['webdoo.media'].with_user(self.designer).search_media('coffee', kind='icons')
        ids = [m['id'] for m in result['media']]
        self.assertEqual(ids, ['iconify:mdi:coffee', 'iconify:tabler:coffee'])
        self.assertIn('color=%233AADAA', result['media'][0]['thumbnail_url'])

    def test_save_photo_with_credit(self):
        Media = self.env['webdoo.media'].with_user(self.designer)
        [info] = Media.save_media({f'openverse:{OV_ID}': {'query': 'coffee'}})
        attachment = self.env['ir.attachment'].browse(info['id'])
        self.assertTrue(attachment.public)
        self.assertEqual(attachment.mimetype, 'image/jpeg')
        self.assertEqual(attachment.webdoo_media_author, 'Ana')
        self.assertEqual(attachment.webdoo_media_license, 'CC BY 2.0')
        self.assertEqual(attachment.webdoo_media_source_url, 'https://www.flickr.com/photos/ana/1')
        # saving it again reuses the attachment
        [again] = Media.save_media({f'openverse:{OV_ID}': {'query': 'coffee'}})
        self.assertEqual(again['id'], attachment.id)
        # and the credit is on the public page
        response = self.url_open('/media-credits')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Ana', response.text)
        self.assertIn('CC BY 2.0', response.text)

    def test_credit_inside_the_file(self):
        """The credit is written in the file's metadata, also in the copies
        the editor makes when it crops or converts the image to WebP."""
        [info] = self.env['webdoo.media'].with_user(self.designer).save_media({f'openverse:{OV_ID}': {'query': 'coffee'}})
        attachment = self.env['ir.attachment'].browse(info['id'])
        credit = read_credit(attachment.raw.content)
        self.assertEqual(credit['author'], 'Ana')
        self.assertEqual(credit['source_url'], 'https://www.flickr.com/photos/ana/1')
        self.assertIn('CC BY 2.0', credit['rights'])
        image = Image.open(io.BytesIO(attachment.raw.content))
        self.assertEqual(image.getexif().get(0x013B), 'Ana')
        # The editor's copy (html_editor's modify_image) with canvas data
        webp = io.BytesIO(WEBP_LOSSY)
        copy = attachment.copy({'raw': webp.getvalue(), 'mimetype': 'image/webp', 'original_id': attachment.id})
        self.assertEqual(read_credit(copy.raw.content)['author'], 'Ana')
        # and its resized versions, stored under the copy
        resized = self.env['ir.attachment'].create({
            'name': 'x.webp', 'raw': webp.getvalue(), 'mimetype': 'image/webp',
            'res_model': 'ir.attachment', 'res_id': copy.id})
        self.assertEqual(read_credit(resized.raw.content)['author'], 'Ana')
        # Other images are left untouched
        plain = self.env['ir.attachment'].create({'name': 'p.webp', 'raw': webp.getvalue(), 'mimetype': 'image/webp'})
        self.assertEqual(plain.raw.content, webp.getvalue())

    def test_credit_writers(self):
        credit = {'title': 'Café', 'author': 'José', 'license': 'CC0 1.0', 'license_url': 'https://creativecommons.org/publicdomain/zero/1.0/',
                  'source_url': 'https://example.com/1', 'provider': 'Openverse', 'author_url': ''}
        for fmt, mimetype in (('JPEG', 'image/jpeg'), ('PNG', 'image/png'), ('WEBP', 'image/webp'), ('WEBPL', 'image/webp')):
            if fmt.startswith('WEBP'):
                # Odoo does not load Pillow's WebP encoder: files made with libwebp
                source = WEBP_LOSSY if fmt == 'WEBP' else WEBP_LOSSLESS
            else:
                out = io.BytesIO()
                Image.new('RGB', (20, 15), (9, 9, 9)).save(out, fmt)
                source = out.getvalue()
            data = embed_credit(source, mimetype, credit)
            self.assertNotEqual(data, source, fmt)
            self.assertEqual(read_credit(data)['author'], 'José', fmt)
            if fmt.startswith('WEBP'):
                # extended header with the 20x15 canvas, EXIF and XMP flags
                self.assertEqual(data[12:16], b'VP8X', fmt)
                self.assertEqual(data[20] & 0x0C, 0x0C, fmt)
                self.assertEqual(data[24:30], bytes.fromhex('1300000e0000'), fmt)
            else:
                image = Image.open(io.BytesIO(data))
                image.load()
                self.assertEqual(image.size, (20, 15), fmt)
            # writing twice replaces, it does not pile up
            self.assertEqual(len(embed_credit(data, mimetype, credit)), len(data), fmt)
        self.assertEqual(embed_credit(b'not an image', 'image/jpeg', credit), b'not an image')
        self.assertEqual(embed_credit(b'GIF89a', 'image/gif', credit), b'GIF89a')

    def test_save_icon_clean_and_dynamic(self):
        [info] = self.env['webdoo.media'].with_user(self.designer).save_media(
            {'iconify:mdi:coffee': {'query': 'coffee', 'is_dynamic_svg': True, 'dynamic_colors': {'c1': '#112233', 'x': 'bad'}}})
        attachment = self.env['ir.attachment'].browse(info['id'])
        self.assertEqual(attachment.mimetype, 'image/svg+xml')
        svg = attachment.raw.content if hasattr(attachment.raw, 'content') else attachment.raw
        for bad in (b'<script', b'onload', b'javascript', b'evil.example'):
            self.assertNotIn(bad, svg)
        self.assertIn(b'<path', svg)
        self.assertTrue(attachment.url.startswith('/html_editor/shape/illustration/'))
        self.assertIn('c1=%23112233', attachment.url)
        self.assertNotIn('x=', attachment.url)
        self.assertEqual(attachment.webdoo_media_license, 'Apache 2.0')
        self.assertEqual(read_credit(svg).get('provider'), 'Iconify')
        # the themed version served to the page keeps it
        response = self.url_open(attachment.url)
        self.assertIn(b'<metadata>', response.content)

    def test_ids_never_become_addresses(self):
        Media = self.env['webdoo.media'].with_user(self.designer)
        for bad in ('openverse:../../etc', 'wikimedia:1 OR 1', 'iconify:../x', 'http://evil/x.jpg', 'pexels:1'):
            with self.assertRaises(UserError):
                Media.save_media({bad: {}})

    def test_svg_cleaner(self):
        with self.assertRaises(UserError):
            _clean_svg(b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><html>&e;</html>')

    def test_portal_users_cannot_use_it(self):
        portal = new_test_user(self.env, 'media_portal', groups='base.group_portal')
        with self.assertRaises(AccessError):
            self.env['webdoo.media'].with_user(portal).search_media('coffee')

    def test_dialog_routes(self):
        self.authenticate('media_designer', 'media_designer')
        result = self.make_jsonrpc_request('/html_editor/media_library_search',
                                           {'query': 'coffee', 'offset': 0, 'kind': 'icons'})
        self.assertEqual(result['media'][0]['id'], 'iconify:mdi:coffee')

    def test_mcp_tools(self):
        from odoo.addons.webdoo_mcp.tools import TOOLS  # noqa: PLC0415
        env = self.env(user=self.designer)
        found = TOOLS['website_search_free_media'].func(env, query='coffee', kind='icons')
        self.assertEqual(found['media'][0]['id'], 'iconify:mdi:coffee')
        [added] = TOOLS['website_add_free_media'].func(env, ids=['iconify:mdi:coffee'], query='coffee')
        self.assertIn('c1=o-color-1', added['src'])
        self.assertIn('website_add_free_media', TOOLS)
        self.assertIn('files', TOOLS['website_add_free_media'].gates)
