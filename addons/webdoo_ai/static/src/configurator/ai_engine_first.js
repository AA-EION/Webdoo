// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Configurator } from "@website/client_actions/configurator/configurator";
import { patch } from "@web/core/utils/patch";
import { onMounted } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";

// Webdoo: lo primero del arranque es elegir el motor de IA, porque es el que
// redacta el contenido del sitio en los pasos siguientes.
patch(Configurator.prototype, {
    setup() {
        super.setup(...arguments);
        const orm = useService("orm");
        const action = useService("action");
        onMounted(async () => {
            if (!(await user.hasGroup("base.group_system"))) {
                return;
            }
            const status = await orm.call("webdoo.ai.engine", "get_status", []);
            if (status.mode === "none") {
                await action.doAction("webdoo_ai.webdoo_ai_engine_setup_action");
            }
        });
    },
});
