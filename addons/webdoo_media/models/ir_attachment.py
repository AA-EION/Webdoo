# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models
from odoo.tools.binary import BinaryBytes

from .credit_metadata import embed_credit

CREDIT_KEYS = ('provider', 'title', 'author', 'author_url', 'license', 'license_url', 'source_url')
CREDIT_MIMETYPES = ('image/jpeg', 'image/png', 'image/webp', 'image/svg+xml')


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    # Credit of a free photo or icon added from the image dialog. It is also
    # written inside the file (XMP, EXIF, PNG text, SVG metadata), and in
    # every copy the editor makes of it, so the credit travels with the image
    # without changing how the page looks. /media-credits lists them too.
    webdoo_media_provider = fields.Char("Free media source", readonly=True)
    webdoo_media_title = fields.Char("Media title", readonly=True)
    webdoo_media_author = fields.Char("Author", readonly=True)
    webdoo_media_author_url = fields.Char("Author link", readonly=True)
    webdoo_media_license = fields.Char("License", readonly=True)
    webdoo_media_license_url = fields.Char("License link", readonly=True)
    webdoo_media_source_url = fields.Char("Original", readonly=True)

    def _webdoo_media_credit(self, values):
        """The credit for new file contents: given in the values (a new free
        image, or a copy the editor makes when it crops or converts one), or
        taken from the image this file is made from (``original_id``, or the
        resized versions the editor stores under ``res_model`` ir.attachment)."""
        credit = {key: values.get(f'webdoo_media_{key}') or '' for key in CREDIT_KEYS}
        if any(credit.values()):
            return credit
        source = self.browse()
        if values.get('original_id'):
            source = self.browse(values['original_id'])
        elif values.get('res_model') == 'ir.attachment' and values.get('res_id'):
            source = self.browse(values['res_id'])
        elif len(self) == 1 and self.id:
            source = self
        source = source.sudo().exists()
        for _depth in range(3):
            if not source:
                break
            credit = {key: source[f'webdoo_media_{key}'] or '' for key in CREDIT_KEYS}
            if any(credit.values()):
                return credit
            source = source.original_id or (
                source.res_model == 'ir.attachment' and source.res_id and self.sudo().browse(source.res_id).exists())
        return {}

    def _postprocess_contents(self, values):
        values = super()._postprocess_contents(values)
        raw = values.get('raw')
        mimetype = values.get('mimetype')
        if raw and mimetype in CREDIT_MIMETYPES and (credit := self._webdoo_media_credit(values)):
            # After Odoo's resize, which would drop the metadata.
            data = raw.content if hasattr(raw, 'content') else bytes(raw)
            new = embed_credit(data, mimetype, credit)
            if new is not data:
                values['raw'] = BinaryBytes(new, filename=getattr(raw, 'filename', ''))
        return values
