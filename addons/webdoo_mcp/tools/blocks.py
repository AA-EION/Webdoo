# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas de bloques: el catálogo del editor y cada bloque de una zona editable.

Una zona es lo que el editor visual edita: el contenido de una página
(``page_id``), una zona compartida del diseño como el pie de página (``area``,
ver ``website_list_areas``) o un campo HTML de un registro, como el cuerpo de un
artículo (``model`` + ``record_id`` + ``field``). Un bloque es un hijo de primer
nivel de la zona y se nombra por su posición (``index``, desde 0, ver
``website_list_blocks``). Dentro de un bloque, un elemento se elige con un
selector CSS simple (``h1``, ``.btn``, ``img``, ``div > p``) o un XPath.

Las herramientas hacen lo que hace el usuario en el editor y guardan por el
mismo camino (``ir.ui.view.save``); no hay herramienta que escriba HTML libre.
"""
import copy

from lxml import etree

from odoo.tools.translate import html_translate

from . import mcp_tool
from .editor_options import CLASS_FAMILIES, check_option_values, vocabulary
from .page_html import (
    EditableArea,
    describe_block,
    describe_element,
    ensure_editable,
    layout_areas,
    parse_block_markup,
    parse_embed_code,
    set_attributes,
    set_classes,
    set_rich_text,
    set_style,
    set_text,
)

PAGE = {'type': 'integer', 'description': 'Page id (website_list_pages)'}
BLOCK = {'type': 'integer', 'minimum': 0, 'description': 'Block position in the area, from 0 (website_list_blocks)'}
AREA = {
    'page_id': PAGE,
    'area': {'type': 'string', 'description': "Instead of page_id: a shared area of every page, such as "
                                              "'footer' (website_list_areas)"},
    'model': {'type': 'string', 'description': "Instead of page_id: the model of a record whose HTML field the "
                                               "editor edits (website_list_areas), e.g. blog.post"},
    'record_id': {'type': 'integer', 'description': 'With model: the record id'},
    'field': {'type': 'string', 'description': "With model: the HTML field, e.g. content"},
}
AREA_KEYS = tuple(AREA)
TARGET = {
    'selector': {'type': 'string', 'description': "CSS selector inside the block (tag, #id, .class, [attr=value], "
                                                  "descendant and > combinators); the block itself if omitted"},
    'xpath': {'type': 'string', 'description': 'XPath inside the block, instead of selector'},
    'match': {'type': 'integer', 'minimum': 0, 'default': 0, 'description': 'Which match, from 0'},
}


def _doc(env, page_id=None, area=None, model=None, record_id=None, field=None):
    """La zona editable que nombran los argumentos (ver ``AREA``)."""
    return EditableArea(env, page_id=page_id, area=area, model=model, record_id=record_id, field=field)


def _blocks(doc):
    return [describe_block(i, el) for i, el in enumerate(doc.blocks())]


def _result(doc, **extra):
    return dict(doc.describe(), **extra)


def catalog(env, website):
    """Bloques que el editor ofrece a este usuario: ``[{key, name, group, kind, forbid_sanitize}]``.

    Se lee con los permisos del usuario, como el panel de bloques del editor:
    los bloques de grupos que no tiene y los de módulos sin instalar no salen.
    """
    view = env.ref('website.snippets').with_context(website_id=website.id)
    arch = view._get_combined_arch()
    result, seen, kinds = [], set(), {}
    for container in arch.xpath('//snippets'):
        kind = {'snippet_structure': 'section', 'snippet_content': 'inner',
                'snippet_custom': 'custom'}.get(container.get('id'))
        if not kind:
            continue
        for el in container.xpath('.//t[@t-snippet]'):
            key = el.get('t-snippet')
            if key == 'website.s_snippet_group' or el.get('t-install'):
                continue
            kinds.setdefault(key, set()).add(kind)
            groups = el.get('groups')
            if groups and not any(env.user.has_group(g.strip()) for g in groups.split(',')):
                continue
            if key in seen:
                continue
            seen.add(key)
            entry = {'key': key, 'name': el.get('string') or key, 'group': el.get('group') or '',
                     'kind': kind, 'thumbnail': el.get('t-thumbnail') or '',
                     'forbid_sanitize': el.get('t-forbid-sanitize') or ''}
            if kind == 'custom':
                view = env['ir.ui.view'].search([('key', '=', key)], limit=1)
                root = etree.fromstring(view.arch.encode()) if view else None
                entry.update(name=view.name or key, group='custom', view_id=view.id,
                             kind='section' if root is not None and root.tag == 'section' else 'inner')
            result.append(entry)
    for entry in result:
        if entry['group'] != 'custom':
            entry['kind'] = 'section' if 'section' in kinds[entry['key']] else 'inner'
            entry['inner'] = 'inner' in kinds[entry['key']]
        else:
            entry['inner'] = entry['kind'] == 'inner'
    return result


def render_block(env, website, key, name=None):
    """El HTML de un bloque del catálogo, renderizado como lo suelta el editor."""
    # Los mismos valores con que el editor renderiza su catálogo de bloques.
    values = {'website': website, 'user_id': env.user, 'res_company': website.company_id.sudo(),
              'test_mode_enabled': False, 'debug': False}
    markup = env['ir.qweb'].with_context(website_id=website.id, lang=env.lang)._render(key, values)
    elements = parse_block_markup(str(markup))
    if len(elements) == 1:
        root = elements[0]
        root.set('data-snippet', key.split('.', 1)[1])
        if name:
            root.set('data-name', name)
    return elements


@mcp_tool('website_list_areas', readonly=True, title="Editable areas",
          description="What the visual editor edits besides pages: shared areas of every page (footer and "
                      "other areas of the layout) and the HTML fields of records edited on the website (blog "
                      "post bodies, product descriptions, event pages...). Pass them to the block tools as "
                      "'area', or as 'model' + 'record_id' + 'field'.",
          schema={'type': 'object', 'properties': {'website_id': {'type': 'integer'}}})
def website_list_areas(env, website_id=None):
    from .website import _website  # noqa: PLC0415
    website = _website(env, website_id)
    fields = []
    for name in sorted(env.registry):
        model = env[name]
        if model._abstract or model._transient or not model.has_access('write'):
            continue
        for field in model._fields.values():
            if field.type == 'html' and field.translate is html_translate and field.store \
                    and model._has_field_access(field, 'write'):
                fields.append({'model': name, 'field': field.name, 'label': field.string})
    return {'shared_areas': layout_areas(env, website), 'record_fields': fields}


@mcp_tool('website_list_block_types', readonly=True, title="Block catalog",
          description="Blocks the website editor offers to you (intro, columns, content, images, features, "
                      "people, 3D Hero, Motion Hero...). 'section' blocks go in an area with website_insert_block; "
                      "'inner' blocks go inside a block (give index and selector). Blocks with forbid_sanitize "
                      "cannot go in sanitized HTML fields.",
          schema={'type': 'object', 'properties': {
              'group': {'type': 'string', 'description': 'Only this group (intro, content, images...)'},
              'website_id': {'type': 'integer'}}})
def website_list_block_types(env, group=None, website_id=None):
    from .website import _website
    blocks = catalog(env, _website(env, website_id))
    if group:
        blocks = [b for b in blocks if b['group'] == group]
    return {'blocks': blocks}


@mcp_tool('website_list_blocks', readonly=True, title="Blocks of a page or area",
          description="The blocks of a page (or another editable area) in order, with their type, classes, data "
                      "attributes (3D and animated backgrounds, animations) and a text excerpt.",
          schema={'type': 'object', 'properties': {**AREA}})
def website_list_blocks(env, **area):
    doc = _doc(env, **area)
    return _result(doc, blocks=_blocks(doc))


@mcp_tool('website_get_block', readonly=True, title="Get a block",
          description="The HTML of one block, or of an element inside it.",
          schema={'type': 'object', 'required': ['index'], 'properties': {**AREA, 'index': BLOCK, **TARGET}})
def website_get_block(env, index, selector=None, xpath=None, match=0, **area):
    el = _doc(env, **area).element(index, selector, xpath, match)
    return dict(describe_element(el), html=etree.tostring(el, encoding='unicode'))


@mcp_tool('website_insert_block', title="Insert a block",
          description="Drop a block from the catalog (website_list_block_types), as in the editor. A 'section' "
                      "block goes in the area at 'position' (the end if omitted). An 'inner' block goes inside "
                      "the element of block 'index' that 'selector' names (a column, for instance), at "
                      "'position' among its children. Own HTML goes in an 'Embed Code' block "
                      "(website.s_embed_code) with website_set_embed_code.",
          schema={'type': 'object', 'required': ['block_type'], 'properties': {
              **AREA,
              'block_type': {'type': 'string', 'description': "Catalog key, e.g. website.s_banner"},
              'position': {'type': 'integer', 'minimum': 0, 'description': 'Index to insert at; at the end if omitted'},
              'index': {'type': 'integer', 'minimum': 0, 'description': "Inner blocks: the block to drop it in"},
              **TARGET,
          }})
def website_insert_block(env, block_type, position=None, index=None, selector=None, xpath=None, match=0, **area):
    doc = _doc(env, **area)
    entries = {b['key']: b for b in catalog(env, doc.website)}
    entry = entries.get(block_type)
    if not entry:
        raise ValueError(f"{block_type!r} is not a block of the editor's catalog for you; see "
                         f"website_list_block_types")
    if entry['forbid_sanitize'] and doc.sanitized:
        raise ValueError(f"{entry['name']} cannot go in this field: its content is sanitized")
    elements = render_block(env, doc.website, block_type, entry['name'])
    if index is None and entry['kind'] == 'section':
        container = doc.area
        children = doc.blocks()
    elif index is None:
        raise ValueError(f"{entry['name']} is an inner block: give index (and selector) of the element "
                         f"to drop it in, e.g. a column")
    elif not entry['inner']:
        raise ValueError(f"{entry['name']} is a section block: it goes in the area, not inside a block")
    else:
        container = doc.element(index, selector, xpath, match)
        ensure_editable(container)
        if container.tag in ('p', 'a', 'span', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'img', 'button', 'li'):
            raise ValueError(f"blocks cannot go inside a <{container.tag}>; target a column or a container")
        children = [c for c in container if isinstance(c.tag, str)]
    at = len(children) if position is None or position >= len(children) else position
    anchor = list(container).index(children[at]) if at < len(children) else len(container)
    for offset, el in enumerate(elements):
        container.insert(anchor + offset, el)
    if container is doc.area and 'oe_empty' in (container.get('class') or ''):
        set_classes(container, remove=['oe_empty'])
    doc.save()
    return _result(doc, inserted_at=at, count=len(elements), blocks=_blocks(doc))


@mcp_tool('website_move_block', title="Move a block",
          description="Move a block to another position in its area.",
          schema={'type': 'object', 'required': ['index', 'to'], 'properties': {
              **AREA, 'index': BLOCK, 'to': {'type': 'integer', 'minimum': 0}}})
def website_move_block(env, index, to, **area):
    doc = _doc(env, **area)
    block = doc.block(index)
    doc.area.remove(block)
    blocks = doc.blocks()
    if to >= len(blocks):
        doc.area.append(block)
    else:
        blocks[to].addprevious(block)
    doc.save()
    return _result(doc, blocks=_blocks(doc))


@mcp_tool('website_duplicate_block', title="Duplicate a block",
          description="Copy a block right below itself.",
          schema={'type': 'object', 'required': ['index'], 'properties': {**AREA, 'index': BLOCK}})
def website_duplicate_block(env, index, **area):
    doc = _doc(env, **area)
    block = doc.block(index)
    clone = copy.deepcopy(block)
    clone.tail = None
    for el in clone.iter():
        if isinstance(el.tag, str):
            el.attrib.pop('id', None)
    block.addnext(clone)
    doc.save()
    return _result(doc, blocks=_blocks(doc))


@mcp_tool('website_remove_block', title="Remove a block",
          description="Remove a block. The page history (website_list_page_versions) keeps the previous version.",
          schema={'type': 'object', 'required': ['index'], 'properties': {**AREA, 'index': BLOCK}})
def website_remove_block(env, index, **area):
    doc = _doc(env, **area)
    block = doc.block(index)
    removed = describe_block(index, block)
    block.getparent().remove(block)
    doc.save()
    return _result(doc, removed=removed, blocks=_blocks(doc))


@mcp_tool('website_set_text', title="Change a text",
          description="Replace the text of a title, paragraph, button or link (plain text), as typing in the "
                      "editor. The element must hold text only, not columns or images; protected parts of a "
                      "block cannot be changed.",
          schema={'type': 'object', 'required': ['index', 'text'], 'properties': {
              **AREA, 'index': BLOCK, 'text': {'type': 'string'}, **TARGET}})
def website_set_text(env, index, text, selector=None, xpath=None, match=0, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, xpath, match)
    set_text(el, text)
    doc.save()
    return describe_element(el)


@mcp_tool('website_set_rich_text', title="Write formatted text",
          description="Replace the content of a title, paragraph or text column with formatted text, as the "
                      "editor's text toolbar does: <p>, <h1>-<h6>, <ul>/<ol>/<li>, <blockquote>, <b>/<strong>, "
                      "<i>/<em>, <u>, <s>, <a href>, <span>, <br>, with class and style. No blocks, images or "
                      "scripts.",
          schema={'type': 'object', 'required': ['index', 'html'], 'properties': {
              **AREA, 'index': BLOCK, 'html': {'type': 'string'}, **TARGET}})
def website_set_rich_text(env, index, html, selector=None, xpath=None, match=0, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, xpath, match)
    set_rich_text(el, html)
    doc.save()
    return describe_element(el)


@mcp_tool('website_set_embed_code', gates=('code',), title="Set an Embed Code block",
          description="The code of an 'Embed Code' block (website.s_embed_code), as its Edit dialog in the editor: "
                      "your own HTML, widgets, scripts or iframes. QWeb is refused. Insert the block first with "
                      "website_insert_block.",
          schema={'type': 'object', 'required': ['index', 'code'], 'properties': {
              **AREA, 'index': BLOCK, 'code': {'type': 'string'},
              'selector': {'type': 'string', 'default': '.s_embed_code', 'description': TARGET['selector']['description']},
              'match': TARGET['match']}})
def website_set_embed_code(env, index, code, selector='.s_embed_code', match=0, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, None, match)
    saved = el.find("template[@class='s_embed_code_saved']")
    embedded = el.xpath("./div[contains(concat(' ', normalize-space(@class), ' '), ' s_embed_code_embedded ')]")
    if 's_embed_code' not in (el.get('class') or '').split() or saved is None or not embedded:
        raise ValueError("the element is not an Embed Code block; insert website.s_embed_code first")
    content = parse_embed_code(code)
    if not content:
        raise ValueError("the code is empty; remove the block with website_remove_block instead")
    for target in (saved, embedded[0]):
        for child in list(target):
            target.remove(child)
        target.text = None
        for node in content:
            target.append(copy.deepcopy(node))
    doc.save()
    return describe_element(el)


@mcp_tool('website_set_image', title="Change an image",
          description="Replace an image of a block with another one (e.g. from website_upload_image or "
                      "website_list_media), with its alternative text, as the editor's Replace button.",
          schema={'type': 'object', 'required': ['index', 'src'], 'properties': {
              **AREA, 'index': BLOCK, 'src': {'type': 'string'}, 'alt': {'type': 'string'},
              'selector': {'type': 'string', 'default': 'img'}, 'xpath': TARGET['xpath'], 'match': TARGET['match']}})
def website_set_image(env, index, src, alt=None, selector='img', xpath=None, match=0, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, xpath, match)
    if el.tag != 'img':
        raise ValueError(f"the element is a <{el.tag}>, not an image")
    ensure_editable(el)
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
          description="Change the URL, text or target of a link or button inside a block, as the editor's link "
                      "dialog.",
          schema={'type': 'object', 'required': ['index'], 'properties': {
              **AREA, 'index': BLOCK, 'url': {'type': 'string'}, 'text': {'type': 'string'},
              'new_window': {'type': 'boolean'},
              'selector': {'type': 'string', 'default': 'a'}, 'xpath': TARGET['xpath'], 'match': TARGET['match']}})
def website_set_link(env, index, url=None, text=None, new_window=None, selector='a', xpath=None, match=0, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, xpath, match)
    if el.tag != 'a':
        raise ValueError(f"the element is a <{el.tag}>, not a link")
    ensure_editable(el)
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
          description="The options of the editor's side panel for a block or an element: add or remove classes "
                      "(color combinations o_cc o_cc1..o_cc5, spacing pt0..pt256/pb.., text-center, container "
                      "widths, visibility d-none d-md-block...), set or remove data-* and other option attributes "
                      "(null removes) and CSS properties in style (empty removes). The classes and attributes the "
                      "editor manages itself (oe_structure, o_not_editable, the block's own class, data-snippet, "
                      "data-name, data-oe-*, contenteditable), QWeb, event handlers and javascript: URLs are "
                      "refused.",
          schema={'type': 'object', 'required': ['index'], 'properties': {
              **AREA, 'index': BLOCK, **TARGET,
              'add_classes': {'type': 'array', 'items': {'type': 'string'}},
              'remove_classes': {'type': 'array', 'items': {'type': 'string'}},
              'attributes': {'type': 'object', 'description': 'name: value, null to remove'},
              'style': {'type': 'object', 'description': 'CSS property: value, empty to remove'},
          }})
def website_set_block_options(env, index, selector=None, xpath=None, match=0,
                              add_classes=None, remove_classes=None, attributes=None, style=None, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, xpath, match)
    set_classes(el, add_classes, remove_classes, protect=True)
    set_attributes(el, attributes, protect=True)
    check_option_values(env, doc.block(index), add_classes, remove_classes, attributes, style)
    if style:
        set_style(el, style)
    doc.save()
    return describe_element(el)


@mcp_tool('website_list_option_values', readonly=True, title="Values of the editor's options",
          description="What the options of the editor's side panel can set, which website_set_block_options "
                      "accepts: classes, data-* and other attributes and CSS properties of the options of the "
                      "installed modules, plus the families the editor computes (theme colors o_cc1..5, spacing "
                      "pt/pb, columns, visibility, borders, shadows, backgrounds), and the classes a block ships "
                      "with (its variants).",
          schema={'type': 'object', 'properties': {'search': {'type': 'string'}}})
def website_list_option_values(env, search=None):
    vocab = vocabulary(env)

    def keep(values):
        return sorted(v for v in values if not search or search.lower() in v.lower())
    return {'classes': keep(vocab['classes']), 'class_patterns': CLASS_FAMILIES, 'data_attributes': keep(vocab['data']),
            'attributes': keep(vocab['attributes']), 'styles': keep(vocab['styles'])}


# -- Bloques guardados («Save» en las opciones de un bloque) -----------------------------

SNIPPETS_TEMPLATE = 'website.snippets'


@mcp_tool('website_save_custom_block', title="Save a block for reuse",
          description="Save a block as a custom block of the catalog, as the Save button of the block's options. "
                      "It then appears in website_list_block_types (group 'custom') and can be inserted anywhere.",
          schema={'type': 'object', 'required': ['index'], 'properties': {
              **AREA, 'index': BLOCK, 'name': {'type': 'string', 'description': "Name; 'Custom <block>' if omitted"},
              **TARGET}})
def website_save_custom_block(env, index, name=None, selector=None, xpath=None, match=0, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, xpath, match)
    snippet_key = el.get('data-snippet')
    if not snippet_key:
        raise ValueError("only blocks of the catalog (with data-snippet) can be saved")
    entries = {b['key'].split('.', 1)[-1]: b for b in catalog(env, doc.website)}
    clone = copy.deepcopy(el)
    clone.tail = None
    set_classes(clone, add=['s_custom_snippet'])
    default_name = f"Custom {clone.attrib.pop('data-name', None) or snippet_key}"
    context = {'website_id': doc.website.id, 'lang': doc.lang}
    if doc.record is not None:
        context.update(model=doc.record._name, field=doc.field.name, resId=doc.record.id)
    else:
        context.update(model='ir.ui.view', field='arch', resId=doc.view.id)
    saved = env['ir.ui.view'].with_context(**context).save_snippet(
        name=name or default_name, arch=etree.tostring(clone, method='html', encoding='unicode'),
        template_key=SNIPPETS_TEMPLATE, snippet_key=snippet_key,
        thumbnail_url=entries.get(snippet_key, {}).get('thumbnail') or '')
    return {'name': saved, 'blocks': [b for b in catalog(env, doc.website) if b['group'] == 'custom']}


def _custom_block(env, view_id):
    view = env['ir.ui.view'].browse(view_id).exists()
    keys = {b['key'] for b in catalog(env, env.website or env['website'].search([], limit=1)) if b['group'] == 'custom'}
    if not view or view.key not in keys:
        raise ValueError(f"{view_id} is not a custom block; see website_list_block_types (group 'custom')")
    return view


@mcp_tool('website_rename_custom_block', title="Rename a saved block",
          description="Rename a custom block of the catalog (view_id from website_list_block_types).",
          schema={'type': 'object', 'required': ['view_id', 'name'], 'properties': {
              'view_id': {'type': 'integer'}, 'name': {'type': 'string'}}})
def website_rename_custom_block(env, view_id, name):
    view = _custom_block(env, view_id)
    env['ir.ui.view'].rename_snippet(name=name, view_id=view.id, template_key=SNIPPETS_TEMPLATE)
    return {'view_id': view.id, 'name': view.name}


@mcp_tool('website_delete_custom_block', gates=('irreversible',), title="Delete a saved block",
          description="Delete a custom block from the catalog. Pages that use it keep their copy.",
          schema={'type': 'object', 'required': ['view_id'], 'properties': {'view_id': {'type': 'integer'}}})
def website_delete_custom_block(env, view_id):
    view = _custom_block(env, view_id)
    env['ir.ui.view'].delete_snippet(view_id=view.id, template_key=SNIPPETS_TEMPLATE)
    return {'deleted': view_id}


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
          schema={'type': 'object', 'required': ['index', 'effect'], 'properties': {
              **AREA, 'index': BLOCK, **TARGET,
              'effect': {'type': 'string', 'description': "none, fade, slide, bounce, rotate, zoom_out, zoom_in, "
                                                          "flash, pulse, shake, tada, flip_in_x, flip_in_y, and "
                                                          "the effects of installed modules"},
              'direction': {'type': 'string', 'enum': ['', *DIRECTIONS]},
              'trigger': {'type': 'string', 'enum': ['appearance', 'scroll'], 'default': 'appearance'},
              'duration': {'type': 'number', 'minimum': 0.1, 'maximum': 10, 'description': 'Seconds'},
              'delay': {'type': 'number', 'minimum': 0, 'maximum': 10, 'description': 'Seconds'},
          }})
def website_set_animation(env, index, effect, selector=None, xpath=None, match=0,
                          direction='', trigger='appearance', duration=None, delay=None, **area):
    from . import _installed_modules
    installed = _installed_modules(env)
    available = [name for name in ANIMATION_EFFECTS if EFFECT_MODULES.get(name, 'website') in installed]
    if effect != 'none' and effect not in available:
        raise ValueError(f"unknown effect {effect!r}; one of none, {', '.join(available)}")
    if trigger == 'scroll' and effect in APPEARANCE_ONLY:
        raise ValueError(f"{effect} only plays when the element appears")
    doc = _doc(env, **area)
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
