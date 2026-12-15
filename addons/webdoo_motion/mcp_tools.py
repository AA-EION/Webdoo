# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas MCP de webdoo_motion: fondos animados, efectos de animación y de imagen."""
from odoo.addons.webdoo_mcp.tools import mcp_tool
from odoo.addons.webdoo_mcp.tools.blocks import (
    BLOCK,
    PAGE,
    TARGET,
    _doc,
    register_animation_effect,
)
from odoo.addons.webdoo_mcp.tools.page_html import describe_element, set_attributes

SCENES = {
    'code': 'Code rain', 'rose': 'Climbing rose', 'tribal': 'Tribal', 'flow': 'Flow field',
    'truchet': 'Truchet tiles', 'circuit': 'Circuit',
}
IMAGE_EFFECTS = {'tilt': 'Tilt on hover', 'duotone': 'Duotone in the theme colors'}

register_animation_effect('webdoo_motion', 'blur_in', 'o_anim_blur_in')
register_animation_effect('webdoo_motion', 'wipe_in', 'o_anim_wipe_in')
register_animation_effect('webdoo_motion', 'decode', 'o_anim_decode', appearance_only=True)
register_animation_effect('webdoo_motion', 'typewriter', 'o_anim_typewriter', appearance_only=True)


@mcp_tool('website_set_motion_background', module='webdoo_motion', title="Animated background",
          description="Give a block a generated animated background, like Style > Animated Background: "
                      + ', '.join(f"{k} ({v})" for k, v in SCENES.items()) + ". 'none' removes it. side 'text' "
                      "draws beside the text, 'full' fills the whole block. It uses the block's colors. For "
                      "Motion Split blocks, pass selector '.s_webdoo_motion_panel'.",
          schema={'type': 'object', 'required': ['page_id', 'index', 'scene'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, **TARGET,
              'scene': {'type': 'string', 'enum': ['none', *SCENES]},
              'speed': {'type': 'number', 'minimum': 0.2, 'maximum': 2, 'default': 1},
              'side': {'type': 'string', 'enum': ['text', 'full'], 'default': 'text'}}})
def website_set_motion_background(env, page_id, index, scene, speed=1, side='text', selector=None, xpath=None, match=0):
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    if scene == 'none':
        set_attributes(el, {'data-webdoo-motion': None, 'data-webdoo-motion-speed': None,
                            'data-webdoo-motion-side': None})
    else:
        set_attributes(el, {
            'data-webdoo-motion': scene,
            'data-webdoo-motion-speed': None if float(speed) == 1 else f'{float(speed):g}',
            'data-webdoo-motion-side': 'full' if side == 'full' else None,
        })
    doc.save()
    return describe_element(el)


@mcp_tool('website_set_image_effect', module='webdoo_motion', title="Image effect",
          description="Give an image an effect, like Image > Image Effect: tilt (on hover) or duotone (in the "
                      "theme colors). 'none' removes it.",
          schema={'type': 'object', 'required': ['page_id', 'index', 'effect'], 'properties': {
              'page_id': PAGE, 'index': BLOCK,
              'effect': {'type': 'string', 'enum': ['none', *IMAGE_EFFECTS]},
              'selector': {'type': 'string', 'default': 'img'}, 'xpath': TARGET['xpath'], 'match': TARGET['match']}})
def website_set_image_effect(env, page_id, index, effect, selector='img', xpath=None, match=0):
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    if el.tag != 'img':
        raise ValueError(f"the element is a <{el.tag}>, not an image")
    set_attributes(el, {'data-webdoo-image-effect': None if effect == 'none' else effect})
    doc.save()
    return describe_element(el)
