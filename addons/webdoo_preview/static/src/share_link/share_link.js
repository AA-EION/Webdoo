// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { Component, t, useProps } from "@odoo/owl";
import { CopyButton } from "@web/core/copy_button/copy_button";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

/** Dialog with an address where a visitor sees the current page. */
export class ShareLinkDialog extends Component {
    static template = "webdoo_preview.ShareLinkDialog";
    static components = { CopyButton, Dialog };
    props = useProps({ close: t.function(), link: t.object() });

    title = _t("Copy viewing link");
    copied = _t("Copied");
    copy = _t("Copy");

    get explanation() {
        const { link } = this.props;
        if (link.public) {
            return _t("This page is public: this is its normal address.");
        }
        return _t(
            "Anyone with this link sees this page as a visitor would, for %(minutes)s minutes and up to %(openings)s openings. It gives access to nothing else. You can cancel it in Site > Viewing links.",
            { minutes: link.minutes, openings: link.openings }
        );
    }
}

registry.category("website_custom_menus").add("webdoo_preview.menu_share_link", {
    openWidget: async ({ website, orm, dialog }) => {
        const { mainObject, lang } = website.currentWebsite.metadata;
        const link = await orm.call("webdoo.preview.link", "share", [mainObject.model, mainObject.id], {
            lang: lang || null,
        });
        dialog.add(ShareLinkDialog, { link });
    },
    isDisplayed: (env) => !!env.services.website.currentWebsite?.metadata.mainObject,
});
