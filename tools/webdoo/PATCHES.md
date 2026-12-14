# Cambios de Webdoo sobre archivos de Odoo

Cada cambio a un archivo que viene de Odoo genera conflictos al sincronizar
(`sync_upstream.sh`). Esta lista es la que se revisa a mano en cada fusión;
cualquier cambio nuevo a un archivo de Odoo se anota aquí.

| Archivo | Cambio | Motivo |
| --- | --- | --- |
| `odoo/addons/base/__manifest__.py` | Quita `data/ir_module_module.xml` | Son anuncios de módulos Enterprise que además apuntan a categorías de módulos podados |
| `addons/payment/data/payment_provider_data.xml` | Quita `payment_provider_sepa_direct_debit` | Anuncio de un módulo Enterprise que ya no está registrado |
| `addons/website/data/website_data.xml` | Quita `feature_module_career` y `feature_module_live_chat` del configurador | Apuntan a `website_hr_recruitment` y `website_livechat`, podados |

## Módulos conservados por imports no declarados

- `iap`: `html_editor` y `website` lo importan en Python sin declararlo en su
  manifest. Hasta cortar esa dependencia (fase 2), `iap` se queda en disco.
