# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Write the credit of a free photo or icon inside the file itself.

The credit travels with the image: whoever downloads it from the site, or
opens its properties, sees the author, the license and the original page,
without any change to how the page looks. Standard fields only, so that
image viewers, search engines and photo tools read them:

* XMP (Dublin Core ``dc:creator``, ``dc:rights``, ``dc:title``,
  ``dc:source``; Creative Commons ``cc:license``, ``cc:attributionName``,
  ``cc:attributionURL``; ``xmpRights:WebStatement``; IPTC
  ``photoshop:Credit``), in JPEG, PNG, WebP and SVG.
* EXIF ``Artist``, ``Copyright`` and ``ImageDescription`` in JPEG and WebP.
* PNG ``iTXt`` keywords ``Title``, ``Author``, ``Copyright`` and ``Source``.

The picture data is never decoded and re-encoded: the metadata blocks are
spliced into the file, so there is no loss of quality. Formats not listed
(GIF) are left as they are; the credit stays on the attachment.
"""
import struct
import unicodedata
import zlib

from lxml import etree
from PIL import Image

NS = {
    'x': 'adobe:ns:meta/',
    'rdf': 'http://www.w3.org/1999/02/22-rdf-syntax-ns#',
    'dc': 'http://purl.org/dc/elements/1.1/',
    'cc': 'http://creativecommons.org/ns#',
    'xmpRights': 'http://ns.adobe.com/xap/1.0/rights/',
    'photoshop': 'http://ns.adobe.com/photoshop/1.0/',
}
XML_LANG = '{http://www.w3.org/XML/1998/namespace}lang'
JPEG_XMP = b'http://ns.adobe.com/xap/1.0/\x00'
JPEG_EXIF = b'Exif\x00\x00'
# EXIF tags
ARTIST, COPYRIGHT, DESCRIPTION = 0x013B, 0x8298, 0x010E


class UnreadableImage(ValueError):
    """The file is not the format it claims; it is kept as it is."""


def credit_text(credit):
    """One line, the way a license asks for it: title, author, license."""
    parts = []
    if credit.get('author'):
        parts.append(f"© {credit['author']}")
    if credit.get('license'):
        parts.append(credit['license'] + (f" ({credit['license_url']})" if credit.get('license_url') else ''))
    if credit.get('source_url'):
        parts.append(credit['source_url'])
    return ' · '.join(parts)


def embed_credit(raw, mimetype, credit):
    """Return ``raw`` with the credit written in its metadata.

    :param bytes raw: the file
    :param str mimetype: its type
    :param dict credit: keys ``provider``, ``title``, ``author``,
        ``author_url``, ``license``, ``license_url``, ``source_url``
    :returns: the new bytes, or ``raw`` unchanged when the format has no
        place for it or the file cannot be read
    """
    if not raw or not any(credit.values()):
        return raw
    writer = {
        'image/jpeg': _embed_jpeg,
        'image/png': _embed_png,
        'image/webp': _embed_webp,
        'image/svg+xml': _embed_svg,
    }.get(mimetype)
    if not writer:
        return raw
    try:
        return writer(bytes(raw), credit)
    except (ValueError, struct.error, etree.XMLSyntaxError, OSError):
        return raw


def read_credit(raw):
    """Read back the XMP credit of a file (used by the tests and the MCP)."""
    data = bytes(raw)
    start = data.find(b'<x:xmpmeta')
    if start < 0:
        start = data.find(b'<rdf:RDF')
    if start < 0:
        return {}
    end_tag = b'</x:xmpmeta>' if data[start:start + 10] == b'<x:xmpmeta' else b'</rdf:RDF>'
    end = data.find(end_tag, start)
    if end < 0:
        return {}
    root = etree.fromstring(data[start:end + len(end_tag)], etree.XMLParser(resolve_entities=False, no_network=True))
    desc = root.find('.//rdf:Description', NS)
    if desc is None:
        return {}

    def text(path):
        el = desc.find(path, NS)
        return el.text or '' if el is not None else ''

    def resource(path):
        el = desc.find(path, NS)
        return el.get(f"{{{NS['rdf']}}}resource", '') if el is not None else ''

    return {
        'title': text('dc:title/rdf:Alt/rdf:li'),
        'author': text('dc:creator/rdf:Seq/rdf:li'),
        'rights': text('dc:rights/rdf:Alt/rdf:li'),
        'license_url': resource('cc:license'),
        'source_url': text('dc:source'),
        'provider': text('photoshop:Credit'),
    }


# ----------------------------------------------------------------------
# Metadata blocks
# ----------------------------------------------------------------------
def _xmp_description(credit):
    rdf, dc, cc = NS['rdf'], NS['dc'], NS['cc']
    desc = etree.Element(f'{{{rdf}}}Description', {f'{{{rdf}}}about': ''}, nsmap=NS)

    def alt(tag, value):
        if value:
            li = etree.SubElement(etree.SubElement(etree.SubElement(desc, tag), f'{{{rdf}}}Alt'), f'{{{rdf}}}li')
            li.set(XML_LANG, 'x-default')
            li.text = value

    def simple(tag, value):
        if value:
            etree.SubElement(desc, tag).text = value

    def link(tag, value):
        if value:
            etree.SubElement(desc, tag, {f'{{{rdf}}}resource': value})

    alt(f'{{{dc}}}title', credit.get('title'))
    if credit.get('author'):
        etree.SubElement(etree.SubElement(etree.SubElement(desc, f'{{{dc}}}creator'), f'{{{rdf}}}Seq'),
                         f'{{{rdf}}}li').text = credit['author']
    alt(f'{{{dc}}}rights', credit_text(credit))
    simple(f'{{{dc}}}source', credit.get('source_url'))
    link(f'{{{cc}}}license', credit.get('license_url'))
    simple(f'{{{cc}}}attributionName', credit.get('author'))
    link(f'{{{cc}}}attributionURL', credit.get('author_url') or credit.get('source_url'))
    simple(f"{{{NS['xmpRights']}}}WebStatement", credit.get('license_url'))
    simple(f"{{{NS['photoshop']}}}Credit", credit.get('provider'))
    return desc


def _xmp_packet(credit):
    meta = etree.Element(f"{{{NS['x']}}}xmpmeta", nsmap={'x': NS['x']})
    rdf = etree.SubElement(meta, f"{{{NS['rdf']}}}RDF", nsmap={'rdf': NS['rdf']})
    rdf.append(_xmp_description(credit))
    body = etree.tostring(meta, encoding='utf-8')
    return (b'<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            + body + b'<?xpacket end="r"?>')


def _exif_tiff(credit):
    """EXIF block as a TIFF structure (no ``Exif\\0\\0`` prefix). EXIF text
    is ASCII by the standard, so other characters are transliterated."""
    exif = Image.Exif()
    for tag, value in ((ARTIST, credit.get('author')), (COPYRIGHT, credit_text(credit)),
                       (DESCRIPTION, credit.get('title'))):
        if value:
            exif[tag] = _ascii(value)
    data = exif.tobytes()
    return data.removeprefix(JPEG_EXIF)


def _ascii(value):
    value = value.replace('©', '(c)').replace('·', '-')
    return unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode()


# ----------------------------------------------------------------------
# JPEG: APP1 segments right after SOI and the JFIF APP0
# ----------------------------------------------------------------------
def _embed_jpeg(data, credit):
    if data[:2] != b'\xff\xd8':
        raise UnreadableImage
    pos, head, kept = 2, [], []
    while pos + 4 <= len(data) and data[pos] == 0xFF:
        marker = data[pos + 1]
        if marker in (0xDA, 0xD9):  # start of scan: picture data follows
            break
        size = struct.unpack('>H', data[pos + 2:pos + 4])[0]
        segment = data[pos:pos + 2 + size]
        payload = segment[4:]
        if marker == 0xE1 and payload.startswith((JPEG_EXIF, JPEG_XMP)):
            pass  # replaced below
        elif marker == 0xE0 and not kept:
            head.append(segment)
        else:
            kept.append(segment)
        pos += 2 + size
    new = []
    for payload in (JPEG_EXIF + _exif_tiff(credit), JPEG_XMP + _xmp_packet(credit)):
        if len(payload) + 2 > 0xFFFF:
            continue
        new.append(b'\xff\xe1' + struct.pack('>H', len(payload) + 2) + payload)
    return b'\xff\xd8' + b''.join(head + new + kept) + data[pos:]


# ----------------------------------------------------------------------
# PNG: iTXt chunks after IHDR
# ----------------------------------------------------------------------
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
PNG_KEYS = (b'XML:com.adobe.xmp', b'Title', b'Author', b'Copyright', b'Source')


def _png_chunk(kind, body):
    return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xFFFFFFFF)


def _itxt(keyword, text):
    # keyword, NUL, not compressed, method 0, no language, no translated keyword
    if isinstance(text, str):
        text = text.encode('utf-8')
    return _png_chunk(b'iTXt', keyword + b'\x00\x00\x00\x00\x00' + text)


def _embed_png(data, credit):
    if not data.startswith(PNG_SIGNATURE):
        raise UnreadableImage
    pos, chunks = len(PNG_SIGNATURE), []
    while pos + 8 <= len(data):
        size, kind = struct.unpack('>I4s', data[pos:pos + 8])
        chunk = data[pos:pos + 12 + size]
        if len(chunk) < 12 + size:
            raise UnreadableImage
        keyword = data[pos + 8:pos + 8 + min(size, 80)].split(b'\x00', 1)[0]
        if not (kind in (b'iTXt', b'tEXt', b'zTXt') and keyword in PNG_KEYS):
            chunks.append(chunk)
        pos += 12 + size
        if kind == b'IEND':
            break
    if not chunks or chunks[0][4:8] != b'IHDR':
        raise UnreadableImage
    new = [_itxt(b'XML:com.adobe.xmp', _xmp_packet(credit))]
    for keyword, value in ((b'Title', credit.get('title')), (b'Author', credit.get('author')),
                           (b'Copyright', credit_text(credit)), (b'Source', credit.get('source_url'))):
        if value:
            new.append(_itxt(keyword, value))
    return PNG_SIGNATURE + chunks[0] + b''.join(new) + b''.join(chunks[1:])


# ----------------------------------------------------------------------
# WebP: extended format (VP8X) with EXIF and XMP chunks at the end
# ----------------------------------------------------------------------
def _riff_chunk(kind, body):
    return kind + struct.pack('<I', len(body)) + body + (b'\x00' if len(body) % 2 else b'')


def _webp_size(chunks):
    """Canvas size of a simple WebP, from its VP8 or VP8L header."""
    kind, body = chunks[0] if chunks else (b'', b'')
    if kind == b'VP8 ' and body[3:6] == b'\x9d\x01\x2a':
        width, height = struct.unpack('<HH', body[6:10])
        return width & 0x3FFF, height & 0x3FFF, False
    if kind == b'VP8L' and body[:1] == b'\x2f':
        bits = int.from_bytes(body[1:5], 'little')
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1, bool((bits >> 28) & 1)
    raise UnreadableImage


def _embed_webp(data, credit):
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        raise UnreadableImage
    pos, chunks = 12, []
    while pos + 8 <= len(data):
        kind, size = data[pos:pos + 4], struct.unpack('<I', data[pos + 4:pos + 8])[0]
        chunks.append((kind, data[pos + 8:pos + 8 + size]))
        pos += 8 + size + (size % 2)
    chunks = [(k, b) for k, b in chunks if k not in (b'EXIF', b'XMP ')]
    if chunks and chunks[0][0] == b'VP8X':
        header = bytearray(chunks.pop(0)[1])
    else:
        width, height, alpha = _webp_size(chunks)
        header = bytearray(10)
        header[0] = 0x10 if alpha else 0
        header[4:7] = (width - 1).to_bytes(3, 'little')
        header[7:10] = (height - 1).to_bytes(3, 'little')
    header[0] |= 0x08 | 0x04  # EXIF and XMP present
    body = _riff_chunk(b'VP8X', bytes(header)) + b''.join(_riff_chunk(k, b) for k, b in chunks)
    body += _riff_chunk(b'EXIF', _exif_tiff(credit)) + _riff_chunk(b'XMP ', _xmp_packet(credit))
    return b'RIFF' + struct.pack('<I', 4 + len(body)) + b'WEBP' + body


# ----------------------------------------------------------------------
# SVG: <title> and <metadata> with the same RDF
# ----------------------------------------------------------------------
def _embed_svg(data, credit):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    root = etree.fromstring(data, parser)
    svg_ns = etree.QName(root).namespace or 'http://www.w3.org/2000/svg'
    for el in root.findall(f'{{{svg_ns}}}metadata'):
        root.remove(el)
    metadata = etree.Element(f'{{{svg_ns}}}metadata')
    rdf = etree.SubElement(metadata, f"{{{NS['rdf']}}}RDF", nsmap={'rdf': NS['rdf']})
    rdf.append(_xmp_description(credit))
    root.insert(0, metadata)
    if credit.get('title') and root.find(f'{{{svg_ns}}}title') is None:
        title = etree.Element(f'{{{svg_ns}}}title')
        title.text = credit['title']
        root.insert(0, title)
    return etree.tostring(root, xml_declaration=False, encoding='utf-8')
