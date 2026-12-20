#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Webdoo themes: the pictures of each theme, drawn from code.

Every Webdoo theme replaces the default pictures of its homepage blocks with
its own artwork: flat vector compositions in the colors of the theme (layered
mountains for an outdoor theme, waves for a beach hotel, a stained-glass
mosaic for a museum...). They are drawn here as SVG, then rasterized to WebP
so that every image tool of the editor (crop, filters, shapes, devices) keeps
working on them. Being generated, they carry no third-party license and weigh
a few kilobytes each.

Themes of trades that people visit or hire (``art='photo:theme_x'``) use
photographs instead: the licensed photographs of the Odoo design theme of the
same trade in this repository, cropped to each picture key.

Themes with a 3D background on their intro (``art='3d:<scene>'``) get still
frames of that same scene instead, rendered with the bundle of ``webdoo_3d``.

Used by ``tools/webdoo/themes.py --art``; needs Pillow and the Playwright
Chromium of the environment (``node`` with ``playwright``).
"""
import math
import random
import subprocess
import tempfile
from pathlib import Path


def _hex(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Blend two #rrggbb colors (t=0 -> a, t=1 -> b)."""
    ra, rb = _hex(a), _hex(b)
    return '#%02x%02x%02x' % tuple(round(x + (y - x) * t) for x, y in zip(ra, rb))


def lum(c):
    r, g, b = (v / 255 for v in _hex(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class Canvas:
    def __init__(self, w, h, colors, rng):
        self.w, self.h, self.rng = w, h, rng
        self.c1, self.c2, self.c3, self.c4, self.c5 = colors
        self.light = self.c4 if lum(self.c4) > lum(self.c5) else self.c5
        self.dark = self.c5 if self.light == self.c4 else self.c4
        self.defs, self.body, self._ids = [], [], 0

    def id(self):
        self._ids += 1
        return f'g{self._ids}'

    def lin(self, stops, x1=0, y1=0, x2=0, y2=1):
        gid = self.id()
        s = ''.join(f'<stop offset="{o}" stop-color="{c}"{f" stop-opacity=\"{a}\"" if a != 1 else ""}/>'
                    for o, c, a in ((st + (1,))[:3] for st in stops))
        self.defs.append(f'<linearGradient id="{gid}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{s}</linearGradient>')
        return f'url(#{gid})'

    def rad(self, stops, cx=.5, cy=.5, r=.5):
        gid = self.id()
        s = ''.join(f'<stop offset="{o}" stop-color="{c}"{f" stop-opacity=\"{a}\"" if a != 1 else ""}/>'
                    for o, c, a in ((st + (1,))[:3] for st in stops))
        self.defs.append(f'<radialGradient id="{gid}" cx="{cx}" cy="{cy}" r="{r}">{s}</radialGradient>')
        return f'url(#{gid})'

    def add(self, s):
        self.body.append(s)

    def bg(self, fill):
        self.add(f'<rect width="{self.w}" height="{self.h}" fill="{fill}"/>')

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}"><defs>{"".join(self.defs)}</defs>{"".join(self.body)}</svg>')


def f(v):
    return f'{v:.1f}'.rstrip('0').rstrip('.')


def ridge(c, y0, amp, steps, jag=0.5):
    """A mountain-like ridge polyline from left to right, closed at the bottom."""
    r = c.rng
    pts = [(0, y0 + r.uniform(-amp, amp) * .5)]
    for i in range(1, steps + 1):
        x = c.w * i / steps
        y = y0 + r.uniform(-amp, amp) * (jag if i % 2 else 1)
        pts.append((x, y))
    d = 'M' + ' L'.join(f'{f(x)},{f(y)}' for x, y in pts) + f' L{c.w},{c.h} L0,{c.h} Z'
    return d


def wave(c, y0, amp, n, phase):
    pts = []
    for i in range(0, 61):
        x = c.w * i / 60
        y = y0 + amp * math.sin(i / 60 * n * 2 * math.pi + phase)
        pts.append(f'{f(x)},{f(y)}')
    return 'M' + ' L'.join(pts) + f' L{c.w},{c.h} L0,{c.h} Z'


def blob(cx, cy, r, rng, k=8, var=.25):
    pts = []
    for i in range(k):
        a = 2 * math.pi * i / k
        rr = r * (1 + rng.uniform(-var, var))
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d = []
    for i in range(k):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % k]
        m1 = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        m2 = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        if not d:
            d.append(f'M{f(m1[0])},{f(m1[1])}')
        d.append(f'Q{f(p1[0])},{f(p1[1])} {f(m2[0])},{f(m2[1])}')
    return ''.join(d) + 'Z'


# --------------------------------------------------------------------------
# Motifs: one per theme. Each draws on a Canvas whatever its aspect ratio.
# --------------------------------------------------------------------------

