# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class PublisherWarrantyContract(models.AbstractModel):
    _inherit = 'publisher_warranty.contract'

    @api.model
    def _get_sys_logs(self):
        """Odoo's weekly "Publisher: Update Notification" job sends the
        database id, the number of users, the site address, the installed apps
        and the company name, email and phone to services.odoo.com. Webdoo
        does not call home: nothing is sent and nothing comes back."""
        _logger.debug("Webdoo does not send publisher warranty messages.")
        return {'messages': []}
