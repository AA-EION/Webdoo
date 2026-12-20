# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Site-wide SEO checks added to Site Health (webdoo_health)."""
import logging
from collections import defaultdict
from urllib.parse import urlparse

from werkzeug.exceptions import MethodNotAllowed, NotFound
from werkzeug.routing import RequestRedirect

from odoo import api, models

from odoo.addons.webdoo_seo.tools import content as page_content

_logger = logging.getLogger(__name__)
NOT_FOUND_ALERT = 5  # visits to a missing address before it is reported


class WebdooHealth(models.TransientModel):
    _inherit = 'webdoo.health'

    @api.model
    def _run(self, website):
        issues = super()._run(website)
        for method in (self._check_seo_site, self._check_seo_not_found):
            try:
                issues += method(website)
            except Exception:  # noqa: BLE001 - a broken check must not hide the others
                _logger.exception("health check %s failed", method.__name__)
        order = {'error': 0, 'warning': 1, 'info': 2}
        return sorted(issues, key=lambda i: order[i['level']])

    @api.model
    def _seo_pages(self, website):
        return self.env['website.page'].sudo().with_context(website_id=website.id).search([
            ('website_id', 'in', (website.id, False)), ('website_published', '=', True),
        ])._get_most_specific_pages()

    @api.model
    def _check_seo_site(self, website):
        _ = self.env._
        issues = []
        pages = self._seo_pages(website)
        titles, descriptions = defaultdict(list), defaultdict(list)
        known = self._seo_known_paths(website, pages)
        router = self.env['ir.http'].routing_map().bind('localhost')
        lang_codes = {lang.url_code for lang in website.language_ids}
        host = self._site_host(website)
        broken = defaultdict(set)
        for page in pages:
            if not page.website_indexed:
                continue
            titles[(page.website_meta_title or page.name or '').strip().lower()].append(page)
            if page.website_meta_description:
                descriptions[page.website_meta_description.strip().lower()].append(page)
            for link in page_content.parse(page.view_id.arch_db or '')['links']:
                path = self._seo_internal_path(link['href'], host)
                if path and not self._seo_path_exists(path, known, router, lang_codes):
                    broken[page].add(path)
        for title, same in titles.items():
            if title and len(same) > 1:
                issues.append({'level': 'warning', 'category': 'seo', 'url': same[0].url,
                               'res_model': 'website.page', 'res_id': same[0].id,
                               'title': _("Same title on %(n)s pages: %(urls)s", n=len(same),
                                          urls=', '.join(p.url for p in same[:5])),
                               'detail': _("Search engines show one of them and may skip the others. Give each "
                                           "page its own title in Site > Optimize SEO.")})
        for description, same in descriptions.items():
            if len(same) > 1:
                issues.append({'level': 'info', 'category': 'seo', 'url': same[0].url,
                               'res_model': 'website.page', 'res_id': same[0].id,
                               'title': _("Same description on %(n)s pages: %(urls)s", n=len(same),
                                          urls=', '.join(p.url for p in same[:5])),
                               'detail': _("Each page should say what it is about in its own words.")})
        for page, paths in broken.items():
            issues.append({'level': 'warning', 'category': 'seo', 'url': page.url,
                           'res_model': 'website.page', 'res_id': page.id,
                           'title': _("Links to missing pages: %s", page.url),
                           'detail': _("These links lead to “page not found”: %s. Fix them in Site > Optimize "
                                       "SEO > Broken links, or add a redirect.", ', '.join(sorted(paths)[:10]))})
        if not website._webdoo_seo_same_as():
            issues.append({'level': 'info', 'category': 'seo',
                           'title': _("Search engines do not know your other profiles"),
                           'detail': _("Add your social links (Settings > Companies) or other profiles (Settings > "
                                       "Website > SEO) so search and answer engines connect them to your site."),
                           'action': 'website.action_website_configuration'})
        return issues

    @api.model
    def _check_seo_not_found(self, website):
        _ = self.env._
        missing = self.env['webdoo.seo.not_found'].sudo().search([
            ('website_id', '=', website.id), ('hits', '>=', NOT_FOUND_ALERT)], limit=20)
        if not missing:
            return []
        return [{'level': 'warning', 'category': 'seo',
                 'title': _("%s missing addresses get visits", len(missing)),
                 'detail': _("Visitors and search engines keep asking for %s. Redirect them to the right page in "
                             "Website > Configuration > Pages not found.", ', '.join(missing[:5].mapped('url'))),
                 'action': 'webdoo_seo.webdoo_seo_not_found_action'}]

    # ------------------------------------------------------------------
    @api.model
    def _seo_known_paths(self, website, pages):
        known = {p.url for p in pages} | {'/'}
        rewrites = self.env['website.rewrite'].sudo().search([
            ('url_from', '!=', False), ('redirect_type', 'in', ('301', '302', '308')),
            ('website_id', 'in', (website.id, False))])
        known |= set(rewrites.mapped('url_from'))
        return known

    @api.model
    def _seo_internal_path(self, href, host):
        if href.startswith('//'):
            href = 'https:' + href
        parsed = urlparse(href)
        if parsed.scheme and parsed.scheme not in ('http', 'https'):
            return None
        if parsed.hostname and parsed.hostname != host:
            return None
        path = parsed.path or '/'
        if not path.startswith('/') or '{' in path or '$' in path:
            return None
        return path

    @api.model
    def _seo_path_exists(self, path, known, router, lang_codes):
        if path in known or path.rstrip('/') in known:
            return True
        parts = path.split('/', 2)
        if len(parts) > 1 and parts[1] in lang_codes:
            path = '/' + (parts[2] if len(parts) > 2 else '')
            if path in known or path.rstrip('/') in known:
                return True
        if path.startswith(('/web/', '/website/', '/web/image', '/web/content')):
            return True
        try:
            router.match(path, method='GET')
            return True
        except (RequestRedirect, MethodNotAllowed):
            return True
        except NotFound:
            pass
        # files of the media library are served by the fallback
        return bool(self.env['ir.attachment'].sudo().search_count([('url', '=', path)], limit=1))
