# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""One MCP server per Webdoo: the one of ``webdoo_mcp``.

Modules declare MCP tools with ``@mcp_tool`` and Webdoo serves them, with its
own authentication, permission policies and call log. A module may never
serve its own MCP server: it would bypass all of that. This file finds what
looks like one in a module's source, statically (nothing is imported or run):

* MCP server libraries in ``external_dependencies`` or in an import
  (``mcp``, ``fastmcp``, ``mcp-server-*``...);
* routes on the paths of the Webdoo MCP server (``/mcp``, its OAuth metadata);
* a controller that answers the MCP JSON-RPC methods (``tools/list``,
  ``tools/call``...).

It is used when a zip is staged (``webdoo_package.inspect_zip``), by
``odoo-bin webdoo check`` and by the tests of ``webdoo_mcp``, which also
drops such routes at runtime.
"""
import re
from pathlib import Path

OWNER = 'webdoo_mcp'

# Distribuciones de PyPI (normalizadas) que son servidores MCP o su SDK.
SERVER_DISTRIBUTIONS = {'mcp', 'fastmcp', 'modelcontextprotocol', 'mcp-server', 'mcpserver', 'fast-mcp',
                        'django-mcp', 'flask-mcp', 'fastapi-mcp', 'mcp-python', 'mcp-sdk'}
SERVER_DISTRIBUTION_RE = re.compile(r'^(mcp[-_.]server|mcp[-_.]sdk|[a-z0-9]+[-_.]mcp[-_.]server)', re.I)
IMPORT_RE = re.compile(
    r'^\s*(?:from|import)\s+(mcp|fastmcp|fast_mcp|modelcontextprotocol|mcp_server\w*|fastapi_mcp|flask_mcp)\b',
    re.M)
# Rutas que solo sirve webdoo_mcp.
RESERVED_PATH_RE = re.compile(
    r'^/(mcp(/.*)?|\.well-known/oauth-(protected-resource|authorization-server)(/.*)?)$')
_ROUTE_CALL_RE = re.compile(r'\broute\s*\(\s*(\[[^\]]*\]|[\'"][^\'"]*[\'"])', re.S)
_STRING_RE = re.compile(r'[\'"]([^\'"]+)[\'"]')
# Un controlador que despacha estos métodos JSON-RPC es un servidor MCP.
MCP_METHOD_RE = re.compile(r'[\'"](tools/list|tools/call|prompts/list|resources/list|notifications/initialized)[\'"]')


def _normalize(requirement):
    name = re.split(r'[<>=!~;\[\s]', requirement.strip(), maxsplit=1)[0]
    return re.sub(r'[-_.]+', '-', name).lower()


def is_reserved_path(path):
    return bool(RESERVED_PATH_RE.match(path.split('<', 1)[0].rstrip('/') or '/'))


def check_requirements(requirements):
    """Problemas en ``external_dependencies['python']``."""
    problems = []
    for requirement in requirements or ():
        name = _normalize(str(requirement))
        if name in SERVER_DISTRIBUTIONS or SERVER_DISTRIBUTION_RE.match(name):
            problems.append(f"external dependency {requirement!r} is an MCP server library; declare tools with "
                            f"@mcp_tool and let Webdoo serve them")
    return problems


def check_source(relative, text):
    """Problemas en un archivo Python del módulo (``relative`` es su ruta para el mensaje)."""
    problems = []
    for match in IMPORT_RE.finditer(text):
        problems.append(f"{relative} imports the MCP library {match[1]!r}; modules cannot serve their own MCP "
                        f"server, declare tools with @mcp_tool")
    for match in _ROUTE_CALL_RE.finditer(text):
        for path in _STRING_RE.findall(match[1]):
            if is_reserved_path(path):
                problems.append(f"{relative} declares the route {path!r}, which only the Webdoo MCP server serves")
    if MCP_METHOD_RE.search(text) and 'jsonrpc' in text and _ROUTE_CALL_RE.search(text):
        problems.append(f"{relative} answers MCP JSON-RPC methods; modules cannot serve their own MCP server, "
                        f"declare tools with @mcp_tool")
    return problems


def check_files(module, files):
    """``files``: iterable de ``(ruta relativa, texto)`` de los ``.py`` del módulo."""
    if module == OWNER:
        return []
    problems = []
    for relative, text in files:
        problems += check_source(relative, text)
    return problems


def check_module_dir(module_dir):
    """Problemas de un módulo en disco: sus ``.py`` y su manifiesto."""
    root = Path(module_dir)
    if root.name == OWNER:
        return []
    from odoo.tools.webdoo_package import parse_manifest  # noqa: PLC0415
    manifest = parse_manifest((root / '__manifest__.py').read_text('utf-8'))
    problems = check_requirements((manifest.get('external_dependencies') or {}).get('python'))
    files = ((str(p.relative_to(root.parent)), p.read_text('utf-8', errors='replace'))
             for p in sorted(root.rglob('*.py')) if 'tests' not in p.relative_to(root).parts)
    return problems + check_files(root.name, files)
