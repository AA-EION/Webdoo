// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
// Analítica sin cookies: una sola petición por página vista, nada en el navegador.
(function () {
    "use strict";
    const doc = document.documentElement;
    if (
        !navigator.sendBeacon ||
        document.visibilityState === "prerender" ||
        window.location.pathname.startsWith("/@/") ||  // vista previa del editor
        window.self !== window.top ||                  // iframes (editor, previews)
        doc.dataset.editable === "1" ||
        navigator.webdriver
    ) {
        return;
    }
    const send = () => {
        const params = new URLSearchParams(window.location.search);
        const body = new URLSearchParams({
            p: window.location.pathname,
            r: document.referrer || "",
            w: String(window.screen.width || 0),
            s: params.get("utm_source") || params.get("ref") || "",
            m: params.get("utm_medium") || "",
            c: params.get("utm_campaign") || "",
        });
        navigator.sendBeacon("/webdoo/analytics/hit", body);
    };
    if (document.readyState === "complete") {
        send();
    } else {
        window.addEventListener("load", send, { once: true });
    }
})();
