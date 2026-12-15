# Cambios de Webdoo sobre archivos de Odoo

Cada cambio a un archivo que viene de Odoo genera conflictos al sincronizar
(`sync_upstream.sh`). Esta lista es la que se revisa a mano en cada fusión;
cualquier cambio nuevo a un archivo de Odoo se anota aquí.

| Archivo | Cambio | Motivo |
| --- | --- | --- |
| `odoo/addons/base/__manifest__.py` | Quita `data/ir_module_module.xml` | Son anuncios de módulos Enterprise que además apuntan a categorías de módulos podados |
| `addons/payment/data/payment_provider_data.xml` | Quita `payment_provider_sepa_direct_debit` | Anuncio de un módulo Enterprise que ya no está registrado |
| `addons/website/data/website_data.xml` | Quita `feature_module_career` y `feature_module_live_chat` del configurador | Apuntan a `website_hr_recruitment` y `website_livechat`, podados |
| `addons/html_editor/controllers/main.py`, `addons/website/models/website.py` | Importan `odoo.tools.webdoo_rpc` en lugar de `odoo.addons.iap.tools.iap_tools` | Quita la dependencia no declarada de `iap`, que se poda; `webdoo_rpc` es un archivo nuevo de Webdoo con la misma interfaz |
| `addons/website/tests/test_configurator.py` | Parchea `odoo.tools.webdoo_rpc.iap_jsonrpc` | Sigue al cambio anterior |
| `addons/website/__manifest__.py`, `addons/website/models/__init__.py`, `addons/website/tests/__init__.py` | Quita `digest` de las dependencias y los archivos de digest | La integración con digest se movió al módulo nuevo `website_digest` (auto_install), así un sitio no instala `digest` ni `resource`. Si Odoo cambia `website/models/digest.py`, `website/data/digest_data.xml`, `website/views/digest_digest_views.xml` o `website/tests/test_digest.py`, el cambio se aplica a su copia en `website_digest` |

## Dependencias que se conservan a propósito

- `utm`: `website` lo usa en 9 archivos (seguimiento de visitas, opciones de
  visibilidad por campaña en el editor, plantillas). Cortarlo obligaría a
  parchear todos esos archivos en cada fusión, y `utm` es pequeño (unas 500
  líneas), así que se conserva.

## Rebrand de Odoo a Webdoo

El rebrand toca muchos archivos de Odoo. Para no revisarlos uno por uno en cada
fusión, se divide en dos partes:

1. **Automático**: `python3 tools/webdoo/rebrand.py` cambia "Odoo" por "Webdoo"
   en los textos visibles y en las traducciones (.po/.pot), y en las traducciones
   tomadas de Odoo repone los enlaces de Webdoo ("Powered by", ejemplos) cuando
   así su msgid vuelve a coincidir con el .pot del módulo. Ante un conflicto en
   esos textos, se toma la versión de Odoo y se vuelve a correr el script.
   El mismo script pasa los colores morados de Odoo (`#714B67`, `#71639e`,
   `#875A7B`) a `#000000` en XML, Python, SCSS, JS y .po/.pot (msgid y msgstr,
   para que los correos traducidos no queden morados), salvo `static/lib` y pruebas.
   `python3 tools/webdoo/monochrome.py` (requiere Pillow) pasa a gris los íconos
   de apps y el morado de los SVG.
2. **A mano**: los cambios de esta tabla se revisan en cada fusión.

