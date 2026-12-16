# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Las zonas que edita el editor visual y lo que se puede hacer en ellas.

Las herramientas hacen lo mismo que el usuario en el editor, y nada más:
soltar bloques del catálogo, escribir texto con formato en títulos, párrafos y
botones, cambiar imágenes y enlaces, y las opciones de cada bloque (clases,
atributos ``data-*`` y estilos). No escriben HTML libre: el HTML propio solo
entra por el bloque «Embed Code», como en el editor. Respetan las zonas
protegidas (``o_not_editable``) y las clases y atributos que el editor reserva
para sí, nunca escriben QWeb (``t-*``), manejadores de eventos (``on*``) ni URLs
``javascript:``, y guardan con ``ir.ui.view.save``, el mismo método que el
botón Guardar del editor.
"""
import copy
import re

from lxml import etree, html

# Atributos que el editor visual no deja escribir: QWeb, eventos, y los que
# pueden llevar una URL ejecutable.
FORBIDDEN_ATTR_RE = re.compile(r'^(t-|on|xmlns|formaction$|srcdoc$)', re.I)
URL_ATTRS = {'href', 'src', 'action', 'poster', 'data', 'xlink:href'}
BAD_URL_RE = re.compile(r'^\s*(javascript|vbscript|data:text/html)', re.I)
BAD_STYLE_RE = re.compile(r'(expression\s*\(|javascript:|url\s*\(\s*["\']?\s*javascript)', re.I)
CLASS_RE = re.compile(r'^[A-Za-z_][\w-]*$')

_SIMPLE_RE = re.compile(
    r'(?P<tag>[a-zA-Z][\w-]*|\*)?'
    r'(?P<rest>(?:[#.][\w-]+|\[[\w:-]+(?:[~^$*|]?=(?:"[^"]*"|\'[^\']*\'|[^\]]*))?\])*)'
    r'(?::nth-of-type\((?P<nth>\d+)\))?$')
_PART_RE = re.compile(r'([#.])([\w-]+)|\[([\w:-]+)(?:([~^$*|]?=)("[^"]*"|\'[^\']*\'|[^\]]*))?\]')


def _xpath_literal(value):
    if "'" not in value:
        return f"'{value}'"
    if '"' not in value:
        return f'"{value}"'
    return "concat('" + value.replace("'", "', \"'\", '") + "')"


def css_to_xpath(selector):
    """CSS simple a XPath: etiqueta, ``#id``, ``.clase``, ``[attr]``, ``[attr=v]``,
    ``[attr^=v]``, ``[attr*=v]``, ``:nth-of-type(n)``, descendiente (espacio) e
    hijo (``>``). Varias alternativas separadas por comas."""
    alternatives = []
    for alternative in selector.split(','):
        tokens = alternative.replace('>', ' > ').split()
        if not tokens:
            raise ValueError(f"empty selector in {selector!r}")
        parts, axis = [], './/'
        for token in tokens:
            if token == '>':
                axis = './' if not parts else '/'
                continue
            match = _SIMPLE_RE.match(token)
            if not match:
                raise ValueError(f"unsupported selector {token!r}; use tag, #id, .class, [attr=value], "
                                 f"descendant or child combinators, or pass an xpath")
            step = match['tag'] or '*'
            for hash_or_dot, name, attr, op, value in _PART_RE.findall(match['rest'] or ''):
                if hash_or_dot == '#':
                    step += f"[@id={_xpath_literal(name)}]"
                elif hash_or_dot == '.':
                    step += f"[contains(concat(' ', normalize-space(@class), ' '), {_xpath_literal(' ' + name + ' ')})]"
                elif not op:
                    step += f"[@{attr}]"
                else:
                    value = value.strip('"\'')
                    literal = _xpath_literal(value)
                    step += {
                        '=': f"[@{attr}={literal}]",
                        '^=': f"[starts-with(@{attr}, {literal})]",
                        '*=': f"[contains(@{attr}, {literal})]",
                        '$=': f"[substring(@{attr}, string-length(@{attr}) - string-length({literal}) + 1) = {literal}]",
                        '~=': f"[contains(concat(' ', normalize-space(@{attr}), ' '), {_xpath_literal(' ' + value + ' ')})]",
                        '|=': f"[@{attr}={literal} or starts-with(@{attr}, {_xpath_literal(value + '-')})]",
                    }[op]
            if match['nth']:
                step += f"[{int(match['nth'])}]"
            prefix = axis if not parts else ('/' if axis == '/' else '//')
            parts.append(prefix + step)
            axis = '//'
        alternatives.append(''.join(parts))
    return ' | '.join(alternatives)


# Lo que el editor no deja tocar: zonas protegidas y la estructura que lo hace funcionar.
RESERVED_ATTR_RE = re.compile(r'^(data-oe-|data-snippet$|data-name$|contenteditable$|data-note-id$)', re.I)
RESERVED_CLASSES = {'oe_structure', 'oe_structure_solo', 'oe_empty', 'o_not_editable', 'o_editable',
                    'o_savable', 'o_dirty', 'oe_snippet_body', 'o_fake_editable'}
TEXT_TAGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'a', 'span', 'li', 'button', 'blockquote', 'td', 'th',
             'label', 'small', 'strong', 'b', 'em', 'i', 'u', 'figcaption', 'caption', 'dt', 'dd', 'cite',
             'font', 'q', 'mark', 'sub', 'sup', 'code', 'pre', 'div'}
INLINE_TAGS = {'a', 'b', 'strong', 'i', 'em', 'u', 's', 'span', 'font', 'br', 'small', 'sub', 'sup', 'mark',
               'code', 'q', 'cite'}
RICH_TEXT_TAGS = INLINE_TAGS | {'p', 'ul', 'ol', 'li', 'blockquote', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre'}
RICH_TEXT_ATTRS = {'href', 'target', 'rel', 'class', 'style', 'title'}


def _numbered_path(el):
    """XPath del elemento con índices, como el ``data-oe-xpath`` del branding."""
    steps = []
    while el is not None and isinstance(el.tag, str):
        parent = el.getparent()
        if parent is None:
            steps.append(f'/{el.tag}[1]')
        else:
            same = [c for c in parent if c.tag == el.tag]
            steps.append(f'/{el.tag}[{same.index(el) + 1}]')
        el = parent
    return ''.join(reversed(steps))


class EditableArea:
    """Una zona que el editor visual edita, guardada por el mismo camino que el editor.

    Puede ser el contenido de una página (``#wrap`` de su vista), una zona
    compartida del diseño (pie de página y demás ``.oe_structure``) o un campo
    HTML de un registro (el cuerpo de un artículo del blog, la descripción de un
    producto...). ``save`` llama a ``ir.ui.view.save``, el método que usa el
    botón Guardar del editor, en el idioma por defecto del sitio y con el sitio
    en el contexto: así se aplican la copia por sitio (COW), las estructuras
    ``oe_structure``, el saneamiento de los campos HTML y la traducción diferida.
    """

    def __init__(self, env, *, page_id=None, area=None, model=None, record_id=None, field=None,
                 website_id=None):
        given = [bool(page_id), bool(area), bool(model or record_id or field)]
        if sum(given) != 1:
            raise ValueError("give page_id, area, or model + record_id + field")
        self.env = env
        self.page = env['website.page']
        self.view = env['ir.ui.view']
        self.record = None
        if page_id:
            self.page = env['website.page'].browse(page_id).exists()
            if not self.page:
                raise ValueError(f"page {page_id} not found")
            website = self.page.website_id
        else:
            website = env['website'].browse(website_id).exists() if website_id else env.website
            website = website or env['website'].search([], limit=1)
        self.website = website
        self.lang = website.default_lang_id.code or env['ir.http']._get_default_lang().code
        self.ctx = {'website_id': website.id, 'lang': self.lang}
        if page_id:
            self._load_view(self.page.view_id, "//*[@id='wrap']")
        elif area:
            self._load_layout_area(area)
        else:
            self._load_field(model, record_id, field)

    # -- carga -----------------------------------------------------------------------
    def _load_view(self, view, area_xpath):
        view = view.with_context(**self.ctx)
        view.check_access('write')
        self.view = view
        self.tree = etree.fromstring(view.arch.encode())
        found = self.tree.xpath(area_xpath)
        if not found:
            raise ValueError("this page has no editable area (#wrap)")
        self.root = found[0]
        self.xpath = _numbered_path(self.root)
        if self._qweb_inside():
            self._render_like_the_editor()

    def _qweb_inside(self):
        return bool(self.root.xpath('./descendant::*[local-name()="t"] | ./descendant::*/@*[starts-with(name(), "t-")]'))

    def _render_like_the_editor(self):
        """El editor no ve QWeb sino lo que se renderiza (``t-ignore`` del pie de
        página, enlaces generados...) y guarda ese HTML. Se hace lo mismo aquí."""
        holder = etree.Element(self.root.tag, {k: v for k, v in self.root.attrib.items() if not k.startswith('t-')})
        holder.text = self.root.text
        for child in self.root:
            holder.append(copy.deepcopy(child))
        template = etree.Element('t')
        template.append(holder)
        values = {'website': self.website, 'res_company': self.website.company_id.sudo(),
                  'main_object': self.page or self.website, 'no_header': False, 'no_footer': False}
        try:
            markup = self.env['ir.qweb'].with_context(**self.ctx)._render(template, values)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"this area holds QWeb that the editor would render first, and it cannot be "
                             f"rendered here: {e}") from e
        rendered = html.fragment_fromstring(str(markup))
        self.root.text = rendered.text
        del self.root[:]
        for child in rendered:
            self.root.append(_to_etree(child))

    def _load_layout_area(self, area):
        areas = {a['area']: a for a in layout_areas(self.env, self.website)}
        if area not in areas:
            raise ValueError(f"unknown area {area!r}; one of {', '.join(sorted(areas)) or 'none'}")
        view = self.env['ir.ui.view'].browse(areas[area]['view_id'])
        self._load_view(view, f"//*[@id={_xpath_literal(area)}]")

    def _load_field(self, model, record_id, field_name):
        if not (model and record_id and field_name):
            raise ValueError("a record area needs model, record_id and field")
        if model not in self.env:
            raise ValueError(f"unknown model {model!r}")
        record = self.env[model].with_context(**self.ctx).browse(record_id).exists()
        if not record:
            raise ValueError(f"{model} {record_id} not found")
        field = record._fields.get(field_name)
        if not field or field.type != 'html':
            raise ValueError(f"{model}.{field_name} is not an HTML field")
        record.check_access('write')
        if not record._has_field_access(field, 'write'):
            raise ValueError(f"you cannot change {model}.{field_name}")
        self.record, self.field = record, field
        content = record[field_name] or ''
        wrapper = html.fragment_fromstring(str(content), create_parent='div')
        self.root = etree.fromstring(etree.tostring(wrapper))
        self.xpath = None

    # -- bloques ---------------------------------------------------------------------
    @property
    def area(self):
        return self.root

    @property
    def sanitized(self):
        """True si el campo se sanea para este usuario (como el editor, que entonces
        no ofrece los bloques marcados ``t-forbid-sanitize``)."""
        if self.record is None:
            return False
        if not self.field.sanitize:
            return False
        return not (self.field.sanitize_overridable and self.env.user.has_group('base.group_sanitize_override'))

    def describe(self):
        if self.record is not None:
            return {'model': self.record._name, 'record_id': self.record.id, 'field': self.field.name}
        if self.page:
            return {'page_id': self.page.id, 'url': self.page.url}
        return {'area': self.root.get('id'), 'view_id': self.view.id}

    def blocks(self):
        return [el for el in self.root if isinstance(el.tag, str)]

    def block(self, index):
        blocks = self.blocks()
        if not isinstance(index, int) or not 0 <= index < len(blocks):
            raise ValueError(f"block index {index} out of range (there are {len(blocks)} blocks)")
        return blocks[index]

    def element(self, block_index, selector=None, xpath=None, match=0):
        """Un elemento: el bloque, o lo que ``selector``/``xpath`` encuentre dentro."""
        block = self.block(block_index)
        if not selector and not xpath:
            return block
        if not xpath:
            # El bloque mismo también puede coincidir con el selector.
            xpath = ' | '.join('descendant-or-self::' + alt[3:] if alt.startswith('.//') else alt
                               for alt in css_to_xpath(selector).split(' | '))
        found = [el for el in block.xpath(xpath) if isinstance(el, etree._Element)]
        if not found:
            raise ValueError(f"nothing matches {selector or xpath!r} in block {block_index}")
        if not 0 <= match < len(found):
            raise ValueError(f"match {match} out of range ({len(found)} elements match)")
        return found[match]

    # -- guardado --------------------------------------------------------------------
    def save(self):
        if self._qweb_inside():
            raise ValueError("QWeb (t-* attributes or <t>) cannot be written by the visual editor")
        View = self.env['ir.ui.view'].with_context(**self.ctx, delay_translations=True)
        if self.record is not None:
            el = etree.Element('div', {
                'data-oe-model': self.record._name, 'data-oe-id': str(self.record.id),
                'data-oe-field': self.field.name, 'data-oe-type': 'html',
                'data-oe-expression': f'{self.record._name}.{self.field.name}'})
            el.text = self.root.text
            for child in self.root:
                el.append(copy.deepcopy(child))
            View.browse(self.record.id).save(etree.tostring(el, method='html', encoding='unicode'), None)
            self.record.invalidate_recordset([self.field.name])
        else:
            value = etree.tostring(self.root, method='html', encoding='unicode', with_tail=False)
            View.browse(self.view.id).save(value, self.xpath)
        return self


def layout_areas(env, website):
    """Zonas compartidas que el editor edita en todas las páginas (``.oe_structure`` con id del diseño)."""
    layout = website.with_context(website_id=website.id).viewref('website.layout', raise_if_not_found=False)
    if not layout:
        return []
    arch = layout.with_context(website_id=website.id, inherit_branding=True)._get_combined_arch()
    result = []
    for el in arch.xpath("//*[contains(concat(' ', normalize-space(@class), ' '), ' oe_structure ')][@id]"):
        if el.get('data-oe-model') == 'ir.ui.view' and el.get('data-oe-id'):
            result.append({'area': el.get('id'), 'view_id': int(el.get('data-oe-id')),
                           'blocks': len([c for c in el if isinstance(c.tag, str)])})
    return result


# Compatibilidad con módulos que importaban el nombre anterior.
PageDocument = EditableArea


def is_protected(el):
    """True si el usuario no puede escribir en ``el`` en el editor (``o_not_editable`` y similares).

    Manda el ancestro más cercano que marque la zona: una zona marcada editable
    dentro de una protegida vuelve a ser editable, como en el editor."""
    for node in (el, *el.iterancestors()):
        if node.get('contenteditable') == 'true' or node.get('data-oe-protected') == 'false':
            return False
        classes = (node.get('class') or '').split()
        if ('o_not_editable' in classes or node.get('contenteditable') == 'false'
                or node.get('data-oe-protected') == 'true' or node.get('data-oe-readonly')):
            return True
    return False


def ensure_editable(el):
    if is_protected(el):
        raise ValueError("this element is protected: the visual editor does not let users change it; "
                         "use the block's options instead")


def describe_block(index, el):
    text = ' '.join(''.join(el.itertext()).split())
    data = {
        'index': index,
        'tag': el.tag,
        'block_type': el.get('data-snippet') or '',
        'name': el.get('data-name') or '',
        'classes': (el.get('class') or '').split(),
        'text': text[:160] + ('…' if len(text) > 160 else ''),
    }
    attributes = {k: v for k, v in el.attrib.items() if k.startswith('data-') and k not in ('data-snippet', 'data-name')}
    if attributes:
        data['attributes'] = attributes
    if el.get('style'):
        data['style'] = el.get('style')
    return data


def describe_element(el):
    text = ' '.join(''.join(el.itertext()).split())
    return {'tag': el.tag, 'attributes': dict(el.attrib), 'text': text[:300]}


def check_attribute(name, value):
    if FORBIDDEN_ATTR_RE.match(name) or not re.match(r'^[A-Za-z_][\w:.-]*$', name):
        raise ValueError(f"the attribute {name!r} cannot be set with this tool")
    if value is None:
        return
    if name.lower() in URL_ATTRS and BAD_URL_RE.match(str(value)):
        raise ValueError(f"unsafe URL in {name!r}")
    if name.lower() == 'style' and BAD_STYLE_RE.search(str(value)):
        raise ValueError("unsafe style")


def set_classes(el, add=(), remove=(), *, protect=False):
    """Añade y quita clases. Con ``protect`` (opciones pedidas por el agente) no deja
    tocar las clases de las que depende el editor ni la clase raíz del bloque."""
    for name in list(add or ()) + list(remove or ()):
        if not CLASS_RE.match(name):
            raise ValueError(f"invalid class name {name!r}")
    if protect:
        reserved = RESERVED_CLASSES | ({el.get('data-snippet')} if el.get('data-snippet') else set())
        touched = (set(add or ()) | set(remove or ())) & reserved
        if touched:
            raise ValueError(f"the editor manages the class(es) {sorted(touched)}; they cannot be changed")
    classes = [c for c in (el.get('class') or '').split() if c not in set(remove or ())]
    classes += [c for c in (add or ()) if c not in classes]
    if classes:
        el.set('class', ' '.join(classes))
    elif 'class' in el.attrib:
        del el.attrib['class']


def set_attributes(el, attributes, *, protect=False):
    """Pone o quita atributos (``None`` quita). Con ``protect`` rechaza los que el
    editor reserva para sí (``data-oe-*``, ``data-snippet``, ``contenteditable``...)."""
    for name, value in (attributes or {}).items():
        check_attribute(name, value)
        if protect and (RESERVED_ATTR_RE.match(name) or name.lower() == 'class'):
            raise ValueError(f"the editor manages the attribute {name!r}; it cannot be changed"
                             + (" (use add_classes/remove_classes)" if name.lower() == 'class' else ''))
        if value is None or value is False:
            el.attrib.pop(name, None)
        else:
            el.set(name, str(value))


def set_style(el, style):
    """Fusiona propiedades CSS en ``style``; un valor vacío o nulo quita la propiedad."""
    current = {}
    for part in (el.get('style') or '').split(';'):
        if ':' in part:
            key, value = part.split(':', 1)
            current[key.strip()] = value.strip()
    for key, value in (style or {}).items():
        if not re.match(r'^-{0,2}[a-zA-Z][\w-]*$', key):
            raise ValueError(f"invalid CSS property {key!r}")
        if value in (None, ''):
            current.pop(key, None)
        else:
            check_attribute('style', f'{key}: {value}')
            if re.search(r'[;{}<>]', str(value)):
                raise ValueError(f"invalid CSS value for {key!r}")
            current[key] = str(value)
    if current:
        el.set('style', ' '.join(f'{k}: {v};' for k, v in current.items()))
    else:
        el.attrib.pop('style', None)


def _fragments(markup):
    elements = []
    for el in html.fragments_fromstring(markup):
        if isinstance(el, str):
            if el.strip():
                raise ValueError("text outside an element; wrap it in a tag")
            continue
        elements.append(el)
    return elements


def _to_etree(el):
    return etree.fromstring(etree.tostring(el))


def parse_block_markup(markup):
    """Elementos de un bloque del catálogo ya renderizado (lo mismo que el editor
    suelta en la página); solo se rechazan QWeb y manejadores de eventos."""
    result = []
    for el in _fragments(markup):
        for node in el.iter():
            if isinstance(node.tag, str):
                for name in node.attrib:
                    if FORBIDDEN_ATTR_RE.match(name):
                        raise ValueError(f"the block renders a forbidden attribute {name!r}")
        result.append(_to_etree(el))
    return result


def parse_embed_code(markup):
    """El código de un bloque «Embed Code»: el HTML que el usuario escribe en su
    diálogo (puede tener scripts e iframes), pero nunca QWeb, que se ejecuta en el servidor."""
    result = []
    for el in _fragments(markup):
        for node in el.iter():
            if not isinstance(node.tag, str):
                continue
            if node.tag.lower() == 't' or any(n.lower().startswith('t-') for n in node.attrib):
                raise ValueError("embedded code cannot contain QWeb (t-* attributes or <t>)")
        result.append(_to_etree(el))
    return result


def parse_rich_text(markup):
    """Texto con formato, como lo que se escribe en el editor: párrafos, listas,
    títulos, negrita, cursiva, enlaces. Sin estructura de bloques, imágenes ni scripts."""
    wrapper = html.fragment_fromstring(markup or '', create_parent='div')
    for node in wrapper.iterdescendants():
        if not isinstance(node.tag, str):
            continue
        if node.tag.lower() not in RICH_TEXT_TAGS:
            raise ValueError(f"<{node.tag}> is not text formatting; add blocks with website_insert_block "
                             f"and images with website_set_image")
        for name, value in node.attrib.items():
            if name.lower() not in RICH_TEXT_ATTRS:
                raise ValueError(f"the attribute {name!r} is not allowed in text")
            check_attribute(name, value)
    return _to_etree(wrapper)


def is_text_container(el):
    """Lo que el editor deja escribir: un elemento sin bloques, filas, columnas ni medios dentro."""
    if el.tag not in TEXT_TAGS:
        return False
    for node in el.iterdescendants():
        if isinstance(node.tag, str) and node.tag not in RICH_TEXT_TAGS:
            return False
    return not (el.tag == 'div' and (el.get('data-snippet') or any(
        c in ('row', 'container', 'container-fluid') or c.startswith(('col', 's_'))
        for c in (el.get('class') or '').split())))


def ensure_text_container(el):
    ensure_editable(el)
    if not is_text_container(el):
        raise ValueError(f"<{el.tag}> holds blocks, columns or media, not text; target the title, paragraph, "
                         f"link or button inside it (e.g. selector 'h2' or 'p')")


def set_text(el, text):
    """Reemplaza el texto de un título, párrafo, enlace o botón."""
    ensure_text_container(el)
    for child in list(el):
        el.remove(child)
    el.text = text


def set_rich_text(el, markup):
    """Reemplaza el contenido de un elemento de texto por texto con formato."""
    ensure_text_container(el)
    content = parse_rich_text(markup)
    for child in list(el):
        el.remove(child)
    el.text = content.text
    for child in content:
        el.append(child)
