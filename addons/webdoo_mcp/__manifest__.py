# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Webdoo MCP',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Website/Website',
    'summary': 'Model Context Protocol server with OAuth 2.1 and per-group tool permissions',
    'description': """
Exposes Webdoo to AI agents through the Model Context Protocol (MCP).

* Endpoint ``/mcp`` (streamable HTTP, JSON-RPC 2.0).
* OAuth 2.1 with dynamic client registration and PKCE, rotating refresh
  tokens, hashed tokens; Webdoo API keys with the ``mcp`` scope also work.
* Generic ORM tools that run as the signed-in user, under their access rights,
  so every model of every installed module is covered.
* Website builder tools, and tools declared by modules (``@mcp_tool``).
* Policies per group or user choose which tools internal and portal users may
  use, and which sensitive capabilities (code, secrets, irreversible actions,
  files, users) they may touch.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'webdoo_modules'],
    'data': [
        'security/ir.access.csv',
        'data/webdoo_mcp_data.xml',
        'views/webdoo_mcp_views.xml',
        'views/webdoo_mcp_templates.xml',
    ],
    'post_init_hook': '_post_init_hook',
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
