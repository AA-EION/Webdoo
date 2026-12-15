# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas de diseño: tema, paleta, fuentes, encabezado, pie, botones y logo.

El editor guarda el diseño como variables SCSS en dos archivos
personalizables del sitio (``user_values.scss`` y ``user_color_palette.scss``)
y activa vistas para el encabezado y el pie. Estas herramientas hacen lo
mismo con ``website.assets.make_scss_customization`` y ``theme.utils``.
"""
import base64
import binascii
import re

from odoo.tools.binary import BinaryBytes

from . import mcp_tool
from .website import WEBSITE_ID, _website

VALUES_URL = '/website/static/src/scss/options/user_values.scss'
COLORS_URL = '/website/static/src/scss/options/colors/user_color_palette.scss'
BUNDLE = 'web.assets_frontend'
COLOR_KEYS = {f'o-color-{i}' for i in range(1, 6)}
KEY_RE = re.compile(r'^[a-z][a-z0-9-]*$')
VALUE_RE = re.compile(r'^[^;{}<>\n\\]*$')
COLOR_RE = re.compile(r'^(#[0-9a-fA-F]{3,8}|(rgb|rgba|hsl|hsla)\([0-9.,%\s/]+\)|null)$')
MAP_LINE_RE = re.compile(r"^\s*'([a-z0-9-]+)'\s*:\s*(.+?),?\s*$", re.M)

# Variables que el panel "Theme" del editor cambia, con su significado.
DESIGN_VARIABLES = {
    'font': 'Body font name', 'headings-font': 'Headings font', 'navbar-font': 'Menu font',
    'buttons-font': 'Buttons font', 'font-size-base': 'Base font size (e.g. 1rem)',
    'body-line-height': 'Line height', 'headings-line-height': 'Headings line height',
    'h1-font-size': 'H1 size (e.g. 3.5rem)', 'small-font-size': 'Small text size',
    'paragraph-margin-bottom': 'Space after paragraphs',
    'layout': "'full' or 'boxed'", 'color-palettes-name': 'Name of a built-in palette',
    'btn-border-radius': 'Button corners', 'btn-padding-y': 'Button vertical padding',
    'btn-padding-x': 'Button horizontal padding', 'btn-font-size': 'Button font size',
    'input-border-radius': 'Input corners', 'input-padding-y': 'Input vertical padding',
    'logo-height': 'Logo height in the header', 'fixed-logo-height': 'Logo height when the header is fixed',
    'header-font-size': 'Menu font size', 'link-underline': "'never', 'hover' or 'always'",
    'btn-ripple': 'Ripple effect on buttons (true/false)', 'footer-scrolltop': 'Back-to-top button (true/false)',
    'menu': 'Header color combination (1-5)', 'footer': 'Footer color combination (1-5)',
    'copyright': 'Copyright color combination (1-5)',
}
HEADER_TEMPLATES = ['default', 'hamburger', 'vertical', 'sidebar', 'boxed', 'stretch', 'search',
                    'sales_one', 'sales_two', 'sales_three', 'sales_four']
FOOTER_TEMPLATES = ['default', 'descriptive', 'centered', 'links', 'minimalist', 'contact', 'call_to_action',
                    'headline', 'mega', 'mega_columns', 'mega_links', 'mega_cards']


def _assets(env, website):
    return env['website.assets'].with_context(website_id=website.id)


def _read_map(env, website, url):
    assets = _assets(env, website)
    custom = assets._get_custom_attachment(assets._make_custom_asset_url(url, BUNDLE))
    if not custom:
        return {}
    raw = custom.raw
    content = bytes(getattr(raw, 'content', raw) or b'').decode()
    return {key: value.strip().strip("'") for key, value in MAP_LINE_RE.findall(content) if value.strip() != 'null'}


def _scss_value(key, value):
    value = str(value).strip()
    if not VALUE_RE.match(value):
        raise ValueError(f"invalid value for {key!r}")
    if key in COLOR_KEYS:
        if not COLOR_RE.match(value):
            raise ValueError(f"{key} must be a CSS color (#rrggbb, rgb(), hsl())")
        return value
    if value in ('null', 'true', 'false') or re.match(r'^-?[0-9.]+(px|rem|em|%|vh|vw)?$', value):
        return value
    return "'%s'" % value.replace("'", '')


def _theme_utils(env, website):
    return env['theme.utils'].with_context(website_id=website.id)


@mcp_tool('website_list_themes', readonly=True, title="List themes",
          description="Themes that can be applied to the website (Webdoo and Odoo design themes), with the one in "
                      "use. Webdoo themes have author 'Issen Software Group'.",
          schema={'type': 'object', 'properties': {
              'search': {'type': 'string', 'description': 'Filter on name, category or keywords'},
              'website_id': WEBSITE_ID}})
def website_list_themes(env, search=None, website_id=None):
    website = _website(env, website_id)
    Module = env['ir.module.module'].sudo()
    domain = [('name', '=like', 'theme_%'), ('name', 'not in', ('theme_default', 'theme_common'))]
    themes = []
    for module in Module.search(domain, order='sequence, name'):
        if module.name.count('_') > 1 and Module.search_count([('name', '=', module.name.rsplit('_', 1)[0])]):
            continue  # extensiones de un tema (theme_x_sale)
        text = f'{module.name} {module.shortdesc} {module.summary or ""} {module.category_id.name or ""}'
        if search and search.lower() not in text.lower():
            continue
        themes.append({
            'name': module.name, 'title': module.shortdesc, 'summary': module.summary or '',
            'description': module.description or '' if len(module.description or '') < 400 else '',
            'category': module.category_id.name or '', 'author': module.author or '',
            'state': module.state, 'image': f'/{module.name}/static/description/{module.name[6:]}_screenshot.webp',
        })
    return {'current': website.theme_id.name or False, 'themes': themes}


@mcp_tool('website_apply_theme', gates=('code',), title="Apply a theme",
          description="Install a theme on the website, replacing the current one. Pages keep their content; "
                      "colors, fonts, header and footer come from the theme. This installs a module.",
          schema={'type': 'object', 'required': ['name'], 'properties': {
              'name': {'type': 'string', 'description': 'Theme module, e.g. theme_rosal'}, 'website_id': WEBSITE_ID}})
def website_apply_theme(env, name, website_id=None):
    website = _website(env, website_id)
    theme = env['ir.module.module'].search([('name', '=', name), ('name', '=like', 'theme_%')])
    if not theme:
        raise ValueError(f"theme {name!r} not found; see website_list_themes")
    theme.with_context(website_id=website.id).button_choose_theme()
    return {'website_id': website.id, 'theme': website.theme_id.name}


@mcp_tool('website_get_design', readonly=True, title="Get the design",
          description="Theme, palette colors (o-color-1 to o-color-5), fonts, header and footer templates, button "
                      "shapes and every other design value changed on this website. Values the website did not "
                      "change come from the theme and are not listed.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def website_get_design(env, website_id=None):
    website = _website(env, website_id)
    values = _read_map(env, website, VALUES_URL)
    colors = _read_map(env, website, COLORS_URL)
    return {
        'theme': website.theme_id.name or False,
        'colors': {k: v for k, v in colors.items() if k in COLOR_KEYS},
        'values': values,
        'header_template': values.get('header-template') or 'default',
        'footer_template': values.get('footer-template') or 'default',
        'known_variables': DESIGN_VARIABLES,
        'header_templates': HEADER_TEMPLATES,
        'footer_templates': FOOTER_TEMPLATES,
    }


@mcp_tool('website_set_design', title="Change the design",
          description="Change design values like the editor's Theme panel: 'colors' (o-color-1 to o-color-5; 1 "
                      "and 2 are the accents, 3 the light background, 4 white-ish, 5 the dark text), 'values' "
                      "(fonts, sizes, layout, button and input shapes, see website_get_design known_variables; "
                      "null resets one), header_template and footer_template.",
          schema={'type': 'object', 'properties': {
              'colors': {'type': 'object', 'description': "{'o-color-1': '#123456', ...}"},
              'values': {'type': 'object', 'description': "{'font': 'Inter', 'btn-border-radius': '10rem'}"},
              'header_template': {'type': 'string', 'enum': HEADER_TEMPLATES},
              'footer_template': {'type': 'string', 'enum': FOOTER_TEMPLATES},
              'website_id': WEBSITE_ID}})
def website_set_design(env, colors=None, values=None, header_template=None, footer_template=None, website_id=None):
    website = _website(env, website_id)
    assets = _assets(env, website)
    if colors:
        unknown = set(colors) - COLOR_KEYS
        if unknown:
            raise ValueError(f"not palette colors: {sorted(unknown)} (use o-color-1 to o-color-5)")
        assets.make_scss_customization(COLORS_URL, {k: _scss_value(k, v) for k, v in colors.items()})
    variables = {}
    for key, value in (values or {}).items():
        if not KEY_RE.match(key) or key in ('header-template', 'footer-template', 'google-fonts',
                                            'google-local-fonts', 'delete-font-attachment-id'):
            raise ValueError(f"{key!r} cannot be set here")
        variables[key] = 'null' if value is None else _scss_value(key, value)
    utils = _theme_utils(env, website)
    if header_template:
        variables['header-template'] = f"'{header_template}'"
        utils.enable_view('website.template_header_default' if header_template == 'default'
                          else f'website.template_header_{header_template}')
    if footer_template:
        variables['footer-template'] = f"'{footer_template}'"
        utils.enable_view('website.footer_custom' if footer_template == 'default'
                          else f'website.template_footer_{footer_template}')
    if variables:
        assets.make_scss_customization(VALUES_URL, variables)
    return website_get_design(env, website.id)


@mcp_tool('website_reset_design', gates=('irreversible',), title="Reset the design",
          description="Drop every design change made on this website (colors, fonts, values) and go back to the "
                      "theme's own design.",
          schema={'type': 'object', 'properties': {'website_id': WEBSITE_ID}})
def website_reset_design(env, website_id=None):
    website = _website(env, website_id)
    assets = _assets(env, website)
    assets.reset_asset(VALUES_URL, BUNDLE)
    assets.reset_asset(COLORS_URL, BUNDLE)
    _theme_utils(env, website)._reset_default_config()
    return website_get_design(env, website.id)


@mcp_tool('website_set_header_footer_options', title="Header and footer options",
          description="Turn on or off parts of the header and footer: logo, text, search box, call to action "
                      "button, social links, copyright, back-to-top button.",
          schema={'type': 'object', 'properties': {
              'logo': {'type': 'boolean'}, 'text': {'type': 'boolean'}, 'search': {'type': 'boolean'},
              'call_to_action': {'type': 'boolean'}, 'social_links': {'type': 'boolean'},
              'copyright': {'type': 'boolean'}, 'scroll_to_top': {'type': 'boolean'},
              'website_id': WEBSITE_ID}})
def website_set_header_footer_options(env, website_id=None, **options):
    website = _website(env, website_id)
    utils = _theme_utils(env, website)
    views = {
        'logo': ('website.option_header_brand_logo', False), 'text': ('website.header_text_element', False),
        'search': ('website.header_search_box', False), 'call_to_action': ('website.header_call_to_action', False),
        'social_links': ('website.header_social_links', False), 'copyright': ('website.footer_no_copyright', True),
        'scroll_to_top': ('website.option_footer_scrolltop', False),
    }
    changed = {}
    for name, value in options.items():
        if value is None or name not in views:
            continue
        xmlid, inverted = views[name]
        if not env.ref(xmlid, raise_if_not_found=False):
            continue
        (utils.enable_view if value != inverted else utils.disable_view)(xmlid)
        changed[name] = value
    if 'scroll_to_top' in changed:
        _assets(env, website).make_scss_customization(
            VALUES_URL, {'footer-scrolltop': 'true' if changed['scroll_to_top'] else 'false'})
    return {'changed': changed}


def _image(data_base64):
    try:
        data = base64.b64decode(data_base64, validate=True)
    except binascii.Error as e:
        raise ValueError("data_base64 is not valid base64") from e
    if len(data) > 5 * 1024 * 1024:
        raise ValueError("image larger than 5 MB")
    return BinaryBytes(data)


@mcp_tool('website_set_logo', gates=('files',), title="Set the logo or favicon",
          description="Replace the website logo, the favicon or the default image shown when a page is shared "
                      "on social networks (PNG, JPEG, WebP or SVG, base64).",
          schema={'type': 'object', 'required': ['data_base64'], 'properties': {
              'data_base64': {'type': 'string'},
              'kind': {'type': 'string', 'enum': ['logo', 'favicon', 'social_image'], 'default': 'logo'},
              'website_id': WEBSITE_ID}})
def website_set_logo(env, data_base64, kind='logo', website_id=None):
    website = _website(env, website_id)
    field = {'logo': 'logo', 'favicon': 'favicon', 'social_image': 'social_default_image'}[kind]
    website.write({field: _image(data_base64)})
    return {'website_id': website.id, 'updated': kind, 'url': f'/web/image/website/{website.id}/{field}'}
