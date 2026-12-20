# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestCollections(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['webdoo.collection'].search([]).unlink()
        cls.collection = cls.env['webdoo.collection'].create({'name': 'Our team'})
        Item = cls.env['webdoo.collection.item']
        cls.ana = Item.create({'collection_id': cls.collection.id, 'name': 'Ana Gómez', 'summary': 'Designer',
                               'content': '<p>Ana draws websites.</p>', 'tags': 'design, branding'})
        cls.hidden = Item.create({'collection_id': cls.collection.id, 'name': 'Secret person', 'is_published': False})
        other = cls.env['webdoo.collection'].create({'name': 'Projects'})
        cls.project = Item.create({'collection_id': other.id, 'name': 'Bakery website'})

    def test_collection_gets_listing_and_item_pages(self):
        self.assertEqual(self.collection.url, '/model/our-team')
        res = self.url_open('/model/our-team')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Ana Gómez', res.text)
        self.assertNotIn('Secret person', res.text, "unpublished items are not listed")
        self.assertNotIn('Bakery website', res.text, "only the items of this collection")
        self.assertTrue(self.ana.website_url.startswith('/model/our-team/'))
        page = self.url_open(self.ana.website_url)
        self.assertEqual(page.status_code, 200)
        self.assertIn('Ana draws websites.', page.text)
        self.assertIn('branding', page.text)
        self.assertIn(self.url_open(self.hidden.website_url).status_code, (403, 404))

    def test_list_layout_search_and_menu(self):
        self.collection.layout = 'list'
        res = self.url_open('/model/our-team?search=nobody')
        self.assertIn('Nothing here yet.', res.text)
        self.assertIn('o_webdoo_collection', self.url_open('/model/our-team').text)
        self.collection.action_add_to_menu()
        self.collection.action_add_to_menu()
        menus = self.env['website.menu'].search([('url', '=', '/model/our-team')])
        self.assertEqual(len(menus), 1)

    def test_unpublish_and_delete(self):
        self.collection.is_published = False
        self.assertEqual(self.url_open('/model/our-team').status_code, 404)
        page = self.collection.page_id
        views = page.view_id | page.record_view_id
        self.collection.unlink()
        self.assertFalse(page.exists())
        self.assertFalse(views.exists())
