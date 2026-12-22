# Webdoo changes to Odoo files

Every change to a file that comes from Odoo can conflict when syncing
(`sync_upstream.sh`). This list is what gets reviewed by hand on every merge;
any new change to an Odoo file must be recorded here.

| File | Change | Reason |
| --- | --- | --- |
| `odoo/addons/base/__manifest__.py` | Drops `data/ir_module_module.xml` (the file is deleted too, `removed_paths.txt`) | Those are ads for Enterprise modules, and they point to categories of pruned modules |
| `addons/payment/data/payment_provider_data.xml` | Drops `payment_provider_sepa_direct_debit` | Ad for an Enterprise module that is no longer registered |
| `addons/website/data/website_data.xml` | Drops `feature_module_career` and `feature_module_live_chat` from the configurator | They point to `website_hr_recruitment` and `website_livechat`, which are pruned |
| `addons/html_editor/controllers/main.py`, `addons/website/models/website.py` | Import `odoo.tools.webdoo_rpc` instead of `odoo.addons.iap.tools.iap_tools` | Removes the undeclared dependency on `iap`, which is pruned; `webdoo_rpc` is a new Webdoo file with the same interface |
| `addons/website/tests/test_configurator.py` | Patches `odoo.tools.webdoo_rpc.iap_jsonrpc`; `test_ai_recommend_themes` mocks `_OLG_api_rpc` (overridden by `webdoo_ai`) | Follows the previous change |
| `addons/website/static/tests/builder/image_shape.test.js`, `s_tabs.test.js` | Color previews expect `rgb(0, 0, 0)` instead of `rgb(113, 75, 103)` | `rebrand.py` turns the purple first theme color black (tests are skipped by the script) |
| `addons/website_mass_mailing/static/src/website_builder/mailing_list_subscribe_option_plugin.js` | A dropped newsletter block starts with a public mailing list when there is one | Odoo took the newest list, often a private one that visitors cannot subscribe to (`test_snippet_newsletter_popup` failed with demo data) |
| `addons/website/__manifest__.py`, `addons/website/models/__init__.py`, `addons/website/tests/__init__.py` | Drops `digest` from the dependencies, and the digest files | The digest integration moved to the new module `website_digest` (auto_install), so a site installs neither `digest` nor `resource`. If Odoo changes `website/models/digest.py`, `website/data/digest_data.xml`, `website/views/digest_digest_views.xml` or `website/tests/test_digest.py`, apply the change to its copy in `website_digest` |

## Dependencies kept on purpose

- `utm`: `website` uses it in 9 files (visit tracking, per-campaign visibility
  options in the editor, templates). Cutting it would mean patching all those
  files on every merge, and `utm` is small (about 500 lines), so it stays.

## Rebrand from Odoo to Webdoo

The rebrand touches many Odoo files. To avoid reviewing them one by one on
every merge, it has two parts:

1. **Automatic**: `python3 tools/webdoo/rebrand.py` replaces "Odoo" with
   "Webdoo" in visible texts and translations (.po/.pot), and in translations
   taken from Odoo it restores the Webdoo links ("Powered by", examples) when
   that makes their msgid match the module's .pot again. On a conflict in those
   texts, take Odoo's version and run the script again.
   The same script turns Odoo's purple colors (`#714B67`, `#71639e`,
   `#875A7B`) into `#000000` in XML, Python, SCSS, JS and .po/.pot (msgid and
   msgstr, so translated emails are not purple), except `static/lib` and tests.
   `python3 tools/webdoo/monochrome.py` (needs Pillow) turns app icons grey and
   removes the purple from SVGs.
2. **By hand**: the changes in this table are reviewed on every merge.

