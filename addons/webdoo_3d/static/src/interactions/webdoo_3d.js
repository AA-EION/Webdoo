// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

// three.js and the scenes: one file, only fetched by pages that use it.
const LIB_URL = "/webdoo_3d/static/lib/webdoo_3d.min.js";
let libPromise = null;

function loadLib() {
    libPromise ||= import(LIB_URL);
    return libPromise;
}

function cssColor(style, name, fallback) {
    return style.getPropertyValue(name).trim() || fallback;
}

function luminance(color) {
    const m = color.match(/\d+(\.\d+)?/g);
    if (!m) {
        return 1;
    }
    const [r, g, b] = m.map(Number);
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
}

/** Background color actually shown behind an element. */
function backgroundOf(el) {
    for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
        const bg = getComputedStyle(node).backgroundColor;
        const alpha = bg.match(/rgba\([^)]*,\s*([\d.]+)\)/);
        if (bg && bg !== "transparent" && !(alpha && Number(alpha[1]) < 0.5)) {
            return bg;
        }
    }
    return "rgb(255, 255, 255)";
}

export class Webdoo3DBackground extends Interaction {
    static selector = "[data-webdoo3d]";

    async willStart() {
        if (!window.WebGLRenderingContext || !("IntersectionObserver" in window)) {
            return;
        }
        try {
            this.lib = await this.waitFor(loadLib());
        } catch {
            this.lib = null;  // the block keeps its normal background
        }
    }

    start() {
        if (!this.lib) {
            return;
        }
        const box = document.createElement("div");
        box.className = "o_webdoo_3d_canvas";
        box.setAttribute("contenteditable", "false");
        this.insert(box, this.el, "afterbegin");
        const root = getComputedStyle(document.documentElement);
        const bg = backgroundOf(this.el);
        const dark = luminance(bg) < 0.5;
        const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const destroy = this.lib.mount(box, {
            scene: this.el.dataset.webdoo3d,
            speed: parseFloat(this.el.dataset.webdoo3dSpeed) || 1,
            interactive: this.el.dataset.webdoo3dInteractive !== "false",
            still: reduced,
            colors: {
                bg,
                dark,
                a: cssColor(root, "--o-color-1", "#444444"),
                b: cssColor(root, "--o-color-2", "#888888"),
                c: dark ? cssColor(root, "--o-color-3", "#dddddd") : cssColor(root, "--o-color-5", "#222222"),
            },
        });
        this.registerCleanup(destroy);
    }
}

registry.category("public.interactions").add("webdoo_3d.background", Webdoo3DBackground);
registry.category("public.interactions.edit").add("webdoo_3d.background", {
    Interaction: Webdoo3DBackground,
});
