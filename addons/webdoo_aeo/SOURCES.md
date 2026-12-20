# Sources and licenses

Everything in this module was written for Webdoo. No code was copied from the
projects below; they were studied to choose which checks and features are
worth offering. The module is LGPL-3 like the rest of Webdoo. Projects under
GPL-3 are marked "do not copy" (their code would make this module GPL-3).

## Standards and published guidance

| Feature | Reference |
| --- | --- |
| llms.txt and llms-full.txt | https://llmstxt.org (proposal by Jeremy Howard, 2024) |
| Markdown versions of pages (`.md`) | the same proposal, section "Markdown versions of pages" |
| AI crawler names and purposes | each company's crawler documentation: OpenAI (platform.openai.com/docs/bots), Anthropic (support pages on its crawlers), Google (developers.google.com/search/docs/crawling-indexing/google-common-crawlers), Apple (support.apple.com/en-us/119829), Perplexity (docs.perplexity.ai/guides/bots), Meta, Common Crawl, DuckDuckGo, Mistral AI, Amazon, Cohere, AI2 |
| robots.txt groups | RFC 9309, "Robots Exclusion Protocol": a crawler follows only the most specific group, which is why allowed crawlers get no group of their own |
| What answer engines quote | P. Aggarwal et al., "GEO: Generative Engine Optimization", KDD 2024 (facts, statistics, quotations and clear structure raise visibility in generated answers) |

## Projects studied

| Project | License | What was looked at |
| --- | --- | --- |
| geo-optimizer (Auriti-Labs/geo-optimizer-skill) | MIT | the categories of an answer-engine audit, Markdown negotiation, AI crawler access |
| GeoForge (uggukr-create/geoforge) | MIT | question headings with short answers, llms-full.txt with a size budget |
| open-geo (geofn-com/open-geo) | MIT | FAQ extraction, llms.txt from the site navigation |
| nuxt-llms (nuxt-content/nuxt-llms) | MIT | sections of a generated llms.txt |
| The SEO Framework (sybrew/the-seo-framework) | GPL-3.0-only, do not copy | blocking AI crawlers from robots.txt |
| Yoast SEO (Yoast/wordpress-seo) | GPL-3.0-or-later, do not copy | generated llms.txt |
| Elmo (elmohq/elmo) | MIT | citation tracking; not used, because it needs paid AI and scraping services |
