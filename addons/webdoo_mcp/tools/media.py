# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Video y mapa, como sus diálogos en el editor.

El diálogo de video del editor (``html_editor/static/src/main/media``) arma la
URL de inserción en el navegador. Aquí está ese mismo código en Python, proveedor
por proveedor, y el elemento que inserta (``VideoSelector.createElements``).
El mapa sigue la opción «Map» (``mapUpdateSrc``): atributos ``data-map-*`` y la
URL de Google Maps que genera ``generateGMapLink``.
"""
import json
import re
from urllib.parse import parse_qs, quote, urlsplit

from lxml import etree

from . import mcp_tool
from .blocks import AREA, BLOCK, TARGET, _doc
from .page_html import describe_element, ensure_editable

BOOL, BOOL_INT, NUMBER, STRING = 'bool', 'bool_int', 'number', 'string'


def _param_value(value, config):
    kind, reversed_ = config['type'], config.get('reversed')
    if kind in (BOOL, BOOL_INT):
        on = value in (True, '1', 'true')
        if reversed_:
            on = not on
        if kind == BOOL:
            return 'true' if on else 'false'
        return '1' if on else '0'
    return str(value)


def _parse_param(value, config):
    kind = config['type']
    if kind in (BOOL, BOOL_INT):
        on = value in ('1', 'true')
        return not on if config.get('reversed') else on
    if kind == NUMBER:
        match = re.match(r'-?\d+', value)
        return int(match.group()) if match else config['default']
    return value


def encode_options(options, config):
    """``encodeOptionsToParams``: opciones a parámetros de URL, en orden alfabético."""
    params = []
    for name in sorted(options):
        value, spec = options[name], config.get(name)
        if not spec or value == spec['default']:
            continue
        for param in (spec.get('params') or [])[:1] + list(spec.get('linked_params') or ()):
            params.append(f"{quote(param, safe='')}={quote(_param_value(value, spec), safe=':/')}")
    return '&'.join(params)


def url_options(url, config):
    """``getUrlOptions``: valores de las opciones que trae la URL."""
    query = parse_qs(urlsplit(url).query)
    options = {}
    for name, spec in config.items():
        value = spec['default']
        for param in spec.get('params') or ():
            if query.get(param) and query[param][0]:
                value = _parse_param(query[param][0], spec)
                break
        options[name] = value
    return options


class Provider:
    id = name = ''
    matcher = re.compile(r'$')
    config = {}

    @classmethod
    def match(cls, url):
        url = url.strip()
        if not re.match(r'^https?://', url, re.I):
            url = 'https://' + url
        return cls.matcher.match(url)

    @classmethod
    def custom_options(cls, url, match):
        return {}

    @classmethod
    def embed_url(cls, video_id, options, website):
        return ''

    @classmethod
    def data(cls, match, forced, website):
        url = match.group(0)
        options = {**url_options(url, cls.config), **cls.custom_options(url, match), **forced}
        if options.get('autoplay'):
            options['muted'] = True
        return {'base_url': url, 'platform': cls.id, 'video_id': match.group('id'),
                'embed_url': cls.embed_url(match.group('id'), dict(options), website), 'options': options}

    @classmethod
    def player(cls, data):
        return etree.Element('iframe', {'loading': 'lazy', 'frameborder': '0', 'contenteditable': 'false',
                                        'allowfullscreen': 'allowfullscreen', 'src': data['embed_url']})


class Youtube(Provider):
    id, name = 'youtube', 'YouTube'
    matcher = re.compile(r'^(?:https?://)?(?:www\.|m\.)?(?:youtu\.be/|youtube(-nocookie)?\.com/(?:embed/|v/|shorts/|'
                         r'live/|watch\?v=|watch\?.+&v=))(?P<id>(?:\w|-){11})\S*$', re.I)
    config = {
        'startFrom': {'default': 0, 'type': NUMBER, 'params': ['start', 't']},
        'autoplay': {'default': False, 'type': BOOL_INT, 'params': ['autoplay']},
        'muted': {'default': False, 'type': BOOL_INT, 'params': ['mute']},
        'loop': {'default': False, 'type': BOOL_INT, 'params': ['loop']},
        'hideControls': {'default': False, 'type': BOOL_INT, 'params': ['controls'], 'reversed': True},
        'hideFullscreen': {'default': False, 'type': BOOL_INT, 'params': ['fs'], 'reversed': True},
        'isVertical': {'default': False, 'type': BOOL},
        'noCookie': {'default': False, 'type': BOOL},
        'playlist': {'default': '', 'type': STRING, 'linked_params': ['playlist']},
        'enableJsApi': {'default': False, 'type': BOOL_INT, 'params': ['enablejsapi']},
        'showRelatedVideos': {'default': True, 'type': BOOL_INT, 'params': ['rel']},
    }

    @classmethod
    def custom_options(cls, url, match):
        return {'noCookie': 'youtube-nocookie' in (urlsplit(url).hostname or ''), 'enableJsApi': True,
                'showRelatedVideos': False}

    @classmethod
    def embed_url(cls, video_id, options, website):
        if options.get('loop'):
            options['playlist'] = video_id
        params = encode_options(options, cls.config)
        nocookie = '-nocookie' if options.get('noCookie') else ''
        return f"https://www.youtube{nocookie}.com/embed/{video_id}{'?' + params if params else ''}"


class Vimeo(Provider):
    id, name = 'vimeo', 'Vimeo'
    matcher = re.compile(r'^(?:(?:https?:)?//)?(player.)?vimeo.com/([a-z]*/)?(?P<id>[^/?#]+)(?:/(?P<hash>[^/?#]+))?'
                         r'/?(?:\?(?P<params>\S+))?(?:#\S*)?$', re.I)
    config = {
        'startFrom': {'default': 0, 'type': NUMBER},
        'autoplay': {'default': False, 'type': BOOL_INT, 'params': ['autoplay']},
        'muted': {'default': False, 'type': BOOL_INT, 'params': ['muted']},
        'loop': {'default': False, 'type': BOOL_INT, 'params': ['loop']},
        'hideControls': {'default': False, 'type': BOOL_INT, 'params': ['controls'], 'reversed': True},
        'hideFullscreen': {'default': False, 'type': BOOL_INT, 'params': ['fullscreen'], 'reversed': True},
        'hash': {'default': '', 'type': STRING, 'params': ['h']},
    }

    @classmethod
    def custom_options(cls, url, match):
        options = {}
        if match.group('hash'):
            options['hash'] = match.group('hash')
        fragment = parse_qs(urlsplit(url).fragment).get('t', [''])[0]
        time = re.match(r'^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$', fragment or '')
        if time:
            hours, minutes, seconds = (int(g or 0) for g in time.groups())
            if hours * 3600 + minutes * 60 + seconds:
                options['startFrom'] = hours * 3600 + minutes * 60 + seconds
        return options

    @classmethod
    def embed_url(cls, video_id, options, website):
        params = encode_options(options, cls.config)
        params += ('&' if params else '') + 'dnt=1'
        if options.get('autoplay'):
            params += '&autopause=0'
        url = f'https://player.vimeo.com/video/{video_id}?{params}'
        return url + (f"#t={options['startFrom']}" if options.get('startFrom') else '')


class Dailymotion(Provider):
    id, name = 'dailymotion', 'Dailymotion'
    matcher = re.compile(r'^(https?://)(www\.)?(dailymotion\.com/(embed/video/|embed/|video/|hub/.*#video=)|'
                         r'geo\.dailymotion\.com/player\.html\?video=|dai\.ly/)(?P<id>[A-Za-z0-9]{6,7})'
                         r'(?:[-_][-_a-z]*)?(?:[?&=](?:[0-9a-z]+))*$', re.I)
    config = {'startFrom': {'default': 0, 'type': NUMBER, 'params': ['startTime']}}

    @classmethod
    def embed_url(cls, video_id, options, website):
        params = encode_options(options, cls.config)
        return f"https://geo.dailymotion.com/player.html?video={video_id}{'&' + params if params else ''}"


class Loom(Provider):
    id, name = 'loom', 'Loom'
    matcher = re.compile(r'^https://(?:www\.)?loom\.com/(?:embed|share)/(?P<id>[0-9a-z]+)\\?'
                         r'(?:[?&]([0-9a-zA-Z_]+)=([0-9a-zA-Z_-]+))*$', re.I)
    config = {
        'startFrom': {'default': 0, 'type': NUMBER, 'params': ['t']},
        'autoplay': {'default': False, 'type': BOOL_INT, 'params': ['autoplay']},
        'muted': {'default': False, 'type': BOOL_INT, 'params': ['muted']},
        'hideControls': {'default': False, 'type': BOOL_INT, 'params': ['hideEmbedTopBar'],
                         'linked_params': ['hide_share', 'hide_title', 'hide_owner', 'hide_speed'], 'reversed': True},
        'hideFullscreen': {'default': False, 'type': BOOL_INT, 'params': ['fullscreen'], 'reversed': True},
    }

    @classmethod
    def embed_url(cls, video_id, options, website):
        params = encode_options(options, cls.config)
        return f"https://www.loom.com/embed/{video_id}{'?' + params if params else ''}"


class Twitch(Provider):
    id, name = 'twitch', 'Twitch'
    matcher = re.compile(r'^(?:https?://)?(?:www\.|player\.|clips\.)?twitch\.tv/(?:(?:(?:videos/|embed\?clip=)|'
                         r'\?(?:([0-9a-z]+)=([0-9a-z_\-.]+)&)*video=)|[0-9a-z_]{4,25}/clip/)(?P<id>[0-9a-zA-Z_-]+)'
                         r'(?:[?&=]([0-9a-z_\-.]+))*$', re.I)
    config = {
        'startFrom': {'default': 0, 'type': NUMBER, 'params': ['time']},
        'autoplay': {'default': True, 'type': BOOL, 'params': ['autoplay']},
        'muted': {'default': False, 'type': BOOL, 'params': ['muted']},
        'isClip': {'default': False, 'type': BOOL},
    }

    @classmethod
    def custom_options(cls, url, match):
        return {'isClip': 'clip' in (urlsplit(url).hostname or '')}

    @classmethod
    def embed_url(cls, video_id, options, website):
        params = encode_options(options, cls.config)
        # Twitch exige el dominio que inserta el video (en el editor, el del navegador).
        parent = urlsplit(website.domain or '').hostname or website.domain or 'localhost'
        base = 'https://clips.twitch.tv/embed?clip=' if options.get('isClip') else 'https://player.twitch.tv/?video='
        return f"{base}{video_id}&parent={parent}{'&' + params if params else ''}"


class Instagram(Provider):
    id, name = 'instagram', 'Instagram'
    matcher = re.compile(r'^(?:https?://)?(?:(.*)instagram\.com|instagr\.am)(?:/([a-zA-Z0-9\-_\\.]+))?/(?:p|reels?)/'
                         r'(?P<id>[a-zA-Z0-9\-_\\.]+)(?:/embed)?/?$', re.I)
    config = {'isVertical': {'default': True, 'type': BOOL}}

    @classmethod
    def embed_url(cls, video_id, options, website):
        return f'https://www.instagram.com/p/{video_id}/embed/'


class Facebook(Provider):
    id, name = 'facebook', 'Facebook'
    matcher = re.compile(r'^(?:https?://)?(?:www\.)?facebook\.com(?:/(?:[^/]+/)?videos/|/watch/?\?v=|(?:/username)?'
                         r'/reel/|/plugins/video\.php\?[^ ]*?href=.*?(?:videos|reel)%2f)(?P<id>\d+)(/|%2f)?$', re.I)

    @classmethod
    def embed_url(cls, video_id, options, website):
        href = quote(f'https://www.facebook.com/username/videos/{video_id}/', safe='')
        return f'https://facebook.com/plugins/video.php?href={href}'


class GDrive(Provider):
    id, name = 'gDrive', 'Google Drive'
    matcher = re.compile(r'^https://drive\.google\.com/file/d/(?P<id>.*?)/.*?(?:\?[0-9a-z_\-=&]+)?$', re.I)

    @classmethod
    def embed_url(cls, video_id, options, website):
        return f'https://drive.google.com/file/d/{video_id}/preview'


class VideoFile(Provider):
    id, name = 'video_file', 'Video file'
    config = {
        'autoplay': {'default': False, 'type': BOOL}, 'muted': {'default': False, 'type': BOOL},
        'loop': {'default': False, 'type': BOOL}, 'hideControls': {'default': False, 'type': BOOL},
        'isVertical': {'default': False, 'type': BOOL}, 'startFrom': {'default': 0, 'type': NUMBER},
    }
    PLAYABLE = {'mp4', 'm4v', 'webm', 'ogg', 'ogv'}

    @classmethod
    def match(cls, url):
        url = (url or '').strip()
        parts = urlsplit(url)
        local = url.startswith('/web/')
        if not local and parts.scheme not in ('http', 'https'):
            return None
        name = parts.path.rsplit('/', 1)[-1]
        extension = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        # El diálogo prueba el archivo en el navegador; aquí hace falta una extensión
        # reproducible o un archivo de la biblioteca de medios.
        if extension not in cls.PLAYABLE and not local:
            return None
        return re.match(r'(?P<id>)(.*)', url)

    @classmethod
    def data(cls, match, forced, website):
        url = match.group(0).strip()
        base, _sep, fragment = url.partition('#')
        start = re.match(r'^t=(\d+)', fragment)
        options = {**{k: v['default'] for k, v in cls.config.items()},
                   'startFrom': int(start.group(1)) if start else 0, **forced}
        if options.get('autoplay'):
            options['muted'] = True
        embed = f"{base}#t={int(options['startFrom'])}" if int(options['startFrom'] or 0) > 0 else base
        return {'base_url': base, 'platform': cls.id, 'video_id': '', 'embed_url': embed, 'options': options}

    @classmethod
    def player(cls, data):
        options = data['options']
        attrs = {'src': data['embed_url'], 'playsinline': '', 'preload': 'none', 'contenteditable': 'false'}
        for name, on in (('controls', not options.get('hideControls')), ('loop', options.get('loop')),
                         ('autoplay', options.get('autoplay')), ('muted', options.get('muted'))):
            if on:
                attrs[name] = ''
        return etree.Element('video', attrs)


PROVIDERS = [Youtube, Instagram, Facebook, GDrive, Dailymotion, Vimeo, Twitch, Loom]
# Opciones del diálogo (``VideoSelector.OPTIONS``) y su nombre en la herramienta.
DIALOG_OPTIONS = {'autoplay': 'autoplay', 'loop': 'loop', 'hide_controls': 'hideControls',
                  'hide_fullscreen': 'hideFullscreen', 'vertical': 'isVertical', 'start_from': 'startFrom'}
# Lo propio de cada pestaña del diálogo de medios (``mediaSpecificClasses`` / ``Styles``).
IMAGE_CLASSES = {'img', 'img-fluid', 'o_we_custom_image', 'o_modified_image_to_save', 'oe_edited_link'}
IMAGE_STYLES = {'transform', 'width'}
ICON_CLASS_RE = re.compile(r'^(oi|oi-\S+|fa|fab|fad|far|fa-\S+)$')


def video_element(url, website, **dialog):
    """El elemento que inserta el diálogo de video para ``url`` y sus opciones."""
    provider = match = None
    for candidate in PROVIDERS:
        match = candidate.match(url or '')
        if match:
            provider = candidate
            break
    if not provider:
        match = VideoFile.match(url)
        provider = VideoFile if match else None
    if not provider:
        raise ValueError("the URL is not a video of YouTube, Vimeo, Dailymotion, Instagram, Facebook, Google Drive, "
                         "Twitch or Loom, nor a video file (mp4, webm, ogg)")
    forced = {}
    for arg, option in DIALOG_OPTIONS.items():
        value = dialog.get(arg)
        if value is None or option not in provider.config:
            continue
        forced[option] = int(value) if option == 'startFrom' else bool(value)
    if forced.get('hideControls'):
        forced.pop('hideFullscreen', None)  # la opción se oculta en el diálogo
    data = provider.data(match, forced, website)
    div = etree.Element('div', {'data-platform': data['platform'], 'data-base-url': data['base_url'],
                                'data-embed-url': data['embed_url']})
    if provider is VideoFile:
        div.set('data-video-options', json.dumps(data['options'], separators=(',', ':')))
    else:
        div.set('data-video-id', data['video_id'])
    size = 'media_iframe_video_size'
    if data['options'].get('isVertical'):
        div.set('data-is-vertical', 'true')
        size = 'media_iframe_video_size_for_vertical'
    etree.SubElement(div, 'div', {'class': 'css_editable_mode_display'})
    etree.SubElement(div, 'div', {'class': size, 'contenteditable': 'false'})
    div.append(provider.player(data))
    return div, data


@mcp_tool('website_set_video', title="Insert or change a video",
          description="Put a video where an image, a Video block (website.s_video) or another video is, as the "
                      "editor's media dialog (Videos tab): a URL of YouTube, Vimeo, Dailymotion, Instagram, "
                      "Facebook, Google Drive, Twitch or Loom, or of a video file, with the dialog's options "
                      "(autoplay, which mutes, loop, hide controls, hide fullscreen button, vertical, start at "
                      "seconds). Options a platform does not offer are ignored, as in the dialog.",
          schema={'type': 'object', 'required': ['index', 'url'], 'properties': {
              **AREA, 'index': BLOCK, 'url': {'type': 'string'},
              'autoplay': {'type': 'boolean'}, 'loop': {'type': 'boolean'}, 'hide_controls': {'type': 'boolean'},
              'hide_fullscreen': {'type': 'boolean'}, 'vertical': {'type': 'boolean'},
              'start_from': {'type': 'integer', 'minimum': 0, 'description': 'Seconds'},
              'selector': {'type': 'string', 'default': '.media_iframe_video, img',
                           'description': TARGET['selector']['description']},
              'xpath': TARGET['xpath'], 'match': TARGET['match']}})
def website_set_video(env, index, url, selector='.media_iframe_video, img', xpath=None, match=0, autoplay=None,
                      loop=None, hide_controls=None, hide_fullscreen=None, vertical=None, start_from=None, **area):
    doc = _doc(env, **area)
    old = doc.element(index, selector, xpath, match)
    is_media = old.tag == 'img' or 'media_iframe_video' in (old.get('class') or '').split()
    if not is_media:
        raise ValueError(f"the element is a <{old.tag}>, not an image or a video; insert a Video block "
                         f"(website.s_video) first")
    if old.getparent() is not None and old.getparent() is not doc.area:
        ensure_editable(old.getparent())
    new, data = video_element(url, doc.website, autoplay=autoplay, loop=loop, hide_controls=hide_controls,
                              hide_fullscreen=hide_fullscreen, vertical=vertical, start_from=start_from)
    classes = [c for c in (old.get('class') or '').split() if c not in IMAGE_CLASSES and not ICON_CLASS_RE.match(c)]
    if 'media_iframe_video' not in classes:
        classes.append('media_iframe_video')
    new.set('class', ' '.join(classes))
    style = [part for part in (old.get('style') or '').split(';')
             if ':' in part and part.split(':', 1)[0].strip() not in IMAGE_STYLES]
    if style:
        new.set('style', ';'.join(style).strip() + ';')
    new.tail = old.tail
    old.getparent().replace(old, new)
    doc.save()
    return dict(describe_element(new), platform=data['platform'], embed_url=data['embed_url'])


MAP_TYPES = {'road': 'm', 'satellite': 'k'}


def gmap_link(address, map_type, zoom):
    """``generateGMapLink``: la URL del iframe del bloque Mapa."""
    return (f"https://maps.google.com/maps?q={quote(address, safe='')}&t={quote(map_type, safe='')}"
            f"&z={quote(str(zoom), safe='')}&ie=UTF8&iwloc=&output=embed")


@mcp_tool('website_set_map', title="Set a map",
          description="The address, type and zoom of a Map block (website.s_map), as its options in the editor: "
                      "address or GPS position, road or satellite, zoom 2 (2000 km) to 21 (2.5 m). An empty "
                      "address hides the map.",
          schema={'type': 'object', 'required': ['index'], 'properties': {
              **AREA, 'index': BLOCK, 'address': {'type': 'string'},
              'map_type': {'type': 'string', 'enum': sorted(MAP_TYPES)},
              'zoom': {'type': 'integer', 'minimum': 2, 'maximum': 21},
              'selector': {'type': 'string', 'default': '.s_map', 'description': TARGET['selector']['description']},
              'match': TARGET['match']}})
def website_set_map(env, index, address=None, map_type=None, zoom=None, selector='.s_map', match=0, **area):
    doc = _doc(env, **area)
    el = doc.element(index, selector, None, match)
    if 's_map' not in (el.get('class') or '').split():
        raise ValueError("the element is not a Map block; insert website.s_map first")
    embedded = el.xpath(".//iframe[contains(concat(' ', normalize-space(@class), ' '), ' s_map_embedded ')]")
    container = el.xpath(".//*[contains(concat(' ', normalize-space(@class), ' '), ' map_container ')]")
    if not embedded and container:
        # El iframe de la plantilla del bloque (no se renderiza en el modo de pruebas).
        iframe = etree.Element('iframe', {'class': 's_map_embedded o_not_editable', 'width': '100%', 'height': '100%',
                                          'frameborder': '0', 'scrolling': 'no', 'marginheight': '0',
                                          'marginwidth': '0', 'aria-label': 'Map'})
        color = container[0].xpath("./*[contains(@class, 's_map_color_filter')]")
        if color:
            color[0].addprevious(iframe)
        else:
            container[0].append(iframe)
        embedded = [iframe]
    if not embedded:
        raise ValueError("the Map block has no map container; insert website.s_map again")
    if address is not None:
        el.set('data-map-address', address)
    if map_type is not None:
        el.set('data-map-type', MAP_TYPES[map_type])
    if zoom is not None:
        el.set('data-map-zoom', str(zoom))
    address = el.get('data-map-address') or ''
    iframe = embedded[0]
    iframe.set('src', gmap_link(address, el.get('data-map-type') or 'm', el.get('data-map-zoom') or '12')
               if address else 'about:blank')
    for node, hide in ((iframe, not address),
                       *((w, bool(address)) for w in el.xpath(".//*[contains(concat(' ', normalize-space(@class), "
                                                               "' '), ' missing_option_warning ')]"))):
        classes = [c for c in (node.get('class') or '').split() if c != 'd-none'] + (['d-none'] if hide else [])
        node.set('class', ' '.join(classes))
    doc.save()
    return {'address': address, 'map_type': el.get('data-map-type'), 'zoom': el.get('data-map-zoom'),
            'src': iframe.get('src')}
