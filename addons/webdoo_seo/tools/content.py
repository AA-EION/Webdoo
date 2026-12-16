# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Read the text structure of a page (headings, paragraphs, lists, links...).

Written for Webdoo; the measures follow published SEO and readability
guidance (see SOURCES.md). Language independent on purpose: Webdoo keeps
every language, so nothing here relies on English syllables or word lists.
"""
import re
import unicodedata

from lxml import etree
from lxml import html as lxml_html

SKIP_TAGS = {'script', 'style', 'noscript', 'template', 'svg', 'iframe', 'button', 'form', 'select', 'option'}
BLOCK_TAGS = {'p', 'li', 'td', 'th', 'blockquote', 'dd', 'dt', 'figcaption', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
WORD_RE = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
SENTENCE_RE = re.compile(r'(?<=[.!?…。！？])\s+')
NUMBER_RE = re.compile(r'\d')
QUESTION_WORDS_RE = re.compile(r'[?？]\s*$')


def normalize(text):
    """Lowercase without accents, for matching a keyphrase in any language."""
    text = unicodedata.normalize('NFKD', text or '')
    return ''.join(c for c in text if not unicodedata.combining(c)).lower().strip()


def words(text):
    return WORD_RE.findall(text or '')


def sentences(text):
    return [s for s in SENTENCE_RE.split((text or '').strip()) if words(s)]


def _text(el):
    return ' '.join(''.join(el.itertext()).split())


def _clean(tree, keep=()):
    for el in tree.xpath('//*[self::%s]' % ' or self::'.join(SKIP_TAGS - set(keep))):
        el.drop_tree()
    for el in tree.xpath('//*[contains(concat(" ", normalize-space(@class), " "), " d-none ")]'):
        el.drop_tree()
    # QWeb directives left in an arch (t-call, t-out...) are not content
    for el in tree.xpath('//t'):
        el.drop_tag()
    return tree


def parse(html):
    """Return the parts of ``html`` that SEO and answer engines look at."""
    try:
        tree = lxml_html.fromstring(html or '<div/>')
    except (etree.ParserError, ValueError):
        tree = lxml_html.fromstring('<div/>')
    wrap = tree.xpath('//*[@id="wrap"]')
    root = wrap[0] if wrap else tree
    faq = faq_items(root)
    root = _clean(root)

    headings = [{'level': int(h.tag[1]), 'text': _text(h)}
                for h in root.iter('h1', 'h2', 'h3', 'h4', 'h5', 'h6') if _text(h)]
    # paragraphs: every block of running text, in order, with the heading it follows
    blocks = []
    current_heading = None
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        if el.tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            current_heading = _text(el)
            blocks.append({'type': 'heading', 'level': int(el.tag[1]), 'text': current_heading})
        elif el.tag in ('p', 'li', 'blockquote', 'dd') and not el.xpath('ancestor::p|ancestor::li'):
            text = _text(el)
            if words(text):
                blocks.append({'type': el.tag if el.tag != 'dd' else 'p', 'text': text, 'heading': current_heading})
    paragraphs = [b['text'] for b in blocks if b['type'] in ('p', 'blockquote')]
    text = ' '.join(b['text'] for b in blocks)
    links = []
    for a in root.iter('a'):
        href = (a.get('href') or '').strip()
        if href and not href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
            links.append({'href': href, 'text': _text(a)})
    images = [{'src': img.get('src') or '', 'alt': (img.get('alt') or '').strip(),
               'decorative': img.get('role') == 'presentation'} for img in root.iter('img')]
    return {
        'headings': headings,
        'blocks': blocks,
        'paragraphs': paragraphs,
        'text': text,
        'words': len(words(text)),
        'sentences': sentences(' '.join(paragraphs)),
        'lists': len(root.xpath('//ul[li]|//ol[li]')),
        'tables': len(root.xpath('//table[.//td]')),
        'links': links,
        'images': images,
        'accordions': faq,
    }


def faq_items(root):
    """Questions and answers of the accordion blocks of the website builder.

    Every FAQ and accordion block of the builder (``s_accordion``,
    ``s_faq_collapse``...) uses Bootstrap's accordion: a header button holds
    the question and ``.accordion-body`` the answer.
    """
    if isinstance(root, str):
        try:
            root = lxml_html.fromstring(root or '<div/>')
        except (etree.ParserError, ValueError):
            return []
    root = _clean(lxml_html.fromstring(lxml_html.tostring(root)), keep=('button',))
    items = []
    for item in root.xpath('//*[contains(concat(" ", normalize-space(@class), " "), " accordion-item ")]'):
        question = item.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " accordion-button ")]')
        answer = item.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " accordion-body ")]')
        if question and answer:
            q, a = _text(question[0]), _text(answer[0])
            if q and a:
                items.append({'question': q, 'answer': a})
    return items


def parse_root(html):
    try:
        tree = lxml_html.fromstring(html or '<div/>')
    except (etree.ParserError, ValueError):
        tree = lxml_html.fromstring('<div/>')
    return _clean(tree)


def first_description(html, limit=155):
    """A meta description from the first paragraph of real text of a page."""
    content = parse(html)
    for paragraph in content['paragraphs']:
        if len(paragraph) >= 50:
            return shorten(paragraph, limit)
    return shorten(content['paragraphs'][0], limit) if content['paragraphs'] else ''


def shorten(text, limit):
    text = ' '.join((text or '').split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(' ', 1)[0].rstrip(',;:.-–—')
    return cut + '…'


def is_question(text):
    return bool(QUESTION_WORDS_RE.search(text or '')) or (text or '').lstrip().startswith('¿')


def has_number(text):
    return bool(NUMBER_RE.search(text or ''))