| Archivo | Cambio |
| --- | --- |
| `addons/web/static/src/scss/primary_variables.scss` | Color de marca monocromo (`$o-webdoo-color: #000000`) |
| `addons/html_editor/static/src/scss/html_editor.variables.scss` | Acento, éxito y primario del editor en blanco (UI oscura) |
| `addons/website/static/src/img/snippets_thumbs/*.svg` | Verde `#00FDA3` a blanco |
| `addons/web/static/img/` | Logos e íconos `webdoo*`, `logo*.png` y `favicon.ico` nuevos; íconos y logos de Odoo borrados |
| `addons/web/controllers/webmanifest.py`, `addons/web/views/webclient_templates.xml`, `addons/mail/models/mail_thread.py`, `odoo/http/not_found_nodb.html` | Íconos `webdoo-icon-*`, nombre de app Webdoo, sin `twitter:site @Odoo` |
| `addons/web/views/webclient_templates.xml`, `addons/portal/views/portal_templates.xml`, `addons/website/views/website_templates.xml`, `addons/mail/data/mail_templates_email_layouts.xml`, `addons/auth_signup/data/mail_template_data.xml`, `addons/digest/data/digest_data.xml` | "Powered by" y enlaces de marca apuntan a la repo de Webdoo |
| `addons/website/views/website_templates.xml`, `addons/website/views/snippets/s_*.xml`, `addons/mass_mailing/static/src/snippets/mass_mailing_marketing_snippets.xml` | Textos de ejemplo sin cifras de clientes de Odoo |
| `addons/website/static/src/builder/plugins/options/countdown.edit.xml`, `addons/website/views/snippets/s_form_aside.xml` | Textos de ejemplo sin Odoo |
| `addons/web/static/src/webclient/settings_form_view/widgets/res_config_edition.xml` | "Based on Odoo." antes del copyright de Odoo S.A. |
| `addons/web/static/src/core/install_scoped_app/install_scoped_app.xml` | El editor de la app instalable es Webdoo |
| `addons/mail/models/res_company.py` | Color del botón de correo por defecto negro |
| `addons/mail/static/src/core/common/message.js` | Colores de enlace monocromos |
| `odoo/http/dispatcher.py` | "Webdoo Server Error" |
| Marcadores de ejemplo (`https://www.odoo.com`, redes sociales de Odoo) en `base`, `html_editor`, `website`, `mass_mailing`, `mass_mailing_themes` | Pasan a `example.com` o `YourCompany` |
| `addons/mass_mailing_themes/views/mass_mailing_themes_templates.xml` | Enlaces a odoo.com pasan a `#` |
| `addons/account/views/report_*.xml`, `addons/payment_paypal/controllers/onboarding.py` | Logo del QR y de PayPal pasan al de Webdoo |
| `addons/base_setup/models/res_config_settings.py` | `_get_view` quita de Ajustes las opciones de módulos Enterprise (`widget="upgrade_boolean"`) |
| `addons/web/static/src/webclient/settings_form_view/fields/upgrade_dialog.*` | Sin anuncio de Odoo Enterprise: solo dice que la función no está disponible |
| `addons/stock/views/res_config_settings_views.xml` | Sin "Buy Odoo Enterprise" en proveedores de envío |
| `addons/digest/data/digest_data.xml` | Sin el banner de Odoo Mobile |
| `addons/website_digest/data/digest_data.xml` | Consejo sin la app Odoo Social |
| `addons/mass_mailing/static/src/snippets/mass_mailing_website_snippets.xml` | Imagen de Odoo Mobile cambiada por una genérica |
| `addons/website/views/snippets/s_mega_menu_odoo_menu.xml`, `addons/website/static/src/builder/plugins/options/mega_menu_option.xml` | El estilo de menú "Odoo Menu" se llama "Store Menu" (los ids técnicos no cambian) |
| `addons/web/static/src/scss/primary_variables.dark.scss` (nuevo), `addons/web/__manifest__.py` (`web.assets_web_dark`) | Modo oscuro de Webdoo: paleta invertida, marca en blanco |
| `addons/web/models/ir_http.py` | `color_scheme()` lee la cookie `color_scheme` |
| `addons/web/static/src/webclient/user_menu/color_scheme_item.js` (nuevo) | Interruptor "Dark mode" en el menú de usuario |
| `SECURITY.md`, `CONTRIBUTING.md` | Reescritos para Webdoo |
| `.github/ISSUE_TEMPLATE/*`, `.github/PULL_REQUEST_TEMPLATE.md` | Reescritos para Webdoo (sin runbot, tickets ni CLA de Odoo) |
| `addons/mail/data/res_partner_data.xml`, `addons/mail/static/src/img/odoobot*.webp` | El bot de sistema se llama "Webdoo Bot", con avatar monocromo (`webdoo_backend` lo renombra en bases existentes) |

### Rebrand a mano fuera de `rebrand.py`

`rebrand.py` deja a propósito algunas frases (`EXCL`: "Odoo framework", "Odoo apps"...) y no toca pruebas ni enlaces de ejemplo. Estos archivos se cambiaron a mano y se revisan en cada fusión:

