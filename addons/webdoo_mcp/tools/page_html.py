# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Lectura y escritura de los bloques de una página (su vista QWeb).

Las herramientas de bloques cambian solo HTML estático: atributos, clases,
estilos y texto. Nunca escriben atributos QWeb (``t-*``), manejadores de
eventos (``on*``) ni URLs ``javascript:``, así que no necesitan el permiso
``code``, igual que el editor visual.
"""
import re

from lxml import etree, html

# Atributos que el editor visual no deja escribir: QWeb, eventos, y los que
# pueden llevar una URL ejecutable.
FORBIDDEN_ATTR_RE = re.compile(r'^(t-|on|xmlns|formaction$|srcdoc$)', re.I)
URL_ATTRS = {'href', 'src', 'action', 'poster', 'data', 'xlink:href'}
BAD_URL_RE = re.compile(r'^\s*(javascript|vbscript|data:text/html)', re.I)
BAD_STYLE_RE = re.compile(r'(expression\s*\(|javascript:|url\s*\(\s*["\']?\s*javascript)', re.I)
FORBIDDEN_TAGS = {'script', 'iframe', 'object', 'embed', 'base', 'meta', 'link', 't', 'style', 'frame', 'frameset'}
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


class PageDocument:
    """El arch de una página, con acceso a sus bloques de primer nivel."""

    def __init__(self, page):
        self.page = page
        self.view = page.view_id
        self.root = etree.fromstring(self.view.arch.encode())

    @property
    def area(self):
        """El contenedor editable principal de la página (``#wrap``)."""
        for xpath in ("//*[@id='wrap']", "//*[contains(concat(' ', @class, ' '), ' oe_structure ')]"):
            found = self.root.xpath(xpath)
            if found:
                return found[0]
        raise ValueError("this page has no editable area (#wrap)")

    def blocks(self):
        return [el for el in self.area if isinstance(el.tag, str)]

    def block(self, index):
        blocks = self.blocks()
        if not isinstance(index, int) or not 0 <= index < len(blocks):
            raise ValueError(f"block index {index} out of range (the page has {len(blocks)} blocks)")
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

    def save(self):
        arch = etree.tostring(self.root, encoding='unicode')
        self.view.with_context(website_id=self.page.website_id.id).write({'arch': arch})
        return self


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


def set_classes(el, add=(), remove=()):
    for name in list(add or ()) + list(remove or ()):
        if not CLASS_RE.match(name):
            raise ValueError(f"invalid class name {name!r}")
    classes = [c for c in (el.get('class') or '').split() if c not in set(remove or ())]
    classes += [c for c in (add or ()) if c not in classes]
    if classes:
        el.set('class', ' '.join(classes))
    elif 'class' in el.attrib:
        del el.attrib['class']


def set_attributes(el, attributes):
    for name, value in (attributes or {}).items():
        check_attribute(name, value)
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


def parse_fragment(markup):
    """HTML a elementos lxml, rechazando QWeb, scripts y manejadores de eventos."""
    elements = html.fragments_fromstring(markup)
    result = []
    for el in elements:
        if isinstance(el, str):
            if el.strip():
                raise ValueError("text outside an element; wrap it in a tag")
            continue
        for node in el.iter():
            if not isinstance(node.tag, str):
                continue
            if node.tag.lower() in FORBIDDEN_TAGS:
                raise ValueError(f"<{node.tag}> needs the website_set_page_content tool (code permission)")
            for name, value in node.attrib.items():
                check_attribute(name, value)
        result.append(etree.fromstring(etree.tostring(el)))
    return result


def set_text(el, text):
    """Reemplaza el texto de un elemento sin hijos de bloque (títulos, párrafos, botones)."""
    for child in list(el):
        el.remove(child)
    el.text = text
