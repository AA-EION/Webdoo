// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Component, signal, t, useProps } from "@odoo/owl";
import { Plugin } from "@html_editor/plugin";
import { toolbarButtonProps } from "@html_editor/main/toolbar/toolbar";
import { useDropdownAutoVisibility } from "@html_editor/toolbar_dropdown_hook";
import { isContentEditable } from "@html_editor/utils/dom_info";
import { withSequence } from "@html_editor/utils/resource";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { WebdooAiDialog } from "./ai_dialog";
import { AI_ACTIONS, textToFragment } from "./ai_writer";

export class WebdooAiToolbarButton extends Component {
    static template = "webdoo_ai.AiToolbarButton";
    static components = { Dropdown, DropdownItem };
    props = useProps({ ...toolbarButtonProps, onSelected: t.function() });

    setup() {
        this.actions = AI_ACTIONS;
        this.menuRef = signal.ref();
        useDropdownAutoVisibility(this.env.overlayState, this.menuRef);
    }
}

/**
 * AI in the website editor, through the AI engine chosen in Webdoo (API key,
 * account or the agent connected by MCP): rewrite the selected text from the
 * toolbar, or write new text with the "/AI" command.
 */
export class WebdooAiPlugin extends Plugin {
    static id = "webdooAi";
    static dependencies = ["baseContainer", "selection", "history", "dom", "dialog", "split"];
    /** @type {import("plugins").EditorResources} */
    resources = {
        user_commands: [
            {
                id: "webdooAiWrite",
                title: _t("AI"),
                description: _t("Write text with AI"),
                icon: "edit_square",
                run: () => this.openDialog(),
                isAvailable: () => !!user.userId,
            },
        ],
        powerbox_categories: withSequence(5, { id: "webdoo_ai", name: _t("AI") }),
        powerbox_items: [{ categoryId: "webdoo_ai", commandId: "webdooAiWrite" }],
        toolbar_groups: withSequence(44, { id: "webdoo_ai" }),
        toolbar_items: [
            {
                id: "webdoo_ai",
                groupId: "webdoo_ai",
                description: _t("Rewrite with AI"),
                isAvailable: (selection) => !selection.isCollapsed && !!user.userId,
                isDisabled: this.cannotReplace.bind(this),
                Component: WebdooAiToolbarButton,
                props: {
                    onSelected: (action) => this.openDialog(action),
                },
            },
        ],
    };

    cannotReplace(selection = this.dependencies.selection.getEditableSelection()) {
        if (!selection.toString().replace(/\s+/g, "")) {
            return true;
        }
        return !!this.dependencies.selection
            .getTargetedNodes()
            .find((el) => this.dependencies.split.isUnsplittable(el) || !isContentEditable(el));
    }

    openDialog(action = null) {
        const selection = this.dependencies.selection.getEditableSelection();
        const originalText = selection.isCollapsed ? "" : selection.toString();
        const page = this.document.title || "";
        this.dependencies.dialog.addDialog(WebdooAiDialog, {
            originalText,
            page,
            instruction: action ? action.prompt : "",
            insert: (text) => {
                const container = this.dependencies.baseContainer.getDefaultNodeName();
                this.dependencies.dom.insert(textToFragment(text, this.document, container));
                this.dependencies.history.commit();
            },
        });
    }
}

registry.category("website-plugins").add(WebdooAiPlugin.id, WebdooAiPlugin);
