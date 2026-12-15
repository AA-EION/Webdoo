// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
// Visual check of the themes on their configurator preview, in every palette of
// the theme and at desktop and phone widths:
//   node tools/webdoo/theme_qa.js [theme_x ...]   (default: the Webdoo themes)
//   QA_JSON=report.json  also writes every finding as JSON
//   QA_SITES=sites.json  checks real websites instead ([{theme, palette, url}], see
//                        theme_qa.py, which builds them: the preview is compiled with
//                        another palette, so its link and button colors are not the
//                        ones a site gets; use theme_qa.py for the real verdict)
// Two checks, printed per theme, exit code 1 if anything is found:
// - contrast: the text is hidden, the page is painted, and the pixels behind each
//   line of text are compared with its color. The darkest or lightest tenth of
//   those pixels must still reach WCAG AA (4.5:1, or 3:1 for large text), so text
//   over a photograph, a shape or a 3D scene counts the parts that are hard to read.
// - overlap: a line of text drawn right on a picture (<img>). Text on a card laid
//   over a picture is fine, and so is text on a section background picture or a
//   3D scene: the contrast check covers those.
// - shape: a background shape of the builder (o_we_shape) passes under a line of
//   text (the page is painted again without the shapes and compared).
const fs = require("fs");
const path = require("path");
const { launch, preparePage, palettes, THEMES } = require("./theme_preview_page");

const VIEWPORTS = [["desktop", 1280, 960], ["phone", 390, 844]];

function webdooThemes() {
    return fs.readdirSync(THEMES).filter((n) => {
        const manifest = path.join(THEMES, n, "__manifest__.py");
        return fs.existsSync(path.join(THEMES, n, "static/description/preview.html")) &&
            fs.readFileSync(manifest, "utf8").includes("Issen Software Group");
    }).sort();
}

// In the page: every visible line of text, with its color and size.
function collectText() {
    const items = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const path = (el) => {
        const parts = [];
        for (let e = el; e && e !== document.body && parts.length < 4; e = e.parentElement) {
            const section = e.dataset && e.dataset.snippet;
            parts.unshift(section ? `[${section}]` : e.tagName.toLowerCase() + (e.classList[0] ? "." + e.classList[0] : ""));
            if (section) break;
        }
        return parts.join(" > ");
    };
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const text = node.textContent.replace(/\s+/g, " ").trim();
        if (text.length < 2) continue;
        const el = node.parentElement;
        if (!el || el.closest("script,style,noscript,.d-none,[aria-hidden=true],.o_we_shape,.dropdown-menu,.modal,.offcanvas,.o_header_mobile,.o_skip_to_content,.visually-hidden")) continue;
        const style = getComputedStyle(el);
        if (style.visibility === "hidden" || style.display === "none") continue;
        let hidden = false;
        for (let e = el; e; e = e.parentElement) if (parseFloat(getComputedStyle(e).opacity) < 0.05) hidden = true;
        if (hidden) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        const rects = [...range.getClientRects()].filter((r) => r.width > 2 && r.height > 4)
            .map((r) => ({ x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height }));
        if (!rects.length) continue;
        const size = parseFloat(style.fontSize);
        const bold = parseInt(style.fontWeight) >= 700;
        items.push({ el, text: text.slice(0, 60), where: path(el), color: style.color, rects,
            large: size >= 24 || (bold && size >= 18.66) });
    }
    // pictures: text may sit on a card placed over a picture, not on the picture
    const pictures = [...document.querySelectorAll("img")].filter((e) => {
        const r = e.getBoundingClientRect();
        return r.width > 24 && r.height > 24 && getComputedStyle(e).visibility !== "hidden";
    });
    const opaque = (e) => { const m = getComputedStyle(e).backgroundColor.match(/[\d.]+/g);
        return m && (m.length < 4 || +m[3] >= 0.7); };
    for (const item of items) {
        for (const img of pictures) {
            const r = img.getBoundingClientRect();
            const box = { x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height };
            const hit = item.rects.some((t) => Math.min(t.x + t.w, box.x + box.w) - Math.max(t.x, box.x) > 4 &&
                Math.min(t.y + t.h, box.y + box.h) - Math.max(t.y, box.y) > t.h * 0.4);
            if (!hit) continue;
            let onCard = false;
            for (let e = item.el; e && !e.contains(img); e = e.parentElement) if (opaque(e)) onCard = true;
            if (!onCard) item.over = "img";
        }
        delete item.el;
    }
    return { items };
}

