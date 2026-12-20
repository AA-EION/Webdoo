// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.

export function luminance(color) {
    const text = String(color).trim();
    let channels = null;
    if (text.startsWith("#")) {
        // (a hex color must be read first: its digits look like rgb() numbers)
        let hex = text.slice(1);
        if (hex.length === 3) {
            hex = [...hex].map((ch) => ch + ch).join("");
        }
        channels = [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
    } else {
        const m = text.match(/\d+(\.\d+)?/g);
        channels = m && m.length >= 3 ? m.slice(0, 3).map(Number) : null;
    }
    if (!channels || channels.some(Number.isNaN)) {
        return 1;
    }
    const [r, g, b] = channels;
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
}

/** Background color actually shown behind an element. */
export function backgroundOf(el) {
    for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
        const bg = getComputedStyle(node).backgroundColor;
        const alpha = bg.match(/rgba\([^)]*,\s*([\d.]+)\)/);
        if (bg && bg !== "transparent" && !(alpha && Number(alpha[1]) < 0.5)) {
            return bg;
        }
    }
    return "rgb(255, 255, 255)";
}

/** The theme palette, seen from an element: which colors read on its background. */
export function themeColors(el) {
    const root = getComputedStyle(document.documentElement);
    const css = (name, fallback) => root.getPropertyValue(name).trim() || fallback;
    const bg = backgroundOf(el);
    const dark = luminance(bg) < 0.5;
    // the block's own text color: always readable on its background
    const c = getComputedStyle(el).color || (dark ? "#dddddd" : "#222222");
    // an accent too close to the block's background would not show: the
    // drawing then uses the block's text color instead
    const bgLum = luminance(bg);
    const ratio = (color) => {
        const [x, y] = [luminance(color), bgLum].sort((m, n) => n - m);
        return (x + 0.05) / (y + 0.05);
    };
    // a different hue shows even at the same lightness (rose on leaf green)
    const channels = (color) => {
        const m = String(color).match(/\d+(\.\d+)?/g);
        if (String(color).trim().startsWith("#")) {
            const hex = String(color).trim().slice(1);
            return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
        }
        return m ? m.slice(0, 3).map(Number) : [128, 128, 128];
    };
    const distance = (color) => {
        const [p, q] = [channels(color), channels(bg)];
        return Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
    };
    // an accent that does not show is pulled towards the text color, so it
    // keeps a trace of its hue instead of turning into plain text color
    const visible = (color) => {
        if (ratio(color) >= 1.5 || distance(color) >= 110) {
            return color;
        }
        const [p, q] = [channels(color), channels(c)];
        return `rgb(${p.map((v, i) => Math.round(v + (q[i] - v) * 0.6)).join(", ")})`;
    };
    return {
        bg,
        dark,
        a: visible(css("--o-color-1", "#444444")),
        b: visible(css("--o-color-2", "#888888")),
        c,
        accents: [css("--o-color-1", "#444444"), css("--o-color-2", "#888888")],
        light: css("--o-color-3", "#eeeeee"),
        ink: css("--o-color-5", "#222222"),
    };
}

export function prefersReducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
