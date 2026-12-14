# Webdoo MCP server

`webdoo_mcp` (installed with `website`) exposes Webdoo to AI agents through
the [Model Context Protocol](https://modelcontextprotocol.io).

## Connecting

- Endpoint: `https://<your site>/mcp` (streamable HTTP, JSON-RPC 2.0, stateless).
- Clients that support MCP authorization discover everything from
  `/.well-known/oauth-protected-resource` and
  `/.well-known/oauth-authorization-server`: they register themselves
  (dynamic client registration), send the user to a consent page and get
  tokens with PKCE (S256 only).
- Scripts can use a Webdoo API key created with the `mcp` scope:
  `Authorization: Bearer <key>`.

Security properties:

- Public clients only; redirect URIs must be https, loopback http or a native
  app scheme; no fragments. Codes live two minutes and work once.
- Access tokens last one hour; refresh tokens 30 days and rotate on every use.
  Presenting a used refresh token revokes the whole token family.
- Only SHA-256 hashes of codes and tokens are stored.
- Requests with a foreign `Origin` header are refused (DNS rebinding).
- Dynamic registration can be turned off with the system parameter
  `webdoo_mcp.allow_dynamic_registration` (then admins create clients in
  Settings > Webdoo > MCP > Clients). At most 30 registrations per hour.
- Every tool call is logged (Settings > Webdoo > MCP > Call log, 90 days).

## Permissions

Tools always run as the signed-in user, so Webdoo's access rights and record
rules apply. On top of that, **policies** (Settings > Webdoo > MCP > Policies)
choose, per group or per user:

- which tools are available (all tools, a list, or read-only tools only);
- which sensitive capabilities are allowed:
  - `code`: QWeb views, custom site code, server actions, modules;
  - `secrets`: tokens, passwords, system parameters, provider credentials;
  - `irreversible`: deleting records, uninstalling modules;
  - `files`: uploading or downloading files;
  - `users`: users, groups and access rights.

A user gets the union of the active policies that name them or their groups.
Defaults: administrators get everything; internal users get read-only tools;
the portal (external users) policy exists but is off.

## Tools

- Generic ORM tools that cover every model of every installed module:
  `server_info`, `list_models`, `describe_model`, `search_read`,
  `read_records`, `create_record`, `update_records`, `delete_records`,
  `call_method` (public methods only, like the web client).
- Website builder: pages, page content, properties and SEO, menus, images,
  settings and custom code.
- Modules: list, check for updates, upload a zip, apply, install, uninstall.

## Declaring tools in a module

```python
from odoo.addons.webdoo_mcp.tools import mcp_tool

@mcp_tool('blog_publish_post',
          description="Publish a blog post.",
          schema={'type': 'object', 'required': ['post_id'],
                  'properties': {'post_id': {'type': 'integer'}}},
          gates=())            # e.g. ('code',) or ('irreversible',)
def blog_publish_post(env, post_id):
    post = env['blog.post'].browse(post_id)
    post.website_published = True
    return {'id': post.id, 'url': post.website_url}
```

Add `webdoo_mcp` to the module's `depends` and import the file from the
module's `__init__.py`. The tool shows up as soon as the module is installed
and is listed in Settings > Webdoo > MCP > Tools, where policies can grant it.
Use `readonly=True` for tools that only read, and `dynamic_gates=` when the
capabilities needed depend on the arguments.
