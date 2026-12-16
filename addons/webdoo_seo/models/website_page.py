# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models

from odoo.addons.webdoo_seo.tools import content as page_content


class WebsitePage(models.Model):
    _name = 'website.page'
    _inherit = ['website.page', 'website.structured_data.mixin']

    # ------------------------------------------------------------------
    # Automatic description (Odoo's own fallback mechanism)
    # ------------------------------------------------------------------
    def _webdoo_seo_auto_description(self):
        self.ensure_one()
        website = self.env.website or self.website_id
        if website and not website.webdoo_seo_auto_description:
            return ''
        return page_content.first_description(self.view_id.sudo().arch_db or '')

    # ------------------------------------------------------------------
    # Structured data of a page: WebPage, its FAQ and its breadcrumb
    # ------------------------------------------------------------------
    def _webdoo_seo_faq(self):
        self.ensure_one()
        website = self.env.website or self.website_id
        if website and not website.webdoo_seo_faq_schema:
            return []
        return page_content.faq_items(self.view_id.sudo().arch_db or '')

    def _get_jsonld_dict(self, is_detail_page=False):
        schemas = super()._get_jsonld_dict(is_detail_page=is_detail_page)
        if len(self) != 1:
            return schemas
        website = self.env.website or self.website_id
        base_url = website.get_base_url()
        url = base_url + (self.url if self.url != '/' else '/')
        description = self.website_meta_description or self._webdoo_seo_auto_description()
        modified = self.view_write_date or self.write_date
        published = self.published_date or self.create_date
        page = {
            '@type': 'WebPage',
            '@id': f'{url}#webpage',
            'url': url,
            'name': self.website_meta_title or self.name,
            'description': description or None,
            'inLanguage': (self.env.lang or website.default_lang_id.code or '').replace('_', '-') or None,
            'isPartOf': {'@id': f'{base_url}/#website'},
            'datePublished': published.isoformat() if published else None,
            'dateModified': modified.isoformat() if modified else None,
        }
        if self.website_meta_og_img:
            page['primaryImageOfPage'] = base_url + self.website_meta_og_img if self.website_meta_og_img.startswith('/') \
                else self.website_meta_og_img
        schemas.append({k: v for k, v in page.items() if v})
        faq = self._webdoo_seo_faq()
        if faq:
            schemas.append({
                '@type': 'FAQPage',
                '@id': f'{url}#faq',
                'mainEntity': [{
                    '@type': 'Question',
                    'name': item['question'],
                    'acceptedAnswer': {'@type': 'Answer', 'text': item['answer']},
                } for item in faq],
            })
        return schemas

    def _get_breadcrumb_items(self, is_detail_page=False):
        items = super()._get_breadcrumb_items(is_detail_page=is_detail_page)
        if len(self) == 1 and self.url and self.url != '/':
            items.append((self.website_meta_title or self.name, self.url))
        return items


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    def _default_website_meta(self):
        """Pages keep their SEO fields on their view (website.page.get_website_meta)."""
        res = super()._default_website_meta()
        if self.page_ids:
            description = self.page_ids[:1]._webdoo_seo_auto_description()
            if description:
                res['default_meta_description'] = description
                res['default_opengraph'].setdefault('og:description', description)
        return res
