# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    # Credit of a free photo or icon added from the image dialog. Licenses such
    # as CC BY ask to name the author and the license where the image is used;
    # the /media-credits page lists them.
    webdoo_media_provider = fields.Char("Free media source", readonly=True)
    webdoo_media_title = fields.Char("Media title", readonly=True)
    webdoo_media_author = fields.Char("Author", readonly=True)
    webdoo_media_author_url = fields.Char("Author link", readonly=True)
    webdoo_media_license = fields.Char("License", readonly=True)
    webdoo_media_license_url = fields.Char("License link", readonly=True)
    webdoo_media_source_url = fields.Char("Original", readonly=True)
