import { rpc } from "@web/core/network/rpc";
import { redirect } from "@web/core/utils/urls";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/** Loads Wompi's card window only when both contracts are accepted. It submits the form by itself. */
export class WompiSaveCard extends Interaction {
    static selector = "form.o_wompi_save_form[data-widget-url]";
    dynamicContent = {
        "input[type='checkbox']": { "t-on-change": this.onChange },
    };

    start() {
        this.onChange();
    }

    onChange() {
        const accepted = [...this.el.querySelectorAll("input[type='checkbox']")].every((box) => box.checked);
        const widget = this.el.querySelector(".o_wompi_widget");
        widget.classList.toggle("d-none", !accepted);
        this.el.querySelector(".o_wompi_widget_hint").classList.toggle("d-none", accepted);
        if (accepted && !widget.childElementCount) {
            const script = document.createElement("script");
            script.src = this.el.dataset.widgetUrl;
            script.dataset.render = "button";
            script.dataset.widgetOperation = "tokenize";
            script.dataset.publicKey = this.el.dataset.publicKey;
            script.onerror = () => {
                widget.replaceChildren();
                this.el.querySelector(".o_wompi_widget_failed").classList.remove("d-none");
            };
            widget.appendChild(script);
        }
    }
}

/** Waits for the customer's bank or app, and shows the bank's own check when it asks for it. */
export class WompiWait extends Interaction {
    static selector = ".o_wompi_wait";

    start() {
        this.delay = 3000;
        this.ask();
    }

    async ask() {
        const { txId, accessToken, url } = this.el.dataset;
        try {
            const answer = await this.waitFor(
                rpc("/payment/wompi/save/status", { tx_id: parseInt(txId), access_token: accessToken }, { silent: true })
            );
            if (!answer.waiting) {
                redirect(url);
                return;
            }
            this.showBankCheck(answer);
        } catch {
            // The next try may work: what was started goes on without this page.
        }
        this.delay = Math.min(this.delay * 1.1, 15000);
        this.waitForTimeout(() => this.ask(), this.delay);
    }

    showBankCheck({ html, visible }) {
        const place = this.el.querySelector(".o_wompi_bank_check");
        place.classList.toggle("d-none", !html || !visible);
        if (html === this.shown) {
            return;
        }
        this.shown = html;
        place.replaceChildren();
        if (html) {
            const frame = document.createElement("iframe");
            // The bank's page cannot reach this one.
            frame.setAttribute("sandbox", "allow-forms allow-scripts");
            frame.title = this.el.querySelector(".lead").textContent;
            frame.srcdoc = html;
            place.appendChild(frame);
        }
    }
}

registry.category("public.interactions").add("payment_wompi_advanced.save_card", WompiSaveCard);
registry.category("public.interactions").add("payment_wompi_advanced.wait", WompiWait);
