# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import models

PREVIEW_MODELS = {'website.page', 'product.template'}


class WebsitePublishedMixin(models.AbstractModel):
    """What a viewing link shows of each model. A module makes its own model
    previewable by overriding ``_webdoo_preview_supported``, and the other two
    when a record is public, or needs others to be seen, in its own way."""
    _inherit = 'website.published.mixin'

    def _webdoo_preview_supported(self):
        """Not every published model: reading a contact, for example, shows more than its page."""
        return self._name in PREVIEW_MODELS

    def _webdoo_preview_is_public(self):
        """Whether a visitor sees the record without a link."""
        self.ensure_one()
        visitor = self.env.website.user_id
        return bool(self.website_published and self.with_user(visitor).has_access('read'))

    def _webdoo_preview_records(self):
        """``{model: ids}`` that the visitor may read while the link works, besides what is public."""
        return {self._name: self.ids}