// In the page: contrast of each item against the pixels behind it (text hidden).
async function measure([png, withShapes, bare, items]) {
    const load = async (b64) => {
        const img = new Image();
        img.src = "data:image/png;base64," + b64;
        await img.decode();
        const canvas = document.createElement("canvas");
        canvas.width = img.width;
        canvas.height = img.height;
        const context = canvas.getContext("2d", { willReadFrequently: true });
        context.drawImage(img, 0, 0);
        return [canvas, context];
    };
    const [c, ctx] = await load(png);
    // the same page without the background shapes: where they differ, a shape
    // passes under the text
    const [, shapeCtx] = await load(withShapes);
    const [, bareCtx] = await load(bare);
    const lin = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    const L = (r, g, b) => 0.2126 * lin(r / 255) + 0.7152 * lin(g / 255) + 0.0722 * lin(b / 255);
    const ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    return items.map((item) => {
        const m = item.color.match(/[\d.]+/g).map(Number);
        const alpha = m.length > 3 ? m[3] : 1;
        const bgL = [];
        let r = 0, g = 0, b = 0, shaped = 0;
        for (const rect of item.rects) {
            const x0 = Math.max(0, Math.round(rect.x)), y0 = Math.max(0, Math.round(rect.y));
            const w = Math.min(c.width - x0, Math.round(rect.w)), h = Math.min(c.height - y0, Math.round(rect.h));
            if (w <= 0 || h <= 0) continue;
            const data = ctx.getImageData(x0, y0, w, h).data;
            const shaped_ = shapeCtx.getImageData(x0, y0, w, h).data;
            const plain = bareCtx.getImageData(x0, y0, w, h).data;
            const step = Math.max(1, Math.floor(Math.sqrt((w * h) / 400)));
            for (let y = 0; y < h; y += step) {
                for (let x = 0; x < w; x += step) {
                    const i = (y * w + x) * 4;
                    bgL.push(L(data[i], data[i + 1], data[i + 2]));
                    if (Math.abs(shaped_[i] - plain[i]) + Math.abs(shaped_[i + 1] - plain[i + 1]) + Math.abs(shaped_[i + 2] - plain[i + 2]) > 40) shaped++;
                    r += data[i]; g += data[i + 1]; b += data[i + 2];
                }
            }
        }
        if (!bgL.length) return null;
        const n = bgL.length;
        // the text color blended on the average background, when it is translucent
        const t = [0, 1, 2].map((k) => m[k] * alpha + [r, g, b][k] / n * (1 - alpha));
        const textL = L(...t);
        const ratios = bgL.map((l) => ratio(textL, l)).sort((a, b2) => a - b2);
        return { worst: ratios[Math.floor(n * 0.1)], median: ratios[Math.floor(n / 2)], shaped: shaped / n };
    });
}

(async () => {
    const names = process.argv.slice(2).length ? process.argv.slice(2) : webdooThemes();
    const sites = process.env.QA_SITES && JSON.parse(fs.readFileSync(process.env.QA_SITES, "utf8"));
    const targets = sites ? sites.filter((s) => !process.argv.slice(2).length || names.includes(s.theme))
        : names.flatMap((name) => palettes(name).map((palette) => ({ theme: name, palette: palette.name, palette_spec: palette })));
    const browser = await launch();
    const findings = [];
    for (const [label, width, height] of VIEWPORTS) {
        const page = await browser.newPage({ viewport: { width, height } });
        const open = sites ? null : await preparePage(page);
        if (sites) {
            // nothing leaves the machine
            await page.route("**/*", (route) => (/^https?:\/\/[^/]*localhost[:/]/.test(route.request().url()) ? route.continue() : route.abort()));
        }
        for (const target of targets) {
            const name = target.theme, palette = { name: target.palette };
            {
                if (sites) {
                    await page.goto(target.url, { waitUntil: "networkidle", timeout: 180000 });
                    // still frame of the 3D scenes, and no animation on scroll
                    await page.addStyleTag({ content: "*{animation:none!important;transition:none!important}" +
                        ".o_animate{visibility:visible!important;opacity:1!important;transform:none!important}" });
                    await page.waitForTimeout(1500);
                } else {
                    await open(name, target.palette_spec);
                }
                const { items } = await page.evaluate(collectText);
                await page.addStyleTag({ content: "*, *::before, *::after { color: transparent !important;" +
                    " -webkit-text-fill-color: transparent !important; text-shadow: none !important;" +
                    " text-decoration-color: transparent !important; caret-color: transparent !important; }" });
                const png = (await page.screenshot({ type: "png", fullPage: true })).toString("base64");
                // shapes: two paintings without the 3D scenes (they move between them)
                const still = await page.addStyleTag({ content: "canvas { visibility: hidden !important; }" });
                const withShapes = (await page.screenshot({ type: "png", fullPage: true })).toString("base64");
                const shapes = await page.addStyleTag({ content: ".o_we_shape { display: none !important; }" });
                const bare = (await page.screenshot({ type: "png", fullPage: true })).toString("base64");
                await shapes.evaluate((el) => el.remove());
                await still.evaluate((el) => el.remove());
                const results = await page.evaluate(measure, [png, withShapes, bare, items]);
                items.forEach((item, i) => {
                    const res = results[i];
                    const need = item.large ? 3 : 4.5;
                    const base = { theme: name, palette: palette.name, viewport: label, text: item.text, where: item.where };
                    if (res && res.worst < need) {
                        findings.push({ ...base, check: "contrast", worst: +res.worst.toFixed(2),
                            median: +res.median.toFixed(2), need });
                    }
                    if (res && res.shaped > 0.03) findings.push({ ...base, check: "shape", share: +res.shaped.toFixed(2) });
                    if (item.over) findings.push({ ...base, check: "overlap", over: item.over });
                });
            }
        }
        await page.close();
    }
    await browser.close();
    // one line per problem: the same text in several palettes or widths is grouped
    const groups = new Map();
    for (const f of findings) {
        const key = [f.theme, f.check, f.where, f.text].join("|");
        if (!groups.has(key)) groups.set(key, { ...f, cases: [] });
        groups.get(key).cases.push(`${f.palette}/${f.viewport}${f.worst ? ` ${f.worst}:1` : ""}`);
    }
    let theme = null;
    for (const g of [...groups.values()].sort((a, b) => a.theme.localeCompare(b.theme))) {
        if (g.theme !== theme) console.log(`\n${theme = g.theme}`);
        const what = { contrast: `contrast < ${g.need}:1`, overlap: `covers <${g.over}>`, shape: "shape under text" }[g.check];
        console.log(`  ${what}  "${g.text}"  ${g.where}  [${g.cases.join(", ")}]`);
    }
    console.log(`\n${groups.size} problems in ${new Set(findings.map((f) => f.theme)).size} of ${names.length} themes`);
    if (process.env.QA_JSON) fs.writeFileSync(process.env.QA_JSON, JSON.stringify(findings, null, 1));
    process.exit(groups.size ? 1 : 0);
})();