| Archivo | Cambio |
| --- | --- |
| `addons/web/static/src/core/errors/error_service.js` | "Webdoo framework" en el error sin detalles |
| `addons/mail/static/scripts/odoo-mailgate.py` | Ayuda de las opciones dice Webdoo |
| `addons/website/static/src/components/website_loader/website_loader.scss` | Logo de carga `webdoo_logo.svg` |
| `addons/account/views/report_invoice.xml`, `report_templates.xml` | Ícono `webdoo-icon.svg` en el QR |
| `addons/html_editor/static/src/main/link/link_popover.xml`, `media_dialog/document_selector.js`, `image_selector.js` | Ejemplos de URL con `example.com` |
| `addons/mass_mailing/static/src/builder/components/company_update_dialog.js`, `plugins/social_media_option_plugin.js`, `snippets/mass_mailing_inner_snippets.xml`, `views/themes_templates_blocks.xml` | Redes sociales de ejemplo `YourCompany` |
| `addons/mass_mailing/views/mailing_list_views.xml`, `mailing_mailing_views.xml` | "other Webdoo apps" |
| `addons/website/static/src/builder/plugins/options/facebook_option_plugin.js`, `instagram_option.xml`, `website_info_option.xml` | Página de Facebook de ejemplo genérica; textos con Webdoo |
| `addons/website/views/snippets/s_call_to_action.xml`, `s_cta_*.xml` | Llamados sin "50,000+ companies run Odoo" |
| `addons/mail/static/src/discuss/core/public/welcome_page.xml` | Plantilla de vista previa de llamada vacía (sigue a `strip_calls.py`) |
| `odoo/addons/base/views/ir_actions_views.xml`, `res_company_views.xml`, `res_partner_views.xml` | Textos con Webdoo y URL de ejemplo `example.com` |
| `addons/web/tests/test_action.py`, `test_router.py`, `test_webmanifest.py`, `addons/web/static/tests/` (`mock_server_utils.js`, `clickbot.test.js`, `error_dialogs.test.js`, `download.test.js`, vistas de calendario, formulario y lista, `client_action.test.js`) | Esperan "Webdoo Server Error", el nombre Webdoo y los íconos `webdoo-icon-*` |

## Módulos y actualizaciones

| Archivo | Cambio |
| --- | --- |
| `addons/website/__manifest__.py` | `'version': '1.1'` para que corra `migrations/1.1` |
| `addons/website/migrations/1.1/pre-migrate.py` (nuevo) | En bases existentes, pasa los registros de digest a `website_digest` y lo marca para instalar |
| `odoo/tools/webdoo_package.py`, `odoo/tools/webdoo_records.py`, `odoo/tools/webdoo_runtime.py`, `odoo/cli/webdoo.py` (nuevos) | Contrato de releases, instantáneas por versión, modo de despliegue y CLI `odoo-bin webdoo` |
| `odoo/release.py`, `setup.py` | `description`, `long_desc` y `url` de Webdoo; `maintainer = 'Issen Software Group'` como autor del paquete. `product_name` y `author` no cambian: de ellos salen las carpetas de datos por defecto (`~/.local/share/Odoo`) |
| `tools/webdoo/removed_paths.txt` | Borra `debian/`, `setup/package.py`, `setup/docker/`, `setup/rpm/`, `setup/win32/` y `setup/iot_box_builder/` (paquetes de Odoo S.A.); `sync_upstream.sh` resuelve solos sus conflictos |
| `tools/webdoo/sync_upstream.sh` | En un clon superficial trae la historia necesaria (`--shallow-since`) antes de fusionar |
| `addons/account/tests/__init__.py` | Sin `test_account_journal` ni `test_account_incoming_supplier_invoice` (importan `test_mail`, podado). `prune.py --check` avisa de estos imports |
| `base_import_module`, `base_install_request` (en `exclude.txt`) | Podados: eran una segunda vía para instalar módulos por zip, fuera de `webdoo_modules` y del orquestador. `odoo-bin deploy` queda sin servidor que lo reciba |
| `tools/webdoo/prune.py` | También borra carpetas de `addons/` sin `__manifest__.py` que upstream deja (p. ej. `mrp_subcontracting_repair`, solo traducciones) |

## Sin llamadas ni chat

`tools/webdoo/strip_calls.py` borra de `mail` las llamadas y videollamadas (cliente SFU, WebRTC, fondo difuminado), los mensajes de voz y el selector de GIF (unos 1,6 MB de JS y librerías). Es idempotente: correrlo después de `sync_upstream.sh` y de `rebrand.py`; si upstream agrega imports nuevos a lo borrado, falla y los lista. El chatter (mensajes, notas, actividades, seguidores) se conserva. El módulo nuevo `webdoo_backend` cierra el resto: Discuss sin menú, sin crear chats, canales ni grupos, y el tablero web como primera pantalla.

