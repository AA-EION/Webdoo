# SEO and AI answers

Two modules complete the SEO tools Webdoo inherits from Odoo. They only
extend Odoo's own pieces (by model, view and template inheritance and a
component added to the editor's dialog), so no Odoo file is patched and
upstream merges stay clean.

| Already in the website (Odoo) | Added by `webdoo_seo` | Added by `webdoo_aeo` |
| --- | --- | --- |
| Optimize SEO dialog: title, description, preview, social image, keywords used in title/headings/content, image descriptions, broken links | **Content analysis** section with a score: focus keyphrase (the first keyword) in URL, first paragraph and image descriptions, density, length, readability, heading order, internal links, vague link texts | **Answer engines** group in the same analysis: question headings answered right below, FAQ, lists and tables, figures, freshness, Markdown |
| Meta title, description, keywords, image per page | **Automatic description** from the first paragraph when a page has none (meta and Open Graph) | |
| JSON-LD: Organization, breadcrumb, products, posts, events | Organization type, presentation, address, contact and **other profiles** (`sameAs`), a **WebSite** node, every page as **WebPage** with its dates, **FAQPage** from accordion and FAQ blocks | |
| Redirects (`website.rewrite`) | **Pages not found**: missing addresses with visits and referring site, one-click redirect | |
| Sitemap | **IndexNow** notice on publication (off by default) | |
| robots.txt (editable) | | **AI crawlers**: block training crawlers and, separately, answer engines |
| llms.txt (written by hand) | | **Automatic llms.txt** while the written one is empty (off by default; Site Health suggests it), **llms-full.txt**, **Markdown** of every page (`/page.md`, `/index.md`) |
| Site Health | duplicate titles and descriptions, links to missing pages, missing profiles, visited missing addresses | blocked answer engines, no llms.txt, no summary, no page about you |

Settings are in Settings > Website, next to robots.txt and llms.txt; the
list of pages not found is in Website > Configuration > Pages not found.
Every feature is an MCP tool (see [mcp.md](mcp.md), "SEO and AI answers").

## Choices

- **No outside service.** Every check runs on the server. IndexNow is the
  only call out, off by default, and nothing depends on it.
- **Language independent.** Readability uses sentence, paragraph and
  section lengths, not English syllable formulas, because Webdoo keeps every
  language. Keyphrases are matched without accents and case.
- **Allowed crawlers get no robots.txt group of their own**, so they keep
  the rules written for every robot (RFC 9309: a crawler follows only its
  most specific group).
- **Markdown pages** carry a `Link: rel="canonical"` header to the HTML page,
  which stays the one search engines index.
- **What was studied** (and what must not be copied) is listed in each
  module's `SOURCES.md`.
