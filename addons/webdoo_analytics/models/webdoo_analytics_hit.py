# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from odoo import api, fields, models

KEEP_DAYS = 400
BOTS = ('bot', 'crawl', 'spider', 'slurp', 'facebookexternalhit', 'preview', 'headless', 'lighthouse',
        'curl', 'wget', 'python-requests', 'httpclient', 'monitor', 'uptime')


class WebdooAnalyticsHit(models.Model):
    _name = 'webdoo.analytics.hit'
    _description = "Page view"
    _order = 'day desc, id desc'
    _log_access = False  # sin create_uid/write_uid: menos peso por fila

    day = fields.Date(required=True, index=True)
    website_id = fields.Many2one('website', index=True, ondelete='cascade')
    path = fields.Char(required=True, index=True)
    visitor = fields.Char(help="Daily salted hash, cannot be followed across days")
    source = fields.Char(index=True, help="Referring site or utm_source")
    medium = fields.Char()
    campaign = fields.Char()
    device = fields.Selection([('mobile', "Phone"), ('tablet', "Tablet"), ('desktop', "Computer")])

    # ------------------------------------------------------------------
    @api.model
    def _daily_salt(self, day):
        Param = self.env['ir.config_parameter'].sudo()
        key = 'webdoo_analytics.salt'
        value = Param.get_str(key) or ''
        stamp, _sep, salt = value.partition(':')
        if stamp != str(day) or not salt:
            salt = secrets.token_hex(16)
            Param.set_str(key, f'{day}:{salt}')  # la sal de ayer se pierde: nada se puede unir
        return salt

    @api.model
    def _is_bot(self, user_agent):
        ua = (user_agent or '').lower()
        return not ua or any(word in ua for word in BOTS)

    @api.model
    def _device(self, width):
        try:
            width = int(width)
        except (TypeError, ValueError):
            return False
        if not width:
            return False
        return 'mobile' if width < 768 else 'tablet' if width < 1100 else 'desktop'

    @api.model
    def _record(self, website, path, referrer, width, ip, user_agent, source='', medium='', campaign=''):
        if self._is_bot(user_agent):
            return False
        day = fields.Date.context_today(self)
        salt = self._daily_salt(day)
        visitor = hashlib.sha256(f'{salt}|{website.id}|{ip}|{user_agent}'.encode()).hexdigest()[:16]
        ref_host = urlparse(referrer or '').hostname or ''
        own = {urlparse(website.domain or '').hostname, urlparse(website.get_base_url()).hostname}
        if ref_host in own:
            ref_host = ''
        return self.sudo().create({
            'day': day, 'website_id': website.id,
            'path': (path or '/')[:300],
            'visitor': visitor,
            'source': (source or ref_host or '')[:100] or False,
            'medium': (medium or '')[:50] or False,
            'campaign': (campaign or '')[:100] or False,
            'device': self._device(width),
        })

    # ------------------------------------------------------------------
    @api.model
    def _stats(self, website, days=7):
        """Views and visitors of the last ``days`` and of the period before, top lists."""
        today = fields.Date.context_today(self)
        start, prev_start = today - timedelta(days=days - 1), today - timedelta(days=2 * days - 1)
        Hit = self.sudo()
        base = [('website_id', '=', website.id)]

        def totals(domain):
            [(views, visitors)] = Hit._read_group(domain, [], ['__count', 'visitor:count_distinct'])
            return views, visitors

        current = base + [('day', '>=', start)]
        views, visitors = totals(current)
        prev_views, prev_visitors = totals(base + [('day', '>=', prev_start), ('day', '<', start)])

        def top(field, limit=5):
            groups = Hit._read_group(current + [(field, '!=', False)], [field], ['__count'],
                                     order='__count desc', limit=limit)
            return [{'name': value, 'views': count} for value, count in groups]

        per_day = dict(Hit._read_group(current, ['day:day'], ['__count']))
        series = [{'day': fields.Date.to_string(start + timedelta(days=i)),
                   'views': per_day.get(start + timedelta(days=i), 0)} for i in range(days)]
        return {
            'views': views, 'visitors': visitors,
            'previous_views': prev_views, 'previous_visitors': prev_visitors,
            'top_pages': top('path'), 'sources': top('source'), 'devices': top('device', 3),
            'series': series,
        }

    @api.model
    def _cron_prune(self):
        self.sudo().search([('day', '<', fields.Date.context_today(self) - timedelta(days=KEEP_DAYS))]).unlink()