def arches(c):
    """Fashion: ivory room with tall arches and a brass sun."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.lin([(0, mix(c.c3, c.c4, .3)), (1, c.c3)]))
    n = r.choice([2, 3, 3, 4])
    aw = w / (n + 1)
    for i in range(n):
        x = aw * (i + .5) + r.uniform(-aw * .1, aw * .1)
        top = h * r.uniform(.12, .3)
        ww = aw * r.uniform(.55, .8)
        fill = [c.c2, mix(c.c2, c.c3, .5), c.c1, mix(c.c1, c.c3, .75)][(i + r.randint(0, 3)) % 4]
        c.add(f'<path d="M{f(x)},{h} V{f(top + ww / 2)} A{f(ww / 2)},{f(ww / 2)} 0 0 1 {f(x + ww)},{f(top + ww / 2)} V{h} Z" fill="{fill}"/>')
    c.add(f'<circle cx="{f(w * r.uniform(.6, .85))}" cy="{f(h * r.uniform(.2, .4))}" r="{f(min(w, h) * .09)}" fill="{c.c2}" opacity=".85"/>')
    c.add(f'<rect y="{f(h * .86)}" width="{w}" height="{f(h * .14)}" fill="{mix(c.c5, c.c3, .82)}"/>')


def pebbles(c):
    """Spa: soft stacked pebbles over a misty gradient."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.lin([(0, mix(c.c1, c.c4, .82)), (1, mix(c.c2, c.c4, .7))]))
    for i in range(3):
        c.add(f'<path d="{blob(w * r.uniform(.1, .9), h * r.uniform(.1, .9), min(w, h) * r.uniform(.25, .45), r, 7, .2)}" '
              f'fill="{c.c4}" opacity=".35"/>')
    cx, base = w * r.uniform(.35, .65), h * .88
    sizes = sorted([r.uniform(.16, .22), r.uniform(.12, .16), r.uniform(.09, .12), r.uniform(.06, .08)], reverse=True)
    y = base
    for i, s in enumerate(sizes):
        rx, ry = min(w, h) * s * 1.3, min(w, h) * s * .55
        y -= ry
        col = [mix(c.c1, c.c5, .25), c.c1, mix(c.c2, c.c1, .4), c.c2][i]
        c.add(f'<ellipse cx="{f(cx + r.uniform(-rx * .1, rx * .1))}" cy="{f(y)}" rx="{f(rx)}" ry="{f(ry)}" fill="{col}"/>')
        y -= ry * .85
    c.add(f'<ellipse cx="{f(cx)}" cy="{f(base + h * .03)}" rx="{f(min(w, h) * .32)}" ry="{f(h * .02)}" fill="{c.c5}" opacity=".12"/>')


def blueprint(c):
    """Construction: isometric blocks on a blueprint grid."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    step = max(24, min(w, h) / 14)
    lines = ''.join(f'<path d="M{f(x)},0V{h}"/>' for x in [i * step for i in range(int(w / step) + 1)])
    lines += ''.join(f'<path d="M0,{f(y)}H{w}"/>' for y in [i * step for i in range(int(h / step) + 1)])
    c.add(f'<g stroke="{c.c2}" stroke-opacity=".25" stroke-width="1">{lines}</g>')
    s = min(w, h) * .11
    ox, oy = w * r.uniform(.3, .6), h * .78
    for i in range(r.randint(5, 8)):
        gx, gy, hz = r.randint(-2, 2), r.randint(-2, 1), r.randint(1, 4)
        x = ox + (gx - gy) * s * .87
        y = oy + (gx + gy) * s * .5
        top = y - hz * s
        c.add(f'<path d="M{f(x)},{f(top)} l{f(s * .87)},{f(s * .5)} l{f(-s * .87)},{f(s * .5)} l{f(-s * .87)},{f(-s * .5)}Z" fill="{mix(c.c1, c.c4, .35)}"/>')
        c.add(f'<path d="M{f(x - s * .87)},{f(top + s * .5)} l{f(s * .87)},{f(s * .5)} V{f(y + s)} l{f(-s * .87)},{f(-s * .5)}Z" fill="{c.c1}"/>')
        c.add(f'<path d="M{f(x)},{f(top + s)} l{f(s * .87)},{f(-s * .5)} V{f(y + s * .5)} l{f(-s * .87)},{f(s * .5)}Z" fill="{mix(c.c1, c.c5, .35)}"/>')
    c.add(f'<path d="M{f(w * .08)},{f(h * .12)} h{f(w * .25)} M{f(w * .08)},{f(h * .12)} v{f(h * .2)}" stroke="{c.c5}" stroke-width="3"/>')


def mountains(c):
    """Outdoor: layered ridges at dawn."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.lin([(0, mix(c.c2, c.c4, .55)), (.6, mix(c.c2, c.c4, .85)), (1, c.c4)]))
    c.add(f'<circle cx="{f(w * r.uniform(.2, .8))}" cy="{f(h * r.uniform(.25, .4))}" r="{f(min(w, h) * .12)}" fill="{mix(c.c2, c.c4, .2)}"/>')
    layers = 5
    for i in range(layers):
        t = i / (layers - 1)
        col = mix(mix(c.c1, c.c4, .7), mix(c.c1, c.c5, .45), t)
        c.add(f'<path d="{ridge(c, h * (.4 + .12 * i), h * (.12 - .015 * i), r.randint(5, 9), .3)}" fill="{col}"/>')
    for _ in range(r.randint(6, 14)):
        x, y, s = w * r.random(), h * r.uniform(.85, .97), h * r.uniform(.04, .08)
        c.add(f'<path d="M{f(x)},{f(y - s)} l{f(s * .4)},{f(s)} h{f(-s * .8)}Z" fill="{mix(c.c1, c.c5, .7)}"/>')


def sweets(c):
    """Bakery: macarons and sprinkles on a pastel table."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    for _ in range(int(w * h / 9000)):
        x, y, a = w * r.random(), h * r.random(), r.uniform(0, 180)
        c.add(f'<rect x="{f(x)}" y="{f(y)}" width="14" height="4" rx="2" fill="{r.choice([c.c1, c.c2, mix(c.c1, c.c4, .5)])}" transform="rotate({f(a)} {f(x)} {f(y)})"/>')
    s = min(w, h)
    for _ in range(r.randint(6, 10)):
        x, y, rr = w * r.uniform(.1, .9), h * r.uniform(.15, .85), s * r.uniform(.12, .22)
        col = r.choice([c.c1, c.c2, mix(c.c1, c.c4, .45), mix(c.c2, c.c4, .4)])
        c.add(f'<ellipse cx="{f(x)}" cy="{f(y + rr * .28)}" rx="{f(rr)}" ry="{f(rr * .45)}" fill="{mix(col, c.c5, .15)}"/>')
        c.add(f'<rect x="{f(x - rr * .93)}" y="{f(y - rr * .05)}" width="{f(rr * 1.86)}" height="{f(rr * .22)}" rx="{f(rr * .1)}" fill="{c.c4}"/>')
        c.add(f'<ellipse cx="{f(x)}" cy="{f(y - rr * .12)}" rx="{f(rr)}" ry="{f(rr * .45)}" fill="{col}"/>')


def beams(c):
    """Corporate: columns and a diagonal beam of light."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.lin([(0, c.c1), (1, mix(c.c1, c.c5, .5))]))
    c.add(f'<path d="M{f(w * .55)},0 L{w},0 L{w},{h} L{f(w * .1)},{h}Z" fill="{c.c2}" opacity=".18"/>')
    n = r.randint(4, 7)
    cw = w / (n * 2.2)
    for i in range(n):
        x = w * .08 + i * cw * 2
        top = h * r.uniform(.25, .45)
        c.add(f'<rect x="{f(x)}" y="{f(top)}" width="{f(cw)}" height="{f(h - top)}" fill="{c.c4}" opacity="{f(.1 + .08 * i)}"/>')
        c.add(f'<rect x="{f(x - cw * .15)}" y="{f(top - cw * .3)}" width="{f(cw * 1.3)}" height="{f(cw * .3)}" fill="{c.c2}" opacity=".7"/>')
    c.add(f'<rect x="0" y="{f(h * .9)}" width="{w}" height="{f(h * .1)}" fill="{c.c2}" opacity=".5"/>')


