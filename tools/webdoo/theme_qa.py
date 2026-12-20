# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Visual check of the Webdoo themes on real websites.

    python3 tools/webdoo/theme_qa.py [theme_x ...] [--reuse] [--keep]

Builds a database (``theme-qa``) with one website per theme and palette, made by
the configurator like a user would, then runs ``theme_qa.js`` on them: text over
pictures or 3D scenes, and WCAG AA contrast, at desktop and phone widths.
``--reuse`` keeps the websites of the previous run (only the assets and the
views change when a theme is edited, so ``-u`` the themes first); ``--keep``
leaves the server running afterwards (http://<theme>-<n>.localhost:8895/).
Needs the same setup as theme_previews.py (Postgres, the Python requirements).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import theme_previews as tp  # noqa: E402

DATABASE = 'theme-qa'
PORT = 8895
SITES = Path(tempfile.gettempdir()) / 'theme-qa-sites.json'


def palettes(theme_dir):
    """[(name, dark)] of a theme, from its primary_variables.scss."""
    import re
    text = (theme_dir / 'static/src/scss/primary_variables.scss').read_text()
    dark = set(re.findall(r"\$o-dark-color-palette-names, '([^']+)'", text))
    return [(name, name in dark) for name in re.findall(r"'([a-z0-9_]+-\d+)': \(", text)]


def build_sites(session, context, themes):
    sites = []
    for theme_dir in themes:
        for name, dark in palettes(theme_dir):
            host = f"{name}.localhost:{PORT}"
            print(f"website {host}", flush=True)
            website_id = tp.create_website(session, name, f"http://{host}")
            tp.CONFIGURATOR_VALUES = {**BASE_VALUES, 'selected_palette': name, 'is_dark_palette': dark}
            tp.generate_website(session, context, theme_dir.name, website_id)
            tp.create_menu_items(session, context, website_id)
            sites.append({'theme': theme_dir.name, 'palette': name, 'url': f"http://{host}/"})
    return sites


BASE_VALUES = dict(tp.CONFIGURATOR_VALUES)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    reuse, keep = '--reuse' in sys.argv, '--keep' in sys.argv
    themes = [tp.THEMES_DIR / a for a in args] if args else [
        d for d in tp.get_theme_dirs() if 'Issen Software Group' in (d / '__manifest__.py').read_text()]
    tp.DATABASE, tp.HTTP_PORT, tp.BASE_URL = DATABASE, PORT, f"http://localhost:{PORT}"
    if not reuse:
        tp.prepare_base_database()
        tp.copy_database(DATABASE)
    server = tp.start_odoo()
    session = tp.requests.Session()
    try:
        tp.wait_for_odoo(server)
        if not reuse:
            info = tp.login(session)
            SITES.write_text(json.dumps(build_sites(session, info.get('user_context', {}), themes), indent=1))
        env = {**os.environ, 'QA_SITES': str(SITES)}
        code = subprocess.call(['node', str(HERE / 'theme_qa.js'), *[d.name for d in themes]], env=env)
        if keep:
            print(f"server left running, pid {server.pid}")
            return code
    finally:
        session.close()
        if not keep:
            tp.stop_odoo(server)
    return code


if __name__ == '__main__':
    sys.exit(main())
