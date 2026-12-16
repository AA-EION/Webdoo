# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models
from odoo.fields import Domain
from odoo.http import request

from odoo.addons.webdoo_aeo.tools.markdown import html_to_markdown


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _serve_page(cls):
        path = request.httprequest.path
        if path.endswith('.md') and request.env.website.webdoo_aeo_markdown:
            markdown = cls._webdoo_aeo_serve_markdown(path[:-3])
            if markdown is not None:
                return markdown
        return super()._serve_page()

    @classmethod
    def _webdoo_aeo_render_page(cls, page):
        """HTML of a published page as a visitor sees it, or None.

        Renders the page's view as ``website.page._get_response`` does, but
        without its response: that one is cached under the requested address
        (``webdoo_performance``), which here is the .md or llms-full.txt one.
        """
        if not (page.is_visible or request.env.user.has_group('website.group_website_designer')):
            return None
        if page.view_id.sudo().visibility not in (False, 'public'):
            return None
        return request.env['ir.ui.view']._render_template(page.view_id.id, {'main_object': page})

    @classmethod
    def _webdoo_aeo_serve_markdown(cls, url):
        """``/about-us.md`` (and ``/index.md`` for the homepage) in Markdown."""
        url = '/' if url in ('/index', '') else url
        website = request.env.website
        Page = request.env['website.page'].sudo().with_context(website_id=website.id)
        page = Page.search(website.website_domain() & Domain('url', '=', url) & Domain('website_published', '=', True)
                           & Domain('website_indexed', '=', True))._get_most_specific_pages()[:1]
        if not page:
            return None
        html = cls._webdoo_aeo_render_page(page)
        if html is None:
            return None
        if isinstance(html, bytes):
            html = html.decode()
        base_url = website.get_base_url()
        body = html_to_markdown(html, base_url, title=page.website_meta_title or page.name)
        return request.make_response(body, headers=[
            ('Content-Type', 'text/markdown; charset=utf-8'),
            # the HTML page stays the one search engines index
            ('Link', f'<{base_url}{page.url}>; rel="canonical"'),
        ])
