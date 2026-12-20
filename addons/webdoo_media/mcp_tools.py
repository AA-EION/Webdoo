# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""MCP tools of webdoo_media: the free photos and icons of the image dialog.

To put a saved picture on the page, use ``website_set_image`` (webdoo_mcp)
with the ``src`` these tools return.
"""
from odoo.addons.webdoo_mcp.tools import mcp_tool


@mcp_tool('website_search_free_media', module='webdoo_media', readonly=True, title="Search free photos and icons",
          description="Search free pictures as the image dialog does: kind 'photos' (Openverse or Wikimedia "
                      "Commons, licenses that allow commercial use and changes; Pexels first when a key is set) "
                      "or 'icons' (Iconify open source icons, drawn in the theme's first color). Each result has "
                      "an id to pass to website_add_free_media, a thumbnail, its author and license.",
          schema={'type': 'object', 'required': ['query'], 'properties': {
              'query': {'type': 'string', 'description': "Search terms, preferably in English"},
              'kind': {'type': 'string', 'enum': ['photos', 'icons'], 'default': 'photos'},
              'offset': {'type': 'integer', 'minimum': 0, 'default': 0,
                         'description': "Results already seen, to get the next 10"}}})
def website_search_free_media(env, query, kind='photos', offset=0):
    result = env['webdoo.media'].search_media(query, kind=kind, offset=offset)
    return {'total': result.get('results'), 'media': [
        {k: item.get(k) for k in ('id', 'tooltip', 'thumbnail_url', 'author', 'author_link', 'license')}
        for item in result['media']]}


@mcp_tool('website_add_free_media', module='webdoo_media', gates=('files',), title="Add free photos or icons",
          description="Download pictures found with website_search_free_media into the website's media, with "
                      "their credit (author, license, original page; listed on /media-credits), as choosing them "
                      "in the image dialog does. Icons follow the theme colors when follow_theme is true. "
                      "Returns each picture's src for website_set_image.",
          schema={'type': 'object', 'required': ['ids'], 'properties': {
              'ids': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1, 'maxItems': 10},
              'query': {'type': 'string', 'description': "The search terms, used in the file name"},
              'follow_theme': {'type': 'boolean', 'default': True,
                               'description': "Icons only: recolor with the theme like the editor does"}}})
def website_add_free_media(env, ids, query='', follow_theme=True):
    media = {}
    for media_id in ids:
        options = {'query': query}
        if follow_theme and media_id.startswith('iconify:'):
            # Like the dialog: the icon stays dynamic, colored with the
            # theme's first color (the shape route reads o-color-1).
            options.update(is_dynamic_svg=True, dynamic_colors={'c1': 'o-color-1'})
        media[media_id] = options
    saved = env['webdoo.media'].save_media(media)
    return [{'id': info['id'], 'name': info.get('name'), 'src': info.get('image_src') or info.get('url')}
            for info in saved]
