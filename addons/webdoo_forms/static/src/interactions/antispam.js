// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

/**
 * Antispam local de los formularios: un campo trampa que los visitantes no ven
 * (los bots lo llenan) y la hora en que se abrió el formulario (los bots envían
 * en menos de un segundo). Nada sale del sitio.
 */
export class WebdooFormAntispam extends Interaction {
    static selector = ".s_website_form form, form.s_website_form";

    start() {
        const wrapper = document.createElement("div");
        wrapper.setAttribute("aria-hidden", "true");
        wrapper.style.cssText = "position:absolute;left:-10000px;width:1px;height:1px;overflow:hidden;";
        const trap = document.createElement("input");
        trap.type = "text";
        trap.name = "webdoo_hp";
        trap.tabIndex = -1;
        trap.autocomplete = "off";
        wrapper.appendChild(trap);
        const started = document.createElement("input");
        started.type = "hidden";
        started.name = "webdoo_ts";
        started.value = String(Date.now());
        this.insert(wrapper, this.el);
        this.insert(started, this.el);
    }
}

registry.category("public.interactions").add("webdoo_forms.antispam", WebdooFormAntispam);
