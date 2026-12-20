import { registry } from "@web/core/registry";
import { stepUtils } from "@web_tour/tour_utils";

registry.category("web_tour.tours").add("discuss_configuration_tour", {
    steps: () => [
        stepUtils.showAppsMenuItem(),
        {
            trigger: '.o_app[data-menu-xmlid="mail.menu_root_discuss"]',
            run: "click",
        },
        {
            trigger: ".o_main_navbar button:text('Configuration')",
            run: "click",
        },
        {
            trigger: ".dropdown-menu .dropdown-header:text('User Settings')",
        },
        {
            trigger: ".dropdown-menu .dropdown-item:text('Notifications')",
            run: "click",
        },
        {
            trigger: "button:text('All Messages')",
            run: "click",
        },
        {
            trigger: "button:text('Mentions Only')",
            run: "click",
        },
        {
            trigger: "button:text('Nothing')",
            run: "click",
        },
        {
            trigger: ".modal-header button[aria-label='Close']",
            run: "click",
        },
        {
            trigger: ".o_main_navbar button:text('Configuration')",
            run: "click",
        },
        {
            trigger: ".dropdown-menu a:text('Settings')",
            expectUnloadPage: true,
            run: "click",
        },
        {
            trigger: "#discuss_setting",
        },
    ],
});