def embers(c):
    """Restaurant: plates and flames over warm charcoal."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.rad([(0, mix(c.c1, c.c5, .35)), (1, mix(c.c5, '#000000', .2))], .5, .9, .9))
    s = min(w, h)
    for _ in range(r.randint(2, 3)):
        x, y, rr = w * r.uniform(.2, .8), h * r.uniform(.25, .7), s * r.uniform(.18, .28)
        c.add(f'<circle cx="{f(x + rr * .06)}" cy="{f(y + rr * .08)}" r="{f(rr)}" fill="#000" opacity=".25"/>')
        c.add(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rr)}" fill="{c.c4}"/>')
        c.add(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rr * .72)}" fill="none" stroke="{c.c3}" stroke-width="{f(rr * .04)}"/>')
        for _ in range(r.randint(3, 6)):
            a, d = r.uniform(0, 6.28), r.uniform(0, rr * .45)
            c.add(f'<circle cx="{f(x + d * math.cos(a))}" cy="{f(y + d * math.sin(a))}" r="{f(rr * r.uniform(.08, .2))}" fill="{r.choice([c.c1, c.c2, mix(c.c1, c.c2, .5)])}"/>')
    for i in range(r.randint(5, 9)):
        x, fh = w * r.random(), h * r.uniform(.12, .3)
        c.add(f'<path d="M{f(x)},{h} q{f(-fh * .3)},{f(-fh * .5)} 0,{f(-fh)} q{f(fh * .3)},{f(fh * .5)} 0,{f(fh)}Z" fill="{r.choice([c.c1, c.c2])}" opacity=".85"/>')


def cutouts(c):
    """Artist: paper cut-outs with one bold accent."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    s = min(w, h)
    c.add(f'<rect x="{f(w * r.uniform(.05, .3))}" y="{f(h * r.uniform(.05, .3))}" width="{f(w * r.uniform(.3, .5))}" height="{f(h * r.uniform(.4, .7))}" fill="{c.c5}"/>')
    c.add(f'<circle cx="{f(w * r.uniform(.4, .8))}" cy="{f(h * r.uniform(.3, .7))}" r="{f(s * r.uniform(.2, .32))}" fill="{c.c1}"/>')
    c.add(f'<path d="{blob(w * r.uniform(.2, .8), h * r.uniform(.5, .9), s * .18, r, 9, .45)}" fill="{c.c2}"/>')
    for _ in range(3):
        y = h * r.uniform(.1, .9)
        c.add(f'<path d="M{f(w * r.uniform(0, .3))},{f(y)} C{f(w * .4)},{f(y - h * .2)} {f(w * .6)},{f(y + h * .2)} {f(w * r.uniform(.7, 1))},{f(y)}" stroke="{c.c5}" stroke-width="{f(s * .012)}" fill="none"/>')


def harvest(c):
    """Farm: rolling rows of crops and round fruits."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.lin([(0, c.c4), (1, c.c3)]))
    c.add(f'<circle cx="{f(w * r.uniform(.6, .9))}" cy="{f(h * .2)}" r="{f(min(w, h) * .1)}" fill="{mix(c.c2, c.c4, .45)}"/>')
    for i in range(4):
        y = h * (.38 + i * .16)
        col = mix(c.c1, c.c5, .1 + i * .12) if i % 2 else mix(c.c1, c.c4, .35 - i * .05)
        c.add(f'<path d="{wave(c, y, h * .04, r.uniform(.5, 1.2), r.uniform(0, 6))}" fill="{col}"/>')
        for k in range(14):
            x = w * (k + .5) / 14
            c.add(f'<path d="M{f(x)},{f(y + h * .05)} q{f(w * .01)},{f(-h * .05)} 0,{f(-h * .08)} q{f(-w * .01)},{f(h * .03)} 0,{f(h * .08)}" fill="{mix(c.c1, c.c5, .45)}" opacity=".5"/>')
    for _ in range(r.randint(2, 4)):
        x, y, rr = w * r.uniform(.1, .9), h * r.uniform(.75, .9), min(w, h) * r.uniform(.05, .08)
        c.add(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rr)}" fill="{c.c2}"/><path d="M{f(x)},{f(y - rr)} q{f(rr * .4)},{f(-rr * .6)} {f(rr * .8)},{f(-rr * .4)}" stroke="{c.c1}" stroke-width="{f(rr * .2)}" fill="none"/>')


def aperture(c):
    """Photography: light leaks and aperture rings on black."""
    r, w, h = c.rng, c.w, c.h
    c.bg(mix(c.c4, '#000000', .3))
    c.add(f'<rect width="{w}" height="{h}" fill="{c.rad([(0, c.c1, .55), (1, c.c1, 0)], r.uniform(.1, .9), r.uniform(.1, .9), .6)}"/>')
    c.add(f'<rect width="{w}" height="{h}" fill="{c.rad([(0, mix(c.c1, "#ff6a3d", .5), .35), (1, c.c1, 0)], r.uniform(.1, .9), r.uniform(.1, .9), .5)}"/>')
    s = min(w, h)
    cx, cy = w * r.uniform(.35, .65), h * r.uniform(.35, .65)
    for i in range(4):
        c.add(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(s * (.12 + .09 * i))}" fill="none" stroke="{c.c5}" stroke-opacity="{f(.5 - .1 * i)}" stroke-width="{f(s * .006)}"/>')
    blades = ''.join(f'<path d="M{f(cx)},{f(cy)} L{f(cx + s * .12 * math.cos(a))},{f(cy + s * .12 * math.sin(a))} L{f(cx + s * .12 * math.cos(a + 1.05))},{f(cy + s * .12 * math.sin(a + 1.05))}Z" fill="{c.c5}" opacity="{f(.08 + .04 * k)}"/>'
                     for k, a in enumerate([i * 1.047 for i in range(6)]))
    c.add(blades)
    c.add(f'<g fill="none" stroke="{c.c5}" stroke-opacity=".5" stroke-width="2"><path d="M30,30h60M30,30v60M{w - 30},{h - 30}h-60M{w - 30},{h - 30}v-60"/></g>')


def sea(c):
    """Beach hotel: sun over layered waves."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.lin([(0, mix(c.c2, c.c4, .65)), (1, mix(c.c1, c.c4, .8))]))
    c.add(f'<circle cx="{f(w * r.uniform(.25, .75))}" cy="{f(h * .42)}" r="{f(min(w, h) * .16)}" fill="{c.c2}"/>')
    for i in range(5):
        col = mix(mix(c.c1, c.c4, .55), mix(c.c1, c.c5, .3), i / 4)
        c.add(f'<path d="{wave(c, h * (.5 + .1 * i), h * .025, r.uniform(1.5, 3.5), r.uniform(0, 6))}" fill="{col}"/>')
    c.add(f'<path d="{wave(c, h * .93, h * .02, 1, 1)}" fill="{mix(c.c2, c.c4, .5)}"/>')


