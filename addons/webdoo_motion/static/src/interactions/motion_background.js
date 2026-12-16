// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { themeColors } from "./motion_utils";

// The generators: one small file, only fetched by pages that use it.
const LIB_URL = "/webdoo_motion/static/lib/webdoo_motion.js";
let libPromise = null;

function loadLib() {
    libPromise ||= import(LIB_URL);
    return libPromise;
}

export class WebdooMotionBackground extends Interaction {
    static selector = "[data-webdoo-motion]";

    async willStart() {
        if (!this.el.dataset.webdooMotion || !("IntersectionObserver" in window)) {
            return;
        }
        try {
            this.lib = await this.waitFor(loadLib());
        } catch {
            this.lib = null; // the block keeps its normal background
        }
    }

    start() {
        if (!this.lib) {
            return;
        }
        const box = document.createElement("div");
        box.className = "o_webdoo_motion_canvas";
        box.setAttribute("contenteditable", "false");
        this.insert(box, this.el, "afterbegin");
        const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const destroy = this.lib.mount(box, {
            scene: this.el.dataset.webdooMotion,
            speed: parseFloat(this.el.dataset.webdooMotionSpeed) || 1,
            side: this.el.dataset.webdooMotionSide || "auto",
            textBottom: () => {
                // how far down the block its content goes (texts, buttons...)
                const box = this.el.getBoundingClientRect();
                let bottom = box.top;
                for (const child of this.el.querySelectorAll(".container > *, .container-fluid > *, .o_container_small > *")) {
                    bottom = Math.max(bottom, child.getBoundingClientRect().bottom);
                }
                return box.height ? (bottom - box.top) / box.height : 0;
            },
            still: reduced,
            colors: themeColors(this.el),
        });
        this.registerCleanup(destroy);
    }
}

registry.category("public.interactions").add("webdoo_motion.background", WebdooMotionBackground);
registry.category("public.interactions.edit").add("webdoo_motion.background", {
    Interaction: WebdooMotionBackground,
});
