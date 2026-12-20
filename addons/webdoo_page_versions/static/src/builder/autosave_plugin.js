// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Plugin } from "@html_editor/plugin";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { debounce } from "@web/core/utils/timing";

const PREFIX = "webdoo_draft:";
const MAX_AGE = 7 * 24 * 3600 * 1000;
const IDENTITY = ["oeModel", "oeId", "oeField", "oeXpath", "oeType"];

function keyOf(el) {
    return IDENTITY.map((name) => el.dataset[name] || "").join("|");
}

/**
 * Keeps the changes made in the editor in the browser until they are saved,
 * so that a closed tab, a crash or a lost connection does not lose the work.
 * When the editor opens on the same page again, the changes can be restored.
 */
export class WebdooAutosavePlugin extends Plugin {
    static id = "webdooAutosave";
    static dependencies = ["history", "savePlugin"];
    /** @type {import("plugins").BuilderResources} */
    resources = {
        on_editor_started_handlers: () => this.offerRestore(),
        on_pending_mutations_staged_handlers: () => this.keepSoon(),
        on_saved_handlers: () => this.forget(),
    };

    setup() {
        this.keepSoon = debounce(this.keep.bind(this), 1500);
        this.storageKey = `${PREFIX}${this.document.defaultView.location.pathname}`;
        this.restoring = false;
    }

    destroy() {
        // Leaving the editor (after saving, or discarding on purpose).
        this.keepSoon.cancel?.();
        this.forget();
        super.destroy();
    }

    keep() {
        if (this.restoring) {
            return;
        }
        const items = [...this.editable.querySelectorAll(".o_dirty[data-oe-model]")].map((el) => ({
            key: keyOf(el),
            html: el.innerHTML,
        }));
        try {
            if (items.length) {
                browser.localStorage.setItem(this.storageKey, JSON.stringify({ at: Date.now(), items }));
            } else {
                browser.localStorage.removeItem(this.storageKey);
            }
        } catch {
            // Storage full or disabled: nothing else to do.
        }
    }

    forget() {
        browser.localStorage.removeItem(this.storageKey);
    }

    read() {
        try {
            const draft = JSON.parse(browser.localStorage.getItem(this.storageKey) || "null");
            if (draft && Date.now() - draft.at < MAX_AGE && draft.items?.length) {
                return draft;
            }
        } catch {
            // Unreadable draft.
        }
        this.forget();
        return null;
    }

    offerRestore() {
        const draft = this.read();
        if (!draft) {
            return;
        }
        const when = new Date(draft.at).toLocaleString();
        const close = this.services.notification.add(
            _t("Changes made on this page on %s were not saved.", when),
            {
                title: _t("Unsaved changes"),
                type: "warning",
                sticky: true,
                buttons: [
                    {
                        name: _t("Restore them"),
                        primary: true,
                        onClick: () => {
                            this.restore(draft);
                            close();
                        },
                    },
                    {
                        name: _t("Discard"),
                        onClick: () => {
                            this.forget();
                            close();
                        },
                    },
                ],
            }
        );
    }

    restore(draft) {
        const byKey = new Map(draft.items.map((item) => [item.key, item.html]));
        this.restoring = true;
        let restored = 0;
        try {
            for (const el of this.editable.querySelectorAll("[data-oe-model]")) {
                const html = byKey.get(keyOf(el));
                if (html !== undefined && el.innerHTML !== html) {
                    el.innerHTML = html;
                    this.dependencies.savePlugin.setDirtyElement(el);
                    restored++;
                }
            }
            this.dependencies.history.commit();
        } finally {
            this.restoring = false;
        }
        this.keep();
        this.services.notification.add(
            restored
                ? _t("Your changes are back. Save them to publish them.")
                : _t("The page changed since then: nothing to restore."),
            { type: restored ? "success" : "info" }
        );
    }
}

registry.category("website-plugins").add(WebdooAutosavePlugin.id, WebdooAutosavePlugin);