def interface(c):
    """Software: floating interface cards with a chart."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.lin([(0, mix(c.c1, c.c4, .9)), (1, mix(c.c2, c.c4, .85))], 0, 0, 1, 1))
    for _ in range(3):
        c.add(f'<circle cx="{f(w * r.random())}" cy="{f(h * r.random())}" r="{f(min(w, h) * r.uniform(.2, .4))}" fill="{r.choice([c.c1, c.c2])}" opacity=".12"/>')
    s = min(w, h)
    x, y, cw, ch = w * .12, h * .15, w * .62, h * .62
    c.add(f'<rect x="{f(x + 8)}" y="{f(y + 12)}" width="{f(cw)}" height="{f(ch)}" rx="{f(s * .03)}" fill="{c.c5}" opacity=".12"/>')
    c.add(f'<rect x="{f(x)}" y="{f(y)}" width="{f(cw)}" height="{f(ch)}" rx="{f(s * .03)}" fill="{c.c4}"/>')
    c.add(f'<rect x="{f(x)}" y="{f(y)}" width="{f(cw)}" height="{f(ch * .12)}" rx="{f(s * .03)}" fill="{c.c3}"/>')
    for i in range(3):
        c.add(f'<circle cx="{f(x + ch * .06 + i * ch * .06)}" cy="{f(y + ch * .06)}" r="{f(ch * .018)}" fill="{[c.c1, c.c2, c.c5][i]}" opacity=".6"/>')
    n = 7
    for i in range(n):
        bh = ch * r.uniform(.15, .55)
        c.add(f'<rect x="{f(x + cw * (.08 + i * .12))}" y="{f(y + ch * .9 - bh)}" width="{f(cw * .07)}" height="{f(bh)}" rx="4" fill="{c.c1 if i % 3 else c.c2}"/>')
    px, py = w * .55, h * .5
    c.add(f'<rect x="{f(px)}" y="{f(py)}" width="{f(w * .35)}" height="{f(h * .36)}" rx="{f(s * .03)}" fill="{c.c4}" stroke="{c.c3}" stroke-width="2"/>')
    c.add(f'<circle cx="{f(px + w * .09)}" cy="{f(py + h * .18)}" r="{f(min(w * .06, h * .1))}" fill="none" stroke="{c.c2}" stroke-width="{f(s * .025)}" stroke-dasharray="{f(s * .3)} {f(s * .2)}"/>')
    for i in range(3):
        c.add(f'<rect x="{f(px + w * .18)}" y="{f(py + h * (.08 + .09 * i))}" width="{f(w * .13)}" height="{f(h * .025)}" rx="3" fill="{c.c3}"/>')


def speed(c):
    """Gym: diagonal speed stripes and a bold stroke."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c4)
    for i in range(r.randint(10, 16)):
        x, th = w * r.uniform(-.3, 1.1), r.uniform(4, 40)
        col = r.choice([c.c1, c.c1, c.c2, mix(c.c4, c.c5, .2)])
        c.add(f'<path d="M{f(x)},{h} L{f(x + h * .6)},0 h{f(th)} L{f(x + th)},{h}Z" fill="{col}" opacity="{f(r.uniform(.3, 1))}"/>')
    c.add(f'<circle cx="{f(w * r.uniform(.3, .7))}" cy="{f(h * .5)}" r="{f(min(w, h) * .2)}" fill="none" stroke="{c.c5}" stroke-width="{f(min(w, h) * .05)}"/>')


