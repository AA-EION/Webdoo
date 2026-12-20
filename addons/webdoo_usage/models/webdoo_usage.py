# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import os
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.tools import config

METRICS = [
    ('db_mb', 'Database (MB)'),
    ('filestore_mb', 'Files (MB)'),
    ('pages', 'Website pages'),
    ('internal_users', 'Internal users'),
    ('portal_users', 'Portal users'),
    ('visitors_30d', 'Visitors (30 days)'),
    ('pageviews_30d', 'Page views (30 days)'),
    ('modules', 'Installed modules'),
]
WARN_RATIO = 0.8


class WebdooUsage(models.Model):
    _name = 'webdoo.usage'
    _description = 'Webdoo usage snapshot'
    _order = 'date desc, id desc'

    date = fields.Date(required=True, default=fields.Date.context_today, index=True)
    db_mb = fields.Float('Database (MB)', digits=(16, 1))
    filestore_mb = fields.Float('Files (MB)', digits=(16, 1))
    pages = fields.Integer()
    internal_users = fields.Integer()
    portal_users = fields.Integer()
    visitors_30d = fields.Integer('Visitors (30 days)')
    pageviews_30d = fields.Integer('Page views (30 days)')
    modules = fields.Integer('Installed modules')

    _date_unique = models.Constraint('UNIQUE(date)', "One snapshot per day.")

    @api.model
    def _filestore_mb(self):
        path = config.filestore(self.env.cr.dbname)
        total = 0
        for root, _dirs, files in os.walk(path):
            for name in files:
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    pass
        return total / 1024 / 1024

    @api.model
    def _measure_one(self, metric):
        """Una métrica. Se calcula con sudo: son cifras de la instancia, no del usuario."""
        env = self.sudo().env
        since = fields.Datetime.now() - timedelta(days=30)
        users = env['res.users'].with_context(active_test=True)
        if metric == 'db_mb':
            env.cr.execute("SELECT pg_database_size(current_database())")
            return round(env.cr.fetchone()[0] / 1024 / 1024, 1)
        if metric == 'filestore_mb':
            return round(self._filestore_mb(), 1)
        if metric == 'pages':
            return env['website.page'].search_count([])
        if metric == 'internal_users':
            return users.search_count([('share', '=', False)])
        if metric == 'portal_users':
            return users.search_count([('share', '=', True), ('id', '!=', env.ref('base.public_user').id)])
        if metric == 'visitors_30d':
            return env['website.visitor'].search_count([('last_connection_datetime', '>=', since)])
        if metric == 'pageviews_30d':
            return env['website.track'].search_count([('visit_datetime', '>=', since)])
        if metric == 'modules':
            return env['ir.module.module'].search_count([('state', '=', 'installed')])
        raise ValueError(metric)

    @api.model
    def _measure(self):
        """Uso actual, sin guardarlo."""
        return {metric: self._measure_one(metric) for metric, _label in METRICS}

    @api.model
    def _snapshot(self):
        values = self._measure()
        today = fields.Date.context_today(self)
        existing = self.sudo().search([('date', '=', today)], limit=1)
        if existing:
            existing.write(values)
            return existing
        return self.sudo().create(dict(values, date=today))

    @api.model
    def _cron_snapshot(self):
        self._snapshot()
        self.env['webdoo.usage.limit']._notify()
        self.sudo().search([('date', '<', fields.Date.today() - timedelta(days=730))]).unlink()

    @api.model
    def _report(self):
        usage = self._measure()
        limits = {lim.metric: lim for lim in self.env['webdoo.usage.limit'].sudo().search([])}
        return {
            'usage': usage,
            'limits': {
                metric: {'value': lim.value, 'hard': lim.hard,
                         'ratio': round(usage[metric] / lim.value, 3) if lim.value else None}
                for metric, lim in limits.items()
            },
        }

    def action_measure_now(self):
        self._snapshot()


class WebdooUsageLimit(models.Model):
    _name = 'webdoo.usage.limit'
    _description = 'Webdoo usage limit'
    _order = 'metric'

    metric = fields.Selection(METRICS, required=True)
    value = fields.Float(required=True, help="0 means no limit")
    hard = fields.Boolean(help="Refuse new pages, users or files past this limit. Otherwise only warn.")
    current = fields.Float(compute='_compute_current')
    ratio = fields.Float(compute='_compute_current', string='Used (%)')

    _metric_unique = models.Constraint('UNIQUE(metric)', "One limit per metric.")

    def _compute_current(self):
        usage = self.env['webdoo.usage']._measure() if self else {}
        for limit in self:
            limit.current = usage.get(limit.metric, 0)
            limit.ratio = 100 * limit.current / limit.value if limit.value else 0

    @api.model
    def _check(self, metric, adding=0):
        """``UserError`` si un límite estricto de ``metric`` quedaría superado."""
        from odoo.exceptions import UserError  # noqa: PLC0415
        limit = self.sudo().search([('metric', '=', metric), ('hard', '=', True), ('value', '>', 0)], limit=1)
        if not limit:
            return
        current = self.env['webdoo.usage']._measure_one(metric)
        if current + adding > limit.value:
            label = dict(METRICS)[metric]
            raise UserError(_("This site reached its limit of %(label)s (%(value)s). Ask the administrator.",
                              label=label, value=limit.value))

    @api.model
    def _notify(self):
        """Aviso a los administradores cuando el uso pasa el 80 % de un límite."""
        admins = self.env.ref('base.group_system').sudo().all_user_ids.filtered('active')
        for limit in self.sudo().search([('value', '>', 0)]):
            if limit.ratio >= WARN_RATIO * 100 and admins:
                self.env['mail.mail'].sudo().create({
                    'subject': _("Webdoo usage: %(label)s at %(ratio)s%%", label=dict(METRICS)[limit.metric],
                                 ratio=round(limit.ratio)),
                    'body_html': _("<p>%(label)s: %(current)s of %(value)s.</p>", label=dict(METRICS)[limit.metric],
                                   current=round(limit.current, 1), value=limit.value),
                    'email_to': ','.join(admins.filtered('email').mapped('email')),
                    'auto_delete': True,
                })
