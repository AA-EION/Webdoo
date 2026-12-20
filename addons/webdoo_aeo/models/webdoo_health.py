# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Answer-engine checks added to Site Health."""
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class WebdooHealth(models.TransientModel):
    _inherit = 'webdoo.health'

    @api.model
    def _run(self, website):
        issues = super()._run(website)
        try:
            issues += self._check_aeo(website)
        except Exception:  # noqa: BLE001 - a broken check must not hide the others
            _logger.exception("health check _check_aeo failed")
        order = {'error': 0, 'warning': 1, 'info': 2}
        return sorted(issues, key=lambda i: order[i['level']])

    @api.model
    def _check_aeo(self, website):
        _ = self.env._
        issues = []
        settings = 'website.action_website_configuration'
        if website.webdoo_aeo_block_answer:
            issues.append({'level': 'warning', 'category': 'aeo', 'action': settings,
                           'title': _("AI answer engines are blocked"),
                           'detail': _("ChatGPT search, Claude, Perplexity and other assistants are asked not to read "
                                       "the site, so they will not cite or link it. Change it in Settings > Website.")})
        if not (website.llms_txt or '').strip() and not website.webdoo_aeo_llms_auto:
            issues.append({'level': 'info', 'category': 'aeo', 'action': settings,
                           'title': _("No llms.txt"),
                           'detail': _("AI assistants use /llms.txt to understand the site. Turn on the automatic "
                                       "one or write it in Settings > Website.")})
        if not website._webdoo_aeo_summary_text():
            issues.append({'level': 'info', 'category': 'aeo', 'action': settings,
                           'title': _("Say what the site is about"),
                           'detail': _("Write a short summary for AI assistants (Settings > Website > Automatic "
                                       "llms.txt), or a description for the homepage.")})
        pages = website._webdoo_aeo_pages()
        urls = ' '.join(pages.mapped('url')).lower()
        if not any(word in urls for word in ('about', 'nosotros', 'acerca', 'quienes', 'a-propos', 'uber', 'sobre')):
            issues.append({'level': 'info', 'category': 'aeo',
                           'title': _("No page about you"),
                           'detail': _("An “About us” page helps search and answer engines know who is behind the "
                                       "site and trust it.")})
        return issues