def roots(c):
    """Community: overlapping circles of people and growing roots."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    s = min(w, h)
    for i in range(r.randint(4, 7)):
        c.add(f'<circle cx="{f(w * r.uniform(.15, .85))}" cy="{f(h * r.uniform(.2, .6))}" r="{f(s * r.uniform(.12, .22))}" '
              f'fill="{r.choice([c.c1, c.c2, mix(c.c1, c.c2, .5)])}" opacity=".75" style="mix-blend-mode:multiply"/>')
    base = h * .75
    c.add(f'<rect y="{f(base)}" width="{w}" height="{f(h - base)}" fill="{mix(c.c1, c.c5, .4)}"/>')
    for _ in range(r.randint(5, 8)):
        x = w * r.random()
        d = f'M{f(x)},{f(base)}'
        y, xx = base, x
        for _ in range(4):
            xx += r.uniform(-w * .05, w * .05)
            y += (h - base) * .25
            d += f' L{f(xx)},{f(y)}'
        c.add(f'<path d="{d}" stroke="{c.c2}" stroke-width="{f(s * .008)}" fill="none" opacity=".8"/>')


def toys(c):
    """Kids: primary shapes tossed on a playful background."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    s = min(w, h)
    for _ in range(r.randint(10, 16)):
        x, y, z = w * r.random(), h * r.random(), s * r.uniform(.12, .26)
        col = r.choice([c.c1, c.c2, mix(c.c1, c.c2, .5), c.c5])
        a = r.uniform(0, 360)
        kind = r.choice('ctsrz')
        if kind == 'c':
            el = f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(z / 2)}" fill="{col}"/>'
        elif kind == 't':
            el = f'<path d="M{f(x)},{f(y - z / 2)} L{f(x + z / 2)},{f(y + z / 2)} L{f(x - z / 2)},{f(y + z / 2)}Z" fill="{col}"/>'
        elif kind == 's':
            el = f'<rect x="{f(x - z / 2)}" y="{f(y - z / 2)}" width="{f(z)}" height="{f(z)}" rx="{f(z * .15)}" fill="{col}"/>'
        elif kind == 'r':
            el = f'<path d="M{f(x - z / 2)},{f(y)} a{f(z / 2)},{f(z / 2)} 0 0 1 {f(z)},0" fill="none" stroke="{col}" stroke-width="{f(z * .22)}"/>'
        else:
            el = f'<path d="M{f(x - z / 2)},{f(y)} l{f(z / 4)},{f(-z / 4)} l{f(z / 4)},{f(z / 4)} l{f(z / 4)},{f(-z / 4)} l{f(z / 4)},{f(z / 4)}" fill="none" stroke="{col}" stroke-width="{f(z * .12)}" stroke-linecap="round" stroke-linejoin="round"/>'
        c.add(f'<g transform="rotate({f(a)} {f(x)} {f(y)})">{el}</g>')


