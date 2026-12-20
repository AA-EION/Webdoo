import { describe, expect, test } from "@odoo/hoot";
import {
    click,
    contains,
    defineMailModels,
    openDiscuss,
    patchUiSize,
    SIZES,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import { makeRecordFieldLocalId } from "@mail/model/misc";
import { toRawValue } from "@mail/utils/common/local_storage";
import { Settings } from "@mail/core/common/settings_model";
import { DiscussApp } from "@mail/core/public_web/discuss_app/discuss_app_model";
import { getService, serverState } from "@web/../tests/web_test_helpers";

describe.current.tags("desktop");
defineMailModels();

test("message sound is 'off'", async () => {
    localStorage.setItem("mail.user_setting.message_sound", "false");
    await start();
    expect(serverState.serverVersion).toEqual([99, 9]);
    getService("action").doAction({
        tag: "mail.discuss_notification_settings_action",
        type: "ir.actions.client",
    });
    await contains("label:has(h5:contains('Message sound')) input:not(:checked)");
    const messageSoundKey = makeRecordFieldLocalId(Settings.localId(), "messageSound");
    expect(localStorage.getItem(messageSoundKey)).toBe(toRawValue(false));
    expect(localStorage.getItem("mail.user_setting.message_sound")).toBe(null);
});

test("message sound is 'off' (serverVersion with 'saas~' prefix)", async () => {
    // same test as above but testing with server version with `saas~` prefix that should be ignored and upgrade as expected.
    localStorage.setItem("mail.user_setting.message_sound", "false");
    await start({ serverVersion: ["saas~99", "9"] });
    expect(serverState.serverVersion).toEqual(["saas~99", "9"]);
    getService("action").doAction({
        tag: "mail.discuss_notification_settings_action",
        type: "ir.actions.client",
    });
    await contains("label:has(h5:contains('Message sound')) input:not(:checked)");
    const messageSoundKey = makeRecordFieldLocalId(Settings.localId(), "messageSound");
    expect(localStorage.getItem(messageSoundKey)).toBe(toRawValue(false));
    expect(localStorage.getItem("mail.user_setting.message_sound")).toBe(null);
});

test("show only video 'on'", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({ name: "test" });
    localStorage.setItem("mail_user_setting_show_only_video", "true");
    patchUiSize({ size: SIZES.SM });
    await start();
    await openDiscuss(channelId);
    expect(getService("mail.store").settings.showOnlyVideo).toBe(true);
    const showOnlyVideoKey = makeRecordFieldLocalId(Settings.localId(), "showOnlyVideo");
    expect(localStorage.getItem(showOnlyVideoKey)).toBe(toRawValue(true));
    expect(localStorage.getItem("mail_user_setting_show_only_video")).toBe(null);
});

test("member default open is 'off'", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({ name: "test" });
    localStorage.setItem("mail.user_setting.no_members_default_open", "true");
    await start();
    await openDiscuss(channelId);
    await contains(".o-mail-Thread:contains('Welcome to #test')");
    await contains(".o-mail-ActionList-button[title='Members']");
    await contains(".o-mail-ActionList-button[title='Members']:not(.active)");
    const isMemberPanelOpenByDefaultKey = makeRecordFieldLocalId(
        DiscussApp.localId(),
        "isMemberPanelOpenByDefault"
    );
    expect(localStorage.getItem(isMemberPanelOpenByDefaultKey)).toBe(toRawValue(false));
    expect(localStorage.getItem("mail.user_setting.no_members_default_open")).toBe(null);
    await click(".o-mail-ActionList-button[title='Members']");
    await contains(".o-mail-ActionList-button[title='Members'].active"); // just to validate .active is correct selector
    expect(localStorage.getItem(isMemberPanelOpenByDefaultKey)).toBe(null);
});

test("last active id of discuss app", async () => {
    const pyEnv = await startServer();
    const channelId = pyEnv["discuss.channel"].create({ name: "test" });
    localStorage.setItem(
        "mail.user_setting.discuss_last_active_id",
        `discuss.channel_${channelId}`
    );
    await start();
    await openDiscuss();
    await contains(".o-mail-Thread:contains('Welcome to #test')");
    const lastActiveId = makeRecordFieldLocalId(DiscussApp.localId(), "lastActiveId");
    expect(localStorage.getItem(lastActiveId)).toBe(toRawValue(`discuss.channel_${channelId}`));
    expect(localStorage.getItem("mail.user_setting.discuss_last_active_id")).toBe(null);
});