| File | Change |
| --- | --- |
| `addons/web/static/src/scss/primary_variables.scss` | Monochrome brand color (`$o-webdoo-color: #000000`) |
| `addons/html_editor/static/src/scss/html_editor.variables.scss` | Editor accent, success, primary and global (theme options, was lime) in white (dark UI) |
| `addons/website/static/src/systray_items/edit_website.scss` | The website's Edit button takes the contrast of the navbar (white, or near black in dark mode) instead of Odoo's teal |
| `addons/website/static/src/img/snippets_thumbs/*.svg` | Green `#00FDA3` to white |
| `addons/web/static/img/` | New `webdoo*` logos and icons, `logo*.png` and `favicon.ico`; Odoo icons and logos deleted |
| `addons/web/controllers/webmanifest.py`, `addons/web/views/webclient_templates.xml`, `addons/mail/models/mail_thread.py`, `odoo/http/not_found_nodb.html` | `webdoo-icon-*` icons, Webdoo app name, no `twitter:site @Odoo` |
| `addons/web/views/webclient_templates.xml`, `addons/portal/views/portal_templates.xml`, `addons/website/views/website_templates.xml`, `addons/mail/data/mail_templates_email_layouts.xml`, `addons/auth_signup/data/mail_template_data.xml`, `addons/digest/data/digest_data.xml` | "Powered by" and brand links point to Webdoo |
| `addons/website/views/website_templates.xml`, `addons/website/views/snippets/s_*.xml`, `addons/mass_mailing/static/src/snippets/mass_mailing_marketing_snippets.xml` | Sample texts without Odoo customer figures |
| `addons/website/static/src/builder/plugins/options/countdown.edit.xml`, `addons/website/views/snippets/s_form_aside.xml` | Sample texts without Odoo |
| `addons/web/static/src/webclient/settings_form_view/widgets/res_config_edition.xml` | "Based on Odoo." before the Odoo S.A. copyright |
| `addons/web/static/src/core/install_scoped_app/install_scoped_app.xml` | The publisher of the installable app is Webdoo |
| `addons/mail/models/res_company.py` | Default email button color is black |
| `addons/mail/static/src/core/common/message.js` | Monochrome link colors |
| `odoo/http/dispatcher.py` | "Webdoo Server Error" |
| Sample placeholders (`https://www.odoo.com`, Odoo social networks) in `base`, `html_editor`, `website`, `mass_mailing`, `mass_mailing_themes`; in `base`: `odoo/addons/base/views/res_partner_views.xml`, `odoo/addons/base/views/res_company_views.xml` and their entries in `odoo/addons/base/i18n/*.po` and `odoo/addons/base/i18n/base.pot` (regenerated by `odoo-bin i18n export`, so its line wrapping can differ from Odoo's) | Become `example.com` or `YourCompany` |
| `addons/mass_mailing_themes/views/mass_mailing_themes_templates.xml` | Links to odoo.com become `#` |
| `addons/account/views/report_*.xml`, `addons/payment_paypal/controllers/onboarding.py` | The QR and PayPal logo become the Webdoo one |
| `addons/base_setup/models/res_config_settings.py` | `_get_view` removes Enterprise module options (`widget="upgrade_boolean"`) from Settings |
| `addons/web/static/src/webclient/settings_form_view/fields/upgrade_dialog.*` | No Odoo Enterprise ad: it only says the feature is not available |
| `addons/stock/views/res_config_settings_views.xml` | No "Buy Odoo Enterprise" in shipping providers |
| `addons/digest/data/digest_data.xml` | No Odoo Mobile banner |
| `addons/website_digest/data/digest_data.xml` | Tip without the Odoo Social app |
| `addons/mass_mailing/static/src/snippets/mass_mailing_website_snippets.xml` | Odoo Mobile image replaced with a generic one |
| `addons/website/views/snippets/s_mega_menu_odoo_menu.xml`, `addons/website/static/src/builder/plugins/options/mega_menu_option.xml` | The "Odoo Menu" style is called "Store Menu" (technical ids unchanged) |
| `addons/web/static/src/scss/primary_variables.dark.scss` (new), `addons/web/__manifest__.py` (`web.assets_web_dark`) | Webdoo dark mode: inverted palette, white brand |
| `addons/web/models/ir_http.py` | `color_scheme()` reads the `color_scheme` cookie |
| `addons/web/static/src/webclient/user_menu/color_scheme_item.js` (new) | "Dark mode" switch in the user menu |
| `SECURITY.md`, `CONTRIBUTING.md` | Rewritten for Webdoo |
| `.github/ISSUE_TEMPLATE/*`, `.github/PULL_REQUEST_TEMPLATE.md` | Rewritten for Webdoo (no Odoo runbot, tickets or CLA) |
| `addons/mail/data/res_partner_data.xml`, `addons/mail/static/src/img/odoobot*.webp` | The system bot is called "Webdoo Bot", with a monochrome avatar (`webdoo_backend` renames it in existing databases) |

### Hand-made rebrand outside `rebrand.py`

`rebrand.py` leaves some phrases alone on purpose (`EXCL`: "Odoo framework", "Odoo apps"...) and does not touch tests or sample links. These files were changed by hand and are reviewed on every merge:

| File | Change |
| --- | --- |
| `addons/web/static/src/core/errors/error_service.js` | "Webdoo framework" in the error without details |
| `addons/mail/static/scripts/odoo-mailgate.py` | Option help says Webdoo |
| `addons/website/static/src/components/website_loader/website_loader.scss` | Loading logo `webdoo_logo.svg` |
| `addons/account/views/report_invoice.xml`, `report_templates.xml` | `webdoo-icon.svg` icon in the QR |
| `addons/html_editor/static/src/main/link/link_popover.xml`, `media_dialog/document_selector.js`, `image_selector.js` | Sample URLs with `example.com` |
| `addons/mass_mailing/static/src/builder/components/company_update_dialog.js`, `plugins/social_media_option_plugin.js`, `snippets/mass_mailing_inner_snippets.xml`, `views/themes_templates_blocks.xml` | Sample social networks `YourCompany` |
| `addons/mass_mailing/views/mailing_list_views.xml`, `mailing_mailing_views.xml` | "other Webdoo apps" |
| `addons/website/static/src/builder/plugins/options/facebook_option_plugin.js`, `instagram_option.xml`, `website_info_option.xml` | Generic sample Facebook page; texts with Webdoo |
| `addons/website/views/snippets/s_call_to_action.xml`, `s_cta_*.xml` | Calls to action without "50,000+ companies run Odoo" |
| `addons/mail/static/src/discuss/core/public/welcome_page.xml` | Empty call preview template (follows `strip_calls.py`) |
| `odoo/addons/base/views/ir_actions_views.xml`, `res_company_views.xml`, `res_partner_views.xml` | Texts with Webdoo and sample URL `example.com` |
| `addons/web/tests/test_action.py`, `test_router.py`, `test_webmanifest.py`, `addons/web/static/tests/` (`mock_server_utils.js`, `clickbot.test.js`, `error_dialogs.test.js`, `download.test.js`, `core/browser/title_service.test.js`, calendar, form and list views, `client_action.test.js`) | Expect "Webdoo Server Error", the Webdoo name and the `webdoo-icon-*` icons |
| `addons/mail/tests/discuss/test_discuss_channel.py` | The group avatar test recolors `#000000`, the glyph color after `rebrand.py` |
| `addons/html_editor/static/tests/color.test.js`, `color_selector.test.js` | Theme color 1 is black (`rgb(0, 0, 0)`), as `rebrand.py` leaves the primary palette |
| `addons/payment_adyen/tests/test_adyen.py` | Expects `externalPlatform.name` "Webdoo" (set by `rebrand.py` in the model and controller; the integrator stays "Odoo SA") |

## Modules and updates

| File | Change |
| --- | --- |
| `addons/website/__manifest__.py` | `'version': '1.1'` so that `migrations/1.1` runs |
| `addons/website/migrations/1.1/pre-migrate.py` (new) | In existing databases, moves the digest records to `website_digest` and marks it for install |
| `odoo/tools/webdoo_package.py`, `odoo/tools/webdoo_records.py`, `odoo/tools/webdoo_runtime.py`, `odoo/cli/webdoo.py` (new) | Release contract, per-version snapshots, deployment mode and the `odoo-bin webdoo` CLI |
| `odoo/release.py`, `setup.py` | Webdoo `description`, `long_desc` and `url`; `maintainer = 'Issen Software Group'` as package author. `product_name` and `author` do not change: the default data folders (`~/.local/share/Odoo`) come from them |
| `tools/webdoo/removed_paths.txt` | Deletes `debian/`, `setup/package.py`, `setup/docker/`, `setup/rpm/`, `setup/win32/` and `setup/iot_box_builder/` (Odoo S.A. packages); `sync_upstream.sh` resolves their conflicts by itself |
| `odoo/tools/webdoo_version.py` (new), `.gitignore` | Webdoo release number (`<series>.<n>`) read from the `WEBDOO_VERSION` file that the release workflow writes; `.gitignore` ignores that file and `graphify-out/`. See `doc/webdoo/releases.md` |
| `tools/webdoo/sync_upstream.sh` | In a shallow clone, fetches the needed history (`--shallow-since`) before merging |
| `odoo/addons/test_lint/tests/test_manifests.py` | The `webdoo` manifest key (release `source` and supported `versions`) is a known key |
| `addons/mail/tests/test_res_config_settings.py` | No check of the `mail.assets_odoo_sfu` asset paths (the bundle is removed with calls) |
| `addons/mail/tests/test_discuss_tools.py` | The bot's name is read from its partner (`rebrand.py` renames it in data, not in tests) |
| `addons/mail/tests/common.py` | `_activate_multi_lang` updates `test_mail` translations only if that (pruned) module exists |
| `requirements.txt` | `rl-renderPM` on every platform, so that barcodes render (Odoo installs it only on Windows and relies on the deb package elsewhere). Lines marked "Webdoo: security fixes" use a patched version for every Python: Odoo pins what Debian and Ubuntu ship, whose packages get backported fixes that the ones from PyPI do not. On a merge keep the higher of both versions and run `pip-audit -r requirements.txt`. `PyPDF` replaces the unmaintained `PyPDF2` on every Python |
| `odoo/tools/pdf/incremental_pdf_merge.py` | `get_page_media_box` also catches the `ValueError` that pypdf 6 raises for a page without `/MediaBox` |
| `addons/account/tests/__init__.py` | Without `test_account_journal` or `test_account_incoming_supplier_invoice` (they import `test_mail`, which is pruned); both files are deleted (`removed_paths.txt`) so Odoo's `test_lint` finds no test file left out. `prune.py --check` warns about these imports |
| `base_import_module`, `base_install_request` (in `exclude.txt`) | Pruned: they were a second way to install modules by zip, outside `webdoo_modules` and the orchestrator. `odoo-bin deploy` has no server left to receive it |
| `tools/webdoo/prune.py` | Also deletes `addons/` folders without `__manifest__.py` that upstream leaves behind (e.g. `mrp_subcontracting_repair`, translations only), and new upstream modules that the merge already staged (`git rm -f`) |

## No calls or chat

`tools/webdoo/strip_calls.py` removes from `mail` the calls and video calls (SFU client, WebRTC, background blur), voice messages and the GIF picker (about 1.6 MB of JS and libraries). It is idempotent: run it after `sync_upstream.sh` and `rebrand.py`; if upstream adds new imports of what was removed, it fails and lists them. The chatter (messages, notes, activities, followers) stays. The new module `webdoo_backend` closes the rest: Discuss without a menu, no creating chats, channels or groups, and the web dashboard as the first screen.

| File | Change |
| --- | --- |
| `addons/mail/__manifest__.py` | No `selfie_segmentation`, no call tours, and no `mail.assets_odoo_sfu` or `mail.assets_lamejs` bundles |
| `addons/mail/controllers/discuss/__init__.py` | No `gif` or `voice` |
| `addons/mail/static/src/core/common/thread_actions.js` | No "Meeting chat" action |
| `addons/mail/static/src/core/common/composer.js`, `action_list.xml` | `store.rtc?.` (the call service no longer exists) |
| `addons/mail/static/src/core/common/store_service.js` | `requestStartMeeting` does nothing; no `startMeeting` |
| `addons/mail/static/src/utils/common/hooks.js` | A notice instead of the call dialog |
| `addons/mail/static/src/discuss/core/public/welcome_page.js`, `.xml` | No camera preview |
| `addons/mail/static/src/discuss/core/public_web/discuss_core_public_web_service.js` | No `joinCall` and no dependency on `discuss.rtc` |
| `addons/mail/static/src/discuss/core/common/channel_invitation.js` | No inviting to a call |
| `addons/mail/static/src/discuss/core/public_web/messaging_menu_model_patch.js` | Meetings tab without actions |
| `addons/mail/static/tests/mail_test_helpers.js` | No `makeMockRtcNetwork` and no `Rtc` patch |
| `addons/mail/static/tests/messaging_menu/messaging_menu_tab.test.js` | No "create new meeting" test |
| `addons/mail/tests/discuss/test_discuss_action.py`, `test_discuss_channel_as_guest.py` | No tests that join a call |
| `addons/mail/tests/discuss/test_rtc.py` | No call invitation tour (`discuss_call_invitation.js` is removed with calls; the test hung under `freeze_time`) |
| `addons/mail/static/src/discuss/core/public/discuss_app/client_action_patch.xml` | The welcome page's Join button calls `closeWelcomePage` (Odoo's `requestCloseWelcomePage` came with calls; without it the public channel page crashed) |
| `addons/mail/static/src/discuss/core/web/thread_actions.js` | No "View Recordings" action (there are no calls to record) |
| `addons/mail/views/mail_menus.xml`, `addons/mail/data/ir_actions_data.xml` | No "Voice & Video" settings menu and action (their client action is removed with calls) |
| `addons/mail/static/tests/tours/discuss_configuration_tour.js`, `discuss_channel_as_guest_tour.js` | No steps on the Voice & Video settings or the call button |
| `addons/mail/tests/discuss/test_ui.py` | No meeting view tour test (its tours are removed with calls) |
| `addons/mail/static/tests/chat_window/chat_window.test.js`, `discuss_app/discuss.test.js`, `discuss_app/sidebar.test.js`, `core/common/upgrade_19_1.test.js`, `messaging_menu/messaging_menu.test.js` | No tests of call buttons, call settings, recordings or voice messages; counts of header buttons and actions without them; the tab title and notification texts say Webdoo |
| `addons/mail/models/res_config_settings.py` | No change: the SFU/Twilio settings stay inert (no client uses them) |
| `.dockerignore` | No `static/tests` (22 MB of JS tests and tours; only the test bundles use them) |

