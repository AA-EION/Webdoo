# Webdoo MCP server

`webdoo_mcp` (installed with `website`) exposes Webdoo to AI agents through
the [Model Context Protocol](https://modelcontextprotocol.io).

## Connecting

- Endpoint: `https://<your site>/mcp` (streamable HTTP, JSON-RPC 2.0, stateless).
- Protocol revisions: `2026-07-28` (version in `_meta`, mirrored `Mcp-*`
  headers, `server/discover`) and, for clients that still open with
  `initialize`, `2025-11-25`, `2025-06-18` and `2025-03-26`.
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
  - `users`: users, groups and access rights;
  - `money`: refunding, charging, capturing or voiding payments, and paying out;
  - those that installed modules add (see below).

`money` is off in every policy until an administrator turns it on, also for
administrators. The generic record tools need it for payment transactions,
payments and their refund and capture screens. `code` and `users` are as
strong as all the others together (code that runs, or another account, can do
anything): an assistant that must stay away from payments should have neither.

An assistant cannot give a permission it does not have: saving a policy needs
every sensitive capability that the policy has after the change.

The generic record tools look at the whole call to know what it needs: records
changed through x2many commands or `default_*` context keys, `module_*` and
`group_*` settings, and secret fields named in a domain, an order or a group by
(filtering by a secret tells it as well as reading it). Secrets are never
returned, with or without the permission: tools answer `(set)`.

A user gets the active policies that name them or their groups. Each
policy counts on its own: a call is allowed when one policy gives both the
tool and every sensitive capability it needs, so the capabilities of one
policy never extend the tools of another. `tools/list` shows only the tools
some policy gives with their fixed capabilities.
Defaults: administrators get everything except `money`; internal users get read-only tools;
the portal (external users) policy exists but is off.

## Tools

Every feature of Webdoo has a tool; a tool only appears when its module is
installed. `tests/test_coverage.py` fails when a `webdoo_*` module has no MCP
tools, so new modules cannot be added without them.

| Area | Tools |
| --- | --- |
| Records of any model | `server_info`, `list_models`, `describe_model`, `search_read`, `read_records`, `create_record`, `update_records`, `delete_records`, `call_method` |
| Pages | `website_list_pages`, `website_get_page`, `website_create_page` (with catalog blocks), `website_set_page_properties` (URL, publication, SEO), `website_delete_page` |
| Blocks | `website_list_areas` (shared areas and record HTML fields), `website_list_block_types` (catalog), `website_list_blocks`, `website_get_block`, `website_insert_block` (sections and inner blocks), `website_move_block`, `website_duplicate_block`, `website_remove_block`, `website_set_text`, `website_set_rich_text`, `website_set_image`, `website_set_link`, `website_set_block_options` (classes, data attributes, style), `website_set_animation`, `website_set_embed_code` (`code`), `website_save_custom_block`, `website_rename_custom_block`, `website_delete_custom_block`, `website_list_option_values` |
| Media and forms | `website_search_free_media`, `website_add_free_media` (`files`; free photos and icons of the image dialog, webdoo_media), `website_set_video` (media dialog, Videos tab), `website_set_map` (Map options), `website_list_form_models`, `website_get_form`, `website_set_form` (action, after sending, recipient, marks), `website_add_form_field`, `website_set_form_field`, `website_remove_form_field`, `website_move_form_field` |
| Effects | `website_set_3d_background` (webdoo_3d), `website_set_motion_background`, `website_set_image_effect` and the Blur, Wipe, Decode and Typewriter animations (webdoo_motion) |
| Design | `website_list_themes`, `website_apply_theme`, `website_get_design`, `website_set_design` (palette, fonts, sizes, buttons, header and footer templates), `website_reset_design`, `website_set_header_footer_options`, `website_set_logo` (logo, favicon, social image) |
| Site | `website_get_settings`, `website_set_settings` (domain, cookie bar, third-party embeds, analytics, CDN, search...), `website_list_menus`, `website_save_menu`, `website_upload_image`, `website_list_media`, `website_set_media_details`, `website_delete_media`, `website_list_languages`, `website_add_language`, `website_remove_language`, `website_get_translations`, `website_set_translations`, `website_list_redirects`, `website_save_redirect`, `website_delete_redirect`, `website_get_robots`, `website_set_robots` (robots.txt, llms.txt), `website_get_custom_code`, `website_set_custom_code` |
| Page history | `website_list_page_versions`, `website_restore_page_version`, `website_create_page_draft`, `website_publish_page_drafts` |
| Looking at pages | `website_view_page` (address of a page for the agent's own browser; temporary for drafts and unpublished pages), `website_list_view_links`, `website_cancel_view_links`, and the prompt `webdoo_review_website` (webdoo_preview) |
| Content | `website_list_collections`, `website_save_collection`, `website_save_collection_item`, `website_list_form_submissions`, `website_mark_form_submissions_read` |
| Blog, shop, payments, events | `blog_list_posts`, `blog_save_post`, `shop_list_products`, `shop_save_product`, `shop_list_orders`, `payments_list_providers`, `payments_set_provider`, `events_list`, `events_save`, `events_list_registrations` |
| Wompi | `wompi_test_connection`, `wompi_set_options`, `wompi_list_payments`, `wompi_check_payment`, `wompi_refund_payment`, `wompi_record_refund`, `wompi_settle_refund`, `wompi_capture_payment`, `wompi_list_saved_methods`, `wompi_remove_saved_method`, `wompi_list_banks` (payment_wompi_advanced); `wompi_create_payment_link`, `wompi_list_payment_links`, `wompi_list_link_payments`, `wompi_close_payment_link` (payment_wompi_link); `wompi_list_payouts`, `wompi_list_payout_accounts`, `wompi_update_payout_accounts`, `wompi_check_breb_key`, `wompi_prepare_payout`, `wompi_request_payout_approval`, `wompi_approve_payout`, `wompi_payout_to_draft`, `wompi_check_payout`, `wompi_repeat_failed_payout`, `wompi_list_payout_reports`, `wompi_set_payout_connection`, `wompi_add_test_balance` (wompi_payouts). The ones that move money or create a way to charge need `money` |
| SEO and AI answers | `seo_analyze_page` (the content analysis of Optimize SEO, with answer-engine checks), `seo_get_structured_data`, `seo_get_settings`, `seo_set_settings`, `seo_list_not_found`, `seo_redirect_not_found`, `seo_dismiss_not_found` (`irreversible`), `seo_indexnow_submit` (webdoo_seo); `aeo_get_settings`, `aeo_set_settings`, `aeo_list_ai_crawlers`, `aeo_preview_llms_txt`, `aeo_get_page_markdown` (webdoo_aeo). Meta fields stay in `website_set_page_properties`, redirects in `website_save_redirect` |
| Insight | `website_health_check`, `website_visit_stats`, `usage_report`, `usage_set_limit` |
| Settings | `settings_get` and `settings_set` (the whole Settings screen of every installed module), `company_get`, `company_set`, `mail_get_servers`, `mail_save_server` |
| Users and MCP access | `users_list`, `users_save` (roles admin, designer, editor, portal), `users_set_active`, `mcp_list_tools`, `mcp_list_policies`, `mcp_save_policy`, `mcp_delete_policy`, `mcp_list_clients`, `mcp_revoke_client`, `mcp_list_calls` |
| AI engine | `ai_get_engine`, `ai_set_engine`, `ai_list_models`, `ai_sign_out`, `ai_list_tasks`, `ai_complete_task`, `ai_cancel_task` |
| Modules and updates | `modules_list`, `modules_check_updates`, `modules_save_source`, `modules_upload`, `modules_apply`, `modules_discard`, `modules_install`, `modules_uninstall` |
| Deployment | `deploy_status`, `deploy_get_job`, `backup_now`, `backup_restore`, `backup_restore_upload`, `upgrade_plan`, `upgrade_start` |

### Looking at pages

`website_view_page` answers with an address and with how to review a page. An
agent opens it in its own browser; Webdoo takes no screenshots. For a page that
visitors cannot see, the address is a temporary link:

- It lasts 15 minutes and 10 openings, and shows only that page, as a visitor
  sees it. It signs nobody in.
- Only someone who can edit the page can create it, and it stops working if
  they lose that right, the link is cancelled, or viewing links are turned off
  in the website settings.
- The token goes after the `#`, so it does not reach server logs, other sites
  or the final address. Only its hash is stored. Opening the link needs
  JavaScript.
- Previews are not cached or indexed, and Webdoo's statistics do not count
  them. Statistics scripts added by the site owner (Google Analytics,
  Plausible) still run.

People use the same links from Site > Copy viewing link, and see them in Site >
Viewing links. Pages and products are supported. A module adds its own model by
extending `website.published.mixin` methods in it:

```python
class MyRecord(models.Model):
    _inherit = 'my.record'

    def _webdoo_preview_supported(self):
        return True

    # Only if the defaults do not fit:
    # _webdoo_preview_is_public(): whether a visitor sees it without a link
    # _webdoo_preview_records(): {model: ids} the visitor may read with the link
```

Its page must read the record with the visitor's rights
(`<model("my.record"):record>` in the route); a controller that searches for
published records itself has to accept `env['webdoo.preview.link']._is_preview(record)`.

### Working like the user, never around the editor

The MCP does what a user does in the visual editor, through the same server
code the editor calls, and nothing the editor would not let them do:

- **Areas.** Block tools work on what the editor edits: a page (`page_id`),
  a shared area of every page such as the footer (`area`), or an HTML field
  of a record edited on the website, such as a blog post body or a product
  description (`model` + `record_id` + `field`). `website_list_areas` lists
  them. A block is addressed by its position in the area (`index`, from 0, see
  `website_list_blocks`) and an element inside it with a simple CSS selector
  (`h2`, `.btn`, `img`, `div > p`, `[data-snippet=s_banner]`) or an XPath.
- **Same save.** Every change is saved with `ir.ui.view.save`, the method of
  the editor's Save button, with the website and its default language in the
  context and delayed translations: the per-website copy of shared views,
  `oe_structure` areas, HTML sanitizing of fields and translations behave as
  in the editor. An area that holds QWeb (the default footer, for instance)
  is rendered first and saved as the rendered HTML, as the editor does.
- **Blocks from the catalog.** Blocks are dropped from the editor's catalog as
  the user sees it (their groups, installed modules, saved custom blocks):
  section blocks in the area, inner blocks inside a column or container of a
  block. Blocks marked `t-forbid-sanitize` are refused in sanitized fields.
- **No free HTML.** There is no tool that writes a page's HTML or QWeb. Text
  is typed into titles, paragraphs, links and buttons (`website_set_text`,
  `website_set_rich_text` with text formatting only); images and links are
  replaced as with the media and link dialogs. Own HTML, scripts or widgets go
  in an **Embed Code** block (`website_set_embed_code`, needs `code`), never
  QWeb.
- **Option values.** `website_set_block_options` only sets what the options
  of the side panel offer: the classes, `data-*` and other attributes and CSS
  properties declared by the option templates of the installed modules
  (`classAction`, `dataAttributeAction`, `attributeAction`, `styleAction`,
  `setClassRange` lists), the families the editor computes in JavaScript
  (theme colors, spacing, columns and grid, device visibility, borders,
  shadows, backgrounds) and the classes the block ships with (its variants).
  `website_list_option_values` lists them.
- **Dialogs ported, not bypassed.** Video, map and form fields are built by
  the editor in the browser; their code is ported to Python
  (`tools/media.py`: the providers of the video dialog and
  `generateGMapLink`; `tools/forms.py`: `renderField` and the templates of
  `form.edit.xml`, `setActiveProperties`, `setLabelsMark`), and forms use the
  same server methods as the editor (`get_compatible_form_models`,
  `get_authorized_fields`, `formbuilder_whitelist` on save). Changing a
  form's action adds the fields its model requires; the extra default fields
  that some actions add in the browser registry are not added.
- **Protected parts.** Elements the editor does not let users write
  (`o_not_editable`, `contenteditable="false"`, `data-oe-protected`) cannot be
  changed, and options cannot touch what the editor manages itself
  (`oe_structure`, the block's own class, `data-snippet`, `data-name`,
  `data-oe-*`, `contenteditable`). QWeb (`t-*`), event handlers (`on*`) and
  `javascript:` URLs are refused everywhere.
- **Generic tools cannot go around it.** `create_record`, `update_records`
  and `call_method` refuse view architecture fields (`arch`, `arch_db`...) of
  views and pages, HTML fields that the editor edits (`html_translate`), and
  the editor's own save methods of `ir.ui.view`; the blog, shop and event
  tools leave the page body to the block tools. Values passed to
  `call_method` by position are checked and gated like named ones.

Every change goes through the page history of `webdoo_page_versions`.

## Declaring tools in a module

```python
from odoo.addons.webdoo_mcp.tools import mcp_tool

@mcp_tool('blog_publish_post',
          description="Publish a blog post.",
          schema={'type': 'object', 'required': ['post_id'],
                  'properties': {'post_id': {'type': 'integer'}}},
          gates=())            # e.g. ('code',), ('irreversible',) or ('money',)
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

### A permission of the module's own

When none of the sensitive capabilities fits, a module adds one: a boolean
field `gate_<name>` on the policy, off by default, and its place in the views.
The label and the help are what the administrator reads, and are translated
like any other field.

```python
from odoo import fields, models
from odoo.addons.webdoo_mcp.tools import register_gate_models

register_gate_models('shipping', 'my.parcel')   # also for the generic record tools

class WebdooMcpPolicy(models.Model):
    _inherit = 'webdoo.mcp.policy'

    gate_shipping = fields.Boolean(string='Shipping', help="Send or cancel parcels")
```

```xml
<record id="webdoo_mcp_policy_view_form" model="ir.ui.view">
    <field name="model">webdoo.mcp.policy</field>
    <field name="inherit_id" ref="webdoo_mcp.webdoo_mcp_policy_view_form"/>
    <field name="arch" type="xml">
        <group name="gates" position="inside"><field name="gate_shipping"/></group>
    </field>
</record>
```

Tools then use `gates=('shipping',)`. A tool that names a capability this
Webdoo does not have is hidden and refused for everybody, and the log says so.
`register_gate_models` also works with Webdoo's own gates, for example
`register_gate_models('money', 'my.refund')`.

If the module should also work without `webdoo_mcp` in the addons path,
import the tools file inside `try: ... except ImportError: pass` instead of
adding the dependency (as `webdoo_3d` and `webdoo_motion` do). A tool for an
Odoo module that Webdoo does not own (blog, shop, events) can live in
`webdoo_mcp/tools/apps.py` with `module='website_blog'`: it appears only when
that module is installed. A module that adds animation effects registers
them with `webdoo_mcp.tools.blocks.register_animation_effect`.
