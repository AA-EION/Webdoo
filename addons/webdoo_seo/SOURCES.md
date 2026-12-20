# Sources and licenses

Everything in this module was written for Webdoo. No code was copied from the
projects below; they were studied to choose which checks and features are
worth offering and how the web standards are used. The module is LGPL-3 like
the rest of Webdoo.

Projects under GPL-3 are marked "do not copy": copying their code would make
this module GPL-3 and could no longer be combined with proprietary modules.
Projects under MIT could be reused with their notice, but none was.

## Standards and published guidance

| Feature | Reference |
| --- | --- |
| Structured data (Organization, WebSite, WebPage, FAQPage, BreadcrumbList) | https://schema.org and Google Search Central, "Introduction to structured data markup" |
| FAQPage from accordion blocks | https://schema.org/FAQPage |
| IndexNow | https://www.indexnow.org/documentation (open protocol, shared endpoint api.indexnow.org) |
| Title and description length | Google Search Central, "Influencing your title links" and "Control your snippets" |
| Readability (sentence, paragraph and section length) | general plain-language guidance (e.g. plainlanguage.gov); kept language independent because Webdoo keeps every language |
| Descriptive link text | Google Search Central, "Link best practices"; WCAG 2.2 success criterion 2.4.4 |
| Heading order | WCAG 2.2, technique H42 |

## Projects studied

| Project | License | What was looked at |
| --- | --- | --- |
| Yoast SEO (Yoast/wordpress-seo) | GPL-3.0-or-later, do not copy | focus keyphrase checks, readability checks, schema graph |
| Rank Math (rankmath/seo-by-rank-math) | GPL-3.0, do not copy | 404 monitor turned into redirects, IndexNow on publish |
| The SEO Framework (sybrew/the-seo-framework) | GPL-3.0-only, do not copy | automatic descriptions from content, no tracking |
| Nuxt SEO (harlan-zw/nuxt-seo) | MIT | schema.org graph with ids that link nodes, link checker |
| Unhead Schema.org (unjs/unhead) | MIT | which properties Google reads for each node |
| next-seo (garmeeh/next-seo) | MIT | meta and JSON-LD coverage |
| SEOnaut (StJudeWasHere/seonaut) | MIT | site checks: duplicate titles and descriptions, broken links, heading order |
| linkinator (JustinBeckwith/linkinator) | MIT | internal link checking |
