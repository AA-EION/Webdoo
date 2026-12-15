// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { MessagingMenuTab } from "@mail/core/public_web/messaging_menu/messaging_menu_tab_model";
import { patch } from "@web/core/utils/patch";

// Webdoo: sin chat, canales ni reuniones; el menú de mensajes solo muestra
// las notificaciones (bandeja de entrada, marcadores).
const HIDDEN = new Set(["chat", "channel", "meeting"]);

patch(MessagingMenuTab.prototype, {
    get canBeShown() {
        return !HIDDEN.has(this.id) && super.canBeShown;
    },
});
