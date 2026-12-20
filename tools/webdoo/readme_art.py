#!/usr/bin/env python3
"""Draw the README illustrations of Webdoo (banner and diagrams).

Writes light and dark versions of each SVG to .github/assets/. The drawings
only use system fonts and no external references, so GitHub shows them as
they are. Run it again after changing a text or the logo:

    python3 tools/webdoo/readme_art.py
"""

import pathlib
import re
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / ".github" / "assets"
LOGO = ROOT / "addons" / "web" / "static" / "img" / "webdoo_logo.svg"

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "light": {"bg": "#FFFFFF", "fg": "#0A0A0A", "muted": "#6B6B6B", "line": "#D9D9D9",
              "card": "#F6F6F6", "term": "#0A0A0A", "term_fg": "#F2F2F2", "term_muted": "#8C8C8C",
              "dot": "#E6E6E6"},
    "dark": {"bg": "#0D1117", "fg": "#F2F2F2", "muted": "#9A9A9A", "line": "#30363D",
             "card": "#161B22", "term": "#F2F2F2", "term_fg": "#0A0A0A", "term_muted": "#6B6B6B",
             "dot": "#1C2128"},
}


def logo_parts():
    """Return the wordmark path of the Webdoo logo (the mark is redrawn)."""
    text = LOGO.read_text()
    return re.search(r'<path[^>]*\sd="([^"]+)"', text).group(1)


WORDMARK = logo_parts()


def mark(x, y, size, fill, stroke):
    s = size / 196
    return (f'<g transform="translate({x} {y}) scale({s:.4f})">'
            f'<rect width="196" height="196" rx="40" fill="{fill}"/>'
            f'<polyline points="40,58 70,140 98,82 126,140 156,58" fill="none" stroke="{stroke}" '
            f'stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/></g>')


def svg(width, height, body, t):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
            f'<rect width="{width}" height="{height}" rx="16" fill="{t["bg"]}"/>{body}</svg>\n')


def text(x, y, value, size, fill, weight=400, anchor="start", family=SANS, extra=""):
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" xml:space="preserve"{extra}>{escape(value)}</text>')


def banner(t):
    w, h = 1280, 400
    body = ['<defs><pattern id="d" width="24" height="24" patternUnits="userSpaceOnUse">'
            f'<circle cx="2" cy="2" r="1.6" fill="{t["dot"]}"/></pattern>'
            f'<radialGradient id="f" cx="50%" cy="45%" r="60%"><stop offset="40%" stop-color="{t["bg"]}"/>'
            f'<stop offset="100%" stop-color="{t["bg"]}" stop-opacity="0"/></radialGradient></defs>',
            f'<rect width="{w}" height="{h}" rx="16" fill="url(#d)"/>',
            f'<rect width="{w}" height="{h}" rx="16" fill="url(#f)"/>']
    # Zigzag of the mark, faint, across the banner.
    body.append(f'<polyline points="-20,372 120,322 260,372 400,322 540,372 680,322 820,372 960,322 1100,372 1300,300" '
                f'fill="none" stroke="{t["line"]}" stroke-width="2" stroke-linejoin="round" opacity=".7"/>')
    # Logo: mark + wordmark, centred. The logo is 1157 x 196 units.
    scale = 0.52
    lw = 1157 * scale
    lx = (w - lw) / 2
    body.append(mark(lx, 70, 196 * scale, t["fg"], t["bg"]))
    body.append(f'<g transform="translate({lx} 70) scale({scale})"><path fill="{t["fg"]}" d="{WORDMARK}"/></g>')
    body.append(text(w / 2, 238, "The lightweight, self-hosted website builder", 34, t["fg"], 600, "middle"))
    body.append(text(w / 2, 282, "Odoo's website engine, reduced, modular, AI-ready and easy to keep up to date",
                     21, t["muted"], 400, "middle"))
    return svg(w, h, "".join(body), t)


def terminal(x, y, w, h, lines, t):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{t["term"]}"/>']
    for i, c in enumerate(("#5C5C5C", "#7A7A7A", "#989898")):
        out.append(f'<circle cx="{x + 18 + i * 16}" cy="{y + 16}" r="4.5" fill="{c}"/>')
    for i, line in enumerate(lines):
        muted = line.startswith("#")
        out.append(text(x + 16, y + 46 + i * 22, line, 14, t["term_muted"] if muted else t["term_fg"],
                        family=MONO))
    return "".join(out)


