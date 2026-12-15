// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
// Screenshots of the themes from their configurator preview (static/description/preview.html):
//   node tools/webdoo/theme_screenshots.js [theme_x ...]   (default: Webdoo themes without a screenshot)
// Writes <slug>_screenshot.webp (whole page, 720 wide like the Odoo themes, for the theme list) and <slug>_description.webp
// (top of the page, 1280 wide) next to preview.html. The preview is painted with
// the theme's first palette; static files are read from this repository, no server.
const fs = require("fs");
const path = require("path");
const { launch, preparePage, THEMES } = require("./theme_preview_page");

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
    const browser = await launch();
    const page = await browser.newPage({ viewport: { width: 1280, height: 960 } });
    const open = await preparePage(page);
    for (const name of names) {
        const slug = name.replace(/^theme_/, "");
        const dir = path.join(THEMES, name, "static/description");
        await open(name);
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
