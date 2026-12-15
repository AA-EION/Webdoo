# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas de bloques: el catálogo del editor y cada bloque de una página.

Un bloque es un hijo de primer nivel del área editable (``#wrap``) de la
página; se nombra por su posición (``index``, desde 0, ver
``website_list_blocks``). Dentro de un bloque, un elemento se elige con un
selector CSS simple (``h1``, ``.btn``, ``img``, ``div > p``) o un XPath.
"""
from lxml import etree

from . import mcp_tool
from .page_html import (
    PageDocument,
    describe_block,
    describe_element,
    parse_fragment,
    set_attributes,
    set_classes,
    set_style,
    set_text,
)

PAGE = {'type': 'integer', 'description': 'Page id (website_list_pages)'}
BLOCK = {'type': 'integer', 'minimum': 0, 'description': 'Block position on the page, from 0 (website_list_blocks)'}
TARGET = {
    'selector': {'type': 'string', 'description': "CSS selector inside the block (tag, #id, .class, [attr=value], "
                                                  "descendant and > combinators); the block itself if omitted"},
    'xpath': {'type': 'string', 'description': 'XPath inside the block, instead of selector'},
    'match': {'type': 'integer', 'minimum': 0, 'default': 0, 'description': 'Which match, from 0'},
}


def _page(env, page_id):
    page = env['website.page'].browse(page_id).exists()
    if not page:
        raise ValueError(f"page {page_id} not found")
    page.view_id.check_access('write')
    return page


def _doc(env, page_id):
    return PageDocument(_page(env, page_id))


def _blocks(doc):
    return [describe_block(i, el) for i, el in enumerate(doc.blocks())]


def catalog(env, website):
    """Bloques del editor: ``[{key, name, group, kind}]`` (``kind`` = section o inner)."""
    view = env.ref('website.snippets').with_context(website_id=website.id)
    arch = view.sudo()._get_combined_arch()
    result, seen = [], set()
    for container in arch.xpath('//snippets'):
        kind = {'snippet_structure': 'section', 'snippet_content': 'inner'}.get(container.get('id'))
        if not kind:
            continue
        for el in container.xpath('.//t[@t-snippet]'):
            key = el.get('t-snippet')
            if key in seen or key == 'website.s_snippet_group':
                continue
            seen.add(key)
            result.append({'key': key, 'name': el.get('string') or key, 'group': el.get('group') or '',
                           'kind': kind, 'thumbnail': el.get('t-thumbnail') or ''})
    return result


def render_block(env, website, key, name=None):
    if not env['ir.ui.view'].sudo().search_count([('key', '=', key)]):
        raise ValueError(f"unknown block {key!r}; see website_list_block_types")
    markup = env['ir.qweb'].with_context(website_id=website.id, lang=env.lang)._render(key, {'website': website})
    elements = parse_fragment(str(markup))
    if len(elements) == 1:
        root = elements[0]
        root.set('data-snippet', key.split('.', 1)[1])
        if name:
            root.set('data-name', name)
    return elements


@mcp_tool('website_list_block_types', readonly=True, title="Block catalog",
          description="Blocks the website editor offers (intro, columns, content, images, features, people, "
                      "3D Hero, Motion Hero...). 'section' blocks go on a page with website_insert_block; "
                      "'inner' blocks go inside a section.",
          schema={'type': 'object', 'properties': {
              'group': {'type': 'string', 'description': 'Only this group (intro, content, images...)'},
              'website_id': {'type': 'integer'}}})
def website_list_block_types(env, group=None, website_id=None):
    from .website import _website
    blocks = catalog(env, _website(env, website_id))
    if group:
        blocks = [b for b in blocks if b['group'] == group]
    return {'blocks': blocks}


@mcp_tool('website_list_blocks', readonly=True, title="Blocks of a page",
          description="The blocks of a page in order, with their type, classes, data attributes (3D and "
                      "animated backgrounds, animations) and a text excerpt.",
          schema={'type': 'object', 'required': ['page_id'], 'properties': {'page_id': PAGE}})
def website_list_blocks(env, page_id):
    page = env['website.page'].browse(page_id).exists()
    if not page:
        raise ValueError(f"page {page_id} not found")
    return {'page_id': page.id, 'url': page.url, 'blocks': _blocks(PageDocument(page))}


@mcp_tool('website_get_block', readonly=True, title="Get a block",
          description="The HTML of one block, or of an element inside it.",
          schema={'type': 'object', 'required': ['page_id', 'index'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, **TARGET}})
def website_get_block(env, page_id, index, selector=None, xpath=None, match=0):
    page = env['website.page'].browse(page_id).exists()
    doc = PageDocument(page)
    el = doc.element(index, selector, xpath, match)
    return dict(describe_element(el), html=etree.tostring(el, encoding='unicode'))


@mcp_tool('website_insert_block', title="Insert a block",
          description="Add a block from the catalog (website_list_block_types), or plain HTML sections, to a "
                      "page. HTML may not contain scripts, iframes, QWeb or event handlers.",
          schema={'type': 'object', 'required': ['page_id'], 'properties': {
              'page_id': PAGE,
              'block_type': {'type': 'string', 'description': "Catalog key, e.g. website.s_banner"},
              'html': {'type': 'string', 'description': 'Static HTML (one or more <section>) instead of block_type'},
              'position': {'type': 'integer', 'minimum': 0, 'description': 'Index to insert at; at the end if omitted'},
          }})
def website_insert_block(env, page_id, block_type=None, html=None, position=None):
    if bool(block_type) == bool(html):
        raise ValueError("give block_type or html")
    doc = _doc(env, page_id)
    if block_type:
        website = doc.page.website_id or env['website'].search([], limit=1)
        names = {b['key']: b['name'] for b in catalog(env, website)}
        elements = render_block(env, website, block_type, names.get(block_type))
    else:
        elements = parse_fragment(html)
    blocks = doc.blocks()
    area = doc.area
    at = len(blocks) if position is None or position >= len(blocks) else position
    anchor_index = list(area).index(blocks[at]) if at < len(blocks) else len(area)
    for offset, el in enumerate(elements):
        area.insert(anchor_index + offset, el)
    if 'oe_empty' in (area.get('class') or ''):
        set_classes(area, remove=['oe_empty'])
    doc.save()
    return {'inserted_at': at, 'count': len(elements), 'blocks': _blocks(PageDocument(doc.page))}


@mcp_tool('website_move_block', title="Move a block",
          description="Move a block to another position on its page.",
          schema={'type': 'object', 'required': ['page_id', 'index', 'to'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, 'to': {'type': 'integer', 'minimum': 0}}})
def website_move_block(env, page_id, index, to):
    doc = _doc(env, page_id)
    block = doc.block(index)
    area = doc.area
    area.remove(block)
    blocks = doc.blocks()
    if to >= len(blocks):
        area.append(block)
    else:
        blocks[to].addprevious(block)
    doc.save()
    return {'blocks': _blocks(doc)}


@mcp_tool('website_duplicate_block', title="Duplicate a block",
          description="Copy a block right below itself.",
          schema={'type': 'object', 'required': ['page_id', 'index'], 'properties': {'page_id': PAGE, 'index': BLOCK}})
def website_duplicate_block(env, page_id, index):
    doc = _doc(env, page_id)
    block = doc.block(index)
    copy = etree.fromstring(etree.tostring(block))
    copy.attrib.pop('id', None)
    block.addnext(copy)
    doc.save()
    return {'blocks': _blocks(doc)}


@mcp_tool('website_remove_block', title="Remove a block",
          description="Remove a block from a page. The page history (website_list_page_versions) keeps the "
                      "previous version.",
          schema={'type': 'object', 'required': ['page_id', 'index'], 'properties': {'page_id': PAGE, 'index': BLOCK}})
def website_remove_block(env, page_id, index):
    doc = _doc(env, page_id)
    block = doc.block(index)
    removed = describe_block(index, block)
    block.getparent().remove(block)
    doc.save()
    return {'removed': removed, 'blocks': _blocks(doc)}


@mcp_tool('website_replace_block', title="Replace a block's HTML",
          description="Replace a block, or an element inside it, with static HTML (no scripts, iframes, QWeb or "
                      "event handlers).",
          schema={'type': 'object', 'required': ['page_id', 'index', 'html'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, 'html': {'type': 'string'}, **TARGET}})
def website_replace_block(env, page_id, index, html, selector=None, xpath=None, match=0):
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    elements = parse_fragment(html)
    if not elements:
        raise ValueError("html is empty; use website_remove_block")
    for new in reversed(elements):
        el.addnext(new)
    el.getparent().remove(el)
    doc.save()
    return {'blocks': _blocks(doc)}


@mcp_tool('website_set_text', title="Change a text",
          description="Replace the text of a title, paragraph, button or any element of a block (plain text; "
                      "the element's children are replaced).",
          schema={'type': 'object', 'required': ['page_id', 'index', 'text'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, 'text': {'type': 'string'}, **TARGET}})
def website_set_text(env, page_id, index, text, selector=None, xpath=None, match=0):
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    set_text(el, text)
    doc.save()
    return describe_element(el)


@mcp_tool('website_set_image', title="Change an image",
          description="Point an image of a block to another URL (e.g. one from website_upload_image), with its "
                      "alternative text.",
          schema={'type': 'object', 'required': ['page_id', 'index', 'src'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, 'src': {'type': 'string'}, 'alt': {'type': 'string'},
              'selector': {'type': 'string', 'default': 'img'}, 'xpath': TARGET['xpath'], 'match': TARGET['match']}})
def website_set_image(env, page_id, index, src, alt=None, selector='img', xpath=None, match=0):
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    if el.tag != 'img':
        raise ValueError(f"the element is a <{el.tag}>, not an image")
    values = {'src': src}
    if alt is not None:
        values['alt'] = alt
    for stale in ('data-original-id', 'data-original-src', 'data-mimetype-before-conversion',
                  'data-attachment-id', 'data-resize-width'):
        values[stale] = None
    set_attributes(el, values)
    doc.save()
    return describe_element(el)


@mcp_tool('website_set_link', title="Change a link or button",
          description="Change the URL, text or target of a link or button inside a block.",
          schema={'type': 'object', 'required': ['page_id', 'index'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, 'url': {'type': 'string'}, 'text': {'type': 'string'},
              'new_window': {'type': 'boolean'},
              'selector': {'type': 'string', 'default': 'a'}, 'xpath': TARGET['xpath'], 'match': TARGET['match']}})
def website_set_link(env, page_id, index, url=None, text=None, new_window=None, selector='a', xpath=None, match=0):
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    if el.tag != 'a':
        raise ValueError(f"the element is a <{el.tag}>, not a link")
    values = {}
    if url is not None:
        values['href'] = url
    if new_window is not None:
        values['target'] = '_blank' if new_window else None
        values['rel'] = 'noopener' if new_window else None
    set_attributes(el, values)
    if text is not None:
        set_text(el, text)
    doc.save()
    return describe_element(el)


@mcp_tool('website_set_block_options', title="Set block options",
          description="Low-level change of a block or an element: add or remove classes (e.g. color "
                      "combinations o_cc o_cc1..o_cc5, spacing pt0..pt256/pb.., text-center, container widths), set "
                      "or remove data-* and other attributes (null removes), and CSS properties in style "
                      "(empty removes). QWeb, event handlers and javascript: URLs are refused.",
          schema={'type': 'object', 'required': ['page_id', 'index'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, **TARGET,
              'add_classes': {'type': 'array', 'items': {'type': 'string'}},
              'remove_classes': {'type': 'array', 'items': {'type': 'string'}},
              'attributes': {'type': 'object', 'description': 'name: value, null to remove'},
              'style': {'type': 'object', 'description': 'CSS property: value, empty to remove'},
          }})
def website_set_block_options(env, page_id, index, selector=None, xpath=None, match=0,
                              add_classes=None, remove_classes=None, attributes=None, style=None):
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    set_classes(el, add_classes, remove_classes)
    set_attributes(el, attributes)
    if style:
        set_style(el, style)
    doc.save()
    return describe_element(el)


# Efectos de animación del editor (opción "Animation"); los módulos añaden los suyos.
ANIMATION_EFFECTS = {
    'fade': 'o_anim_fade_in', 'slide': 'o_anim_slide_in', 'bounce': 'o_anim_bounce_in',
    'rotate': 'o_anim_rotate_in', 'zoom_out': 'o_anim_zoom_out', 'zoom_in': 'o_anim_zoom_in',
    'flash': 'o_anim_flash', 'pulse': 'o_anim_pulse', 'shake': 'o_anim_shake', 'tada': 'o_anim_tada',
    'flip_in_x': 'o_anim_flip_in_x', 'flip_in_y': 'o_anim_flip_in_y',
}
APPEARANCE_ONLY = {'flash', 'pulse', 'shake', 'tada', 'flip_in_x', 'flip_in_y'}
EFFECT_MODULES = {}  # efecto -> módulo que lo añade
DIRECTIONS = ['right', 'left', 'bottom', 'top', 'top_right', 'top_left', 'bottom_right', 'bottom_left']


def register_animation_effect(module, name, css_class, appearance_only=False):
    """Para módulos que añaden efectos a la opción Animation (p. ej. webdoo_motion)."""
    ANIMATION_EFFECTS[name] = css_class
    EFFECT_MODULES[name] = module
    if appearance_only:
        APPEARANCE_ONLY.add(name)


@mcp_tool('website_set_animation', title="Animate an element",
          description="Animation of a block or an element, as the editor's Animation option: an effect when it "
                      "appears or while scrolling, with a direction and a duration. effect 'none' removes it. "
                      "Effects from modules (blur_in, wipe_in, decode, typewriter with webdoo_motion) are listed "
                      "in the enum.",
          schema={'type': 'object', 'required': ['page_id', 'index', 'effect'], 'properties': {
              'page_id': PAGE, 'index': BLOCK, **TARGET,
              'effect': {'type': 'string', 'description': "none, fade, slide, bounce, rotate, zoom_out, zoom_in, "
                                                          "flash, pulse, shake, tada, flip_in_x, flip_in_y, and "
                                                          "the effects of installed modules"},
              'direction': {'type': 'string', 'enum': ['', *DIRECTIONS]},
              'trigger': {'type': 'string', 'enum': ['appearance', 'scroll'], 'default': 'appearance'},
              'duration': {'type': 'number', 'minimum': 0.1, 'maximum': 10, 'description': 'Seconds'},
              'delay': {'type': 'number', 'minimum': 0, 'maximum': 10, 'description': 'Seconds'},
          }})
def website_set_animation(env, page_id, index, effect, selector=None, xpath=None, match=0,
                          direction='', trigger='appearance', duration=None, delay=None):
    from . import _installed_modules
    installed = _installed_modules(env)
    available = [name for name in ANIMATION_EFFECTS if EFFECT_MODULES.get(name, 'website') in installed]
    if effect != 'none' and effect not in available:
        raise ValueError(f"unknown effect {effect!r}; one of none, {', '.join(available)}")
    if trigger == 'scroll' and effect in APPEARANCE_ONLY:
        raise ValueError(f"{effect} only plays when the element appears")
    doc = _doc(env, page_id)
    el = doc.element(index, selector, xpath, match)
    old = [c for c in (el.get('class') or '').split()
           if c.startswith('o_anim_') or c in ('o_animate', 'o_animate_on_scroll')]
    set_classes(el, remove=old)
    set_attributes(el, {'data-scroll-zone-start': None, 'data-scroll-zone-end': None})
    set_style(el, {'animation-duration': '', 'animation-delay': '', '--wanim-intensity': ''})
    if effect != 'none':
        classes = ['o_animate', ANIMATION_EFFECTS[effect]]
        if direction:
            classes.append(f'o_anim_from_{direction}')
        if trigger == 'scroll':
            classes.append('o_animate_on_scroll')
            set_attributes(el, {'data-scroll-zone-start': '0', 'data-scroll-zone-end': '100'})
        set_classes(el, add=classes)
        style = {}
        if duration:
            style['animation-duration'] = f'{duration}s'
        if delay:
            style['animation-delay'] = f'{delay}s'
        if style:
            set_style(el, style)
    doc.save()
    return describe_element(el)
