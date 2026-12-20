# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Turn the content of a rendered page into Markdown, for answer engines.

Written for Webdoo (see SOURCES.md). Only the main content (``#wrap``) is
kept: header, footer, menus, forms, scripts and hidden parts are dropped.
"""
import re
from urllib.parse import urljoin

from lxml import etree
from lxml import html as lxml_html

DROP = ('script', 'style', 'noscript', 'template', 'svg', 'iframe', 'form', 'button', 'select', 'nav', 'header',
        'footer', 'input', 'textarea', 'video', 'audio', 'canvas', 'object')
HIDDEN_CLASSES = ('d-none', 'visually-hidden', 'o_not_editable_hidden', 'modal')
BLOCKS = ('p', 'div', 'section', 'article', 'main', 'aside', 'figure', 'figcaption', 'address')
SPACES_RE = re.compile(r'[ \t\r\f\v]+')
BLANKS_RE = re.compile(r'\n{3,}')
ESCAPE_RE = re.compile(r'([\\`*_\[\]])')


def _has_class(el, names):
    classes = (el.get('class') or '').split()
    return any(c in classes for c in names)


class _Writer:
    def __init__(self, base_url):
        self.base_url = base_url

    def url(self, href):
        if not href:
            return ''
        return urljoin(self.base_url, href) if self.base_url else href

    def inline(self, el):
        out = [ESCAPE_RE.sub(r'\\\1', el.text or '')] if el.text else []
        for child in el:
            out.append(self.node(child, inline=True))
            if child.tail:
                out.append(ESCAPE_RE.sub(r'\\\1', child.tail))
        return SPACES_RE.sub(' ', ''.join(out).replace('\n', ' '))

    def children(self, el):
        out = [SPACES_RE.sub(' ', el.text)] if el.text and el.text.strip() else []
        for child in el:
            out.append(self.node(child))
            if child.tail and child.tail.strip():
                out.append(SPACES_RE.sub(' ', child.tail))
        return ''.join(out)

    def node(self, el, inline=False):
        if not isinstance(el.tag, str):
            return ''
        tag = el.tag.lower()
        if tag in DROP or _has_class(el, HIDDEN_CLASSES) or el.get('aria-hidden') == 'true':
            return ''
        if tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            text = self.inline(el).strip()
            return f'\n\n{"#" * int(tag[1])} {text}\n\n' if text else ''
        if tag in ('strong', 'b'):
            text = self.inline(el).strip()
            return f'**{text}**' if text else ''
        if tag in ('em', 'i'):
            text = self.inline(el).strip()
            return f'*{text}*' if text else ''
        if tag == 'code':
            return f'`{"".join(el.itertext())}`'
        if tag == 'br':
            return '  \n' if not inline else ' '
        if tag == 'a':
            text = self.inline(el).strip()
            href = (el.get('href') or '').strip()
            if not text or not href or href.startswith(('#', 'javascript:')):
                return text
            return f'[{text}]({self.url(href)})'
        if tag == 'img':
            alt = (el.get('alt') or '').strip()
            if not alt or el.get('role') == 'presentation':
                return ''
            return f'![{alt}]({self.url(el.get("src") or "")})'
        if inline:
            return self.inline(el)
        if tag in ('ul', 'ol'):
            lines = []
            for index, li in enumerate(el.xpath('./li'), start=1):
                text = self.inline(li).strip()
                if text:
                    lines.append(f'{index}. {text}' if tag == 'ol' else f'- {text}')
            return '\n\n' + '\n'.join(lines) + '\n\n' if lines else ''
        if tag == 'table':
            return self.table(el)
        if tag == 'blockquote':
            text = self.children(el).strip()
            return '\n\n' + '\n'.join('> ' + line for line in text.splitlines()) + '\n\n' if text else ''
        if tag == 'pre':
            return '\n\n```\n' + ''.join(el.itertext()).strip('\n') + '\n```\n\n'
        if tag == 'hr':
            return '\n\n---\n\n'
        if tag == 'p':
            text = self.inline(el).strip()
            return f'\n\n{text}\n\n' if text else ''
        if _has_class(el, ('accordion-item',)):
            return self.accordion(el)
        body = self.children(el)
        return f'\n\n{body}\n\n' if tag in BLOCKS else body

    def accordion(self, el):
        question = el.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " accordion-button ")]')
        answer = el.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " accordion-body ")]')
        if not (question and answer):
            return self.children(el)
        q = ' '.join(''.join(question[0].itertext()).split())
        return f'\n\n**{q}**\n\n{self.children(answer[0]).strip()}\n\n'

    def table(self, el):
        rows = []
        for tr in el.xpath('.//tr'):
            cells = [self.inline(c).strip().replace('|', '\\|') for c in tr.xpath('./th|./td')]
            if cells:
                rows.append(cells)
        if not rows:
            return ''
        width = max(len(r) for r in rows)
        rows = [r + [''] * (width - len(r)) for r in rows]
        lines = ['| ' + ' | '.join(rows[0]) + ' |', '|' + ' --- |' * width]
        lines += ['| ' + ' | '.join(r) + ' |' for r in rows[1:]]
        return '\n\n' + '\n'.join(lines) + '\n\n'


def html_to_markdown(html, base_url='', title=''):
    """Markdown of the main content of ``html`` (a whole page or a fragment)."""
    try:
        tree = lxml_html.fromstring(html or '<div/>')
    except (etree.ParserError, ValueError):
        return ''
    wrap = tree.xpath('//*[@id="wrap"]')
    root = wrap[0] if wrap else (tree.xpath('//main') or [tree])[0]
    body = _Writer(base_url).children(root)
    text = BLANKS_RE.sub('\n\n', '\n'.join(line.rstrip() for line in body.splitlines())).strip()
    if title and not text.startswith('# '):
        text = f'# {title}\n\n{text}'
    return text + '\n'
