# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models
from odoo.fields import Domain

from odoo.addons.webdoo_aeo.tools.markdown import html_to_markdown

# Crawlers of AI companies, by what they do with the pages. Sources: the
# documentation of each company (see SOURCES.md). Answer engines fetch a page
# to cite and link it in an answer or a search result; training crawlers
# collect pages to train models.
ANSWER_BOTS = [
    ('OAI-SearchBot', "OpenAI", "ChatGPT search results"),
    ('ChatGPT-User', "OpenAI", "pages a ChatGPT user asks about"),
    ('Claude-SearchBot', "Anthropic", "Claude search results"),
    ('Claude-User', "Anthropic", "pages a Claude user asks about"),
    ('PerplexityBot', "Perplexity", "Perplexity search results"),
    ('Perplexity-User', "Perplexity", "pages a Perplexity user asks about"),
    ('DuckAssistBot', "DuckDuckGo", "DuckDuckGo AI answers"),
    ('MistralAI-User', "Mistral AI", "pages a Le Chat user asks about"),
    ('Meta-ExternalFetcher', "Meta", "pages a Meta AI user asks about"),
]
TRAINING_BOTS = [
    ('GPTBot', "OpenAI", "training of OpenAI models"),
    ('ClaudeBot', "Anthropic", "training of Claude models"),
    ('Google-Extended', "Google", "Gemini training and grounding (not Google Search)"),
    ('Applebot-Extended', "Apple", "Apple Intelligence training (not Siri or Spotlight)"),
    ('Meta-ExternalAgent', "Meta", "training of Meta AI models"),
    ('CCBot', "Common Crawl", "open web archive used to train many models"),
    ('Bytespider', "ByteDance", "training of ByteDance models"),
    ('Amazonbot', "Amazon", "Alexa answers and Amazon models"),
    ('cohere-training-data-crawler', "Cohere", "training of Cohere models"),
    ('AI2Bot', "Allen Institute for AI", "training of open models"),
]
LLMS_FULL_LIMIT = 400_000  # characters; llms-full.txt is read whole by assistants
LLMS_SECTION_LIMIT = 50