## Compressed translations

All translations of all modules are kept, but the Docker image ships them compressed: the `source` stage of the `Dockerfile` runs `odoo/tools/webdoo_i18n.py compress`, which replaces each `i18n/<lang>.po` with `<lang>.po.xz` (about 500 MB become 66 MB; `.pot` files do not change). When a language is used, each file is decompressed once into `<data_dir>/i18n/<stamp>/<module>/i18n/<lang>.po` (the stamp changes with every version of the file). Nothing is downloaded. A git checkout keeps the plain `.po` files, which always take priority; the direct (systemd) install does not compress, so that `git pull` stays clean.

| File | Change |
| --- | --- |
| `odoo/tools/webdoo_i18n.py` (new) | Compression at build time, atomic decompression and the module's `.pot` |
| `odoo/tools/translate.py` | `get_po_paths` uses `webdoo_i18n.find_po`; `PoFileReader` looks for the `.pot` in the module if the `.po` comes from the cache |
| `odoo/tools/misc.py` | `file_path` accepts `<data_dir>/i18n` (that folder only) |
| `Dockerfile` | `source` stage (on the build platform) that compresses the translations |

## Themes

`themes/` (next to `addons/`) holds the Webdoo themes generated by `tools/webdoo/themes.py`. The 33 Odoo design themes (odoo/design-themes 20.0) and the photos the Webdoo themes crop from them are not versioned: `odoo/tools/webdoo_themes.py` downloads them (Docker, `deploy/install.sh` or by hand in a checkout), because each Odoo theme ships an OPL-1 LICENSE even though its manifest says LGPL-3. See `doc/webdoo/themes.md`.