def steps(t, title, items, width=1280):
    """Numbered cards joined by arrows: (heading, caption, terminal lines)."""
    n = len(items)
    gap, pad = 36, 32
    cw = (width - 2 * pad - gap * (n - 1)) / n
    h = 350
    body = [text(pad, 46, title, 22, t["fg"], 700)]
    for i, (head, caption, lines) in enumerate(items):
        x = pad + i * (cw + gap)
        y = 72
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{h - y - 24}" rx="14" fill="{t["card"]}" '
                    f'stroke="{t["line"]}"/>')
        body.append(f'<circle cx="{x + 34}" cy="{y + 36}" r="17" fill="{t["fg"]}"/>')
        body.append(text(x + 34, y + 42, str(i + 1), 17, t["bg"], 700, "middle"))
        body.append(text(x + 62, y + 42, head, 18, t["fg"], 700))
        body.append(text(x + 18, y + 80, caption, 14, t["muted"]))
        body.append(terminal(x + 14, y + 98, cw - 28, 40 + 22 * len(lines), lines, t))
        if i < n - 1:
            ax = x + cw + 6
            ay = y + 36
            body.append(f'<path d="M{ax} {ay} h{gap - 14} m-7 -6 l7 6 l-7 6" fill="none" stroke="{t["fg"]}" '
                        f'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    return svg(width, h, "".join(body), t)


SCRIPT_STEPS = [
    ("Run one command", "Linux, macOS and Windows", [
        "# Linux, macOS", "curl -fsSL …/install.sh | sh", "# Windows (PowerShell)", "irm …/install.ps1 | iex"]),
    ("It checks Docker", "Starts it, or offers to install it", [
        "✓ Docker running", "✓ compose.yaml and .env", "✓ images from ghcr.io", "✓ site installed"]),
    ("Open your site", "Address and master password", [
        "==> Webdoo is ready", "Open: localhost:8069", "Master password: ••••"]),
]

COMPOSE_STEPS = [
    ("Get one file", "Every image comes from ghcr.io", [
        "curl -fsSLO …/releases/", "  latest/download/", "  webdoo-compose.yaml"]),
    ("Deploy", "Docker Compose or a Portainer stack", [
        "docker compose \\", "  -f webdoo-compose.yaml \\", "  up -d", "# or Portainer > Stacks"]),
    ("Open your site", "Secrets are created on first start", [
        "open http://localhost:8069", "# Webdoo: fixed version", "# orchestrator: latest"]),
]

DOCKER_STEPS = [
    ("Download", "The deploy kit of the last release", [
        "curl -fsSL \\", "  …/webdoo-docker.tar.gz \\", "  | tar xz", "cd webdoo-docker"]),
    ("Configure", "Instance name, resources, secrets", [
        "cp .env.example .env", "./secrets.sh", "# edit orchestrator.toml"]),
    ("Launch", "Webdoo, its PostgreSQL, orchestrator", [
        "docker compose up -d", "# web · db · orchestrator", "# socket-proxy"]),
    ("Build", "Pick a theme and an AI engine", [
        "open http://localhost:8069", "# pick a theme", "# connect your AI engine"]),
]

DIRECT_STEPS = [
    ("Clone", "Python 3.12+ and PostgreSQL 16 binaries", [
        "git clone https://github.com/", "  AA-EION/Webdoo.git", "cd Webdoo"]),
    ("Install", "One instance, its own sandboxed services", [
        "sudo deploy/install.sh \\", "  --instance acme \\", "  --port 8069"]),
    ("Check", "systemd units created by the installer", [
        "systemctl status \\", "  webdoo@acme \\", "  webdoo-orchestrator@acme"]),
]

DEV_STEPS = [
    ("Get the code", "A virtualenv with the requirements", [
        "python3 -m venv .venv", ". .venv/bin/activate", "pip install -r requirements.txt"]),
    ("Run", "Against any PostgreSQL you own", [
        "./odoo-bin -d webdoo \\", "  -i website --dev=all"]),
    ("Make a module", "Manifest, MCP tools, upgrade records", [
        "./odoo-bin webdoo new \\", "  my_module -d addons"]),
]


def box(x, y, w, h, title, lines, t, strong=False):
    fill = t["fg"] if strong else t["card"]
    fg = t["bg"] if strong else t["fg"]
    muted = t["bg"] if strong else t["muted"]
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{t["fg"] if strong else t["line"]}"/>',
           text(x + w / 2, y + 32, title, 18, fg, 700, "middle")]
    for i, line in enumerate(lines):
        out.append(text(x + w / 2, y + 58 + i * 20, line, 13.5, muted, 400, "middle",
                        extra=' opacity=".85"' if strong else ""))
    return "".join(out)


def arrow(x1, y1, x2, y2, t, label="", dashed=False, label_dy=-8):
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    out = [f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{t["fg"]}" stroke-width="2"{dash} '
           f'marker-end="url(#a)"/>']
    if label:
        out.append(text((x1 + x2) / 2, (y1 + y2) / 2 + label_dy, label, 13, t["muted"], 400, "middle"))
    return "".join(out)


