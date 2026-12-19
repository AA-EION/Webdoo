# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import logging
from urllib.parse import urlparse

from lxml import etree
from lxml import html as lxml_html

from odoo import _, api, fields, models, tools
from odoo.tools import file_open

_logger = logging.getLogger(__name__)

HEAVY_IMAGE = 1024 * 1024  # 1 MB
TITLE_MAX = 60
DESCRIPTION_MAX = 160
LEVELS = [('error', "To fix"), ('warning', "To improve"), ('info', "Good to know")]
CACHE_KEY = 'webdoo_health.last_run'


class WebdooHealth(models.TransientModel):
    _name = 'webdoo.health'
    _description = "Site health check"

    website_id = fields.Many2one('website', required=True, default=lambda self: self._default_website())
    line_ids = fields.One2many('webdoo.health.line', 'health_id')
    error_count = fields.Integer(compute='_compute_counts')
    warning_count = fields.Integer(compute='_compute_counts')
    info_count = fields.Integer(compute='_compute_counts')
    score = fields.Integer(compute='_compute_counts', help="100 when nothing is left to fix")

    def _compute_display_name(self):
        for check in self:
            check.display_name = _("Site health")

    @api.model
    def _default_website(self):
        return self.env.website or self.env['website'].search([], limit=1)

    @api.depends('line_ids.level')
    def _compute_counts(self):
        for check in self:
            levels = check.line_ids.mapped('level')
            check.error_count = levels.count('error')
            check.warning_count = levels.count('warning')
            check.info_count = levels.count('info')
            check.score = max(0, 100 - 15 * check.error_count - 4 * check.warning_count)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            record._fill()
        return records

    def action_run_again(self):
        self.line_ids.unlink()
        self._fill()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'current'}

    def _fill(self):
        self.ensure_one()
        issues = self._run(self.website_id)
        self.line_ids = [(0, 0, {
            'level': i['level'], 'category': i['category'], 'title': i['title'], 'detail': i.get('detail') or '',
            'url': i.get('url') or False, 'res_model': i.get('res_model') or False, 'res_id': i.get('res_id') or 0,
            'action_xmlid': i.get('action') or False,
        }) for i in issues]
        self._store_summary(self.website_id, issues)

    # ------------------------------------------------------------------
    # Comprobaciones
    # ------------------------------------------------------------------
    @api.model
    def _run(self, website):
        issues = []
        for method in (self._check_pages, self._check_images, self._check_setup, self._check_independence):
            try:
                issues += method(website)
            except Exception:  # una comprobación rota no debe tumbar las demás
                _logger.exception("health check %s failed", method.__name__)
        order = {'error': 0, 'warning': 1, 'info': 2}
        return sorted(issues, key=lambda i: order[i['level']])

    def _site_host(self, website):
        base = website.domain or self.env['ir.config_parameter'].sudo().get_str('web.base.url') or ''
        return urlparse(base if '://' in base else f'https://{base}').hostname or ''

    @api.model
    def _check_pages(self, website):
        issues = []
        pages = self.env['website.page'].sudo().with_context(website_id=website.id).search([
            ('website_id', 'in', (website.id, False)), ('website_published', '=', True)])._get_most_specific_pages()
        host = self._site_host(website)
        for page in pages:
            ref = {'url': page.url, 'res_model': 'website.page', 'res_id': page.id}
            if not page.website_meta_description:
                issues.append(dict(ref, level='warning', category='seo', title=_("No description: %s", page.url),
                                   detail=_("Search engines show a description under the title. Write one in "
                                            "Site > Properties > SEO (up to %s characters).", DESCRIPTION_MAX)))
            elif len(page.website_meta_description) > DESCRIPTION_MAX:
                issues.append(dict(ref, level='info', category='seo', title=_("Long description: %s", page.url),
                                   detail=_("Search engines cut descriptions after about %s characters.", DESCRIPTION_MAX)))
            title = page.website_meta_title or page.name or ''
            if len(title) > TITLE_MAX:
                issues.append(dict(ref, level='info', category='seo', title=_("Long title: %s", page.url),
                                   detail=_("Titles longer than %s characters are cut in search results.", TITLE_MAX)))
            try:
                tree = lxml_html.fromstring(page.view_id.arch_db or '<div/>')
            except (etree.ParserError, ValueError):
                continue
            h1 = tree.xpath('//h1')
            if not h1:
                issues.append(dict(ref, level='warning', category='seo', title=_("No main heading: %s", page.url),
                                   detail=_("Give the page one Heading 1 with what it is about.")))
            elif len(h1) > 1:
                issues.append(dict(ref, level='info', category='seo', title=_("Several main headings: %s", page.url),
                                   detail=_("%s Heading 1 on the page; one is clearer for search engines.", len(h1))))
            missing_alt = [img for img in tree.xpath('//img') if not (img.get('alt') or '').strip()
                           and img.get('role') != 'presentation']
            if missing_alt:
                issues.append(dict(ref, level='warning', category='accessibility',
                                   title=_("Images without description: %s", page.url),
                                   detail=_("%s images have no alternative text, which blind visitors and search "
                                            "engines need. Double-click each image > Description.", len(missing_alt))))
            external = sorted({urlparse(src).hostname for src in tree.xpath('//iframe/@src | //script/@src')
                               if src.startswith(('http://', 'https://', '//')) and urlparse(src).hostname
                               and urlparse(src).hostname != host})
            if external:
                issues.append(dict(ref, level='info', category='independence',
                                   title=_("Loads from other servers: %s", page.url),
                                   detail=_("The page embeds content from %s. Visitors' browsers contact those "
                                            "servers, and the page breaks if they are down.", ', '.join(external))))
        return issues

    @api.model
    def _check_images(self, website):
        heavy = self.env['ir.attachment'].sudo().search([
            ('public', '=', True), ('mimetype', 'like', 'image/'), ('file_size', '>', HEAVY_IMAGE),
            ('website_id', 'in', (website.id, False)) if 'website_id' in self.env['ir.attachment']._fields else (1, '=', 1),
        ], limit=50)
        return [{
            'level': 'warning', 'category': 'performance', 'res_model': 'ir.attachment', 'res_id': img.id,
            'title': _("Heavy image: %s", img.name),
            'detail': _("%(size)s MB. Images over 1 MB slow the site on phones; upload a smaller one or let "
                        "the editor optimize it.", size=round(img.file_size / 1024 / 1024, 1)),
        } for img in heavy]

    @api.model
    def _check_setup(self, website):
        issues = []
        Param = self.env['ir.config_parameter'].sudo()
        if not self.env['ir.mail_server'].sudo().search_count([]) and \
                (tools.config.get('smtp_server') or 'localhost') == 'localhost':
            issues.append({'level': 'error', 'category': 'setup', 'title': _("Outgoing email is not set up"),
                           'detail': _("Form submissions, password resets and order emails cannot leave the "
                                       "server. Add an outgoing mail server in Settings."),
                           'action': 'base.action_ir_mail_server_list'})
        if 'webdoo.form.submission' in self.env and not (
                Param.get_str('webdoo_forms.notify_email') or website.company_id.sudo().email):
            issues.append({'level': 'warning', 'category': 'setup', 'title': _("No email receives the forms"),
                           'detail': _("Set the company email or the forms address in the website settings."),
                           'action': 'website.action_website_configuration'})
        if not website.domain:
            issues.append({'level': 'warning', 'category': 'setup', 'title': _("The website has no domain"),
                           'detail': _("Set its domain in the website settings so links, the sitemap and "
                                       "shared previews use it."),
                           'action': 'website.action_website_configuration'})
        if not website.logo or bytes(website.logo) == bytes(website._default_logo()):
            issues.append({'level': 'info', 'category': 'setup', 'title': _("The website uses the default logo"),
                           'detail': _("Upload your logo from the editor (click the logo in the header).")})
        if not website.favicon or bytes(website.favicon) == bytes(website._default_favicon()):
            issues.append({'level': 'info', 'category': 'setup', 'title': _("The website uses the default icon"),
                           'detail': _("Upload a favicon in the website settings."),
                           'action': 'website.action_website_configuration'})
        admin = self.env.ref('base.user_admin', raise_if_not_found=False)
        if admin and admin.active and self._has_password(admin, 'admin'):
            issues.append({'level': 'error', 'category': 'security',
                           'title': _("The administrator still has the password \"admin\""),
                           'detail': _("Anyone can sign in as administrator. Change it now."),
                           'res_model': 'res.users', 'res_id': admin.id})
        if 'webdoo.ai.engine' in self.env:
            engine = self.env['webdoo.ai.engine'].sudo()._get()
            if engine.mode == 'none':
                issues.append({'level': 'info', 'category': 'setup', 'title': _("No AI engine chosen"),
                               'detail': _("Choose one to write texts, translate and optimize pages."),
                               'action': 'webdoo_ai.webdoo_ai_engine_action'})
        if 'webdoo.backup' in self.env:
            summary = self.env['webdoo.backup'].sudo()._summary()
            if summary['managed'] and not summary['count']:
                issues.append({'level': 'error', 'category': 'setup', 'title': _("No backup yet"),
                               'detail': _("Make one now in Webdoo > Backups."),
                               'action': 'webdoo_orchestrator.action_webdoo_backup'})
        if 'webdoo.module.package' in self.env:
            staged = self.env['webdoo.module.package'].sudo().search_count([('state', '=', 'staged')])
            if staged:
                issues.append({'level': 'warning', 'category': 'setup',
                               'title': _("%s module updates are waiting", staged),
                               'detail': _("Apply them in Webdoo > Modules.")})
        return issues

    @api.model
    def _has_password(self, user, password):
        self.env.cr.execute('SELECT COALESCE(password, \'\') FROM res_users WHERE id = %s', [user.id])
        hashed = self.env.cr.fetchone()[0]
        if not hashed:
            return False
        try:
            return user._crypt_context().verify(password, hashed)
        except ValueError:
            return False

    @api.model
    def _check_independence(self, website):
        theme = website.theme_id
        if not theme:
            return []
        try:
            with file_open(f'{theme.name}/static/src/scss/primary_variables.scss') as f:
                scss = f.read()
        except FileNotFoundError:
            return []
        if "'url':" in scss:
            return [{'level': 'info', 'category': 'independence',
                     'title': _("The theme loads its fonts from Google Fonts"),
                     'detail': _("%s uses web fonts from Google: visitors' browsers contact Google on every page. "
                                 "Pick system fonts in the editor (Theme > Fonts) or a Webdoo theme to avoid it.",
                                 theme.shortdesc or theme.name)}]
        return []

    # ------------------------------------------------------------------
    # Resumen (tablero) y cron
    # ------------------------------------------------------------------
    @api.model
    def _store_summary(self, website, issues):
        data = json.loads(self.env['ir.config_parameter'].sudo().get_str(CACHE_KEY) or '{}')
        data[str(website.id)] = {
            'date': fields.Datetime.to_string(fields.Datetime.now()),
            'errors': sum(i['level'] == 'error' for i in issues),
            'warnings': sum(i['level'] == 'warning' for i in issues),
        }
        self.env['ir.config_parameter'].sudo().set_str(CACHE_KEY, json.dumps(data))

    @api.model
    def _summary(self, website):
        data = json.loads(self.env['ir.config_parameter'].sudo().get_str(CACHE_KEY) or '{}').get(str(website.id))
        if not data:
            issues = self._run(website)
            self._store_summary(website, issues)
            data = json.loads(self.env['ir.config_parameter'].sudo().get_str(CACHE_KEY))[str(website.id)]
        return {'issues': data['errors'] + data['warnings'], 'errors': data['errors'], 'date': data['date']}

    @api.model
    def _cron_check(self):
        for website in self.env['website'].sudo().search([]):
            self._store_summary(website, self._run(website))


class WebdooHealthLine(models.TransientModel):
    _name = 'webdoo.health.line'
    _description = "Site health issue"
    _order = 'sequence, id'

    health_id = fields.Many2one('webdoo.health', required=True, ondelete='cascade')
    sequence = fields.Integer()
    level = fields.Selection(LEVELS, required=True)
    category = fields.Selection([
        ('seo', "SEO"), ('accessibility', "Accessibility"), ('performance', "Speed"),
        ('independence', "Independence"), ('setup', "Setup"), ('security', "Security"),
    ], required=True)
    title = fields.Char(required=True)
    detail = fields.Text()
    url = fields.Char()
    res_model = fields.Char()
    res_id = fields.Integer()
    action_xmlid = fields.Char()

    def action_fix(self):
        self.ensure_one()
        if self.url:
            return {'type': 'ir.actions.act_url', 'url': self.url, 'target': 'self'}
        if self.action_xmlid:
            return self.env['ir.actions.actions']._for_xml_id(self.action_xmlid)
        if self.res_model and self.res_id:
            return {'type': 'ir.actions.act_window', 'res_model': self.res_model, 'res_id': self.res_id,
                    'view_mode': 'form'}
        return False
