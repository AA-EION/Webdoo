# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import api, models
from odoo.fields import Domain

from .webdoo_preview_link import current_grants


class IrAccess(models.Model):
    _inherit = 'ir.access'

    def _get_access_context(self):
        # Access domains are cached by this: what a link allows stays with its request.
        yield from super()._get_access_context()
        grants = current_grants()
        if grants:
            yield tuple((model, tuple(sorted(ids))) for model, ids in sorted(grants.items()))


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _access_domain(self, operation):
        domain = super()._access_domain(operation)
        if operation == 'read' and (ids := current_grants().get(self._name)):
            domain |= Domain('id', 'in', list(ids))
        return domain
