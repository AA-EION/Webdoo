# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Lo que ofrecen las opciones del panel lateral del editor.

Las opciones del editor se declaran en las plantillas XML de los módulos
instalados (``static/src/**/*.xml``): ``classAction``, ``dataAttributeAction``,
``attributeAction``, ``styleAction`` y las listas de ``setClassRange``. De ahí
sale el vocabulario que ``website_set_block_options`` acepta. Lo que el editor
calcula en JavaScript (colores del tema, espaciado arrastrando el borde,
columnas y rejilla, visibilidad por dispositivo, bordes, sombras y fondos) se
describe con las familias de abajo, sacadas de ese mismo código.
"""
import glob
import os
import re

from odoo.modules import get_module_path

ATTR_RE = re.compile(
    r'\b(classAction|dataAttributeAction|attributeAction|styleAction|actionParam|actionValue|classActionValue)'
    r'="([^"]*)"')
LITERAL_RE = re.compile(r"'([^']*)'")
MAIN_PARAM_RE = re.compile(r"mainParam:\s*'([^']+)'")
CLASS_TOKEN_RE = re.compile(r'^[A-Za-z_][\w-]*$')

# Clases que el editor pone desde JavaScript (no están en las plantillas).
CLASS_FAMILIES = [
    r'o_cc', r'o_cc\d+', r'o_colored_level',  # combinaciones de color del tema
    r'(bg|text|border)-o-color-\d', r'text-bg-\S+',
    (r'(bg|text|border)-(primary|secondary|success|info|warning|danger|light|dark|white|black|body|muted|'
     r'black-\d+|white-\d+|\d{3}|gradient)'),
    r'p[tbsexy]?\d+', r'm[tbsexy]?\d+', r'p[tbsexy]?-\d', r'm[tbsexy]?-(\d|auto)',  # espaciado
    r'(col|offset|order)(-(sm|md|lg|xl|xxl))?-\d+', r'col(-(sm|md|lg|xl|xxl))?', r'g-col-(lg-)?\d+',
    r'g-height-\d+', r'o_grid_item\S*', r'o_grid_mode', r'o_grid_item_image\S*', r'row', r'g-\d',
    r'd(-(sm|md|lg|xl|xxl))?-(none|block|inline|inline-block|flex|inline-flex|grid)',  # visibilidad
    r'o_snippet_(desktop|mobile)_invisible', r'o_snippet_override_invisible', r'o_conditional_hidden',
    r'rounded(-\d|-circle|-pill|-top|-bottom|-start|-end)?', r'shadow(-sm|-lg|-none)?',
    r'border(-\d|-top|-bottom|-start|-end|-0)?',
    r'text-(start|center|end|justify|uppercase|lowercase|capitalize|break|nowrap|truncate)',
    (r'(justify-content|align-items|align-self|align-content)-(start|end|center|between|around|evenly|stretch|'
     r'baseline)'), r'flex-(row|column|wrap|nowrap|grow-\d|shrink-\d)\S*',
    r'w-(25|50|75|100|auto)', r'h-(25|50|75|100|auto)', r'mw-100', r'mh-100',
    r'container', r'container-fluid', r'o_container_small',
    r'o_half_screen_height', r'o_full_screen_height', r'o_full_screen_height_\S+',
    r'oe_img_bg', r'o_bg_img_\S+', r'parallax', r's_parallax_\S+', r'o_we_shape', r'o_we_animated',
    r'o_anim_\S+', r'o_animate', r'o_animate_on_scroll', r'o_animate_both_scroll', r'o_animating',
    r'(fw|fs|lh)-\S+', r'display-\d', r'lead', r'small', r'h\d',
    r'btn', r'btn-(sm|lg|block|outline-\S+|fill-\S+|primary|secondary|link|custom|\S+)',
    r'img', r'img-fluid', r'img-thumbnail', r'o_we_custom_image', r'oi', r'oi-\S+', r'fa', r'fa-\S+',
    r'ratio', r'ratio-\S+', r'opacity-\d+', r'overflow-\S+', r'position-\S+', r'z-index-\S+',
]
CLASS_FAMILY_RE = re.compile('^(' + '|'.join(CLASS_FAMILIES) + ')$')

# Propiedades CSS de las opciones hechas en JavaScript (bordes, sombras, fondos,
# espaciado, tamaño, animación) y las variables CSS (``--*``) de los bloques.
STYLE_FAMILIES = re.compile(
    r'^(--[\w-]+|background(-color|-image|-position|-size|-repeat|-attachment|-blend-mode)?|color|'
    r'border(-(top|bottom|left|right))?(-(width|style|color))?|border-radius|border-(top|bottom)-(left|right)-radius|'
    r'box-shadow|padding(-(top|bottom|left|right))?|margin(-(top|bottom|left|right))?|'
    r'(min-|max-)?(width|height)|opacity|animation-(duration|delay|timing-function|iteration-count)|'
    r'text-align|font-size|font-weight|font-family|line-height|letter-spacing|gap|row-gap|column-gap|'
    r'grid-(area|row|column|row-start|row-end|column-start|column-end)|z-index|aspect-ratio|object-fit|'
    r'object-position|transform|filter|mix-blend-mode|stroke|fill|order)$')

# Atributos ``data-*`` que el editor maneja desde JavaScript.
DATA_FAMILIES = re.compile(
    r'^data-(bg-video-src|bg-video-is-file|shape|shape-colors|shape-flip|shape-animation-speed|'
    r'scroll-background-ratio|scroll-zone-start|scroll-zone-end|visibility\S*|oe-shape-data|'
    r'gl-filter|filter-options|original-\S+|mimetype\S*|resize-width|quality|attachment-id|'
    r'hover-effect\S*|shape-\S+|file-name|format-mimetype|anim\S*|bs-\S+|interval|row-count|'
    r'number-of-elements\S*|template-key|filter-id|custom-template-data|columns|snippet-\S+|vcss|vxml|'
    r'vjs|display|name-hidden)$')

_CACHE = {}


def _snake_to_kebab(name):
    return re.sub(r'(?<!^)(?=[A-Z])', '-', name).lower()


def _scan(paths):
    classes, data_attrs, attrs, styles = set(), set(), set(), set()
    for path in paths:
        try:
            with open(path, encoding='utf-8') as f:
                text = f.read()
        except OSError:
            continue
        if 'Builder' not in text:
            continue
        for kind, value in ATTR_RE.findall(text):
            literals = LITERAL_RE.findall(value)
            if kind in ('classAction', 'actionParam', 'actionValue', 'classActionValue'):
                for literal in literals:
                    classes.update(t for t in literal.split() if CLASS_TOKEN_RE.match(t))
            elif kind == 'dataAttributeAction':
                data_attrs.update('data-' + _snake_to_kebab(n) for n in literals[:1] if CLASS_TOKEN_RE.match(n))
            elif kind == 'attributeAction':
                attrs.update(n for n in literals[:1] if CLASS_TOKEN_RE.match(n))
            elif kind == 'styleAction':
                styles.update(MAIN_PARAM_RE.findall(value) or literals[:1])
    return {'classes': classes, 'data': data_attrs, 'attributes': attrs, 'styles': styles}


def vocabulary(env):
    """Clases, atributos y estilos que ofrecen las opciones de los módulos instalados."""
    env.cr.execute("SELECT name FROM ir_module_module WHERE state = 'installed' ORDER BY name")
    modules = tuple(name for name, in env.cr.fetchall())
    if modules not in _CACHE:
        paths = []
        for module in modules:
            root = get_module_path(module, display_warning=False)
            if root:
                paths += glob.glob(os.path.join(root, 'static', 'src', '**', '*.xml'), recursive=True)
        _CACHE.clear()
        _CACHE[modules] = _scan(paths)
    return _CACHE[modules]


def block_classes(env, block):
    """Clases con que el bloque viene en el catálogo: sus variantes las ponen y quitan."""
    key = block.get('data-snippet')
    if not key:
        return set()
    view = env['ir.ui.view'].sudo().search([('key', 'like', f'%.{key}'), ('type', '=', 'qweb')], limit=5)
    classes = set()
    for arch in view.mapped('arch_db'):
        for value in re.findall(r'class="([^"]*)"', arch or ''):
            classes.update(t for t in value.split() if CLASS_TOKEN_RE.match(t))
    return classes


def check_option_values(env, block, add_classes=(), remove_classes=(), attributes=None, style=None):
    """``ValueError`` si algo no es un valor que ofrezcan las opciones del editor."""
    vocab = vocabulary(env)
    known = vocab['classes'] | block_classes(env, block)
    bad = [c for c in [*(add_classes or ()), *(remove_classes or ())]
           if c not in known and not CLASS_FAMILY_RE.match(c)]
    if bad:
        raise ValueError(f"no option of the editor sets the class(es) {bad}; see website_list_option_values")
    for name in attributes or {}:
        lower = name.lower()
        if lower.startswith('data-'):
            if lower not in vocab['data'] and not DATA_FAMILIES.match(lower):
                raise ValueError(f"no option of the editor sets {name!r}; see website_list_option_values")
        elif lower not in vocab['attributes'] and lower not in ('id', 'alt', 'loading', 'role', 'aria-hidden'):
            raise ValueError(f"no option of the editor sets the attribute {name!r}; see website_list_option_values")
    for prop in style or {}:
        if prop not in vocab['styles'] and not STYLE_FAMILIES.match(prop):
            raise ValueError(f"no option of the editor sets the CSS property {prop!r}; see website_list_option_values")
