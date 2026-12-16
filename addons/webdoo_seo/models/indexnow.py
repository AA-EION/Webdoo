# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""IndexNow: tell search engines at once that a page was published.

Off by default. The protocol is open (https://www.indexnow.org/documentation):
one POST to the shared endpoint reaches every engine that takes part, and the
site proves it owns the domain with a key file it serves itself. Nothing in
Webdoo depends on it: the sitemap keeps working for every engine.
"""
import logging
import threading

import requests

from odoo import models, modules
from odoo.tools import config

_logger = logging.getLogger(__name__)

ENDPOINT = 'https://api.indexnow.org/indexnow'
TIMEOUT = 5
MAX_URLS = 10000  # protocol limit per request


def _post(payload):
    try:
        response = requests.post(ENDPOINT, json=payload, timeout=TIMEOUT,
                                 headers={'Content-Type': 'application/json; charset=utf-8'})
        if response.status_code >= 400:
            _logger.info("IndexNow answered %s for %s", response.status_code, payload['host'])
    except requests.RequestException as e:
        _logger.info("IndexNow not reached: %s", e)


class WebsitePublishedMixin(models.AbstractModel):
    _inherit = 'website.published.mixin'

    def _finalize_publication(self):
        res = super()._finalize_publication()
        urls = {}
        for record in self:
            website = record.website_id if 'website_id' in record._fields and record.website_id \
                else (self.env.website or self.env['website'].search([], limit=1))
            if website.webdoo_seo_indexnow and record.website_url:
                urls.setdefault(website, []).append(record.website_url)
        for website, paths in urls.items():
            website._webdoo_seo_indexnow_submit(paths)
        return res


class Website(models.Model):
    _inherit = 'website'

    def _webdoo_seo_indexnow_payload(self, paths):
        self.ensure_one()
        website = self.sudo()
        host = website._webdoo_seo_indexnow_host()
        if not (website.webdoo_seo_indexnow and website.webdoo_seo_indexnow_key and host):
            return None
        base = f'https://{host}'
        url_list = [p if p.startswith('http') else base + p for p in paths][:MAX_URLS]
        return {
            'host': host,
            'key': website.webdoo_seo_indexnow_key,
            'keyLocation': f'{base}/indexnow-{website.webdoo_seo_indexnow_key}.txt',
            'urlList': url_list,
        }

    def _webdoo_seo_indexnow_submit(self, paths):
        """Send ``paths`` after the transaction commits, without making the user wait."""
        payload = self._webdoo_seo_indexnow_payload(paths)
        if not payload:
            return None
        if modules.module.current_test or config.get('test_enable'):
            return payload

        def send():
            threading.Thread(target=_post, args=(payload,), daemon=True, name='webdoo-indexnow').start()
        self.env.cr.postcommit.add(send)
        return payload