def contour(c):
    """Travel journal: map contour lines and a dotted route."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    s = min(w, h)
    for _ in range(2):
        cx, cy = w * r.uniform(.2, .8), h * r.uniform(.2, .8)
        for i in range(1, 9):
            c.add(f'<path d="{blob(cx, cy, s * .06 * i, r, 9, .12)}" fill="none" stroke="{c.c2}" stroke-opacity="{f(.25 + .05 * (i % 3))}" stroke-width="1.5"/>')
    pts = [(w * .08, h * r.uniform(.6, .9))]
    for i in range(1, 5):
        pts.append((w * (.08 + .21 * i), h * r.uniform(.15, .85)))
    d = 'M' + ' '.join(f'{f(x)},{f(y)}' for x, y in pts[:1]) + ''.join(
        f' Q{f((pts[i - 1][0] + x) / 2)},{f(y + h * .15)} {f(x)},{f(y)}' for i, (x, y) in enumerate(pts[1:], 1))
    c.add(f'<path d="{d}" fill="none" stroke="{c.c1}" stroke-width="{f(s * .012)}" stroke-dasharray="{f(s * .02)} {f(s * .02)}" stroke-linecap="round"/>')
    x, y = pts[-1]
    c.add(f'<path d="M{f(x)},{f(y)} c{f(-s * .05)},{f(-s * .06)} {f(-s * .05)},{f(-s * .12)} 0,{f(-s * .12)} c{f(s * .05)},0 {f(s * .05)},{f(s * .06)} 0,{f(s * .12)}Z" fill="{c.c1}"/>')


def grain(c):
    """Workshop: wood grain and planks."""
    r, w, h = c.rng, c.w, c.h
    n = r.randint(3, 6)
    ph = h / n
    for i in range(n):
        col = mix(mix(c.c1, c.c4, .25), c.c1, r.uniform(0, .7))
        c.add(f'<rect y="{f(i * ph)}" width="{w}" height="{f(ph)}" fill="{col}"/>')
        for k in range(r.randint(5, 9)):
            y = i * ph + ph * r.uniform(.1, .9)
            c.add(f'<path d="M0,{f(y)} C{f(w * .3)},{f(y + r.uniform(-ph * .2, ph * .2))} {f(w * .6)},{f(y + r.uniform(-ph * .2, ph * .2))} {w},{f(y)}" stroke="{mix(col, c.c5, .3)}" stroke-width="{f(r.uniform(1, 3))}" fill="none" opacity=".6"/>')
        if r.random() < .6:
            kx, ky = w * r.random(), i * ph + ph / 2
            for k in range(1, 5):
                c.add(f'<ellipse cx="{f(kx)}" cy="{f(ky)}" rx="{f(ph * .12 * k)}" ry="{f(ph * .05 * k)}" fill="none" stroke="{mix(col, c.c5, .35)}" stroke-width="1.5"/>')
        c.add(f'<rect y="{f(i * ph + ph - 3)}" width="{w}" height="3" fill="{c.c5}" opacity=".35"/>')


def glass(c):
    """Museum: stained-glass mosaic with dark leading."""
    r, w, h = c.rng, c.w, c.h
    cols = [c.c1, c.c2, mix(c.c1, c.c2, .5), mix(c.c1, c.c4, .4), mix(c.c2, c.c4, .4), mix(c.c1, c.c5, .3)]
    nx, ny = r.randint(4, 6), r.randint(3, 5)
    pts = [[(w * i / nx + (r.uniform(-.3, .3) * w / nx if 0 < i < nx else 0),
             h * j / ny + (r.uniform(-.3, .3) * h / ny if 0 < j < ny else 0)) for j in range(ny + 1)] for i in range(nx + 1)]
    lead = mix(c.c5, '#000000', .4) if lum(c.c5) < .5 else '#1a1010'
    c.bg(lead)
    for i in range(nx):
        for j in range(ny):
            a, b, cc, d = pts[i][j], pts[i + 1][j], pts[i + 1][j + 1], pts[i][j + 1]
            if r.random() < .5:
                tris = [(a, b, cc), (a, cc, d)]
            else:
                tris = [(a, b, d), (b, cc, d)]
            for t in tris:
                c.add(f'<path d="M{"L".join(f"{f(x)},{f(y)}" for x, y in t)}Z" fill="{r.choice(cols)}" stroke="{lead}" stroke-width="{f(min(w, h) * .012)}" stroke-linejoin="round"/>')
    c.add(f'<rect width="{w}" height="{h}" fill="{c.rad([(0, "#ffffff", .35), (1, "#ffffff", 0)], .5, .3, .6)}"/>')


def terminal(c):
    """Developer: a terminal window with code lines."""
    r, w, h = c.rng, c.w, c.h
    c.bg(mix(c.c4, '#000000', .15))
    s = min(w, h)
    x, y, tw, th = w * .06, h * .08, w * .88, h * .84
    c.add(f'<rect x="{f(x)}" y="{f(y)}" width="{f(tw)}" height="{f(th)}" rx="{f(s * .02)}" fill="{c.c3}"/>')
    for i, col in enumerate(['#ff5f57', '#febc2e', '#28c840']):
        c.add(f'<circle cx="{f(x + s * (.04 + .035 * i))}" cy="{f(y + s * .04)}" r="{f(s * .012)}" fill="{col}"/>')
    lh = th / 14
    indent = 0
    for i in range(11):
        ly = y + s * .09 + i * lh
        if ly > y + th - lh:
            break
        indent = max(0, min(3, indent + r.choice([-1, 0, 0, 1])))
        lx = x + s * .04 + indent * s * .04
        for _ in range(r.randint(1, 4)):
            ww = tw * r.uniform(.05, .18)
            if lx + ww > x + tw - s * .04:
                break
            c.add(f'<rect x="{f(lx)}" y="{f(ly)}" width="{f(ww)}" height="{f(lh * .45)}" rx="{f(lh * .2)}" fill="{r.choice([c.c1, c.c2, c.c5, mix(c.c5, c.c3, .5)])}" opacity=".9"/>')
            lx += ww + s * .015
    c.add(f'<rect x="{f(x + s * .04)}" y="{f(y + th - lh * 1.4)}" width="{f(s * .02)}" height="{f(lh * .6)}" fill="{c.c1}"/>')


def care(c):
    """Clinic: daylight through a frosted window, soft overlapping discs (no cross, no pulse)."""
    r, w, h = c.rng, c.w, c.h
    s = min(w, h)
    c.bg(c.lin([(0, c.c4), (1, c.c3)], 0, 0, 1, 1))
    for i in range(3):
        cx, cy = w * r.uniform(.25, .75), h * r.uniform(.3, .7)
        col = (c.c1, c.c2, mix(c.c1, c.c2, .5))[i]
        c.add(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(s * r.uniform(.22, .38))}" '
              f'fill="{c.rad([(0, col, .55), (1, col, .12)])}"/>')
    cx, cy = w * r.uniform(.3, .7), h * r.uniform(.35, .65)
    for k in range(1, 6):
        c.add(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(s * .09 * k)}" fill="none" stroke="{c.c4}" '
              f'stroke-opacity="{f(.7 - k * .1)}" stroke-width="{f(s * .004)}"/>')
    for i in range(1, 4):  # mullions of the window
        c.add(f'<rect x="{f(w * i / 4 - s * .003)}" y="0" width="{f(s * .006)}" height="{h}" fill="{c.c4}" opacity=".35"/>')


def charts(c):
    """Finance: one calm line on ledger paper, no bars or coins."""
    r, w, h = c.rng, c.w, c.h
    s = min(w, h)
    c.bg(c.c4)
    step = s / 14
    grid = ''.join(f'M{f(x)},0V{h}' for x in [i * step for i in range(int(w / step) + 1)])
    grid += ''.join(f'M0,{f(y)}H{w}' for y in [i * step for i in range(int(h / step) + 1)])
    c.add(f'<path d="{grid}" stroke="{mix(c.c3, c.c5, .12)}" stroke-width="1"/>')
    n = 40
    y, pts = h * r.uniform(.65, .75), []
    for i in range(n + 1):
        y -= h * r.uniform(-.02, .035)
        y = min(max(y, h * .2), h * .85)
        pts.append((w * i / n, y))
    line = 'M' + 'L'.join(f'{f(x)},{f(yy)}' for x, yy in pts)
    c.add(f'<path d="{line}L{w},{h}L0,{h}Z" fill="{c.lin([(0, c.c1, .22), (1, c.c1, 0)])}"/>')
    c.add(f'<path d="{line}" fill="none" stroke="{c.c1}" stroke-width="{f(s * .008)}" stroke-linejoin="round"/>')
    x, yy = pts[-6]
    c.add(f'<circle cx="{f(x)}" cy="{f(yy)}" r="{f(s * .018)}" fill="{c.c4}" stroke="{c.c2}" stroke-width="{f(s * .008)}"/>')


def bauhaus(c):
    """Agency: bold grid of quarter circles and blocks."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c4)
    cols = [c.c1, c.c2, c.c5, c.c3, c.c1]
    n = r.randint(3, 5)
    cs = w / n
    rows = math.ceil(h / cs)
    for i in range(n):
        for j in range(rows):
            x, y = i * cs, j * cs
            col = r.choice(cols)
            k = r.randint(0, 4)
            if k == 0:
                c.add(f'<rect x="{f(x)}" y="{f(y)}" width="{f(cs)}" height="{f(cs)}" fill="{col}"/>')
            elif k == 1:
                c.add(f'<circle cx="{f(x + cs / 2)}" cy="{f(y + cs / 2)}" r="{f(cs / 2)}" fill="{col}"/>')
            elif k == 2:
                cx, cy = x + cs * r.choice([0, 1]), y + cs * r.choice([0, 1])
                c.add(f'<clipPath id="q{i}_{j}"><rect x="{f(x)}" y="{f(y)}" width="{f(cs)}" height="{f(cs)}"/></clipPath><circle clip-path="url(#q{i}_{j})" cx="{f(cx)}" cy="{f(cy)}" r="{f(cs)}" fill="{col}"/>')
            elif k == 3:
                c.add(f'<path d="M{f(x)},{f(y + cs)} L{f(x + cs)},{f(y + cs)} L{f(x + cs)},{f(y)}Z" fill="{col}"/>')


