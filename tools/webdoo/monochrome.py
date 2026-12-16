#!/usr/bin/env python3
"""Pasa a monocromo las imágenes de marca de Webdoo.

Uso (desde la raíz del repo; requiere Pillow para los PNG):
    python3 tools/webdoo/monochrome.py

Se corre después de cada sincronización con Odoo, junto con rebrand.py. Es
idempotente.

- Íconos de apps (static/description/icon.png y icon.svg, y los íconos de
  menú de base): escala de grises.
- Demás SVG de los módulos (static/): los colores morados de Odoo pasan al gris
  de la misma luminosidad. Los demás colores no cambian.
"""
import colorsys
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
HEX = re.compile(r'#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b')
RGB = re.compile(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)')
SKIP_DIRS = ('/lib', '/tests', '/i18n', '/node_modules')


def modules():
    for base in ('addons', 'odoo/addons'):
        for m in sorted(os.listdir(os.path.join(ROOT, base))):
            if os.path.isfile(os.path.join(ROOT, base, m, '__manifest__.py')):
                yield os.path.join(ROOT, base, m)


def to_rgb(h):
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def gray(r, g, b):
    y = round(0.2126 * r + 0.7152 * g + 0.0722 * b)
    return y, y, y


def is_purple(r, g, b):
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return s > 0.12 and 0.70 <= h <= 0.95 and 0.05 < l < 0.97


def convert_svg(text, everything):
    def hex_sub(m):
        r, g, b = to_rgb(m.group(1))
        if everything or is_purple(r, g, b):
            return '#%02X%02X%02X' % gray(r, g, b)
        return m.group(0)

    def rgb_sub(m):
        r, g, b = (int(x) for x in m.groups())
        if everything or is_purple(r, g, b):
            y = gray(r, g, b)[0]
            prefix = m.group(0)[:m.start(1) - m.start(0)]
            return f'{prefix}{y}, {y}, {y}'
        return m.group(0)

    text = HEX.sub(hex_sub, text)
    return RGB.sub(rgb_sub, text)


def convert_png(path):
    from PIL import Image
    im = Image.open(path)
    if im.mode in ('L', 'LA'):
        return False
    rgba = im.convert('RGBA')
    r, g, b, a = rgba.split()
    lum = Image.merge('RGB', (r, g, b)).convert('L')
    out = Image.merge('LA', (lum, a))
    out.save(path)
    return True


def main():
    icons = svgs = 0
    for mod in modules():
        desc = os.path.join(mod, 'static', 'description')
        names = ['icon.png', 'icon.svg']
        if mod.endswith('odoo/addons/base') and os.path.isdir(desc):
            # menu icons of the base apps (Settings, Apps, ...)
            names = [f for f in os.listdir(desc) if f.endswith(('.png', '.svg'))]
        for name in names:
            p = os.path.join(desc, name)
            if not os.path.isfile(p):
                continue
            if name.endswith('.png'):
                icons += convert_png(p)
            else:
                s = open(p, encoding='utf-8').read()
                n = convert_svg(s, everything=True)
                if n != s:
                    open(p, 'w', encoding='utf-8').write(n)
                    icons += 1
        for dp, _dn, fn in os.walk(os.path.join(mod, 'static')):
            if any(x in dp for x in SKIP_DIRS) or dp.endswith('description'):
                continue
            for f in fn:
                if not f.endswith('.svg'):
                    continue
                p = os.path.join(dp, f)
                try:
                    s = open(p, encoding='utf-8').read()
                except UnicodeDecodeError:
                    continue
                n = convert_svg(s, everything=False)
                if n != s:
                    open(p, 'w', encoding='utf-8').write(n)
                    svgs += 1
    print('íconos de apps:', icons, '· SVG con morado:', svgs)


if __name__ == '__main__':
    main()
