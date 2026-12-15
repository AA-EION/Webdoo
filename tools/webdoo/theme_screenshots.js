// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
// Screenshots of the themes from their configurator preview (static/description/preview.html):
//   node tools/webdoo/theme_screenshots.js [theme_x ...]   (default: Webdoo themes without a screenshot)
// Writes <slug>_screenshot.webp (whole page, 720 wide like the Odoo themes, for the theme list) and <slug>_description.webp
// (top of the page, 1280 wide) next to preview.html. The preview is painted with
// the theme's first palette; static files are read from this repository, no server.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "../..");
const THEMES = path.join(ROOT, "themes");
const ADDONS = [path.join(ROOT, "addons"), path.join(ROOT, "odoo/addons"), THEMES];
const ORIGIN = "http://webdoo-preview.local";
const MIME = { ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml", ".gif": "image/gif", ".woff2": "font/woff2", ".woff": "font/woff",
    ".css": "text/css", ".html": "text/html", ".js": "text/javascript" };

function firstPalette(name) {
    const scss = path.join(THEMES, name, "static/src/scss/primary_variables.scss");
    if (!fs.existsSync(scss)) return null;
    const text = fs.readFileSync(scss, "utf8");
    const slug = name.replace(/^theme_/, "");
    // the preview is laid out for a light palette: use the first light one
    const dark = new Set([...text.matchAll(/\$o-dark-color-palette-names, '([^']+)'/g)].map((m) => m[1]));
    let i = 1;
    while (dark.has(`${slug}-${i}`)) i++;
    const block = text.split(`'${slug}-${i}': (`)[1];
    if (!block) return null;
    const colors = {};
    for (const m of block.split(")")[0].matchAll(/'o-color-(\d)': (#[0-9a-fA-F]{3,8})/g)) colors[m[1]] = m[2];
    return colors;
}

// /web/image/website.<xmlid> -> static url, from the image library of website
const IMAGES = {};
for (const file of ["image_library.xml", "website_data.xml"]) {
    const xml = path.join(ROOT, "addons/website/data", file);
    if (!fs.existsSync(xml)) continue;
    const text = fs.readFileSync(xml, "utf8");
    for (const m of text.matchAll(/<record id="([^"]+)" model="ir.attachment">([\s\S]*?)<\/record>/g)) {
        const url = m[2].match(/<field name="url">([^<]+)<\/field>/);
        if (url) IMAGES[m[1].includes(".") ? m[1] : `website.${m[1]}`] = url[1];
    }
}

function localFile(urlPath) {
    const image = urlPath.match(/^\/web\/image\/([a-z_]+\.[a-z0-9_]+)/);
    if (image && IMAGES[image[1]]) urlPath = IMAGES[image[1]];
    const rel = decodeURIComponent(urlPath.split("?")[0]).replace(/^\/+/, "");
    for (const base of ADDONS) {
        const file = path.join(base, rel);
        if (file.startsWith(base) && fs.existsSync(file) && fs.statSync(file).isFile()) return file;
    }
    return null;
}

(async () => {
    let names = process.argv.slice(2);
    if (!names.length) {
        names = fs.readdirSync(THEMES).filter((n) => {
            const slug = n.replace(/^theme_/, "");
            const dir = path.join(THEMES, n, "static/description");
            const manifest = path.join(THEMES, n, "__manifest__.py");
            return fs.existsSync(path.join(dir, "preview.html")) &&
                fs.readFileSync(manifest, "utf8").includes("Issen Software Group") &&
                !fs.existsSync(path.join(dir, `${slug}_screenshot.webp`));
        });
    }
    // WebGL without a GPU, for the 3D backgrounds of webdoo_3d
    const browser = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"] });
    const page = await browser.newPage({ viewport: { width: 1280, height: 960 } });
    let current = null, colors = null;  // theme being shot and its palette
    const DEFAULT_SHAPE_COLORS = { 1: "#3AADAA", 2: "#7C6576", 3: "#F6F6F6", 4: "#FFFFFF", 5: "#383E45" };
    const paint = (svg, params) => {
        // what /html_editor/shape does on the server: default colors -> the colors asked for
        const map = {};
        for (const [k, v] of params) {
            const m = k.match(/^c([1-5])$/);
            if (!m) continue;
            const o = v.match(/^o-color-([1-5])$/);
            map[DEFAULT_SHAPE_COLORS[m[1]].toUpperCase()] = o ? (colors && colors[o[1]]) || v : v;
        }
        return svg.replace(/#[0-9A-Fa-f]{6}/g, (c) => map[c.toUpperCase()] || c);
    };
    await page.route("**/*", (route) => {
        const url = new URL(route.request().url());
        if (url.origin !== ORIGIN) return route.abort();  // nada sale a internet
        let m = url.pathname.match(/^\/html_editor\/shape\/([^/]+)\/(.+)$/);
        if (m) {
            const file = path.join(ROOT, "addons", m[1], "static/shapes", m[2]);
            if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: "" });
            return route.fulfill({ status: 200, contentType: "image/svg+xml",
                body: paint(fs.readFileSync(file, "utf8"), url.searchParams) });
        }
        m = url.pathname.match(/^\/html_editor\/image_shape\/website\.([^/]+)\/([^/]+)\/(.+)$/);
        if (m) {
            // the picture of the theme (or of the website library) inside the image shape
            const own = current && path.join(THEMES, current, "static/src/img", `${m[1]}.webp`);
            const img = own && fs.existsSync(own) ? own : localFile(IMAGES[`website.${m[1]}`] || "");
            const file = path.join(ROOT, "addons", m[2], "static/image_shapes", m[3]);
            if (!img || !fs.existsSync(file)) return route.fulfill({ status: 404, body: "" });
            const uri = `data:${MIME[path.extname(img).toLowerCase()]};base64,${fs.readFileSync(img).toString("base64")}`;
            let svg = paint(fs.readFileSync(file, "utf8"), url.searchParams);
            const size = svg.includes("data-forced-size") ? "" : 'width="100%" height="100%" ';
            svg = svg.replace(/<image ([^>]*?)xlink:href="([^>]*)>/, (tag, before, after) => {
                const ratio = tag.includes("preserveAspectRatio") ? "" : 'preserveAspectRatio="xMidYMid slice" ';
                return `<image ${size}${ratio}${before}xlink:href="${uri}${after}>`;
            });
            return route.fulfill({ status: 200, contentType: "image/svg+xml", body: svg });
        }
        const file = localFile(url.pathname);
        if (!file) return route.fulfill({ status: 404, body: "" });
        return route.fulfill({ status: 200, body: fs.readFileSync(file),
            contentType: MIME[path.extname(file).toLowerCase()] || "application/octet-stream" });
    });
    for (const name of names) {
        const slug = name.replace(/^theme_/, "");
        const dir = path.join(THEMES, name, "static/description");
        current = name;
        colors = firstPalette(name);
        await page.goto(`${ORIGIN}/${name}/static/description/preview.html`);

        if (colors) {
            // the preview was compiled with another palette: give each color combination
            // the text color of the theme (the one that contrasts best with its background)
            const lum = (hex) => { const v = hex.replace("#", "").match(/../g).map((x) => parseInt(x, 16) / 255);
                return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
            const text = (bg) => (Math.abs(lum(bg) - lum(colors[5])) > Math.abs(lum(bg) - lum(colors[4])) ? colors[5] : colors[4]);
            const cc = Object.entries({ 1: 4, 2: 3, 3: 2, 4: 1, 5: 5 }).map(([n, bg]) =>
                `--o-cc${n}-text: ${text(colors[bg])} !important; --o-cc${n}-headings: ${text(colors[bg])} !important;`).join("");
            await page.addStyleTag({ content: ":root{" +
                Object.entries(colors).map(([i, c]) => `--o-color-${i}: ${c} !important;`).join("") + cc + "}" });
        }
        // 3D backgrounds (webdoo_3d): one still frame, painted like the module does
        await page.evaluate(async () => {
            const blocks = document.querySelectorAll("[data-webdoo3d]");
            if (!blocks.length) return;
            const lib = await import("/webdoo_3d/static/lib/webdoo_3d.min.js");
            const lum = (c) => { const m = c.match(/\d+(\.\d+)?/g).map(Number); return (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255; };
            for (const el of blocks) {
                const style = getComputedStyle(el);
                const bg = style.backgroundColor;
                const dark = lum(bg) < 0.5;
                const v = (n) => style.getPropertyValue(n).trim();
                Object.assign(el.style, { position: "relative", isolation: "isolate", overflow: "hidden" });
                const box = document.createElement("div");
                box.style.cssText = "position:absolute;inset:0;z-index:-1;pointer-events:none";
                el.prepend(box);
                lib.mount(box, { scene: el.dataset.webdoo3d, still: true, time: 40, pointer: [0.25, 0.1],
                    colors: { bg, dark, a: v("--o-color-1"), b: v("--o-color-2"), c: dark ? v("--o-color-3") : v("--o-color-5") } });
            }
            await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
        });
        await page.waitForTimeout(1000);
        // [file, width of the image, longest height kept]
        for (const [file, width, height] of [[`${slug}_screenshot.webp`, 720, 3200], [`${slug}_description.webp`, 1280, 2400]]) {
            const png = await page.screenshot({ type: "png", fullPage: true });
            const webp = await page.evaluate(async ([b64, width, maxH]) => {
                const img = new Image();
                img.src = "data:image/png;base64," + b64;
                await img.decode();
                const scale = width / img.width;
                const c = document.createElement("canvas");
                c.width = width;
                c.height = Math.min(Math.round(img.height * scale), maxH);
                const ctx = c.getContext("2d");
                ctx.imageSmoothingQuality = "high";
                ctx.drawImage(img, 0, 0, width, img.height * scale);
                return c.toDataURL("image/webp", 0.8).split(",")[1];
            }, [png.toString("base64"), width, height]);
            fs.writeFileSync(path.join(dir, file), Buffer.from(webp, "base64"));
        }
        console.log("screenshot", name);
    }
    await browser.close();
})();
