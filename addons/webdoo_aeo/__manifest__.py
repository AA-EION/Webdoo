# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'AI Answers (AEO)',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.0'},
    'category': 'Website/Website',
    'summary': "Get the site found and quoted by AI search and assistants: llms.txt, Markdown pages, AI crawlers",
    'description': """
Answer engine optimization
==========================

Helps AI search and assistants (ChatGPT search, Claude, Perplexity, Gemini,
Copilot...) read, understand and cite the site, on top of the website's own
llms.txt and robots.txt and of webdoo_seo:

* **Automatic llms.txt** from the published pages, blog posts, products and
  events while the written one is empty, and **llms-full.txt** with the whole
  text of the site in Markdown.
* **Markdown version of every page** (its address plus ``.md``), announced in
  the page head.
* **AI crawlers**: ask training crawlers and, separately, answer engines to
  stay away, with robots.txt rules that keep the other robots' rules intact.
* **Answer-engine checks** in the Optimize SEO dialog: question headings
  answered right below, FAQ, lists and tables, concrete facts, freshness.
* **Site Health**: blocked answer engines, no llms.txt, no summary, no page
  about you.

Nothing is sent to any service, and every feature is an MCP tool.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['webdoo_seo'],
    'data': [
        'views/templates.xml',
        'views/res_config_settings_views.xml',
    ],
    'auto_install': ['webdoo_seo'],
    'license': 'LGPL-3',
}
