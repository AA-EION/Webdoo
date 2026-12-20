# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import _, api, fields, models

LISTING_ARCH = """<t t-name="{key}"><t t-call="website.layout"><div id="wrap">
<div class="oe_structure"/>
<t t-call="webdoo_collections.listing_content"/>
<div class="oe_structure"/>
</div></t></t>"""

ITEM_ARCH = """<t t-name="{key}"><t t-call="website.layout"><div id="wrap">
<t t-call="webdoo_collections.item_content"/>
<div class="oe_structure"/>
</div></t></t>"""


class WebdooCollection(models.Model):
    _name = 'webdoo.collection'
    _description = "Content collection"
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    website_id = fields.Many2one('website', required=True, ondelete='cascade',
                                 default=lambda self: self.env.website or self.env['website'].search([], limit=1))
    page_id = fields.Many2one('website.controller.page', string="Website page", readonly=True, ondelete='set null',
                              copy=False)
    url = fields.Char(compute='_compute_url')
    layout = fields.Selection([('grid', "Grid"), ('list', "List")], default='grid', required=True)
    is_published = fields.Boolean("Published", compute='_compute_is_published', inverse='_inverse_is_published')
    item_ids = fields.One2many('webdoo.collection.item', 'collection_id', string="Items")
    item_count = fields.Integer(compute='_compute_item_count')

    @api.depends('page_id.name_slugified')
    def _compute_url(self):
        for collection in self:
            collection.url = collection.page_id and f'/model/{collection.page_id.name_slugified}'

    @api.depends('page_id.website_published')
    def _compute_is_published(self):
        for collection in self:
            collection.is_published = collection.page_id.website_published

    def _inverse_is_published(self):
        for collection in self:
            collection.page_id.sudo().website_published = collection.is_published

    @api.depends('item_ids')
    def _compute_item_count(self):
        counts = dict(self.env['webdoo.collection.item']._read_group(
            [('collection_id', 'in', self.ids)], ['collection_id'], ['__count']))
        for collection in self:
            collection.item_count = counts.get(collection, 0)

    @api.model_create_multi
    def create(self, vals_list):
        collections = super().create(vals_list)
        for collection in collections:
            collection._make_page()
        return collections

    def write(self, vals):
        res = super().write(vals)
        if 'layout' in vals:
            self.page_id.sudo().write({'default_layout': vals['layout']})
        if 'name' in vals:
            for collection in self.filtered('page_id'):
                collection.page_id.sudo().view_id.name = collection.name
        return res

    def unlink(self):
        pages = self.page_id.sudo()
        record_views = pages.record_view_id
        res = super().unlink()
        pages.exists().unlink()
        record_views.exists().unlink()
        return res

    def _make_page(self):
        self.ensure_one()
        View = self.env['ir.ui.view'].sudo()
        base = f'webdoo_collections.collection_{self.id}'
        item_view = View.create({
            'name': _("%s item", self.name), 'type': 'qweb', 'key': f'{base}_item',
            'website_id': self.website_id.id, 'arch': ITEM_ARCH.format(key=f'{base}_item'),
        })
        page = self.env['website.controller.page'].sudo().create({
            'name': self.name,
            'type': 'qweb',
            'key': f'{base}_list',
            'model': 'webdoo.collection.item',
            'website_id': self.website_id.id,
            'arch': LISTING_ARCH.format(key=f'{base}_list'),
            'record_view_id': item_view.id,
            'record_domain': repr([('collection_id', '=', self.id)]),
            'default_layout': self.layout,
            'website_published': True,
        })
        self.page_id = page

    def action_open_website(self):
        self.ensure_one()
        return self.env['website'].get_client_action(self.url, website_id=self.website_id.id)

    def action_open_items(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('webdoo_collections.action_webdoo_collection_item')
        action.update({'name': self.name, 'domain': [('collection_id', '=', self.id)],
                       'context': {'default_collection_id': self.id}})
        return action

    def action_add_to_menu(self):
        for collection in self:
            menus = self.env['website.menu'].sudo()
            if not menus.search_count([('controller_page_id', '=', collection.page_id.id)]):
                menus.create({
                    'name': collection.name, 'url': collection.url,
                    'controller_page_id': collection.page_id.id,
                    'parent_id': collection.website_id.menu_id.id, 'website_id': collection.website_id.id,
                })
        return True


class WebdooCollectionItem(models.Model):
    _name = 'webdoo.collection.item'
    _description = "Collection item"
    _inherit = ['website.published.mixin', 'website.seo.metadata', 'image.mixin']
    _order = 'sequence, date desc, id desc'

    name = fields.Char("Title", required=True, translate=True)
    collection_id = fields.Many2one('webdoo.collection', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    summary = fields.Text(translate=True)
    content = fields.Html(translate=True, sanitize_attributes=False, sanitize_form=True)
    date = fields.Date()
    link_url = fields.Char("Button link")
    link_label = fields.Char("Button text", translate=True)
    tags = fields.Char(help="Words separated by commas, shown on the item page.")
    website_id = fields.Many2one(related='collection_id.website_id', store=True)
    is_published = fields.Boolean(default=True)

    def _compute_website_url(self):
        super()._compute_website_url()
        slug = self.env['ir.http']._slug
        for item in self:
            page = item.collection_id.page_id
            if page and item.id:
                item.website_url = f'/model/{page.name_slugified}/{slug(item)}'

    def _tag_list(self):
        return [tag.strip() for tag in (self.tags or '').split(',') if tag.strip()]
