# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.webdoo_mcp.tools import TOOLS
from odoo.addons.webdoo_preview.models import webdoo_preview_link


@tagged('post_install', '-at_install')
class TestPreview(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.config_parameter'].set_bool('webdoo_preview.enabled', True)
        cls.website = cls.env['website'].search([], limit=1)
        cls.designer = new_test_user(cls.env, 'preview_designer', 'base.group_user,website.group_website_designer')
        cls.employee = new_test_user(cls.env, 'preview_employee', 'base.group_user')
        cls.hidden = cls._page('hidden', "Hidden text")
        cls.other = cls._page('other', "Other text")
        cls.public = cls._page('public', "Public text", is_published=True)
        cls.Link = cls.env['webdoo.preview.link']

    @classmethod
    def _page(cls, name, text, **values):
        return cls.env['website.page'].create({
            'name': name, 'url': f'/preview-{name}', 'type': 'qweb', 'key': f'test.preview_{name}',
            'website_id': cls.website.id, 'is_published': False, **values,
            'arch': f'<t t-name="test.preview_{name}"><t t-call="website.layout"><div id="wrap"><p>{text}</p></div></t></t>',
        })

    def _share(self, record=None, lang=None, user=None):
        record = record or self.hidden
        return self.Link.with_user(user or self.designer).share(record._name, record.id, lang)

    def _open(self, shared):
        token = shared['url'].partition('#')[2]
        self.assertTrue(token, shared)
        return self.url_open('/webdoo/preview/open', data={'token': token}).json()

    def _status(self, url):
        return self.url_open(url, allow_redirects=False).status_code

    # What a link shows

    def test_request_without_link(self):
        with MockRequest(self.env, website=self.website):
            self.assertFalse(webdoo_preview_link.current_links())
            self.assertFalse(webdoo_preview_link.current_grants())
            self.assertFalse(self.hidden._webdoo_previewed())

    def test_link_opens_only_its_page(self):
        self.assertEqual(self._status(self.hidden.url), 404)
        shared = self._share()
        landing = self.url_open(shared['url'].partition('#')[0].removeprefix(self.website.get_base_url()))
        self.assertEqual(landing.status_code, 200)
        self.assertEqual(landing.headers['Referrer-Policy'], 'no-referrer')

        opened = self._open(shared)
        self.assertEqual(opened, {'url': self.hidden.url}, "the token is not in the final address")
        response = self.url_open(self.hidden.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Hidden text", response.text)
        self.assertIn('o_webdoo_preview_mark', response.text)
        self.assertNotIn('data-editable="1"', response.text)
        self.assertNotIn('data-tracking-enabled', response.text)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertIn('noindex', response.headers['X-Robots-Tag'])

        self.assertEqual(self._status(self.other.url), 404)
        self.assertIn(self._status('/odoo'), (302, 303), "nobody is signed in")
        self.assertNotIn('o_webdoo_preview_mark', self.url_open(self.public.url).text)

    def test_preview_is_never_cached(self):
        self._open(self._share())
        self.assertEqual(self._status(self.hidden.url), 200)
        self.opener.cookies.clear()
        self.assertEqual(self._status(self.hidden.url), 404)

        # The other way round: a cached copy is not shown instead of the preview.
        self.assertEqual(self.url_open(self.public.url).status_code, 200)
        self.public.is_published = False
        self._open(self._share(self.public))
        self.assertIn('o_webdoo_preview_mark', self.url_open(self.public.url).text)
        self.opener.cookies.clear()
        self.assertEqual(self._status(self.public.url), 404)

    def test_menus_keep_hiding_the_page(self):
        self.env['website.menu'].create({
            'name': 'Secret entry', 'url': self.hidden.url, 'page_id': self.hidden.id,
            'parent_id': self.website.menu_id.id, 'website_id': self.website.id})
        self._open(self._share())
        self.assertNotIn('Secret entry', self.url_open(self.public.url).text)

    def test_protected_pages(self):
        password = self._page('password', "Password text", is_published=True)
        password.view_id.write({'visibility': 'password', 'visibility_password_display': 'x'})
        group = self._page('group', "Group text", is_published=True)
        group.view_id.write({'visibility': 'restricted_group',
                             'group_ids': [(6, 0, self.env.ref('website.group_website_designer').ids)]})
        for page in (password, group):
            with self.subTest(page=page.name):
                self.assertEqual(self._status(page.url), 403)
                self._open(self._share(page))
                self.assertIn(f"{page.name.capitalize()} text", self.url_open(page.url).text)
                self.opener.cookies.clear()

    def test_language(self):
        self.env['res.lang']._activate_lang('es_ES')
        self.website.language_ids += self.env.ref('base.lang_es')
        opened = self._open(self._share(lang='es_ES'))
        self.assertEqual(opened['url'], f'/es{self.hidden.url}')
        self.assertIn('lang="es-ES"', self.url_open(opened['url']).text)
        with self.assertRaises(UserError):
            self._share(lang='fr_FR')

    def test_records_with_their_own_rule(self):
        if 'product.template' in self.env and 'website_published' in self.env['product.template']:
            product, other = self.env['product.template'].create([
                {'name': 'Preview one', 'sale_ok': True}, {'name': 'Preview two', 'sale_ok': True}])
            self.assertEqual(self._status(product.website_url), 404)
            self._open(self._share(product, user=self.env.ref('base.user_admin')))
            response = self.url_open(product.website_url)
            self.assertEqual(response.status_code, 200)
            self.assertIn('o_webdoo_preview_mark', response.text)
            self.assertNotIn('data-tracking-enabled', response.text)
            self.assertEqual(self._status(other.website_url), 404)
            self.opener.cookies.clear()
            self.assertEqual(self._status(product.website_url), 404)
        # A published model that nobody checked for this: a contact shows more than its page.
        with self.assertRaises(UserError):
            self._share(self.env.user.partner_id, user=self.env.ref('base.user_admin'))

    # When it stops

    def test_refused_links(self):
        self.assertIn('error', self._open({'url': '#wrong'}))
        self.assertIn('error', self.url_open('/webdoo/preview/open', data={'token': ''}).json())

        shared = self._share()
        link = self.Link.browse(shared['link_id'])
        with patch.object(webdoo_preview_link, 'MAX_OPENINGS', 2):
            self.assertIn('url', self._open(shared))
            self.assertIn('url', self._open(shared))
            self.assertIn('error', self._open(shared), "used too many times")
        self.assertEqual(link.openings, 2)
        self.assertTrue(link.last_opening)

        def expire():
            link.expires = fields.Datetime.now() - timedelta(seconds=1)

        def lose_role():
            self.designer.group_ids -= self.env.ref('website.group_website_designer')

        for stop in (lambda: link.with_user(self.designer).action_cancel(), expire, lose_role,
                     lambda: self.env['ir.config_parameter'].set_bool('webdoo_preview.enabled', False),
                     self.hidden.unlink):
            self.opener.cookies.clear()
            shared = self._share()
            link = self.Link.browse(shared['link_id'])
            url = self._open(shared)['url']
            self.assertEqual(self._status(url), 200)
            stop()
            self.env.flush_all()
            self.assertEqual(self._status(url), 404, "it stops for who had already opened it")
            self.assertIn('error', self._open(shared))
            if stop is lose_role:
                self.designer.group_ids += self.env.ref('website.group_website_designer')
            self.env['ir.config_parameter'].set_bool('webdoo_preview.enabled', True)

    # Who can create it

    def test_only_who_can_edit_the_page(self):
        editor = new_test_user(self.env, 'preview_editor', 'base.group_user,website.group_website_restricted_editor')
        for user in (self.employee, editor):
            with self.assertRaises(AccessError):
                self._share(user=user)
        with self.assertRaises(AccessError):
            self.Link.with_user(self.designer).create({
                'name': 'x', 'res_model': 'website.page', 'res_id': self.hidden.id, 'website_id': self.website.id,
                'user_id': self.env.uid, 'token_hash': 'x', 'expires': fields.Datetime.now()})
        shared = self._share()
        link = self.Link.browse(shared['link_id'])
        self.assertNotIn(shared['url'].partition('#')[2], str(link.read()))
        for user in (self.employee, editor):
            with self.assertRaises(AccessError):
                link.with_user(user).action_cancel()
        with self.assertRaises(AccessError):
            link.with_user(self.designer).read(['token_hash'])

    def test_public_page_gets_its_address(self):
        shared = self._share(self.public)
        self.assertTrue(shared['public'])
        self.assertTrue(shared['url'].endswith(self.public.url))

    def test_mcp_tools(self):
        env = self.env(user=self.designer)
        shared = TOOLS['website_view_page'].func(env, page_id=self.hidden.id)
        self.assertIn('own browser', shared['how_to_look'])
        self.assertIn('url', self._open(shared))
        listed = TOOLS['website_list_view_links'].func(env)['links'][0]
        self.assertEqual((listed['id'], listed['openings'], listed['state']), (shared['link_id'], 1, 'active'))
        self.assertNotIn('token_hash', listed)
        TOOLS['website_cancel_view_links'].func(env)
        self.assertEqual(self._status(self.hidden.url), 404)
        with self.assertRaises(AccessError):
            TOOLS['website_view_page'].func(self.env(user=self.employee), page_id=self.hidden.id)
        with self.assertRaises(ValueError):
            TOOLS['website_view_page'].func(env)
