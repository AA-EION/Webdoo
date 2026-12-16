// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";

/** What the AI is asked to do with the selected text. */
export const AI_ACTIONS = [
    { id: "improve", label: _t("Improve writing"), prompt: "Improve the writing of this text. Keep its meaning, its language and about the same length." },
    { id: "shorter", label: _t("Make shorter"), prompt: "Make this text shorter and clearer. Keep its language." },
    { id: "longer", label: _t("Make longer"), prompt: "Develop this text a little more, with concrete details. Keep its language and tone." },
    { id: "fix", label: _t("Fix spelling and grammar"), prompt: "Fix the spelling and grammar of this text. Change nothing else." },
    { id: "formal", label: _t("More professional"), prompt: "Rewrite this text in a more professional tone. Keep its language." },
    { id: "friendly", label: _t("More friendly"), prompt: "Rewrite this text in a warmer, friendlier tone. Keep its language." },
    { id: "seo", label: _t("Better for search engines"), prompt: "Rewrite this text so that it is clearer for search engines and people: use the words a customer would search for, without keyword stuffing. Keep its language." },
];

const RULES =
    "Answer only with the new text: no introduction, no quotes, no Markdown. " +
    "Separate paragraphs with an empty line. Start list items with '- '.";

/** Ask the AI engine of the website for a text. */
export function askAI({ instruction, text = "", page = "" }) {
    const parts = [instruction, RULES];
    if (page) {
        parts.push(`Page: ${page}`);
    }
    if (text) {
        parts.push(`Text:\n${text}`);
    }
    return rpc("/html_editor/generate_text", {
        prompt: parts.join("\n\n"),
        conversation_history: [],
    });
}

/** Turn the plain text of the AI into blocks of the editor. */
export function textToFragment(text, document, baseContainer = "P") {
    const fragment = document.createDocumentFragment();
    let list = null;
    for (const raw of text.replace(/\r/g, "").split(/\n+/)) {
        const line = raw.trim();
        if (!line) {
            continue;
        }
        if (/^[-*•] /.test(line)) {
            list = list || fragment.appendChild(document.createElement("ul"));
            list.appendChild(document.createElement("li")).textContent = line.slice(2);
            continue;
        }
        list = null;
        fragment.appendChild(document.createElement(baseContainer)).textContent = line;
    }
    return fragment;
}
