// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { prefersReducedMotion } from "./motion_utils";

// Text effects of the Animation option. The website's own animation decides
// when an element appears (it adds "o_animating"); these effects then play on
// the element's text and always put the original text back. They only run on
// the public site, never while editing, so the saved page is never touched.

const GLYPHS = "!<>-_\\/[]{}=+*^?#01ABCDEFabcdef";

function textNodes(el) {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
        acceptNode: (node) => (node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT),
    });
    const nodes = [];
    while (walker.nextNode()) {
        nodes.push(walker.currentNode);
    }
    return nodes;
}

function duration(el) {
    const seconds = parseFloat(getComputedStyle(el).animationDuration) || 1;
    return Math.min(Math.max(seconds, 0.4), 6) * 1000;
}

/** Characters settle from left to right while the rest keep changing. */
function decode(el, frame) {
    const nodes = textNodes(el).map((node) => ({ node, text: node.nodeValue }));
    const total = nodes.reduce((sum, { text }) => sum + text.length, 0);
    const time = duration(el);
    const start = performance.now();
    let last = 0;
    const tick = (now) => {
        const t = Math.min(1, (now - start) / time);
        if (now - last > 45 || t === 1) {
            last = now;
            let index = 0;
            const settled = Math.floor(t * t * (3 - 2 * t) * total);
            for (const item of nodes) {
                let out = "";
                for (const ch of item.text) {
                    out += index < settled || /\s/.test(ch) ? ch : GLYPHS[Math.floor(Math.random() * GLYPHS.length)];
                    index++;
                }
                item.node.nodeValue = out;
            }
        }
        if (t < 1) {
            frame.id = requestAnimationFrame(tick);
        }
    };
    frame.id = requestAnimationFrame(tick);
    return () => nodes.forEach(({ node, text }) => (node.nodeValue = text));
}

/** Letters appear one by one behind a caret; the line never changes length. */
function typewriter(el, frame) {
    const caret = getComputedStyle(el).color;
    const nodes = textNodes(el).map((node) => {
        const rest = document.createElement("span");
        rest.className = "o_webdoo_typewriter_rest";
        rest.setAttribute("aria-hidden", "true");
        rest.style.borderColor = caret;
        node.after(rest);
        return { node, text: node.nodeValue, rest };
    });
    const total = nodes.reduce((sum, { text }) => sum + text.length, 0);
    const time = duration(el);
    const start = performance.now();
    const tick = (now) => {
        const t = Math.min(1, (now - start) / time);
        let left = Math.floor(t * total);
        for (const item of nodes) {
            const shown = Math.max(0, Math.min(item.text.length, left));
            left -= item.text.length;
            item.node.nodeValue = item.text.slice(0, shown);
            item.rest.textContent = item.text.slice(shown);
            item.rest.classList.toggle("o_webdoo_typewriter_caret", shown > 0 && shown < item.text.length);
        }
        if (t < 1) {
            frame.id = requestAnimationFrame(tick);
        } else {
            restore();
        }
    };
    const restore = () => {
        for (const { node, text, rest } of nodes) {
            node.nodeValue = text;
            rest.remove();
        }
    };
    frame.id = requestAnimationFrame(tick);
    return restore;
}

const EFFECTS = { o_anim_decode: decode, o_anim_typewriter: typewriter };

export class WebdooMotionText extends Interaction {
    static selector = ".o_animate.o_anim_decode, .o_animate.o_anim_typewriter";

    setup() {
        this.frame = { id: null };
        this.restore = null;
    }

    start() {
        if (prefersReducedMotion()) {
            return;
        }
        const name = Object.keys(EFFECTS).find((cls) => this.el.classList.contains(cls));
        let wasAnimating = false;
        const check = () => {
            const animating = this.el.classList.contains("o_animating");
            if (animating && !wasAnimating) {
                this.stop();
                this.restore = EFFECTS[name](this.el, this.frame);
            }
            wasAnimating = animating;
        };
        const observer = new MutationObserver(check);
        observer.observe(this.el, { attributes: true, attributeFilter: ["class"] });
        check();
        this.registerCleanup(() => {
            observer.disconnect();
            this.stop();
        });
    }

    stop() {
        cancelAnimationFrame(this.frame.id);
        this.restore?.();
        this.restore = null;
    }
}

registry.category("public.interactions").add("webdoo_motion.text", WebdooMotionText);
