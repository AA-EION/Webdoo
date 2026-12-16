// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class WebdooDashboard extends Component {
    static template = "webdoo_backend.Dashboard";
    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ data: null });
        onWillStart(async () => {
            this.state.data = await this.orm.call("webdoo.dashboard", "get_data", []);
        });
    }

    get trend() {
        const { views, views_before } = this.state.data.traffic;
        if (!views_before) {
            return null;
        }
        return Math.round(((views - views_before) / views_before) * 100);
    }

    open(xmlid, options = {}) {
        return this.action.doAction(xmlid, options);
    }

    editSite() {
        return this.action.doAction("website.website_preview");
    }

    openAiEngine() {
        return this.action.doAction("webdoo_ai.webdoo_ai_engine_setup_action");
    }
}

registry.category("actions").add("webdoo_dashboard", WebdooDashboard);