| File | Change |
| --- | --- |
| `odoo/modules/module.py` | `initialize_sys_path` adds `themes/` to the addons path |
| `odoo/tools/webdoo_i18n.py` | Also compresses the translations in `themes/` |
| `Dockerfile`, `deploy/install.sh` | Run `odoo/tools/webdoo_themes.py fetch`; `WEBDOO_THEMES=all` adds the Odoo themes (`webdoo-full` image) |
| `odoo/tools/webdoo_themes.py`, `themes/odoo_photos.json` (new) | Download of design-themes at a pinned commit and cropping of the Webdoo theme photos |
| `tools/webdoo/theme_previews.py` | Adapted from design-themes' `tooling/theme_preview_generator.py` (paths of this repo, only the requested themes or those without a preview) |
| `addons/web/static/src/scss/bs_mixins_overrides.scss` | `mute-color` removes 20% opacity instead of 30%: muted text (`text-muted`, copyright, quote authors) reaches WCAG AA (4.5:1) also on medium-colored backgrounds |

Webdoo themes are checked with `tools/webdoo/theme_qa.py`: it builds a real site per theme and palette and measures, on desktop and phone, the contrast of text against what is behind it, text over photos, and background shapes that pass under text.

## AI in the editor

- `addons/html_editor/static/src/main/translate/translate_plugin.js`: the
  button says "Translate with AI" (the translation is done by the AI engine of
  `webdoo_ai`, not Google). The rest of the editor does not change: the "AI"
  button in the toolbar, the `/AI` command, local autosave and drafts are
  `webdoo_ai` and `webdoo_page_versions` plugins registered in
  `website-plugins`.
