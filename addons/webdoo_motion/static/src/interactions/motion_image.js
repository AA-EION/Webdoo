// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { luminance, prefersReducedMotion, themeColors } from "./motion_utils";

// Image effects: "tilt" leans the image towards the pointer, "duotone" maps
// the image onto two theme colors with an SVG filter. The filter lives in a
// hidden <svg> at the end of the body, outside the editable page, and the
// image only carries a data attribute, so nothing about it is saved.

const FILTER_ID = "o_webdoo_duotone";

function channels(color) {
    const probe = document.createElement("span");
    probe.style.color = color;
    document.body.appendChild(probe);
    const rgb = getComputedStyle(probe).color.match(/\d+(\.\d+)?/g).slice(0, 3).map((v) => Number(v) / 255);
    probe.remove();
    return rgb;
}

function ensureDuotoneFilter(el) {
    if (document.getElementById(FILTER_ID)) {
        return;
    }
    const colors = themeColors(el);
    // shadows in the darkest theme color, highlights in the lighter accent
    const accents = [...colors.accents].sort((x, y) => luminance(y) - luminance(x));
    const shadow = channels(colors.ink);
    const highlight = channels(luminance(accents[0]) > 0.35 ? accents[0] : colors.light);
    const table = (i) => `${shadow[i].toFixed(3)} ${highlight[i].toFixed(3)}`;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.style.position = "absolute";
    svg.innerHTML = `<filter id="${FILTER_ID}" color-interpolation-filters="sRGB">
        <feColorMatrix type="matrix" values="0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0 0 0 1 0"/>
        <feComponentTransfer>
            <feFuncR type="table" tableValues="${table(0)}"/>
            <feFuncG type="table" tableValues="${table(1)}"/>
            <feFuncB type="table" tableValues="${table(2)}"/>
        </feComponentTransfer>
    </filter>`;
    document.body.appendChild(svg);
    // the rule is added here and not in the SCSS: in a stylesheet, url(#id)
    // would point into the stylesheet's own file instead of this page
    const style = document.createElement("style");
    style.textContent = `img[data-webdoo-image-effect="duotone"] { filter: url(#${FILTER_ID}); }`;
    document.head.appendChild(style);
}

export class WebdooImageDuotone extends Interaction {
    static selector = "img[data-webdoo-image-effect='duotone']";

    start() {
        ensureDuotoneFilter(this.el);
    }
}

export class WebdooImageTilt extends Interaction {
    static selector = "img[data-webdoo-image-effect='tilt']";

    setup() {
        this.enabled = !prefersReducedMotion() && window.matchMedia("(hover: hover)").matches;
    }

    start() {
        if (!this.enabled) {
            return;
        }
        const el = this.el;
        this.addListener(el, "pointermove", (ev) => {
            const box = el.getBoundingClientRect();
            const x = (ev.clientX - box.left) / box.width - 0.5;
            const y = (ev.clientY - box.top) / box.height - 0.5;
            el.style.setProperty("--webdoo-tilt-x", `${(-y * 12).toFixed(2)}deg`);
            el.style.setProperty("--webdoo-tilt-y", `${(x * 12).toFixed(2)}deg`);
        });
        this.addListener(el, "pointerleave", () => this.reset());
        this.registerCleanup(() => this.reset());
    }

    reset() {
        this.el.style.removeProperty("--webdoo-tilt-x");
        this.el.style.removeProperty("--webdoo-tilt-y");
    }
}

registry.category("public.interactions").add("webdoo_motion.image_duotone", WebdooImageDuotone);
registry.category("public.interactions.edit").add("webdoo_motion.image_duotone", {
    Interaction: WebdooImageDuotone,
});
registry.category("public.interactions").add("webdoo_motion.image_tilt", WebdooImageTilt);
