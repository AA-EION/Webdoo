# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.webdoo_mcp.tools import mcp_tool

ITEM_FIELDS = ('name', 'summary', 'content', 'date', 'link_url', 'link_label', 'tags', 'is_published', 'sequence')


def _item(item):
    return {'id': item.id, 'name': item.name, 'summary': item.summary or '', 'date': str(item.date or ''),
            'url': item.website_url, 'is_published': item.is_published, 'tags': item.tags or ''}


@mcp_tool('website_list_collections', module='webdoo_collections', readonly=True, title="List collections",
          description="Content collections of the website (team, projects, services...) with their URL and items.",
          schema={'type': 'object', 'properties': {'with_items': {'type': 'boolean', 'default': False}}})
def website_list_collections(env, with_items=False):
    result = []
    for collection in env['webdoo.collection'].search([]):
        data = {'id': collection.id, 'name': collection.name, 'url': collection.url, 'layout': collection.layout,
                'is_published': collection.is_published, 'item_count': collection.item_count}
        if with_items:
            data['items'] = [_item(item) for item in collection.item_ids]
        result.append(data)
    return {'collections': result}


@mcp_tool('website_save_collection', module='webdoo_collections', title="Create or update a collection",
          description="Create a collection (give name) or update one (give collection_id). Its page is created "
                      "at /model/<name>.",
          schema={'type': 'object', 'properties': {
              'collection_id': {'type': 'integer'}, 'name': {'type': 'string'},
              'layout': {'type': 'string', 'enum': ['grid', 'list']},
              'is_published': {'type': 'boolean'}, 'add_to_menu': {'type': 'boolean'}}})
def website_save_collection(env, collection_id=None, name=None, layout=None, is_published=None, add_to_menu=False):
    vals = {k: v for k, v in (('name', name), ('layout', layout), ('is_published', is_published)) if v is not None}
    Collection = env['webdoo.collection']
    if collection_id:
        collection = Collection.browse(collection_id).exists()
        if not collection:
            raise ValueError(f"collection {collection_id} not found")
        collection.write(vals)
    else:
        if not name:
            raise ValueError("name is required to create a collection")
        collection = Collection.create(vals)
    if add_to_menu:
        collection.action_add_to_menu()
    return {'id': collection.id, 'url': collection.url}


@mcp_tool('website_save_collection_item', module='webdoo_collections', title="Create or update a collection item",
          description="Create an item in a collection (give collection_id and name) or update one (give item_id). "
                      "content is HTML; image is base64.",
          schema={'type': 'object', 'properties': {
              'item_id': {'type': 'integer'}, 'collection_id': {'type': 'integer'},
              'name': {'type': 'string'}, 'summary': {'type': 'string'}, 'content': {'type': 'string'},
              'date': {'type': 'string', 'format': 'date'}, 'link_url': {'type': 'string'},
              'link_label': {'type': 'string'}, 'tags': {'type': 'string'}, 'is_published': {'type': 'boolean'},
              'sequence': {'type': 'integer'}, 'image': {'type': 'string', 'contentEncoding': 'base64'}}})
def website_save_collection_item(env, item_id=None, collection_id=None, image=None, **values):
    vals = {k: v for k, v in values.items() if k in ITEM_FIELDS and v is not None}
    if image:
        vals['image_1920'] = image
    Item = env['webdoo.collection.item']
    if item_id:
        item = Item.browse(item_id).exists()
        if not item:
            raise ValueError(f"item {item_id} not found")
        item.write(vals)
    else:
        if not collection_id or not vals.get('name'):
            raise ValueError("collection_id and name are required to create an item")
        item = Item.create(dict(vals, collection_id=collection_id))
    return _item(item)