def brew(c):
    """Coffee: a cup from above, beans and steam."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    s = min(w, h)
    for _ in range(r.randint(8, 14)):
        x, y, z, a = w * r.random(), h * r.random(), s * r.uniform(.03, .05), r.uniform(0, 180)
        c.add(f'<g transform="rotate({f(a)} {f(x)} {f(y)})"><ellipse cx="{f(x)}" cy="{f(y)}" rx="{f(z)}" ry="{f(z * .7)}" fill="{c.c1}"/>'
              f'<path d="M{f(x - z)},{f(y)} q{f(z)},{f(-z * .4)} {f(z * 2)},0" stroke="{mix(c.c1, c.c5, .5)}" stroke-width="2" fill="none"/></g>')
    cx, cy, rr = w * r.uniform(.35, .65), h * r.uniform(.4, .6), s * .26
    c.add(f'<circle cx="{f(cx + rr * .05)}" cy="{f(cy + rr * .08)}" r="{f(rr * 1.25)}" fill="{c.c5}" opacity=".1"/>')
    c.add(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(rr * 1.25)}" fill="{c.c4}"/>')
    c.add(f'<rect x="{f(cx + rr * .95)}" y="{f(cy - rr * .15)}" width="{f(rr * .5)}" height="{f(rr * .3)}" rx="{f(rr * .15)}" fill="{c.c4}"/>')
    c.add(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(rr * .85)}" fill="{mix(c.c1, c.c5, .3)}"/>')
    c.add(f'<path d="M{f(cx - rr * .3)},{f(cy)} q{f(rr * .3)},{f(-rr * .5)} {f(rr * .6)},0 q{f(-rr * .3)},{f(rr * .5)} {f(-rr * .6)},0Z" fill="{c.c2}" opacity=".8"/>')


def petals(c):
    """Wedding: a rosette of petals and fine rings."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    s = min(w, h)
    for _ in range(r.randint(1, 3)):
        cx, cy, R = w * r.uniform(.2, .8), h * r.uniform(.25, .75), s * r.uniform(.2, .32)
        n = r.choice([6, 8, 10])
        for i in range(n):
            a = 360 * i / n
            c.add(f'<ellipse cx="{f(cx)}" cy="{f(cy - R * .5)}" rx="{f(R * .22)}" ry="{f(R * .5)}" fill="{r.choice([c.c1, c.c2, mix(c.c1, c.c4, .5)])}" opacity=".75" transform="rotate({f(a)} {f(cx)} {f(cy)})"/>')
        c.add(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(R * .15)}" fill="{c.c4}"/>')
    for i in range(2):
        c.add(f'<circle cx="{f(w * r.random())}" cy="{f(h * r.random())}" r="{f(s * r.uniform(.15, .3))}" fill="none" stroke="{c.c2}" stroke-width="1.5"/>')


def ink(c):
    """Editorial: a large serif glyph on paper with a column of text."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    glyph = r.choice('&§¶AQgR')
    s = min(w, h)
    c.add(f'<text x="{f(w * r.uniform(.25, .55))}" y="{f(h * .82)}" font-family="Georgia, \'Times New Roman\', serif" font-size="{f(s * .95)}" fill="{c.c5}" opacity=".9">{glyph}</text>')
    x0 = w * .68
    for i in range(int(h / 22)):
        y = h * .1 + i * 22
        if y > h * .9:
            break
        c.add(f'<rect x="{f(x0)}" y="{f(y)}" width="{f(w * r.uniform(.15, .26))}" height="6" fill="{c.c5}" opacity=".18"/>')
    c.add(f'<rect x="{f(w * .06)}" y="{f(h * .08)}" width="{f(w * .04)}" height="{f(h * .84)}" fill="{c.c2}" opacity=".6"/>')


def minimal(c):
    """Minimal: one circle, one line, lots of air."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c3)
    s = min(w, h)
    c.add(f'<circle cx="{f(w * r.uniform(.3, .7))}" cy="{f(h * r.uniform(.35, .6))}" r="{f(s * r.uniform(.12, .22))}" fill="{c.c1}"/>')
    y = h * r.uniform(.7, .85)
    c.add(f'<path d="M{f(w * .1)},{f(y)} H{f(w * .9)}" stroke="{c.c5}" stroke-width="2"/>')


def mesh(c):
    """Landing page: a vivid gradient mesh with glass cards."""
    r, w, h = c.rng, c.w, c.h
    c.bg(c.c4)
    for col in [c.c1, c.c2, c.c1, mix(c.c1, c.c2, .5)]:
        c.add(f'<rect width="{w}" height="{h}" fill="{c.rad([(0, col, .85), (1, col, 0)], r.uniform(0, 1), r.uniform(0, 1), r.uniform(.4, .7))}"/>')
    s = min(w, h)
    for _ in range(r.randint(2, 3)):
        x, y, cw, ch = w * r.uniform(.05, .55), h * r.uniform(.1, .5), w * r.uniform(.25, .4), h * r.uniform(.2, .35)
        c.add(f'<rect x="{f(x)}" y="{f(y)}" width="{f(cw)}" height="{f(ch)}" rx="{f(s * .03)}" fill="#ffffff" opacity=".35" stroke="#ffffff" stroke-opacity=".7"/>')
        c.add(f'<rect x="{f(x + cw * .1)}" y="{f(y + ch * .2)}" width="{f(cw * .5)}" height="{f(ch * .1)}" rx="4" fill="#ffffff" opacity=".9"/>')
        c.add(f'<rect x="{f(x + cw * .1)}" y="{f(y + ch * .45)}" width="{f(cw * .7)}" height="{f(ch * .07)}" rx="4" fill="#ffffff" opacity=".6"/>')


MOTIFS = {fn.__name__: fn for fn in (
    arches, pebbles, blueprint, mountains, sweets, beams, embers, cutouts, harvest, aperture, sea,
    interface, speed, roots, toys, contour, grain, glass, terminal, care, charts, bauhaus, brew,
    petals, ink, minimal, mesh)}


