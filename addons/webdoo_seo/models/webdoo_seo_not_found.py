# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging
import re
from urllib.parse import urlparse

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

MAX_ROWS = 2000
IGNORED_RE = re.compile(
    r'^/(web|websocket|static|longpolling|mcp|odoo|\.well-known)(/|$)'
    r'|\.(php|asp|aspx|jsp|cgi|env|ini|sql|bak|git)(\?|$)'
    r'|/wp-(admin|content|includes|login)', re.IGNORECASE)


class WebdooSeoNotFound(models.Model):
    """Addresses visitors asked for that do not exist, to redirect them.

    Only the path, a hit counter, the dates and the referring site are kept:
    nothing about the visitor.
    """
    _name = 'webdoo.seo.not_found'
    _description = "Page not found"
    _order = 'hits desc, last_seen desc'
    _rec_name = 'url'

    website_id = fields.Many2one('website', required=True, ondelete='cascade', index=True)
    url = fields.Char("Address", required=True, index=True)
    hits = fields.Integer("Visits", default=1)
    first_seen = fields.Datetime("First visit", default=fields.Datetime.now)
    last_seen = fields.Datetime("Last visit", default=fields.Datetime.now)
    referrer = fields.Char("Linked from", help="The site of the last link that led here, when the browser said so.")

    _url_uniq = models.Constraint('unique(website_id, url)', "Each address is listed once per website.")

    @api.model
    def _record(self, website_id, url, referrer=''):
        """Count a visit to a missing address.

        Runs in its own short transaction, because the request's transaction
        is rolled back when the "page not found" answer is sent; that is why
        it writes with SQL (an upsert, so concurrent visits do not collide).
        """
        url = (url or '')[:512]
        if not url.startswith('/') or IGNORED_RE.search(url):
            return
        host = (urlparse(referrer).hostname or '')[:255] if referrer else ''
        try:
            with self.env.registry.cursor() as cr:
                cr.execute("""
                    INSERT INTO webdoo_seo_not_found (website_id, url, hits, first_seen, last_seen, referrer,
                                                      create_date, write_date)
                    VALUES (%s, %s, 1, now() at time zone 'UTC', now() at time zone 'UTC', NULLIF(%s, ''),
                            now() at time zone 'UTC', now() at time zone 'UTC')
                    ON CONFLICT (website_id, url) DO UPDATE
                       SET hits = webdoo_seo_not_found.hits + 1, last_seen = EXCLUDED.last_seen,
                           referrer = COALESCE(EXCLUDED.referrer, webdoo_seo_not_found.referrer)
                """, (website_id, url, host))
        except Exception:  # noqa: BLE001 - counting must never break the 404 page
            _logger.debug("could not count a missing page", exc_info=True)

    @api.autovacuum
    def _gc_old_rows(self):
        """Keep the list short: the most visited addresses and the recent ones."""
        self.env.cr.execute("""
            DELETE FROM webdoo_seo_not_found WHERE id IN (
                SELECT id FROM webdoo_seo_not_found ORDER BY hits DESC, last_seen DESC OFFSET %s)
        """, (MAX_ROWS,))

    def action_create_redirect(self):
        """Open the redirect form of Website > Configuration > Redirects, filled in."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'website.rewrite',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_name': self.env._("Missing page %s", self.url),
                'default_url_from': self.url,
                'default_redirect_type': '301',
                'default_website_id': self.website_id.id,
            },
        }

    def _create_redirect(self, url_to, redirect_type='301'):
        """What the redirect form does when it is saved (used by MCP)."""
        self.ensure_one()
        return self.env['website.rewrite'].create({
            'name': self.env._("Missing page %s", self.url),
            'url_from': self.url,
            'url_to': url_to,
            'redirect_type': redirect_type,
            'website_id': self.website_id.id,
        })
