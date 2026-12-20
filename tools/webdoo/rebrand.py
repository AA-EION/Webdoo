#!/usr/bin/env python3
"""Rebrand de Webdoo: cambia "Odoo" por "Webdoo" en los textos visibles.

Uso:
    python3 tools/webdoo/rebrand.py          # desde la raíz del repo

Se corre después de cada sincronización con Odoo (sync_upstream.sh). Es
idempotente: lo que ya dice Webdoo no cambia.

Qué toca, en los módulos que hay en disco (addons/* y odoo/addons/*):
- XML y JS: toda línea con la palabra "Odoo", salvo comentarios.
- Python: solo cadenas visibles (_(), _lt(), help=, títulos) y las
  descripciones de los __manifest__.py.
- .po y .pot: las entradas cuyo msgid cambia, en msgid y msgstr, para que
  ningún idioma pierda su traducción.

Qué conserva a propósito (ver EXCL): 'author': 'Odoo S.A.', los avisos de
copyright, los nombres de licencias, los identificadores técnicos (paquete
odoo, rutas /odoo, cabeceras X-Odoo) y las menciones a productos y servicios
reales de Odoo S.A. (Enterprise, Studio, Odoo.sh, IAP, versiones de Odoo) y
los textos que ya dicen Webdoo y nombran a Odoo para compararlos.
"""
import re, sys, os
ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
MODS = sorted(
    os.path.join(base, m)
    for base in ('addons', 'odoo/addons')
    for m in os.listdir(os.path.join(ROOT, base))
    if os.path.isfile(os.path.join(ROOT, base, m, '__manifest__.py'))
    # Webdoo's own modules already say Webdoo and may name Odoo on purpose
    # ("Odoo design themes"): only modules that come from Odoo are rebranded.
    and 'Issen Software Group' not in open(os.path.join(ROOT, base, m, '__manifest__.py'), encoding='utf-8').read()
)
EXCL = re.compile(r"Odoo S\.A|Odoo Studio|Odoo Enterprise|Odoo\.sh|Odoo Mobile|Odoo SaaS|Odoo Social|Odoo \d|Odoo v\d|Odoo Account|Odoo Community|Odoo-Link|Odoo Unicode|Odoo Proprietary|Odoo Menu|odoo_menu|Odoo support\b|Odoo platform|publisher warranty|X-Odoo|facebook\.com/Odoo|twitter\.com/Odoo|@Odoo|XML loader|importing modules in Odoo|Odoo Web Client|Odoo public|In-App Purchase|Odoo Users|Odoo Version|instance of Odoo|Odoo Information|Odoo Apps|run Odoo|trust Odoo|Odoo apps|Odoo Anniversary|since Odoo|in Odoo 1|Odoo framework|Odoo's publisher")
WORD = re.compile(r"\bOdoo\b")
PY_TRIG = re.compile(r"_\(|_lt\(|help=|return \"Odoo\"|\"Odoo Server Error\"|rp_name=|In Odoo|'Odoo'|\"Odoo\"")
def ok(text):
    # A text that already says Webdoo and still names Odoo is comparing the two
    # (e.g. "Odoo backups are not accepted"): leave it as written.
    return WORD.search(text) and not EXCL.search(text) and 'Webdoo' not in text
changed = []
for m in MODS:
    for dp, dn, fn in os.walk(os.path.join(ROOT, m)):
        if '/tests' in dp or '/lib' in dp or '/i18n' in dp or '/tooling' in dp or '/scripts' in dp:
            continue
        for f in fn:
            p = os.path.join(dp, f); ext = f.rsplit('.', 1)[-1]
            if ext not in ('xml', 'js', 'py'): continue
            lines = open(p, encoding='utf-8').read().split('\n'); mod = False
            for i, l in enumerate(lines):
                s = l.strip()
                if not ok(l) or s.startswith(('#', '//', '*', '<!--')): continue
                if ext == 'py' and s.startswith(('import ', 'from ')): continue
                if 'Part of Odoo' in l or "'author'" in l or '"author"' in l or '<field name="author">' in l: continue
                if ext == 'py' and f != '__manifest__.py' and not PY_TRIG.search(l): continue
                if ext == 'js' and ('_logger' in l or 'console.' in l): continue
                lines[i] = WORD.sub('Webdoo', l); mod = True
                changed.append(f"{p}:{i+1}")
            if mod: open(p, 'w', encoding='utf-8').write('\n'.join(lines))
