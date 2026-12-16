# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Answer-engine checks added to the page analysis of webdoo_seo.

What makes a page easy for AI search and assistants to quote: questions as
headings answered right below, short self-contained answers, lists and
tables, facts with numbers, a FAQ, recent content and clear authorship.
"""
from datetime import timedelta

from odoo import api, fields, models

from odoo.addons.webdoo_seo.tools import content as page_content

ANSWER_WORDS = 60
STALE_DAYS = 365


class WebdooSeoAnalysis(models.AbstractModel):
    _inherit = 'webdoo.seo.analysis'

    @api.model
    def _checks(self, ctx):
        return super()._checks(ctx) + self._aeo_checks(ctx)

    @api.model
    def _aeo_checks(self, ctx):
        _ = self.env._
        content = ctx['content']
        record = ctx['record']
        checks = []
        blocks = content['blocks']
        questions = [i for i, b in enumerate(blocks) if b['type'] == 'heading' and b['level'] > 1
                     and page_content.is_question(b['text'])]
        if questions:
            direct = 0
            for index in questions:
                answer = next((b for b in blocks[index + 1:index + 2] if b['type'] != 'heading'), None)
                if answer and len(page_content.words(answer['text'])) <= ANSWER_WORDS:
                    direct += 1
            checks.append(self._check(
                'aeo_answers', 'good' if direct == len(questions) else 'improve', 'aeo',
                _("Question headings answered right below: %(n)s of %(n)s.", n=len(questions))
                if direct == len(questions)
                else _("Answer each question heading in the first sentences below it, in %(max)s words or fewer "
                       "(%(done)s of %(n)s do).", max=ANSWER_WORDS, done=direct, n=len(questions))))
        elif not content['accordions']:
            checks.append(self._check('aeo_questions', 'improve', 'aeo', _(
                "No heading asks a question. Phrase some subheadings as the questions people ask (“How long does "
                "shipping take?”), or add a FAQ block: assistants quote pages that answer questions.")))
        if content['accordions']:
            faq_on = record.env.website.webdoo_seo_faq_schema if 'webdoo_seo_faq_schema' in record.env.website else True
            checks.append(self._check(
                'aeo_faq', 'good' if faq_on else 'improve', 'aeo',
                _("Questions of the FAQ blocks described to answer engines: %s.", len(content['accordions']))
                if faq_on else _("The FAQ blocks are not described to answer engines (Settings > Website > "
                                 "Describe FAQ blocks).")))
        if content['words'] >= 150:
            structured = content['lists'] + content['tables']
            checks.append(self._check(
                'aeo_structure', 'good' if structured else 'improve', 'aeo',
                _("The page has lists or tables, which assistants reuse easily.") if structured
                else _("Add a list or a table (steps, features, prices): assistants reuse them in answers.")))
            has_facts = page_content.has_number(content['text'])
            checks.append(self._check(
                'aeo_facts', 'good' if has_facts else 'improve', 'aeo',
                _("The page gives concrete figures.") if has_facts
                else _("Give concrete facts (figures, dates, prices, sizes): answers cite pages that have them.")))
        modified = record.view_write_date if 'view_write_date' in record._fields else record.write_date
        if modified and modified < fields.Datetime.now() - timedelta(days=STALE_DAYS):
            checks.append(self._check('aeo_fresh', 'improve', 'aeo', _(
                "The content has not changed in over a year. Review it: answer engines prefer recent pages.")))
        if record._name == 'website.page':
            website = record.env.website
            if website.webdoo_aeo_block_answer:
                checks.append(self._check('aeo_blocked', 'problem', 'aeo', _(
                    "AI answer engines are blocked in Settings, so they will not cite this page.")))
            elif not record.website_indexed:
                checks.append(self._check('aeo_indexed', 'problem', 'aeo', _(
                    "The page is hidden from search engines (not indexed), so answer engines skip it too.")))
            else:
                checks.append(self._check('aeo_markdown', 'good' if website.webdoo_aeo_markdown else 'improve', 'aeo',
                                          _("Assistants can read the page as Markdown and find it in llms.txt.")
                                          if website.webdoo_aeo_markdown
                                          else _("Turn on Markdown versions of pages so assistants read it reliably.")))
        return checks
