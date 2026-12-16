// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import { untrack, useEffect } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { ImageSelector } from "@html_editor/main/media/media_dialog/image_selector";

// Odoo's library filter ("Illustrations", Odoo's media service) becomes
// "Free photos" (Openverse, or Wikimedia Commons), and a new "Icons" filter
// searches Iconify. webdoo_media answers on Odoo's routes, so the dialog keeps
// working as in Odoo: this only says which kind to search and shows icons.
export const ICONS = "webdoo-icons";

patch(ImageSelector.prototype, {
    setup() {
        super.setup();
        let lastKind = this.libraryKind;
        useEffect(() => {
            const kind = this.libraryKind;
            if (this.state.searchService === "unsplash" && this.state.needle) {
                // Search Unsplash again, to ask for its key if it has none.
                untrack(() => this.searchUnsplash?.());
            }
            if (kind === lastKind) {
                return;
            }
            lastKind = kind;
            // Switching between photos and icons searches again.
            untrack(() => {
                if (this.state.needle && this.props.useMediaLibrary) {
                    this.state.libraryMedia = [];
                    this.state.libraryResults = 0;
                    this.keepLastLibraryMedia
                        .add(this.fetchLibraryMedia(0))
                        .then(({ media, results }) => {
                            this.state.libraryMedia = media;
                            this.state.libraryResults = results;
                        });
                }
            });
        });
    },

    get libraryKind() {
        return this.state.searchService === ICONS ? "icons" : "photos";
    },

    async fetchLibraryMedia(offset) {
        if (!this.state.needle) {
            return { media: [], results: null };
        }
        this.state.isFetchingLibrary = true;
        try {
            const response = await rpc(
                "/html_editor/media_library_search",
                { query: this.state.needle, offset, kind: this.libraryKind },
                { silent: true }
            );
            const media = (response.media || []).slice(0, this.NUMBER_OF_MEDIA_TO_DISPLAY);
            media.forEach((record) => (record.mediaType = "libraryMedia"));
            return { media, results: response.results };
        } catch {
            return { media: [], results: null };
        } finally {
            this.state.isFetchingLibrary = false;
        }
    },

    get canLoadMore() {
        if (this.state.searchService === ICONS) {
            return (
                !!this.state.libraryResults &&
                this.state.libraryMedia.length < this.state.libraryResults
            );
        }
        return super.canLoadMore;
    },

    get hasContent() {
        if (this.state.searchService === ICONS) {
            return !!this.state.libraryMedia.length;
        }
        return super.hasContent;
    },

    async fetchUnsplashRecords(offset) {
        const result = await super.fetchUnsplashRecords(offset);
        // Without an Unsplash key, web_unsplash shows a form asking for one
        // under every search. Free photos need no key: ask only when the
        // person chose "Photos (via Unsplash)".
        if (
            this.unsplashState.unsplashError === "key_not_found" &&
            this.state.searchService !== "unsplash"
        ) {
            this.unsplashState.unsplashError = false;
        }
        return result;
    },

    async loadMore(...args) {
        await super.loadMore(...args);
        if (!this.props.useMediaLibrary || this.state.searchService !== ICONS) {
            return;
        }
        return this.keepLastLibraryMedia
            .add(this.fetchLibraryMedia(this.state.libraryMedia.length))
            .then(({ media }) => {
                this.state.libraryMedia.push(...media);
            });
    },
});