def draw(motif, colors, w, h, seed):
    c = Canvas(w, h, colors, random.Random(seed))
    MOTIFS[motif](c)
    return c.svg()


RASTERIZE_JS = r"""
const {chromium} = require('playwright');
const fs = require('fs');
(async () => {
  const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch();
  const page = await browser.newPage();
  for (const [svg, png, w, h] of jobs) {
    await page.setViewportSize({width: w, height: h});
    await page.setContent(`<html><body style="margin:0">${fs.readFileSync(svg, 'utf8')}</body></html>`);
    await page.screenshot({path: png, clip: {x: 0, y: 0, width: w, height: h}});
  }
  await browser.close();
})();
"""


LIB_3D = Path(__file__).resolve().parents[2] / 'addons/webdoo_3d/static/lib/webdoo_3d.min.js'
# background of the pictures of each scene: o-color index
SCENE_BG = {'glass': 5, 'terrain': 5, 'particles': 5, 'blob': 3, 'silk': 3, 'contours': 3, 'orbits': 3}


def scene_job(scene, colors, w, h, seed):
    """A still of a webdoo_3d scene in the colors of the theme (a job for render())."""
    rng = random.Random(seed)
    bg = colors[SCENE_BG.get(scene, 3) - 1]
    if scene == 'contours' and rng.random() < .5:
        bg = colors[4]
    dark = lum(bg) < .5
    return {'scene': scene, 'centered': True, 'time': rng.uniform(5, 300), 'pointer': [rng.uniform(-.6, .6), rng.uniform(-.4, .4)],
            'colors': {'bg': bg, 'dark': dark, 'a': colors[0], 'b': colors[1], 'c': colors[2] if dark else colors[4]}}


def photo_jobs(source, images, base, slug, prefer=()):
    """Jobs [({'photo': path}, out, w, h)]: each picture key gets the photograph of
    ``source`` (an Odoo design theme) whose shape fits it best, none used twice;
    ``prefer`` (file names without extension) come first, in that order, so the
    first blocks of the homepage get the photographs that show the trade best."""
    prefer = list(prefer)
    import hashlib
    from PIL import Image
    folder = Path(source) / 'static/src/img/configurator'
    pool = []
    for p in sorted(folder.glob('*.webp')):
        if p.name.startswith(('set_avatars', 'set_doers')):
            continue
        w, h = Image.open(p).size
        pool.append((p, w / h))
    jobs, used = [], set()
    for key, (w, h) in images.items():
        def score(item):
            p, ratio = item
            jitter = int(hashlib.md5(f'{slug}:{key}:{p.name}'.encode()).hexdigest()[:4], 16) / 65535 * .15
            rank = prefer.index(p.stem) if p.stem in prefer else None
            bonus = -1.2 + rank * .02 if rank is not None else 0
            return abs(math.log(ratio / (w / h))) + jitter + bonus + (5 if p in used else 0)
        p = min(pool, key=score)[0]
        used.add(p)
        jobs.append(({'photo': str(p)}, str(Path(base) / f'{key}.webp'), w, h))
    return jobs


RENDER_3D_JS = r"""
const {chromium} = require('playwright');
const fs = require('fs');
(async () => {
  const [jobsFile, lib] = process.argv.slice(2);
  const jobs = JSON.parse(fs.readFileSync(jobsFile, 'utf8'));
  const browser = await chromium.launch({args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist']});
  const page = await browser.newPage();
  await page.route('http://art.local/**', (r) => r.request().url().endsWith('/lib.js')
    ? r.fulfill({body: fs.readFileSync(lib), contentType: 'text/javascript'})
    : r.fulfill({body: '<html><body style="margin:0"><div id="b" style="width:100vw;height:100vh"></div></body></html>', contentType: 'text/html'}));
  await page.goto('http://art.local/');
  for (const [opts, png, w, h] of jobs) {
    await page.setViewportSize({width: w, height: h});
    await page.evaluate(async (opts) => {
      const b = document.getElementById('b');
      b.style.background = opts.colors.bg;
      window.__stop?.();
      const lib = await import('/lib.js');
      window.__stop = lib.mount(b, {...opts, still: true});
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    }, opts);
    await page.screenshot({path: png, clip: {x: 0, y: 0, width: w, height: h}});
  }
  await browser.close();
})();
"""


def render(jobs, quality=80):
    """Rasterize ``jobs`` [(svg_text or scene_job(), out_webp_path, w, h)] to WebP files."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        import json
        spec, spec3d = [], []
        for i, (svg, out, w, h) in enumerate(jobs):
            if isinstance(svg, dict) and 'photo' in svg:
                # a photograph: cover-crop to the key's shape, written directly
                from PIL import ImageOps
                im = ImageOps.fit(Image.open(svg['photo']).convert('RGB'), (w, h), Image.LANCZOS)
                Path(out).parent.mkdir(parents=True, exist_ok=True)
                im.save(out, 'WEBP', quality=78, method=6)
                continue
            if isinstance(svg, dict):
                spec3d.append([svg, str(tmp / f'{i}.png'), w, h])
                continue
            (tmp / f'{i}.svg').write_text(svg, encoding='utf-8')
            spec.append([str(tmp / f'{i}.svg'), str(tmp / f'{i}.png'), w, h])
        for name, script, todo, extra in (('r', RASTERIZE_JS, spec, []), ('r3d', RENDER_3D_JS, spec3d, [str(LIB_3D)])):
            if todo:
                (tmp / f'{name}.json').write_text(json.dumps(todo))
                (tmp / f'{name}.js').write_text(script)
                subprocess.run(['node', str(tmp / f'{name}.js'), str(tmp / f'{name}.json'), *extra], check=True)
        for i, (_svg, out, _w, _h) in enumerate(jobs):
            if isinstance(_svg, dict) and 'photo' in _svg:
                continue
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Image.open(tmp / f'{i}.png').convert('RGB').save(out, 'WEBP', quality=quality, method=6)