print('líneas cambiadas:', len(changed))
# .po/.pot: rewrite entries whose msgid qualifies
pon = 0
for m in MODS:
    d = os.path.join(ROOT, m, 'i18n')
    if not os.path.isdir(d): continue
    for f in os.listdir(d):
        if not f.endswith(('.po', '.pot')): continue
        p = os.path.join(d, f); txt = open(p, encoding='utf-8').read()
        blocks = txt.split('\n\n'); out = []; mod = False
        for b in blocks:
            ls = b.split('\n'); msgid = []; cur = None
            for l in ls:
                if l.startswith('msgid '): cur = 'id'; msgid.append(l[6:])
                elif l.startswith('msgstr') or l.startswith('msgid_plural') or l.startswith('msgctxt'): cur = 'other' if not l.startswith('msgid_plural') else 'id'
                elif l.startswith('"') and cur == 'id': msgid.append(l)
            mid = ''.join(x.strip().strip('"') for x in msgid)
            if ok(mid):
                ls = [WORD.sub('Webdoo', l) if (l.startswith(('msgid', 'msgstr', '"'))) and 'S.A' not in l else l for l in ls]
                mod = True; pon += 1
            out.append('\n'.join(ls))
        if mod: open(p, 'w', encoding='utf-8').write('\n\n'.join(out))
print('entradas .po/.pot cambiadas:', pon)
# Purple brand colors of Odoo -> black, in sources and in translations (msgid and
# msgstr alike, so that every language keeps matching the source and translated
# e-mails are not purple). Skips bundled libraries (static/lib) and tests, whose
# expected values follow the code they test.
PURPLE = re.compile(r"#(?:714B67|71639e|875A7B)\b", re.I)
colors = 0
for m in MODS:
    for dp, dn, fn in os.walk(os.path.join(ROOT, m)):
        if '/static/lib' in dp or '/tests' in dp:
            continue
        for f in fn:
            if f.rsplit('.', 1)[-1] not in ('xml', 'py', 'js', 'scss', 'css', 'po', 'pot'):
                continue
            p = os.path.join(dp, f)
            txt = open(p, encoding='utf-8').read()
            new, n = PURPLE.subn('#000000', txt)
            if n:
                open(p, 'w', encoding='utf-8').write(new)
                colors += n
print('colores morados cambiados a negro:', colors)

# Links that Webdoo changed in its sources (the "Powered by" and "uses Webdoo"
# links of e-mails and pages, example URLs). Translations taken from Odoo by
# sync_upstream.sh still carry the old link, so their msgid no longer matches
# the .pot of the module and the translation is lost. An entry is changed only
# when the change makes its msgid equal to one of the .pot: nothing else moves.
WEBDOO_URL = 'https://issensoftware.com'
LINKS = [
    ('https://www.odoo.com?utm_source=db&amp;utm_medium=email', WEBDOO_URL),
    ('https://www.odoo.com?utm_source=db&amp;utm_medium=auth', WEBDOO_URL),
    ('http://www.odoo.com?utm_source=db&amp;utm_medium=portal', WEBDOO_URL),
    ('https://www.odoo.com?utm_source=db&amp;utm_medium=website', WEBDOO_URL),
    ('https://odoo.com', WEBDOO_URL),
    ('https://www.odoo.com', WEBDOO_URL),
    ('https://www.odoo.com', 'https://www.example.com'),
    ('https://www.odoo.com', 'https://example.com'),
]


def _entries(txt):
    """[(block, msgid)] of a .po/.pot text split on blank lines."""
    res = []
    for b in txt.split('\n\n'):
        msgid, cur = [], None
        for l in b.split('\n'):
            if l.startswith('msgid '):
                cur = 'id'; msgid.append(l[6:])
            elif l.startswith(('msgstr', 'msgid_plural', 'msgctxt')):
                cur = None
            elif l.startswith('"') and cur == 'id':
                msgid.append(l)
        res.append((b, ''.join(x.strip()[1:-1] for x in msgid)))
    return res


links = 0
for m in MODS:
    d = os.path.join(ROOT, m, 'i18n')
    if not os.path.isdir(d):
        continue
    pots = [f for f in os.listdir(d) if f.endswith('.pot')]
    if not pots:
        continue
    known = {mid for _b, mid in _entries(open(os.path.join(d, pots[0]), encoding='utf-8').read())}
    for f in os.listdir(d):
        if not f.endswith('.po'):
            continue
        p = os.path.join(d, f)
        txt = open(p, encoding='utf-8').read()
        out, mod = [], False
        for b, mid in _entries(txt):
            if mid and mid not in known and not b.lstrip().startswith('#~'):
                for old, new in LINKS:
                    if old in mid and mid.replace(old, new) in known:
                        b = '\n'.join(l.replace(old, new) if l.startswith(('msgid', 'msgstr', '"')) else l
                                      for l in b.split('\n'))
                        mid = mid.replace(old, new)
                        mod = True; links += 1
                        if mid in known:
                            break
            out.append(b)
        if mod:
            open(p, 'w', encoding='utf-8').write('\n\n'.join(out))
print('traducciones con enlaces de Webdoo:', links)
