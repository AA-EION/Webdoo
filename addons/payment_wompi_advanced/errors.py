# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.exceptions import ValidationError


class WompiError(ValidationError):
    """A request to Wompi that did not work. ``code`` lets a caller tell the cases apart."""
    code = 'error'


class WompiStopped(WompiError):
    """Nothing was sent: the keys are missing, or this database may not move money."""
    code = 'stopped'


class WompiNoAnswer(WompiError):
    """Wompi did not answer. What was asked may have been done: find out before asking again."""
    code = 'no_answer'


class WompiRefused(WompiError):
    """Wompi answered no: nothing was done."""
    code = 'refused'

    def __init__(self, message, status=None, details=None):
        super().__init__(message)
        self.status = status
        self.details = details if isinstance(details, dict) else {}


class WompiRefundUnavailable(WompiError):
    """The money cannot be returned through the API. It has to be done in Wompi's panel."""
    code = 'refund_unavailable'