class Website(models.Model):
    _inherit = 'website'

    webdoo_aeo_llms_auto = fields.Boolean(
        "Automatic llms.txt", default=False,
        help="Off by default, so that an empty llms.txt answers 404 as in Odoo. When on and llms.txt is empty, Webdoo writes it from the published pages, posts, products and events, and "
             "also serves llms-full.txt with their whole text.")
    webdoo_aeo_summary = fields.Text(
        "Summary for AI assistants", translate=True,
        help="What the site is about, in two or three sentences. It opens llms.txt.")
    webdoo_aeo_markdown = fields.Boolean(
        "Markdown versions of pages", default=True,
        help="Every published page is also available as plain Markdown (add .md to its address), which AI "
             "assistants read more reliably than HTML.")
    webdoo_aeo_block_training = fields.Boolean(
        "Block AI training", default=False,
        help="Ask AI companies not to use the site to train their models (robots.txt). Answer engines can still "
             "cite and link it.")
    webdoo_aeo_block_answer = fields.Boolean(
        "Block AI answer engines", default=False,
        help="Ask AI search and assistants not to read the site. They will not cite or link it.")

    # ------------------------------------------------------------------
    # robots.txt
    # ------------------------------------------------------------------
    def _webdoo_aeo_blocked_bots(self):
        self.ensure_one()
        bots = []
        if self.webdoo_aeo_block_training:
            bots += [b[0] for b in TRAINING_BOTS]
        if self.webdoo_aeo_block_answer:
            bots += [b[0] for b in ANSWER_BOTS]
        return bots

    def _webdoo_aeo_robots_rules(self):
        """Groups added to robots.txt. Allowed crawlers get no group of their own,
        so they keep following the rules for every robot (``User-agent: *``)."""
        self.ensure_one()
        bots = self._webdoo_aeo_blocked_bots()
        if not bots:
            return ''
        lines = ['', '# AI crawlers this site asks to stay away (Settings > Website > SEO)']
        lines += [f'User-agent: {bot}' for bot in bots]
        lines += ['Disallow: /', '']
        return '\n'.join(lines)

    # ------------------------------------------------------------------
    # llms.txt (https://llmstxt.org)
    # ------------------------------------------------------------------
    def _webdoo_aeo_pages(self):
        self.ensure_one()
        pages = self.env['website.page'].sudo().with_context(website_id=self.id).search(
            self.website_domain() & Domain('website_published', '=', True) & Domain('website_indexed', '=', True)
            & Domain('view_id.visibility', 'in', [False, 'public']),
            order='url')._get_most_specific_pages()
        in_menu = set(self.env['website.menu'].sudo().search([('website_id', '=', self.id)]).mapped('url'))
        return pages.sorted(lambda p: (p.url != '/', p.url not in in_menu, p.url))

    def _webdoo_aeo_page_link(self, page, base_url):
        if self.webdoo_aeo_markdown:
            return base_url + ('/index.md' if page.url == '/' else page.url.rstrip('/') + '.md')
        return base_url + page.url

    def _webdoo_aeo_llms_sections(self):
        """Sections of llms.txt: ``[(title, [(name, url, description)])]``.

        Modules add their own sections by extending this method.
        """
        self.ensure_one()
        base_url = self.get_base_url()
        pages = self._webdoo_aeo_pages()
        sections = [(self.env._("Pages"), [
            (page.website_meta_title or page.name, self._webdoo_aeo_page_link(page, base_url),
             page.website_meta_description or page._webdoo_seo_auto_description())
            for page in pages[:LLMS_SECTION_LIMIT * 2]])]
        env = self.env(context=dict(self.env.context, website_id=self.id))
        apps = [
            ('blog.post', self.env._("Blog posts"), 'published_date desc', 'subtitle'),
            ('product.template', self.env._("Products"), 'website_sequence', 'description_sale'),
            ('event.event', self.env._("Events"), 'date_begin', 'subtitle'),
        ]
        for model, title, order, description_field in apps:
            if model not in env:
                continue
            Model = env[model].sudo()
            domain = Domain('website_published', '=', True)
            if 'website_id' in Model._fields:
                domain &= Domain('website_id', 'in', [False, self.id])
            if model == 'event.event':
                domain &= Domain('date_end', '>=', fields.Datetime.now())
            records = Model.search(domain, order=order, limit=LLMS_SECTION_LIMIT)
            items = []
            for record in records:
                description = record.website_meta_description or (
                    record[description_field] if description_field in record._fields else '') or ''
                items.append((record.website_meta_title or record.display_name, base_url + record.website_url,
                              ' '.join(str(description).split())[:200]))
            if items:
                sections.append((title, items))
        return sections

    def _webdoo_aeo_summary_text(self):
        self.ensure_one()
        if self.webdoo_aeo_summary:
            return ' '.join(self.webdoo_aeo_summary.split())
        if 'webdoo_seo_organization_description' in self._fields and self.webdoo_seo_organization_description:
            return ' '.join(self.webdoo_seo_organization_description.split())
        home = self._webdoo_aeo_pages().filtered(lambda p: p.url == '/')[:1]
        if home:
            return home.website_meta_description or home._webdoo_seo_auto_description()
        return ''

    def _webdoo_aeo_llms_txt(self):
        """The llms.txt the site serves: the one written in Settings, else the automatic one."""
        self.ensure_one()
        if self.llms_txt and self.llms_txt.strip():
            return self.llms_txt
        if not self.webdoo_aeo_llms_auto:
            return ''
        base_url = self.get_base_url()
        lines = [f'# {self.name}', '']
        summary = self._webdoo_aeo_summary_text()
        if summary:
            lines += [f'> {summary}', '']
        company = self.company_id.sudo()
        facts = [f for f in (company.email and self.env._("Email: %s", company.email),
                             company.phone and self.env._("Phone: %s", company.phone),
                             company.city and self.env._("Location: %s",
                                                         ', '.join(filter(None, [company.city,
                                                                                 company.country_id.name]))))
                 if f]
        if facts:
            lines += [f'- {f}' for f in facts] + ['']
        for title, items in self._webdoo_aeo_llms_sections():
            if not items:
                continue
            lines += [f'## {title}', '']
            for name, url, description in items:
                lines.append(f'- [{name}]({url})' + (f': {description}' if description else ''))
            lines.append('')
        lines += [f'## {self.env._("Optional")}', '',
                  f'- [{self.env._("Sitemap")}]({base_url}/sitemap.xml)',
                  f'- [{self.env._("Whole text of the site")}]({base_url}/llms-full.txt)', '']
        return '\n'.join(lines)

    def _webdoo_aeo_llms_full_txt(self, render):
        """Every published page as Markdown, up to a size assistants can read whole.

        ``render(page)`` returns the HTML of a page as visitors see it.
        """
        self.ensure_one()
        base_url = self.get_base_url()
        parts, size = [f'# {self.name}\n'], 0
        summary = self._webdoo_aeo_summary_text()
        if summary:
            parts.append(f'> {summary}\n')
        for page in self._webdoo_aeo_pages():
            html = render(page)
            if not html:
                continue
            text = html_to_markdown(html, base_url, title=page.website_meta_title or page.name)
            text = f'\n---\n\nSource: {base_url}{page.url}\n\n{text}'
            if size + len(text) > LLMS_FULL_LIMIT:
                break
            parts.append(text)
            size += len(text)
        return '\n'.join(parts)
