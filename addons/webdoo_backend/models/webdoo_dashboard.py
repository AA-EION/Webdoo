# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.tools import BinaryBytes
from odoo.tools.misc import file_open


class WebdooDashboard(models.AbstractModel):
    """Datos del tablero del sitio, la primera pantalla del backend."""
    _name = 'webdoo.dashboard'
    _description = "Website dashboard"

    @api.model
    def get_data(self):
        env = self.env
        website = (env.website or env['website'].search([], limit=1))
        now = fields.Datetime.now()
        week_ago = now - timedelta(days=7)
        two_weeks_ago = now - timedelta(days=14)
        data = {
            'website': {
                'id': website.id, 'name': website.name,
                'url': website.domain or env['ir.config_parameter'].sudo().get_str('web.base.url'),
                'configured': website.configurator_done,
            },
            'is_admin': env.user.has_group('base.group_system'),
            'cards': [],
        }
        Page = env['website.page'].sudo()
        pages = Page.search_count([('website_id', 'in', (website.id, False))])
        published = Page.search_count([('website_id', 'in', (website.id, False)), ('website_published', '=', True)])
        data['pages'] = {'total': pages, 'published': published, 'draft': pages - published}

        if 'webdoo.analytics.hit' in env:
            stats = env['webdoo.analytics.hit']._stats(website, 7)
            data['traffic'] = {
                'views': stats['views'], 'views_before': stats['previous_views'], 'visitors': stats['visitors'],
                'top_pages': [{'url': p['name'], 'views': p['views']} for p in stats['top_pages']],
                'sources': stats['sources'], 'cookieless': True,
            }
        else:
            data['traffic'] = self._website_track_traffic(website, week_ago, two_weeks_ago)

        if 'webdoo.form.submission' in env:
            forms = env['webdoo.form.submission'].sudo()._summary(website)
            data['forms'] = {'new': forms['unread'], 'week': forms['week']}
        if 'sale.order' in env and 'website_id' in env['sale.order']._fields:
            Order = env['sale.order'].sudo()
            domain = [('website_id', '=', website.id), ('state', '=', 'sale'), ('date_order', '>=', week_ago)]
            groups = Order._read_group(domain, ['currency_id'], ['amount_total:sum', '__count'])
            data['shop'] = {
                'orders': sum(count for _cur, _total, count in groups),
                'amounts': [{'currency': cur.symbol or cur.name, 'total': total} for cur, total, _count in groups],
            }
        engine = env['webdoo.ai.engine']._get()
        data['ai'] = {
            'mode': engine.mode, 'connected': engine.connected, 'status': engine.status,
            'pending_tasks': env['webdoo.ai.task'].sudo().search_count([('state', '=', 'pending')]),
        }
        if 'webdoo.module.package' in env:
            data['updates'] = env['webdoo.module.package'].sudo().search_count([('state', '=', 'staged')])
        if 'webdoo.health' in env:
            data['health'] = env['webdoo.health'].sudo()._summary(website)
        if 'webdoo.backup' in env:
            data['backup'] = env['webdoo.backup'].sudo()._summary()
        return data

    @api.model
    def _website_track_traffic(self, website, week_ago, two_weeks_ago):
        env = self.env
        Track = env['website.track'].sudo()
        views = Track.search_count([('visit_datetime', '>=', week_ago)])
        views_before = Track.search_count([('visit_datetime', '>=', two_weeks_ago), ('visit_datetime', '<', week_ago)])
        visitors = env['website.visitor'].sudo().search_count([('last_connection_datetime', '>=', week_ago),
                                                               ('website_id', '=', website.id)])
        top = Track._read_group([('visit_datetime', '>=', week_ago), ('url', '!=', False)], ['url'], ['__count'],
                                order='__count desc', limit=5)
        return {
            'views': views, 'views_before': views_before, 'visitors': visitors,
            'top_pages': [{'url': url, 'views': count} for url, count in top],
        }

    @api.model
    def _rename_system_bot(self):
        root = self.env.ref('base.partner_root', raise_if_not_found=False)
        if root and root.name == 'OdooBot':
            root.name = 'Webdoo Bot'
            with file_open('mail/static/src/img/odoobot.webp', 'rb') as f:
                root.image_1920 = BinaryBytes(f.read(), 'webdoo_bot.webp')
