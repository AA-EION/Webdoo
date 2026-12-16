# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Per-page analysis shown in the editor's "Optimize SEO" dialog and in MCP.

It completes what the dialog already checks (keywords in title, description,
headings and content; image descriptions; broken links) with what it does not:
the focus keyphrase in the URL and first paragraph, keyphrase density,
content length, readability (sentence, paragraph and section length) and
links. Other modules add checks by overriding ``_checks`` (``webdoo_aeo``
adds answer-engine checks).
"""
from itertools import pairwise
from urllib.parse import urlparse

from odoo import api, models

from odoo.addons.webdoo_seo.tools import content as page_content

MIN_WORDS = 300
LONG_SENTENCE = 25
LONG_PARAGRAPH = 150
SECTION_WORDS = 300
DENSITY_MIN, DENSITY_MAX = 0.5, 3.0
TITLE_MAX = 60
DESCRIPTION_MIN, DESCRIPTION_MAX = 70, 160
WEIGHT = {'good': 0, 'improve': 1, 'problem': 3}


class WebdooSeoAnalysis(models.AbstractModel):
    _name = 'webdoo.seo.analysis'
    _description = "Page SEO analysis"

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------
    @api.model
    def _analyze(self, record, keyphrase=None):
        """Analyze a record with SEO fields (a page, a blog post, a product...).

        ``keyphrase`` defaults to the first keyword of the record's meta
        keywords, the list the editor's SEO dialog manages.
        """
        record.ensure_one()
        if not record.env.website:
            website = ('website_id' in record._fields and record.website_id) or self.env.website \
                or self.env['website'].search([], limit=1)
            record = record.with_context(website_id=website.id)
        if keyphrase is None:
            keyphrase = self._focus_keyphrase(record)
        html = self._record_html(record)
        parsed = page_content.parse(html)
        ctx = {
            'record': record,
            'keyphrase': (keyphrase or '').strip(),
            'title': self._record_title(record),
            'description': self._record_description(record),
            'url': self._record_url(record),
            'html': html,
            'content': parsed,
        }
        checks = [c for c in self._checks(ctx) if c]
        penalty = sum(WEIGHT[c['status']] for c in checks)
        worst = 3 * len(checks) or 1
        return {
            'keyphrase': ctx['keyphrase'],
            'words': parsed['words'],
            'score': max(0, round(100 * (1 - penalty / worst))),
            'checks': checks,
            'structured_data': self._schema_types(record),
        }

    @api.model
    def _focus_keyphrase(self, record):
        keywords = record.website_meta_keywords if 'website_meta_keywords' in record._fields else ''
        return (keywords or '').split(',')[0].strip()

    @api.model
    def _record_html(self, record):
        if record._name == 'website.page':
            return record.view_id.sudo().arch_db or ''
        parts = []
        for name, field in record._fields.items():
            if field.type == 'html' and field.translate and not name.startswith('website_meta'):
                parts.append(record[name] or '')
        return ''.join(str(p) for p in parts)

    @api.model
    def _record_title(self, record):
        title = record.website_meta_title if 'website_meta_title' in record._fields else ''
        return title or record.display_name or ''

    @api.model
    def _record_description(self, record):
        if 'website_meta_description' in record._fields and record.website_meta_description:
            return record.website_meta_description
        return ''

    @api.model
    def _record_url(self, record):
        for name in ('url', 'website_url'):
            if name in record._fields and record[name]:
                return record[name]
        return ''

    @api.model
    def _schema_types(self, record):
        if not hasattr(record, '_get_jsonld_dict'):
            return []
        try:
            schemas = record._get_jsonld_dict(is_detail_page=True)
        except Exception:  # noqa: BLE001 - a broken schema must not break the analysis
            return []
        return sorted({s.get('@type') for s in schemas if s and isinstance(s.get('@type'), str)})

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------
    def _check(self, key, status, group, message):
        return {'key': key, 'status': status, 'group': group, 'message': message}

    @api.model
    def _checks(self, ctx):
        return self._keyphrase_checks(ctx) + self._meta_checks(ctx) + self._readability_checks(ctx) \
            + self._link_checks(ctx)

    @api.model
    def _keyphrase_checks(self, ctx):
        _ = self.env._
        phrase = page_content.normalize(ctx['keyphrase'])
        if not phrase:
            return [self._check('keyphrase', 'improve', 'keyphrase', _(
                "No focus keyphrase. Add the words people search for as the first keyword in "
                "Optimize SEO > Keywords."))]
        content = ctx['content']
        checks = []
        slug = page_content.normalize(urlparse(ctx['url']).path.replace('-', ' ').replace('_', ' ').replace('/', ' '))
        if ctx['url'] and ctx['url'] != '/':
            checks.append(self._check('keyphrase_url', 'good' if all(w in slug for w in phrase.split()) else 'improve',
                                      'keyphrase', _("The keyphrase is in the URL.") if all(w in slug for w in phrase.split())
                                      else _("The URL does not contain the keyphrase.")))
        first = page_content.normalize(content['paragraphs'][0]) if content['paragraphs'] else ''
        checks.append(self._check(
            'keyphrase_intro', 'good' if phrase in first else 'improve', 'keyphrase',
            _("The keyphrase appears in the first paragraph.") if phrase in first
            else _("Use the keyphrase in the first paragraph, so readers and search engines see the topic at once.")))
        total = content['words']
        if total:
            count = page_content.normalize(content['text']).count(phrase)
            density = 100.0 * count * len(phrase.split()) / total
            if density < DENSITY_MIN:
                status, msg = 'improve', _("The keyphrase appears %(count)s times (%(density)s%%). Use it a few "
                                           "more times, naturally.", count=count, density=round(density, 1))
            elif density > DENSITY_MAX and count >= 4:
                status, msg = 'problem', _("The keyphrase appears %(count)s times (%(density)s%%), which reads as "
                                           "keyword stuffing. Use synonyms instead.", count=count,
                                           density=round(density, 1))
            else:
                status, msg = 'good', _("Keyphrase density is %(density)s%%.", density=round(density, 1))
            checks.append(self._check('keyphrase_density', status, 'keyphrase', msg))
        images = [i for i in content['images'] if not i['decorative']]
        if images:
            in_alt = any(phrase in page_content.normalize(i['alt']) for i in images)
            checks.append(self._check('keyphrase_alt', 'good' if in_alt else 'improve', 'keyphrase',
                                      _("An image description mentions the keyphrase.") if in_alt
                                      else _("Describe at least one image with the keyphrase.")))
        return checks

    @api.model
    def _meta_checks(self, ctx):
        _ = self.env._
        checks = []
        title = ctx['title']
        if len(title) > TITLE_MAX:
            checks.append(self._check('title_length', 'improve', 'meta', _(
                "The title has %(n)s characters; search results cut it after about %(max)s.",
                n=len(title), max=TITLE_MAX)))
        description = ctx['description']
        if not description:
            checks.append(self._check('description', 'improve', 'meta', _(
                "No description of its own: Webdoo uses the first paragraph. A written one usually gets "
                "more clicks.")))
        elif not DESCRIPTION_MIN <= len(description) <= DESCRIPTION_MAX:
            checks.append(self._check('description_length', 'improve', 'meta', _(
                "The description has %(n)s characters; %(min)s to %(max)s show best in search results.",
                n=len(description), min=DESCRIPTION_MIN, max=DESCRIPTION_MAX)))
        else:
            checks.append(self._check('description_length', 'good', 'meta', _("The description has a good length.")))
        return checks

    @api.model
    def _readability_checks(self, ctx):
        _ = self.env._
        content = ctx['content']
        checks = []
        total = content['words']
        if total < MIN_WORDS:
            checks.append(self._check('length', 'improve', 'readability', _(
                "The page has %(n)s words. Pages that answer a topic fully usually have %(min)s or more.",
                n=total, min=MIN_WORDS)))
        else:
            checks.append(self._check('length', 'good', 'readability', _("The page has %s words.", total)))
        sentences = content['sentences']
        if sentences:
            long_ones = sum(len(page_content.words(s)) > LONG_SENTENCE for s in sentences)
            share = 100 * long_ones // len(sentences)
            checks.append(self._check(
                'sentences', 'improve' if share > 25 else 'good', 'readability',
                _("%(share)s%% of the sentences have more than %(n)s words. Shorter ones are easier to read.",
                  share=share, n=LONG_SENTENCE) if share > 25
                else _("Sentences have a comfortable length.")))
        long_paragraphs = sum(len(page_content.words(p)) > LONG_PARAGRAPH for p in content['paragraphs'])
        if long_paragraphs:
            checks.append(self._check('paragraphs', 'improve', 'readability', _(
                "Paragraphs over %(max)s words: %(n)s. Split them.", n=long_paragraphs, max=LONG_PARAGRAPH)))
        # subheadings: no long stretch of text without a heading
        run, longest = 0, 0
        for block in content['blocks']:
            if block['type'] == 'heading':
                run = 0
            else:
                run += len(page_content.words(block['text']))
                longest = max(longest, run)
        if longest > SECTION_WORDS:
            checks.append(self._check('subheadings', 'improve', 'readability', _(
                "A part of the page has %(n)s words without a heading. Add subheadings about every %(max)s words.",
                n=longest, max=SECTION_WORDS)))
        levels = [h['level'] for h in content['headings']]
        skipped = [(a, b) for a, b in pairwise(levels) if b > a + 1]
        if skipped:
            a, b = skipped[0]
            checks.append(self._check('heading_order', 'improve', 'readability', _(
                "A Heading %(b)s follows a Heading %(a)s. Keep heading levels in order for readers and screen "
                "readers.", a=a, b=b)))
        return checks

    @api.model
    def _link_checks(self, ctx):
        _ = self.env._
        links = ctx['content']['links']
        env = ctx['record'].env
        website = env.website or env['website'].search([], limit=1)
        host = urlparse(website.get_base_url()).hostname
        internal = [lk for lk in links if lk['href'].startswith('/') or urlparse(lk['href']).hostname == host]
        checks = [self._check('internal_links', 'good' if internal else 'improve', 'links',
                              _("Links to other pages of the site: %s.", len(internal)) if internal
                              else _("Link to other pages of your site, so visitors and search engines find them."))]
        vague = [lk for lk in links if page_content.normalize(lk['text']) in {
            'click here', 'here', 'read more', 'more', 'link', 'aqui', 'haga clic aqui', 'clic aqui', 'leer mas',
            'mas', 'ici', 'cliquez ici', 'hier', 'mehr', 'qui', 'clique aqui'}]
        if vague:
            checks.append(self._check('link_text', 'improve', 'links', _(
                "Links that only say “click here” or “read more”: %s. Say where they go.", len(vague))))
        return checks
