// Webdoo: switch between the light and the dark color scheme. The choice is
// kept per browser in the color_scheme cookie, which the server reads to load
// the light or the dark asset bundle.
import { _t } from "@web/core/l10n/translation";
import { cookie } from "@web/core/browser/cookie";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";

export function colorSchemeItem() {
    const isDark = cookie.get("color_scheme") === "dark";
    return {
        type: "switch",
        id: "color_scheme",
        description: _t("Dark mode"),
        isChecked: isDark,
        callback: () => {
            cookie.set("color_scheme", isDark ? "light" : "dark");
            browser.location.reload();
        },
        sequence: 55,
    };
}

registry.category("user_menuitems").add("color_scheme", colorSchemeItem);
