# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import secrets
from urllib.parse import urlparse

from odoo import fields, models

ORGANIZATION_TYPES = [
    ('Organization', "Organization"),
    ('LocalBusiness', "Local business"),
    ('OnlineStore', "Online store"),
    ('ProfessionalService', "Professional service"),
    ('EducationalOrganization', "School or academy"),
    ('NGO', "Non-profit"),
    ('Person', "Person (personal site)"),
]
SOCIAL_FIELDS = ('social_facebook', 'social_twitter', 'social_linkedin', 'social_instagram', 'social_youtube',
                 'social_github', 'social_tiktok', 'social_discord')


class Website(models.Model):
    _inherit = 'website'

    webdoo_seo_auto_description = fields.Boolean(
        "Automatic descriptions", default=True,
        help="Pages without a description of their own use their first paragraph in search results and when "
             "shared.")
    webdoo_seo_faq_schema = fields.Boolean(
        "Describe FAQ blocks", default=True,
        help="Questions and answers of the accordion and FAQ blocks are described to search and answer engines "
             "as a FAQPage.")
    webdoo_seo_organization_type = fields.Selection(
        ORGANIZATION_TYPES, "Who publishes the site", default='Organization', required=True,
        help="How search engines describe the owner of the site (Schema.org type).")
    webdoo_seo_organization_description = fields.Text(
        "About the organization", translate=True,
        help="One or two sentences about who you are, given to search and answer engines.")
    webdoo_seo_same_as = fields.Text(
        "Other profiles",
        help="Other pages about you, one URL per line (Wikipedia, business directories, marketplaces). The social "
             "links of the company are added automatically.")
    webdoo_seo_indexnow = fields.Boolean(
        "Notify search engines", default=False,
        help="Tell search engines that use IndexNow (Bing, Yandex, Naver, Seznam...) right away when a page is "
             "published. Needs the site's domain. Google does not use IndexNow; it reads the sitemap.")
    webdoo_seo_indexnow_key = fields.Char("IndexNow key", copy=False, groups='website.group_website_designer')

    def write(self, vals):
        res = super().write(vals)
        if vals.get('webdoo_seo_indexnow'):
            for website in self.sudo().filtered(lambda w: not w.webdoo_seo_indexnow_key):
                website.webdoo_seo_indexnow_key = secrets.token_hex(16)
        return res

    # ------------------------------------------------------------------
    # Structured data: a fuller description of who publishes the site
    # ------------------------------------------------------------------
    def _webdoo_seo_same_as(self):
        self.ensure_one()
        company = self.company_id.sudo()
        urls = [company[f] for f in SOCIAL_FIELDS if f in company._fields and company[f]]
        urls += [u.strip() for u in (self.webdoo_seo_same_as or '').splitlines() if u.strip().startswith('http')]
        return list(dict.fromkeys(urls))

    def _prepare_jsonld_vals(self):
        vals = super()._prepare_jsonld_vals()
        company = self.company_id.sudo()
        kind = self.webdoo_seo_organization_type or 'Organization'
        vals['@type'] = kind
        if kind == 'Person':
            vals['image'] = vals.pop('logo', None)
        if self.webdoo_seo_organization_description:
            vals['description'] = self.webdoo_seo_organization_description
        same_as = self._webdoo_seo_same_as()
        if same_as:
            vals['sameAs'] = same_as
        if company.email:
            vals['email'] = company.email
        if company.phone:
            vals['telephone'] = company.phone
        if company.street or company.city:
            vals['address'] = {k: v for k, v in {
                '@type': 'PostalAddress',
                'streetAddress': ' '.join(filter(None, [company.street, company.street2])) or None,
                'addressLocality': company.city or None,
                'addressRegion': company.state_id.name or None,
                'postalCode': company.zip or None,
                'addressCountry': company.country_id.code or None,
            }.items() if v}
        return vals

    def _webdoo_seo_website_jsonld(self):
        """The WebSite node: the site itself, published by the organization."""
        self.ensure_one()
        base_url = self.get_base_url()
        node = {
            '@type': 'WebSite',
            '@id': f'{base_url}/#website',
            'name': self.name,
            'url': base_url,
            'inLanguage': [lang.code.replace('_', '-') for lang in self.language_ids] or None,
            'publisher': {'@id': f'{base_url}/#organization'},
        }
        return {k: v for k, v in node.items() if v}

    def _webdoo_seo_indexnow_host(self):
        self.ensure_one()
        domain = self.domain or ''
        return urlparse(domain if '://' in domain else f'https://{domain}').hostname if domain else ''