def architecture(t):
    w, h = 1280, 470
    body = [f'<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{t["fg"]}"/></marker></defs>',
            text(32, 46, "One deploy, one site", 22, t["fg"], 700),
            text(32, 72, "Every instance is isolated: its own database, its own orchestrator, read-only code.",
                 15, t["muted"])]
    # Instance frame.
    body.append(f'<rect x="230" y="100" width="1018" height="340" rx="16" fill="none" stroke="{t["line"]}" '
                f'stroke-width="2" stroke-dasharray="8 6"/>')
    body.append(text(250, 128, "instance  ·  Docker or systemd", 14, t["muted"], 600, family=MONO))
    body.append(box(32, 210, 160, 96, "Visitors", ["browser", "and admins"], t))
    body.append(box(300, 170, 300, 176, "Webdoo", ["website · editor · backend", "themes · modules · MCP",
                                                   "code and modules read-only", "writes only data + outbox"],
                    t, strong=True))
    body.append(box(720, 150, 230, 110, "PostgreSQL", ["own cluster per instance", "never the server's"], t))
    body.append(box(720, 300, 230, 110, "Orchestrator", ["updates · upgrades", "backups · autotune"], t))
    body.append(box(1040, 300, 180, 110, "Socket proxy", ["containers only", "label-scoped"], t))
    body.append(box(1040, 150, 180, 110, "Module sources", ["GitHub · GitLab", "URL · PyPI · zip"], t))
    body.append(arrow(192, 258, 296, 258, t, "HTTPS"))
    body.append(arrow(600, 215, 716, 205, t, "SQL"))
    body.append(arrow(600, 300, 716, 345, t))
    body.append(text(660, 364, "signed requests", 13, t["muted"], 400, "middle"))
    body.append(arrow(950, 355, 1036, 355, t))
    body.append(arrow(1130, 296, 1130, 264, t, dashed=True))
    body.append(arrow(835, 296, 835, 264, t, dashed=True))
    body.append(text(845, 284, "backup", 13, t["muted"]))
    return svg(w, h, "".join(body), t)


def update_flow(t):
    w, h = 1280, 272
    body = [f'<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{t["fg"]}"/></marker></defs>',
            text(32, 46, "Every update is reversible", 22, t["fg"], 700),
            text(32, 72, "Module updates and moves to a new Odoo series follow the same path, from the admin UI.",
                 15, t["muted"])]
    names = [("Plan", ["check sources", "and versions"]), ("Back up", ["database, files", "and modules"]),
             ("Apply", ["new modules or", "OpenUpgrade"]), ("Smoke test", ["the site must", "answer"]),
             ("Live", ["site updated"])]
    bw, gap, y = 196, 58, 104
    for i, (name, lines) in enumerate(names):
        x = 32 + i * (bw + gap)
        body.append(box(x, y, bw, 100, name, lines, t, strong=(i == len(names) - 1)))
        if i < len(names) - 1:
            body.append(arrow(x + bw + 4, y + 50, x + bw + gap - 4, y + 50, t))
    # Rollback loop from smoke test back to backup.
    sx = 32 + 3 * (bw + gap) + bw / 2
    bx = 32 + 1 * (bw + gap) + bw / 2
    body.append(f'<path d="M{sx} {y + 100} v28 H{bx} v-24" fill="none" stroke="{t["fg"]}" stroke-width="2" '
                f'stroke-dasharray="6 5" marker-end="url(#a)"/>')
    body.append(text((sx + bx) / 2, y + 146, "on failure: automatic rollback to the backup", 13.5, t["muted"],
                     400, "middle"))
    return svg(w, h, "".join(body), t)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    drawings = {
        "banner": banner,
        "install-script": lambda t: steps(t, "1 · One command: the installer does the rest", SCRIPT_STEPS),
        "install-compose": lambda t: steps(t, "2 · One compose file: Docker Compose or Portainer", COMPOSE_STEPS),
        "install-docker": lambda t: steps(t, "3 · Deploy kit: Docker with every setting at hand", DOCKER_STEPS),
        "install-direct": lambda t: steps(t, "4 · Native install: systemd services, no Docker", DIRECT_STEPS),
        "develop": lambda t: steps(t, "For developers: run from source", DEV_STEPS),
        "architecture": architecture,
        "updates": update_flow,
    }
    for name, draw in drawings.items():
        for mode, t in THEMES.items():
            (OUT / f"{name}-{mode}.svg").write_text(draw(t))
            print(OUT / f"{name}-{mode}.svg")


if __name__ == "__main__":
    main()
