# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'SEO',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Website/Website',
    'summary': "Completes the website's SEO: content analysis, structured data, pages not found, IndexNow",
    'description': """
Search engine optimization on top of what the website already does
==================================================================

Builds on the SEO tools of the website (Optimize SEO dialog, meta fields,
sitemap, redirects, Site Health) instead of adding a second system:

* **Content analysis** in the Optimize SEO dialog: focus keyphrase (the first
  keyword) in the URL, first paragraph and image descriptions, density,
  length, readability (sentences, paragraphs, sections, heading order),
  internal links and vague link texts, with a score.
* **Automatic descriptions** from the first paragraph for pages without one.
* **Structured data**: who publishes the site (type, presentation, address,
  contact and other profiles), the WebSite, each page as a WebPage with its
  dates, a breadcrumb, and the FAQ and accordion blocks as a FAQPage.
* **Pages not found**: addresses visitors asked for that do not exist, with
  how often, to turn them into redirects in one click.
* **IndexNow** (off by default): tells Bing, Yandex and other engines at
  once when a page is published.
* **Site Health**: duplicate titles and descriptions, links to missing pages,
  missing profiles and frequently visited missing addresses.

Everything is checked on the server, nothing is sent out (except IndexNow
when it is turned on), and every feature is an MCP tool.
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'webdoo_health', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'views/templates.xml',
        'views/webdoo_seo_not_found_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'website.assets_editor': [
            'webdoo_seo/static/src/seo_dialog/*',
        ],
    },
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
