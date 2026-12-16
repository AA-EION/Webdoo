// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Component, onWillDestroy, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { askAI } from "./ai_writer";

/** Shows what the AI wrote, so that it can be inserted, retried or refined. */
export class WebdooAiDialog extends Component {
    static template = "webdoo_ai.AiDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        insert: t.function(),
        originalText: t.string().optional(""),
        instruction: t.string().optional(""),
        page: t.string().optional(""),
    });

    setup() {
        this.instruction = signal(this.props.instruction, { type: t.string() });
        this.result = signal("", { type: t.string() });
        this.state = proxy({ error: "", loading: false });
        this.pending = null;
        onWillDestroy(() => this.pending?.abort?.());
        if (this.props.instruction) {
            this.generate();
        }
    }

    get title() {
        return this.props.originalText ? _t("Rewrite with AI") : _t("Write with AI");
    }

    async generate() {
        if (!this.instruction().trim()) {
            return;
        }
        this.state.loading = true;
        this.state.error = "";
        try {
            this.pending = askAI({
                instruction: this.instruction(),
                text: this.props.originalText,
                page: this.props.page,
            });
            this.result.set((await this.pending).trim());
        } catch (error) {
            this.state.error = error?.data?.message || error?.message || _t("The AI engine did not answer.");
        } finally {
            this.state.loading = false;
            this.pending = null;
        }
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
            this.generate();
        }
    }

    confirm() {
        this.props.insert(this.result());
        this.props.close();
    }
}
