# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas MCP de webdoo_3d: fondos 3D de los bloques."""
from odoo.addons.webdoo_mcp.tools import mcp_tool
from odoo.addons.webdoo_mcp.tools.blocks import AREA, BLOCK, _doc
from odoo.addons.webdoo_mcp.tools.page_html import describe_element, set_attributes

SCENES = {
    'glass': 'Glass panes', 'terrain': 'Terrain', 'particles': 'Particles', 'blob': 'Blob', 'silk': 'Silk',
    'contours': 'Contour lines', 'orbits': 'Orbits',
}


@mcp_tool('website_set_3d_background', module='webdoo_3d', title="3D background",
          description="Give a block an animated 3D background, like Style > 3D Background: "
                      + ', '.join(f"{k} ({v})" for k, v in SCENES.items()) + ". 'none' removes it. The scene "
                      "uses the block's background and the theme colors; it only loads on pages that use it.",
          schema={'type': 'object', 'required': ['index', 'scene'], 'properties': {
              **AREA, 'index': BLOCK,
              'scene': {'type': 'string', 'enum': ['none', *SCENES]},
              'speed': {'type': 'number', 'minimum': 0.2, 'maximum': 2, 'default': 1},
              'follow_pointer': {'type': 'boolean', 'default': True}}})
def website_set_3d_background(env, index, scene, speed=1, follow_pointer=True, **area):
    doc = _doc(env, **area)
    el = doc.block(index)
    if el.tag != 'section':
        raise ValueError("3D backgrounds go on <section> blocks")
    if scene == 'none':
        set_attributes(el, {'data-webdoo3d': None, 'data-webdoo3d-speed': None, 'data-webdoo3d-interactive': None})
    else:
        set_attributes(el, {
            'data-webdoo3d': scene,
            'data-webdoo3d-speed': None if float(speed) == 1 else f'{float(speed):g}',
            'data-webdoo3d-interactive': None if follow_pointer else 'false',
        })
    doc.save()
    return describe_element(el)