| Archivo | Cambio |
| --- | --- |
| `addons/mail/__manifest__.py` | Sin `selfie_segmentation`, sin los tours de llamadas y sin los bundles `mail.assets_odoo_sfu` y `mail.assets_lamejs` |
| `addons/mail/controllers/discuss/__init__.py` | Sin `gif` ni `voice` |
| `addons/mail/static/src/core/common/thread_actions.js` | Sin la acción "Meeting chat" |
| `addons/mail/static/src/core/common/composer.js`, `action_list.xml` | `store.rtc?.` (el servicio de llamadas ya no existe) |
| `addons/mail/static/src/core/common/store_service.js` | `requestStartMeeting` no hace nada; sin `startMeeting` |
| `addons/mail/static/src/utils/common/hooks.js` | Aviso en lugar del diálogo de llamada |
| `addons/mail/static/src/discuss/core/public/welcome_page.js`, `.xml` | Sin vista previa de cámara |
| `addons/mail/static/src/discuss/core/public_web/discuss_core_public_web_service.js` | Sin `joinCall` ni dependencia de `discuss.rtc` |
| `addons/mail/static/src/discuss/core/common/channel_invitation.js` | Sin invitar a llamada |
| `addons/mail/static/src/discuss/core/public_web/messaging_menu_model_patch.js` | Pestaña de reuniones sin acciones |
| `addons/mail/static/tests/mail_test_helpers.js` | Sin `makeMockRtcNetwork` ni el parche de `Rtc` |
| `addons/mail/static/tests/messaging_menu/messaging_menu_tab.test.js` | Sin la prueba "create new meeting" |
| `addons/mail/tests/discuss/test_discuss_action.py`, `test_discuss_channel_as_guest.py` | Sin las pruebas que entran a una llamada |
| `addons/mail/models/res_config_settings.py` | Sin cambio: los ajustes SFU/Twilio quedan inertes (no hay cliente que los use) |
| `.dockerignore` | Sin `static/tests` (22 MB de pruebas JS y tours; solo los usan los bundles de prueba) |

## Traducciones comprimidas

Se conservan todas las traducciones de todos los módulos, pero la imagen Docker las lleva comprimidas: la etapa `source` del `Dockerfile` corre `odoo/tools/webdoo_i18n.py compress`, que cambia cada `i18n/<lang>.po` por `<lang>.po.xz` (unos 500 MB pasan a 66 MB; los `.pot` no cambian). Cuando un idioma se usa, cada archivo se descomprime una vez en `<data_dir>/i18n/<sello>/<módulo>/i18n/<lang>.po` (el sello cambia con cada versión del archivo). No se descarga nada. Un checkout de git conserva los `.po` normales, que siempre tienen prioridad; la instalación directa (systemd) no comprime, para que `git pull` siga limpio.

| Archivo | Cambio |
| --- | --- |
| `odoo/tools/webdoo_i18n.py` (nuevo) | Compresión en build, descompresión atómica y `.pot` del módulo |
| `odoo/tools/translate.py` | `get_po_paths` usa `webdoo_i18n.find_po`; `PoFileReader` busca el `.pot` en el módulo si el `.po` viene de la caché |
| `odoo/tools/misc.py` | `file_path` acepta `<data_dir>/i18n` (solo esa carpeta) |
| `Dockerfile` | Etapa `source` (en la plataforma de build) que comprime las traducciones |

## Temas

`themes/` (al lado de `addons/`) trae los temas de Webdoo generados por `tools/webdoo/themes.py`. Los 33 temas de diseño de Odoo (odoo/design-themes 20.0) y las fotos que los temas de Webdoo recortan de ellos no se versionan: los descarga `odoo/tools/webdoo_themes.py` (Docker, `deploy/install.sh` o a mano en un checkout), porque cada tema de Odoo trae un LICENSE OPL-1 aunque su manifest diga LGPL-3. Ver `doc/webdoo/themes.md`.

| Archivo | Cambio |
| --- | --- |
| `odoo/modules/module.py` | `initialize_sys_path` agrega `themes/` al addons path |
| `odoo/tools/webdoo_i18n.py` | También comprime las traducciones de `themes/` |
| `Dockerfile`, `deploy/install.sh` | Corren `odoo/tools/webdoo_themes.py fetch`; `WEBDOO_THEMES=all` suma los temas de Odoo (imagen `webdoo-full`) |
| `odoo/tools/webdoo_themes.py`, `themes/odoo_photos.json` (nuevos) | Descarga de design-themes a un commit fijo y recorte de las fotos de los temas de Webdoo |
| `tools/webdoo/theme_previews.py` | Adaptado de `tooling/theme_preview_generator.py` de design-themes (rutas de esta repo, solo los temas que se piden o los que no tienen vista previa) |
| `addons/web/static/src/scss/bs_mixins_overrides.scss` | `mute-color` quita 20% de opacidad en vez de 30%: el texto atenuado (`text-muted`, copyright, autores de citas) llega a WCAG AA (4,5:1) también sobre fondos de color medio |

Los temas de Webdoo se revisan con `tools/webdoo/theme_qa.py`: arma un sitio real por tema y paleta y mide, en escritorio y teléfono, el contraste del texto con lo que tiene detrás, el texto sobre fotos y las formas de fondo que pasan bajo el texto.

## IA en el editor

- `addons/html_editor/static/src/main/translate/translate_plugin.js`: el botón
  dice "Translate with AI" (la traducción la hace el motor de IA de
  `webdoo_ai`, no Google). El resto del editor no cambia: el botón "AI" de la
  barra, el comando `/AI`, el autoguardado local y los borradores son
  plugins de `webdoo_ai` y `webdoo_page_versions` registrados en
  `website-plugins`.
