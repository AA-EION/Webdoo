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

Every feature of Webdoo has a tool; a tool only appears when its module is
installed. `tests/test_coverage.py` fails when a `webdoo_*` module has no MCP
tools, so new modules cannot be added without them.

| Area | Tools |
| --- | --- |
| Records of any model | `server_info`, `list_models`, `describe_model`, `search_read`, `read_records`, `create_record`, `update_records`, `delete_records`, `call_method` |
| Pages | `website_list_pages`, `website_get_page`, `website_create_page`, `website_set_page_properties` (URL, publication, SEO), `website_set_page_content` (QWeb, `code`), `website_delete_page` |
| Blocks | `website_list_block_types` (catalog), `website_list_blocks`, `website_get_block`, `website_insert_block`, `website_move_block`, `website_duplicate_block`, `website_remove_block`, `website_replace_block`, `website_set_text`, `website_set_image`, `website_set_link`, `website_set_block_options` (classes, data attributes, style), `website_set_animation` |
| Effects | `website_set_3d_background` (webdoo_3d), `website_set_motion_background`, `website_set_image_effect` and the Blur, Wipe, Decode and Typewriter animations (webdoo_motion) |
| Design | `website_list_themes`, `website_apply_theme`, `website_get_design`, `website_set_design` (palette, fonts, sizes, buttons, header and footer templates), `website_reset_design`, `website_set_header_footer_options`, `website_set_logo` (logo, favicon, social image) |
| Site | `website_get_settings`, `website_set_settings` (domain, cookie bar, third-party embeds, analytics, CDN, search...), `website_list_menus`, `website_save_menu`, `website_upload_image`, `website_list_media`, `website_set_media_details`, `website_delete_media`, `website_list_languages`, `website_add_language`, `website_remove_language`, `website_get_translations`, `website_set_translations`, `website_list_redirects`, `website_save_redirect`, `website_delete_redirect`, `website_get_robots`, `website_set_robots` (robots.txt, llms.txt), `website_get_custom_code`, `website_set_custom_code` |
| Page history | `website_list_page_versions`, `website_restore_page_version`, `website_create_page_draft`, `website_publish_page_drafts` |
| Content | `website_list_collections`, `website_save_collection`, `website_save_collection_item`, `website_list_form_submissions`, `website_mark_form_submissions_read` |
| Blog, shop, payments, events | `blog_list_posts`, `blog_save_post`, `shop_list_products`, `shop_save_product`, `shop_list_orders`, `payments_list_providers`, `payments_set_provider`, `events_list`, `events_save`, `events_list_registrations` |
| Insight | `website_health_check`, `website_visit_stats`, `usage_report`, `usage_set_limit` |
| Settings | `settings_get` and `settings_set` (the whole Settings screen of every installed module), `company_get`, `company_set`, `mail_get_servers`, `mail_save_server` |
| Users and MCP access | `users_list`, `users_save` (roles admin, designer, editor, portal), `users_set_active`, `mcp_list_tools`, `mcp_list_policies`, `mcp_save_policy`, `mcp_delete_policy`, `mcp_list_clients`, `mcp_revoke_client`, `mcp_list_calls` |
| AI engine | `ai_get_engine`, `ai_set_engine`, `ai_list_models`, `ai_sign_out`, `ai_list_tasks`, `ai_complete_task`, `ai_cancel_task` |
| Modules and updates | `modules_list`, `modules_check_updates`, `modules_save_source`, `modules_upload`, `modules_apply`, `modules_discard`, `modules_install`, `modules_uninstall` |
| Deployment | `deploy_status`, `deploy_get_job`, `backup_now`, `backup_restore`, `backup_restore_upload`, `upgrade_plan`, `upgrade_start` |

Block tools address a block by its position on the page (`index`, from 0,
see `website_list_blocks`) and an element inside it with a simple CSS
selector (`h2`, `.btn`, `img`, `div > p`, `[data-snippet=s_banner]`) or an
XPath. They write static HTML only: QWeb (`t-*`), event handlers (`on*`),
`<script>`, `<iframe>` and `javascript:` URLs are refused, so, like the visual
editor, they do not need the `code` permission. Every change goes through the
page history of `webdoo_page_versions`.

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

If the module should also work without `webdoo_mcp` in the addons path,
import the tools file inside `try: ... except ImportError: pass` instead of
adding the dependency (as `webdoo_3d` and `webdoo_motion` do). A tool for an
Odoo module that Webdoo does not own (blog, shop, events) can live in
`webdoo_mcp/tools/apps.py` with `module='website_blog'`: it appears only when
that module is installed. A module that adds animation effects registers
them with `webdoo_mcp.tools.blocks.register_animation_effect`.
