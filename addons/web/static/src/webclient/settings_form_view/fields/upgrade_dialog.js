import { Dialog } from "@web/core/dialog/dialog";

import { Component, t, useProps } from "@odoo/owl";

export class UpgradeDialog extends Component {
    static template = "web.UpgradeDialog";
    static components = { Dialog };
    props = useProps({
        close: t.function(),
    });
}
