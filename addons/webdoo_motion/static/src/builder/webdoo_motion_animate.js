// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { AnimateOption } from "@website/builder/plugins/options/animate_option";
import { AnimateOptionPlugin } from "@website/builder/plugins/options/animate_option_plugin";

// New effects in the Animation option of texts, images, columns, buttons and
// cards. Blur and Wipe are pure CSS; Decode and Typewriter are played on the
// text by the "webdoo_motion.text" interaction, so they only run on appearance.
const NO_DIRECTION = ["o_anim_blur_in", "o_anim_decode", "o_anim_typewriter"];

patch(AnimateOptionPlugin.prototype, {
    getEffectsItems(isActiveItem) {
        const items = super.getEffectsItems(...arguments);
        const isOnAppearance = () => isActiveItem?.("animation_on_appearance_opt");
        return [
            ...items,
            { className: "o_anim_blur_in", label: _t("Blur in") },
            { className: "o_anim_wipe_in", label: _t("Wipe"), directionClass: "o_anim_from_left" },
            { className: "o_anim_decode", label: _t("Decode"), check: isOnAppearance },
            { className: "o_anim_typewriter", label: _t("Typewriter"), check: isOnAppearance },
        ];
    },
});

patch(AnimateOption.prototype, {
    get limitedEffects() {
        return [...super.limitedEffects, ...NO_DIRECTION];
    },
});
