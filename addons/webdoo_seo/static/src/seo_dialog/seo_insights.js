// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Component, onWillStart, proxy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";
import { OptimizeSEODialog, seoContext } from "@website/components/dialog/seo";

/**
 * "Content analysis" section of the Optimize SEO dialog: what the dialog does
 * not check yet (keyphrase placement and density, length, readability, links,
 * structured data and, with webdoo_aeo, answer engines). The analysis runs on
 * the server, the same one agents get through MCP.
 */
export class WebdooSeoInsights extends Component {
    static template = "webdoo_seo.SeoInsights";

    setup() {
        this.website = useService("website");
        this.seoContext = proxy(seoContext);
        this.state = proxy({ loading: true, result: null, error: false });
        onWillStart(() => this.analyze());
    }

    get object() {
        const { mainObject, seoObject } = this.website.currentWebsite.metadata;
        return seoObject || mainObject;
    }

    get groups() {
        const labels = {
            keyphrase: _t("Focus keyphrase"),
            meta: _t("Title and description"),
            readability: _t("Readability"),
            links: _t("Links"),
            aeo: _t("Answer engines (AI search)"),
        };
        const groups = [];
        for (const check of this.state.result?.checks || []) {
            let group = groups.find((g) => g.key === check.group);
            if (!group) {
                group = { key: check.group, label: labels[check.group] || check.group, checks: [] };
                groups.push(group);
            }
            group.checks.push(check);
        }
        return groups;
    }

    async analyze() {
        this.state.loading = true;
        try {
            this.state.result = await rpc("/webdoo_seo/insights", {
                res_model: this.object.model,
                res_id: this.object.id,
                keyphrase: this.seoContext.keywords[0] || "",
            });
            this.state.error = false;
        } catch {
            this.state.error = true;
        }
        this.state.loading = false;
    }
}

OptimizeSEODialog.components = { ...OptimizeSEODialog.components, WebdooSeoInsights };
