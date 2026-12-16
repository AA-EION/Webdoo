# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Formularios del sitio (bloque «Form»), como sus opciones en el editor.

El editor dibuja cada campo en el navegador con las plantillas de
``website/static/src/builder/plugins/form/form.edit.xml`` (``renderField``) y
lee un campo existente con ``setActiveProperties``/``getFieldFormat``
(``utils.js``). Aquí está ese mismo código en Python. Los modelos y campos que
un formulario puede usar vienen de los métodos del servidor que llama el editor
(``ir.model.get_compatible_form_models`` y ``get_authorized_fields``) y, al
guardar, los campos del modelo se habilitan con ``formbuilder_whitelist``, como
hace el editor.
"""
import random
import string

from lxml import etree

from . import mcp_tool
from .blocks import AREA, BLOCK, TARGET, _doc
from .page_html import check_attribute

CUSTOM_TYPES = ['char', 'text', 'email', 'tel', 'url', 'integer', 'float', 'date', 'datetime', 'boolean',
                'selection', 'many2one', 'one2many', 'binary']
CUSTOM_TYPE_HELP = ("char (text), text (long text), email, tel, url, integer, float, date, datetime, boolean "
                    "(checkbox), selection (radio buttons), many2one (dropdown), one2many (multiple checkboxes), "
                    "binary (file upload)")
LABEL_POSITIONS = ['left', 'top', 'right', 'none']
SUCCESS_MODES = ['redirect', 'message', 'nothing']
DEFAULT_DESCRIPTIONS = {
    'default': "Describe your field here.",
    'boolean': None,  # con enlace: ver _description_element
    'email_to': "Separate email addresses with a comma.",
}
DEFAULT_OPTIONS = ["Option 1", "Option 2", "Option 3"]


def _cls(*parts):
    return ' '.join(' '.join(p for p in parts if p).split())


def html_id(prefix='o'):
    """``generateHTMLId``."""
    return prefix + ''.join(random.choices(string.ascii_lowercase + string.digits, k=12))


def _has(el, cls):
    return cls in (el.get('class') or '').split()


def _find(el, cls):
    found = el.xpath(f".//*[contains(concat(' ', normalize-space(@class), ' '), ' {cls} ')]")
    return found[0] if found else None


def _sub(parent, tag, attrs=None, text=None):
    el = etree.SubElement(parent, tag, {k: str(v) for k, v in (attrs or {}).items() if v is not None})
    if text is not None:
        el.text = text
    return el


# -- dibujar un campo (renderField + form.edit.xml) -------------------------------------

def _label_content(label_el, field, fmt):
    _sub(label_el, 'span', {'class': 's_website_form_label_content'},
         field.get('label') or field.get('string') or field.get('name'))
    required = field.get('required') or field.get('modelRequired')
    if (required and fmt.get('requiredMark')) or (not required and fmt.get('optionalMark')):
        _sub(label_el, 'span', {'class': 's_website_form_mark'}, ' ' + (fmt.get('mark') or ''))


def _description(parent, field, fmt, mark=None):
    description = field.get('description')
    if not description:
        return
    span = _sub(parent, 'span', {'class': 's_website_form_field_description small form-text text-muted',
                                 'contenteditable': 'true', 'data-description-mark': mark})
    if isinstance(description, str):
        span.text = description
    elif field['type'] == 'boolean':
        span.text = "I agree to the "
        link = _sub(span, 'a', {'class': 'o_translate_inline', 'href': '#bottom', 'target': '_blank'},
                    "Terms & Conditions")
        link.tail = None
    elif field.get('name') in ('email_cc', 'email_to'):
        span.text = DEFAULT_DESCRIPTIONS['email_to']
    else:
        span.text = DEFAULT_DESCRIPTIONS['default']


def _required(field):
    return '1' if (field.get('required') or field.get('modelRequired')) else None


def _input_content(parent, field, kind):
    """El control del campo según su tipo (las plantillas ``website.form_field_*``)."""
    fid, name, fmt = field['id'], field.get('name'), field['formatInfo']
    if kind == 'hidden':
        _sub(parent, 'input', {'type': 'hidden', 'class': 'form-control s_website_form_input', 'name': name,
                               'value': field.get('value') or '', 'id': fid})
    elif kind in ('char', 'email', 'tel', 'url'):
        _sub(parent, 'input', {
            'type': field.get('inputType') or 'text', 'class': 'form-control s_website_form_input', 'name': name,
            'required': _required(field), 'value': field.get('value') or '', 'data-fill-with': field.get('fillWith'),
            'placeholder': field.get('placeholder') or None, 'id': fid, 'minlength': field.get('minLength'),
            'maxlength': field.get('maxLength')})
    elif kind in ('text', 'html'):
        _sub(parent, 'textarea', {
            'class': 'form-control s_website_form_input', 'name': name, 'required': _required(field),
            'placeholder': field.get('placeholder') or None, 'id': fid, 'rows': field.get('rows') or 3,
            'maxlength': field.get('maxLength'), 'minlength': field.get('minLength')}, field.get('value') or '')
    elif kind in ('integer', 'float', 'monetary'):
        _sub(parent, 'input', {
            'type': 'number', 'class': 'form-control s_website_form_input', 'name': name,
            'step': '1' if kind == 'integer' else 'any', 'required': _required(field),
            'value': field.get('value') or '', 'placeholder': field.get('placeholder') or None, 'id': fid})
    elif kind in ('date', 'datetime'):
        group = _sub(parent, 'div', {'class': f's_website_form_{kind} input-group date'})
        _sub(group, 'input', {
            'type': 'text', 'class': 'form-control datetimepicker-input s_website_form_input', 'name': name,
            'required': _required(field), 'value': field.get('value') or '',
            'placeholder': field.get('placeholder') or None, 'id': fid})
        icon = _sub(group, 'div', {'class': 'input-group-text o_input_group_date_icon'})
        _sub(icon, 'i', {'class': 'oi oi-filled', 'data-icon': 'calendar_today'})
    elif kind == 'boolean':
        check = _sub(parent, 'div', {'class': 'form-check'})
        _sub(check, 'input', {
            'type': 'checkbox', 'value': 'Yes', 'class': 's_website_form_input form-check-input', 'name': name,
            'checked': 'checked' if field.get('value') else None, 'required': _required(field), 'id': fid})
    elif kind in ('selection', 'one2many'):
        records = field.get('records') or []
        if not records:
            _sub(parent, 'input', {'class': ('form-control ' if kind == 'one2many' else '') + 's_website_form_input',
                                   'name': name, 'required': _required(field),
                                   'placeholder': "No matching record!", 'disabled': ''})
            if kind == 'one2many':
                return
        multiple = _sub(parent, 'div', {'class': 'row s_col_no_resize s_col_no_bgcolor s_website_form_multiple',
                                        'data-name': name, 'data-display': fmt.get('multiPosition')})
        horizontal = fmt.get('multiPosition') == 'horizontal'
        for i, record in enumerate(records):
            record_id = f'{fid}{i}'
            box = _sub(multiple, 'div', {'class': _cls('radio' if kind == 'selection' else 'checkbox', 'col-12',
                                                       horizontal and 'col-lg-4 col-md-6')})
            check = _sub(box, 'div', {'class': 'form-check'})
            _sub(check, 'input', {
                'type': 'radio' if kind == 'selection' else 'checkbox',
                'class': 's_website_form_input form-check-input', 'id': record_id, 'name': name,
                'checked': 'checked' if record.get('selected') else None, 'value': record['id'],
                'required': _required(field)})
            _sub(check, 'label', {'class': 'form-check-label s_website_form_check_label', 'for': record_id},
                 str(record.get('display_name') or ''))
    elif kind == 'many2one':
        records = field.get('records') or []
        if not records:
            _sub(parent, 'input', {'class': 'form-control s_website_form_input', 'name': name,
                                   'required': _required(field), 'placeholder': "No matching record!",
                                   'disabled': ''})
            return
        select = _sub(parent, 'select', {
            'class': 'form-select s_website_form_input', 'name': name, 'required': _required(field), 'id': fid,
            'data-fill-with': field.get('fillWith'),
            'data-link-state-to-country': ('true' if field.get('linkStateToCountry') else 'false')
            if name == 'state_id' else None})
        if field.get('allowEmpty'):
            _sub(select, 'option', {'class': 's_website_form_empty_option', 'value': '', 'selected': 'selected'},
                 field.get('placeholder') or '')
        for i, record in enumerate(records):
            _sub(select, 'option', {'id': f'{fid}{i}', 'value': record['id'],
                                    'selected': 'selected' if record.get('selected') else None},
                 str(record.get('display_name') or ''))
    elif kind == 'binary':
        many = int(field.get('maxFilesNumber') or 1) > 1
        _sub(parent, 'input', {
            'type': 'file', 'class': 'form-control s_website_form_input', 'name': name, 'required': _required(field),
            'multiple': '' if many else None, 'id': fid,
            'data-max-files-number': field.get('maxFilesNumber') or '1',
            'data-max-file-size': field.get('maxFileSize') or '64', 'accept': field.get('accept')})


def render_field(field):
    """``renderField``: el elemento de un campo descrito por ``field``."""
    field = dict(field)
    field.setdefault('id', html_id())
    fmt = field.setdefault('formatInfo', {})
    kind = 'many2many' if field['type'] == 'tags' else field['type']
    if kind in ('url', 'email', 'tel'):
        field['inputType'] = kind
    is_check = kind in ('boolean', 'selection') or (kind == 'one2many' and field.get('relation') != 'ir.attachment')
    if field.get('relation') == 'ir.attachment' and kind in ('many2one', 'one2many', 'many2many'):
        if kind != 'many2one':
            field['maxFilesNumber'] = field.get('maxFilesNumber') or 10
        kind = 'binary'
    if kind == 'many2many':
        kind = 'one2many'
    type_classes = None
    description_mark = None
    if kind == 'boolean':
        if fmt.get('textPosition') in ('top', 'center', 'wrap'):
            type_classes = 's_website_form_description_' + fmt['textPosition']
        description_mark = ' ' + (fmt.get('mark') or '')
    required, model_required = field.get('required'), field.get('modelRequired')
    root = etree.Element('div', {
        'class': _cls('s_website_form_field mb-3', fmt.get('col') or 'col-12', fmt.get('offset'),
                      field.get('custom') and 's_website_form_custom',
                      (required and 's_website_form_required') or (model_required and 's_website_form_model_required'),
                      field.get('hidden') and 's_website_form_field_hidden',
                      field.get('dnone') and 's_website_form_dnone', type_classes),
        'data-type': field['type'], 'data-name': 'Field'})
    position = fmt.get('labelPosition') or 'left'
    width = f"width: {fmt.get('labelWidth') or '200px'}"
    if position not in ('none', 'top'):
        row = _sub(root, 'div', {'class': 'row s_col_no_resize s_col_no_bgcolor'})
        label = _sub(row, 'label', {'class': _cls(not is_check and 'col-form-label', 'col-sm-auto s_website_form_label',
                                                  position == 'right' and 'text-end',
                                                  fmt.get('labelInvisible') and 'invisible'),
                                    'style': width, 'for': field['id']})
        _label_content(label, field, fmt)
        holder = _sub(row, 'div', {'class': 'col-sm'})
    else:
        label = _sub(root, 'label', {'class': _cls('s_website_form_label', position == 'none' and 'd-none'),
                                     'style': width, 'for': field['id']})
        _label_content(label, field, fmt)
        holder = root
    _input_content(holder, field, kind)
    _description(holder, field, fmt, description_mark)
    for el in root.iter():
        for attr in ('name', 'data-name'):
            if el.get(attr):
                el.set(attr, el.get(attr).replace('"', '&quot;'))
    return root


# -- leer un formulario (setActiveProperties, getFieldFormat, getListItems) -------------

def _label_position(field_el):
    label = _find(field_el, 's_website_form_label')
    if field_el.xpath(".//*[contains(concat(' ', normalize-space(@class), ' '), ' row ')]"
                      "[not(contains(concat(' ', normalize-space(@class), ' '), ' s_website_form_multiple '))]"):
        return 'right' if _has(label, 'text-end') else 'left'
    return 'none' if _has(label, 'd-none') else 'top'


def _style_width(el):
    for part in (el.get('style') or '').split(';'):
        if ':' in part and part.split(':', 1)[0].strip() == 'width':
            return part.split(':', 1)[1].strip()
    return ''


def _input(field_el):
    return _find(field_el, 's_website_form_input')


def field_name(field_el):
    multiple = _find(field_el, 's_website_form_multiple')
    if multiple is not None:
        return multiple.get('data-name')
    inp = _input(field_el)
    return inp.get('name') if inp is not None else None


def _records(field_el):
    select = field_el.find('.//select')
    multiple = _find(field_el, 's_website_form_multiple')
    result = []
    if select is not None:
        for opt in select.findall('option'):
            if opt.get('value') == '_other' or _has(opt, 's_website_form_empty_option'):
                continue
            result.append({'id': opt.get('value'), 'display_name': (opt.text or '').strip(),
                           'selected': opt.get('selected') is not None})
    elif multiple is not None:
        for inp in multiple.xpath(".//*[contains(@class, 'checkbox') or contains(@class, 'radio')]//input"):
            if inp.get('value') == '_other':
                continue
            label = inp.getnext()
            result.append({'id': inp.get('value'), 'display_name': ''.join(label.itertext()).strip() if label is not None else '',
                           'selected': inp.get('checked') is not None})
    return result


def _form_mark(form):
    return {'requiredMark': _has(form, 'o_mark_required'), 'optionalMark': _has(form, 'o_mark_optional'),
            'mark': form.get('data-mark') or ''}


def read_field(field_el, form):
    """El campo como lo describe el editor (``getActiveField`` sin pedir registros)."""
    classes = (field_el.get('class') or '').split()
    kind = field_el.get('data-type')
    inp = field_el.xpath(".//input[@type='text' or @type='email' or @type='number' or @type='tel' or "
                         "@type='url'] | .//textarea")
    inp = inp[0] if inp else None
    file_el = field_el.find(".//input[@type='file']")
    select = field_el.find('.//select')
    description = _find(field_el, 's_website_form_field_description')
    label = _find(field_el, 's_website_form_label_content')
    mark = _find(field_el, 's_website_form_mark')
    multiple = _find(field_el, 's_website_form_multiple')
    fmt = {
        'labelPosition': _label_position(field_el),
        'labelWidth': _style_width(_find(field_el, 's_website_form_label')),
        'multiPosition': (multiple.get('data-display') if multiple is not None else None) or 'horizontal',
        'col': ' '.join(c for c in classes if c.startswith('col-')),
        'offset': ' '.join(c for c in classes if c.startswith('offset-')),
        'textPosition': next((c.replace('s_website_form_description_', '') for c in classes
                              if c.startswith('s_website_form_description_')), 'stacked')
        if kind == 'boolean' else 'stacked',
        'labelInvisible': _has(_find(field_el, 's_website_form_label'), 'invisible'),
        **_form_mark(form),
    }
    if mark is None:
        fmt['requiredMark'] = fmt['optionalMark'] = False
    field = {
        'name': field_name(field_el), 'type': kind, 'custom': 's_website_form_custom' in classes,
        'label': ''.join(label.itertext()) if label is not None else '',
        'required': 's_website_form_required' in classes, 'modelRequired': 's_website_form_model_required' in classes,
        'hidden': 's_website_form_field_hidden' in classes, 'dnone': 's_website_form_dnone' in classes,
        'placeholder': inp.get('placeholder') or '' if inp is not None else '',
        'description': ''.join(description.itertext()).strip() if description is not None else False,
        'records': _records(field_el), 'formatInfo': fmt,
    }
    target = _input(field_el)
    if target is not None and target.get('id'):
        field['id'] = target.get('id')[:-1] if target.get('type') in ('checkbox', 'radio') and kind != 'boolean' \
            else target.get('id')
    if inp is not None:
        field['value'] = inp.get('value') if inp.tag != 'textarea' else (inp.text or '')
        if inp.get('minlength'):
            field['minLength'] = int(inp.get('minlength'))
        if inp.get('maxlength'):
            field['maxLength'] = int(inp.get('maxlength'))
        if inp.get('data-fill-with'):
            field['fillWith'] = inp.get('data-fill-with')
        if inp.tag == 'textarea':
            field['rows'] = int(inp.get('rows') or 3)
    elif kind == 'boolean':
        field['value'] = field_el.find(".//input[@type='checkbox'][@checked]") is not None
    elif file_el is not None:
        field.update(maxFilesNumber=file_el.get('data-max-files-number'), maxFileSize=file_el.get('data-max-file-size'),
                     accept=file_el.get('accept'))
    elif select is not None:
        empty = _find(select, 's_website_form_empty_option')
        field['allowEmpty'] = empty is not None
        field['placeholder'] = (empty.text if empty is not None else '') or "Please choose any one option"
        if select.get('data-fill-with'):
            field['fillWith'] = select.get('data-fill-with')
    if field['name'] == 'state_id' and target is not None:
        field['linkStateToCountry'] = target.get('data-link-state-to-country') != 'false'
    if 's_website_form_field_hidden_if' in classes:
        field['visibility'] = {k: field_el.get(f'data-visibility-{k}') for k in ('dependency', 'comparator', 'condition')}
    return field


def summarize(field, position):
    data = {'position': position, 'name': field['name'], 'label': field['label'], 'type': field['type'],
            'custom': field['custom'], 'required': field['required'] or field['modelRequired'],
            'model_required': field['modelRequired'], 'hidden': field['hidden'] or field['dnone']}
    for key in ('placeholder', 'value', 'description'):
        if field.get(key):
            data[key] = field[key]
    if field.get('records'):
        data['options'] = [r['display_name'] for r in field['records']]
    if field.get('visibility'):
        data['visible_if'] = field['visibility']
    fmt = field['formatInfo']
    data['width'] = fmt.get('col') or 'col-12'
    data['label_position'] = fmt.get('labelPosition')
    return data


# -- el formulario en una zona editable -------------------------------------------------

class Form:
    def __init__(self, env, index, match=0, **area):
        self.env = env
        self.doc = _doc(env, **area)
        block = self.doc.element(index, '.s_website_form', None, match)
        forms = block.xpath('.//form')
        if not _has(block, 's_website_form') or not forms:
            raise ValueError("the element is not a Form block; insert website.s_website_form first")
        self.block, self.form = block, forms[0]
        rows = self.form.xpath(".//*[contains(concat(' ', normalize-space(@class), ' '), ' s_website_form_rows ')]")
        self.rows = rows[0] if rows else self.form

    @property
    def model(self):
        return self.form.get('data-model_name') or 'mail.mail'

    def field_els(self, with_hidden=True):
        return [el for el in self.rows if isinstance(el.tag, str) and _has(el, 's_website_form_field')
                and (with_hidden or not _has(el, 's_website_form_dnone'))]

    def field_el(self, position):
        fields = self.field_els(with_hidden=False)
        if not 0 <= position < len(fields):
            raise ValueError(f"field position {position} out of range (the form has {len(fields)} fields)")
        return fields[position]

    def submit(self):
        return _find(self.rows, 's_website_form_submit') if _find(self.rows, 's_website_form_recaptcha') is None \
            else _find(self.rows, 's_website_form_recaptcha')

    def insert(self, field_el, position=None):
        fields = self.field_els(with_hidden=False)
        if position is not None and position < len(fields):
            fields[position].addprevious(field_el)
        elif self.submit() is not None:
            self.submit().addprevious(field_el)
        else:
            self.rows.append(field_el)

    def authorized_fields(self, model=None):
        lang = self.doc.website.default_lang_id.code
        return self.env['ir.model'].with_context(additional_lang=lang).get_authorized_fields(model or self.model, {})

    def default_format(self):
        """``getDefaultFormat``."""
        label = _find(self.form, 's_website_form_label')
        return {'labelWidth': _style_width(label) if label is not None else '', 'labelPosition': 'left',
                'multiPosition': 'horizontal', **_form_mark(self.form), 'textPosition': 'stacked',
                'labelInvisible': False}

    def records_for(self, field):
        """``fetchFieldRecords``: opciones de un campo del modelo."""
        if field.get('type') == 'selection' and field.get('selection'):
            return [{'id': k, 'display_name': v} for k, v in field['selection']]
        relation = field.get('relation')
        if relation and relation != 'ir.attachment' and relation in self.env:
            names = ['display_name'] + (['country_id'] if field.get('name') == 'state_id' else [])
            domain = field.get('domain') if isinstance(field.get('domain'), list) else []
            return self.env[relation].with_context(lang=self.doc.lang).search_read(domain, names)
        return []

    def set_marks(self):
        """``setLabelsMark``."""
        for el in self.form.xpath(".//*[contains(concat(' ', normalize-space(@class), ' '), ' s_website_form_mark ')]"):
            el.getparent().remove(el)
        for el in self.form.xpath('.//*[@data-description-mark]'):
            el.set('data-description-mark', '')
        mark = self.form.get('data-mark')
        if not mark:
            return
        for field_el in self.field_els():
            required = _has(field_el, 's_website_form_required') or _has(field_el, 's_website_form_model_required')
            if (_has(self.form, 'o_mark_required') and required) or (_has(self.form, 'o_mark_optional') and not required):
                label = _find(field_el, 's_website_form_label')
                if label is not None:
                    _sub(label, 'span', {'class': 's_website_form_mark'}, f' {mark}')
                description = field_el.find('.//*[@data-description-mark]')
                if description is not None:
                    description.set('data-description-mark', f' {mark}')

    def add_hidden(self, name, value):
        """``addHiddenField``."""
        for el in self.field_els():
            if _has(el, 's_website_form_dnone') and el.xpath(f'.//input[@name={_literal(name)}]'):
                el.getparent().remove(el)
        if value or name == 'email_to':
            hidden = render_field({'name': name, 'value': value, 'dnone': True, 'type': 'hidden', 'formatInfo': {}})
            del hidden.attrib['data-type']
            self.insert(hidden)

    def save(self):
        self.doc.save()
        names = sorted({field_name(el) for el in self.field_els() if not _has(el, 's_website_form_custom')}
                       - {None})
        if names:
            authorized = self.authorized_fields()
            names = [n for n in names if n in authorized and not authorized[n].get('_property')]
            if names:
                self.env['ir.model.fields'].formbuilder_whitelist(self.model, names)

    def describe(self):
        hidden = {field_name(el): (_input(el).get('value') if _input(el) is not None else '')
                  for el in self.field_els() if _has(el, 's_website_form_dnone')}
        mark_mode = 'required' if _has(self.form, 'o_mark_required') else (
            'optional' if _has(self.form, 'o_mark_optional') else 'none')
        return {
            'model': self.model, 'success_mode': self.form.get('data-success-mode') or 'redirect',
            'success_page': self.form.get('data-success-page') or '', 'mark': self.form.get('data-mark') or '',
            'mark_fields': mark_mode, 'hidden_values': hidden,
            'fields': [summarize(read_field(el, self.form), i) for i, el in enumerate(self.field_els(False))],
        }


def _literal(value):
    return f"'{value}'" if "'" not in value else f'"{value}"'


FORM_TARGET = {**AREA, 'index': BLOCK, 'match': TARGET['match']}
FIELD_PROPS = {
    'label': {'type': 'string'},
    'required': {'type': 'boolean'},
    'placeholder': {'type': 'string'},
    'value': {'type': 'string', 'description': 'Default value (text fields)'},
    'description': {'type': 'string', 'description': "Help text under the field; '' removes it"},
    'options': {'type': 'array', 'items': {'type': 'string'},
                'description': 'Choices of a custom selection, many2one or one2many field'},
    'width': {'type': 'string', 'enum': ['col-12', 'col-lg-9', 'col-lg-8', 'col-lg-6', 'col-lg-4', 'col-lg-3'],
              'description': 'Column width of the field'},
    'label_position': {'type': 'string', 'enum': LABEL_POSITIONS},
    'label_width': {'type': 'string', 'description': "e.g. '200px'"},
    'visibility': {'type': 'string', 'enum': ['always', 'hidden', 'conditional'],
                   'description': "hidden: a hidden field with its value; conditional: see visible_if"},
    'visible_if': {'type': 'object', 'description': "{field: name of another field, comparator: e.g. 'selected', "
                                                    "'set', '!set', 'contains', '=', value: condition}"},
}


def _apply_props(form, field, label=None, required=None, placeholder=None, value=None, description=None,
                 options=None, width=None, label_position=None, label_width=None, visibility=None, visible_if=None):
    fmt = field['formatInfo']
    if label is not None:
        field['label'] = label
    if required is not None:
        if field.get('modelRequired') and not required:
            raise ValueError("the model requires this field; it cannot be optional")
        field['required'] = bool(required)
    if placeholder is not None:
        field['placeholder'] = placeholder
    if value is not None:
        check_attribute('value', value)
        field['value'] = value
    if description is not None:
        field['description'] = description or False
    if options is not None:
        if not field.get('custom'):
            raise ValueError("the options of a model field come from the model")
        if field['type'] not in ('selection', 'many2one', 'one2many'):
            raise ValueError("only selection, many2one and one2many fields have options")
        field['records'] = [{'id': o, 'display_name': o} for o in options]
    if width is not None:
        fmt['col'] = width
    if label_position is not None:
        fmt['labelPosition'] = label_position
        fmt['labelInvisible'] = label_position == 'none'
    if label_width is not None:
        fmt['labelWidth'] = label_width
    if visibility is not None:
        field['hidden'] = visibility == 'hidden'
        field.pop('visibility', None)
        if visibility == 'conditional':
            condition = visible_if or {}
            names = {field_name(el) for el in form.field_els()}
            if condition.get('field') not in names:
                raise ValueError("visible_if.field must be the name of another field of the form")
            field['visibility'] = {'dependency': condition['field'],
                                   'comparator': condition.get('comparator') or 'set',
                                   'condition': str(condition.get('value') or '')}
    return field


def _replace(old, field):
    """``replaceFieldElement``: el campo nuevo en el sitio del viejo."""
    new = render_field(field)
    keep = {k: v for k, v in old.attrib.items() if k not in new.attrib and not k.startswith('data-visibility')}
    tail = old.tail
    old.clear()
    old.tail = tail
    for k, v in new.attrib.items():
        old.set(k, v)
    for k, v in keep.items():
        old.set(k, v)
    if field.get('visibility'):
        old.set('class', _cls(old.get('class'), 's_website_form_field_hidden_if d-none'))
        for key, val in field['visibility'].items():
            old.set(f'data-visibility-{key}', val)
    for child in list(new):
        old.append(child)
    return old


@mcp_tool('website_list_form_models', readonly=True, title="Form actions",
          description="What a website form can do (send an e-mail, create a contact, a lead, an application...) "
                      "as the form's Action option, and, for one of them (model), the fields the form can use.",
          schema={'type': 'object', 'properties': {'model': {'type': 'string'}}})
def website_list_form_models(env, model=None):
    models = env['ir.model'].get_compatible_form_models()
    result = {'actions': [{'model': m['model'], 'name': m['website_form_label'] or m['name']} for m in models]}
    if model:
        if model not in {m['model'] for m in models}:
            raise ValueError(f"{model!r} is not a form action; see the list without model")
        fields = env['ir.model'].get_authorized_fields(model, {})
        result['fields'] = [{'name': n, 'label': f.get('string'), 'type': f.get('type'), 'required': f.get('required'),
                             'relation': f.get('relation')} for n, f in sorted(fields.items())]
    return result


@mcp_tool('website_get_form', readonly=True, title="Get a form",
          description="The settings (action, what happens after sending, required marks) and the fields of a "
                      "Form block, in order (position is what the form field tools take).",
          schema={'type': 'object', 'required': ['index'], 'properties': FORM_TARGET})
def website_get_form(env, index, match=0, **area):
    return Form(env, index, match, **area).describe()


@mcp_tool('website_set_form', title="Set a form's options",
          description="The options of a Form block in the editor: its action (model, from website_list_form_models; "
                      "changing it replaces the fields with the ones the model requires), what happens after "
                      "sending (redirect to success_page, show a message, or nothing), the recipient of the 'send "
                      "an e-mail' action (email_to) and the mark of required or optional fields.",
          schema={'type': 'object', 'required': ['index'], 'properties': {
              **FORM_TARGET, 'model': {'type': 'string'},
              'success_mode': {'type': 'string', 'enum': SUCCESS_MODES}, 'success_page': {'type': 'string'},
              'email_to': {'type': 'string'}, 'mark': {'type': 'string'},
              'mark_fields': {'type': 'string', 'enum': ['required', 'optional', 'none']}}})
def website_set_form(env, index, match=0, model=None, success_mode=None, success_page=None, email_to=None,
                     mark=None, mark_fields=None, **area):
    form = Form(env, index, match, **area)
    el = form.form
    if model and model != form.model:
        compatible = {m['model'] for m in env['ir.model'].get_compatible_form_models()}
        if model not in compatible:
            raise ValueError(f"{model!r} is not a form action; see website_list_form_models")
        for field_el in form.field_els():
            field_el.getparent().remove(field_el)
        el.set('data-model_name', model)
        fmt = form.default_format()
        for name, info in sorted(form.authorized_fields(model).items()):
            if not info.get('required'):
                continue
            field = {**{k: v for k, v in info.items() if k != 'required'}, 'name': name, 'modelRequired': True,
                     'formatInfo': dict(fmt), 'label': info.get('string')}
            field['records'] = form.records_for(field)
            field['type'] = 'many2one' if field['type'] in ('selection', 'many2one') and \
                field.get('relation') != 'ir.attachment' and len(field['records']) > 5 else field['type']
            form.insert(render_field(field))
        if model == 'mail.mail':
            form.add_hidden('email_to', email_to or '')
    if success_mode:
        el.set('data-success-mode', success_mode)
        message = form.block.xpath("./*[contains(concat(' ', normalize-space(@class), ' '), "
                                   "' s_website_form_end_message ')]") or \
            el.getparent().xpath("./*[contains(concat(' ', normalize-space(@class), ' '), ' s_website_form_end_message ')]")
        if success_mode == 'message' and not message:
            end = etree.fromstring(
                '<div class="s_website_form_end_message d-none"><div class="oe_structure">'
                '<section class="s_text_block o_colored_level rounded px-5 text-center" data-snippet="s_text_block">'
                '<i class="oi oi-2x oi-filled mb-3 rounded-circle text-bg-success" data-icon="send" role="img" '
                'aria-hidden="true" title="Success"/><h1 class="fw-bolder">Thank you for your feedback!</h1>'
                '<p class="lead mb-0">Our team will message you back as soon as possible.</p>'
                '<p class="lead">In the meantime we invite you to visit our <a class="o_translate_inline" '
                'href="/">website</a>.</p></section></div></div>')
            el.addnext(end)
        elif success_mode != 'message':
            for node in message:
                node.getparent().remove(node)
            el.set('class', _cls(*[c for c in (el.get('class') or '').split() if c != 'o_show_form_success_message']))
    if (success_mode or el.get('data-success-mode')) == 'redirect':
        if success_page is not None:
            check_attribute('href', success_page)
            el.set('data-success-page', success_page)
        elif not el.get('data-success-page'):
            el.set('data-success-page', '/contactus-thank-you')
    if email_to is not None:
        if form.model != 'mail.mail':
            raise ValueError("email_to is only for the 'send an e-mail' action (mail.mail)")
        form.add_hidden('email_to', email_to)
    if mark is not None:
        el.set('data-mark', mark.strip())
    if mark_fields is not None:
        classes = [c for c in (el.get('class') or '').split() if c not in ('o_mark_required', 'o_mark_optional')]
        if mark_fields != 'none':
            classes.append(f'o_mark_{mark_fields}')
        el.set('class', ' '.join(classes))
    if mark is not None or mark_fields is not None:
        form.set_marks()
    form.save()
    return form.describe()


@mcp_tool('website_add_form_field', title="Add a form field",
          description="Add a field to a Form block, as '+ Field' and its Type option: a custom field (type: "
                      + CUSTOM_TYPE_HELP + ") or a field of the form's model (field, from website_list_form_models), "
                      "at position (the end if omitted).",
          schema={'type': 'object', 'required': ['index'], 'properties': {
              **FORM_TARGET, 'type': {'type': 'string', 'enum': CUSTOM_TYPES},
              'field': {'type': 'string', 'description': "A field of the model instead of a custom type"},
              'position': {'type': 'integer', 'minimum': 0}, **FIELD_PROPS}})
def website_add_form_field(env, index, match=0, type=None, field=None, position=None, **props):  # noqa: A002
    area = {k: props.pop(k) for k in list(props) if k in AREA}
    form = Form(env, index, match, **area)
    if bool(type) == bool(field):
        raise ValueError("give type (custom field) or field (field of the model)")
    fmt = form.default_format()
    if type:
        label = props.get('label') or "Custom Text"
        data = {'name': label, 'custom': True, 'type': type, 'formatInfo': fmt, 'label': label,
                'records': [{'id': o, 'display_name': o} for o in DEFAULT_OPTIONS]}
        if type == 'boolean':
            data.update(required=True, description=True)
            fmt['textPosition'] = 'top'
    else:
        authorized = form.authorized_fields()
        if field not in authorized:
            raise ValueError(f"{field!r} is not a field the form of {form.model} can use; see website_list_form_models")
        info = authorized[field]
        if any(field_name(el) == field for el in form.field_els()):
            raise ValueError(f"the form already has the field {field!r}")
        data = {**{k: v for k, v in info.items() if k != 'required'}, 'name': field, 'formatInfo': fmt,
                'label': info.get('string'), 'modelRequired': bool(info.get('required'))}
        data['records'] = form.records_for(data)
        if data['type'] in ('selection', 'many2one') and data.get('relation') != 'ir.attachment' \
                and len(data['records']) > 5:
            data['type'] = 'many2one'
        if field in ('email_cc', 'email_to'):
            data['description'] = True
    _apply_props(form, data, **props)
    if type and props.get('label'):
        data['name'] = props['label']
    field_el = render_field(data)
    form.insert(field_el, position)
    if data.get('visibility'):
        _replace(field_el, data)
    form.set_marks()
    form.save()
    return form.describe()


@mcp_tool('website_set_form_field', title="Change a form field",
          description="Change a field of a Form block (position from website_get_form), as its options: label, "
                      "required, placeholder, default value, help text, choices of custom fields, width, label "
                      "position and width, visibility (always, hidden with a value, or conditional on another "
                      "field), and the type of a custom field (" + CUSTOM_TYPE_HELP + ").",
          schema={'type': 'object', 'required': ['index', 'position'], 'properties': {
              **FORM_TARGET, 'position': {'type': 'integer', 'minimum': 0},
              'type': {'type': 'string', 'enum': CUSTOM_TYPES}, **FIELD_PROPS}})
def website_set_form_field(env, index, position, match=0, type=None, **props):  # noqa: A002
    area = {k: props.pop(k) for k in list(props) if k in AREA}
    form = Form(env, index, match, **area)
    old = form.field_el(position)
    data = read_field(old, form.form)
    if type and type != data['type']:
        if not data['custom']:
            raise ValueError("only custom fields change type; a model field keeps the type of the model")
        data['type'] = type
        data['value'] = ''
        if type == 'boolean':
            data.update(required=True, description=True)
            data['formatInfo']['textPosition'] = 'top'
        if type in ('selection', 'many2one', 'one2many') and not data.get('records'):
            data['records'] = [{'id': o, 'display_name': o} for o in DEFAULT_OPTIONS]
    if not data['custom']:
        info = form.authorized_fields().get(data['name']) or {}
        data.update({k: v for k, v in info.items() if k in ('relation', 'selection', 'domain')})
    _apply_props(form, data, **props)
    if data['custom'] and props.get('label'):
        data['name'] = props['label']
    _replace(old, data)
    form.set_marks()
    form.save()
    return form.describe()


@mcp_tool('website_remove_form_field', title="Remove a form field",
          description="Remove a field from a Form block. Fields the model requires cannot be removed.",
          schema={'type': 'object', 'required': ['index', 'position'], 'properties': {
              **FORM_TARGET, 'position': {'type': 'integer', 'minimum': 0}}})
def website_remove_form_field(env, index, position, match=0, **area):
    form = Form(env, index, match, **area)
    old = form.field_el(position)
    if _has(old, 's_website_form_model_required'):
        raise ValueError("the model requires this field; it cannot be removed")
    name = field_name(old)
    old.getparent().remove(old)
    for dependent in form.form.xpath(f'.//*[@data-visibility-dependency={_literal(name or "")}]'):
        for key in ('dependency', 'comparator', 'condition'):
            dependent.attrib.pop(f'data-visibility-{key}', None)
        dependent.set('class', _cls(*[c for c in dependent.get('class').split()
                                      if c not in ('s_website_form_field_hidden_if', 'd-none')]))
    form.save()
    return form.describe()


@mcp_tool('website_move_form_field', title="Move a form field",
          description="Move a field of a Form block to another position.",
          schema={'type': 'object', 'required': ['index', 'position', 'to'], 'properties': {
              **FORM_TARGET, 'position': {'type': 'integer', 'minimum': 0}, 'to': {'type': 'integer', 'minimum': 0}}})
def website_move_form_field(env, index, position, to, match=0, **area):
    form = Form(env, index, match, **area)
    el = form.field_el(position)
    el.getparent().remove(el)
    form.insert(el, to)
    form.save()
    return form.describe()
