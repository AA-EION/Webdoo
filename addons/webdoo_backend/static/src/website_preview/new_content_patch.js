// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import {
    MODULE_STATUS,
    NewContentSystrayItem,
} from "@website/client_actions/website_preview/new_content_systray_item";
import { patch } from "@web/core/utils/patch";

// The "New" menu of the website offers to install apps that Webdoo does not
// ship (Job Position, Live Chat Widget). Hovering or clicking them failed,
// because the app is not in the apps list. Offer only the apps that exist.
patch(NewContentSystrayItem.prototype, {
    get sortedNewContentElements() {
        return super.sortedNewContentElements.filter(
            ({ status, moduleName }) =>
                status !== MODULE_STATUS.NOT_INSTALLED || !!this.modulesInfo?.[moduleName]
        );
    },
});
