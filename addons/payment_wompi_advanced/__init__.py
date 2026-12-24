# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from . import (
    controllers,
    mcp_tools,  # noqa: F401
    models,
    wizards,
)


def _post_init_hook(env):
    env['payment.provider'].with_context(active_test=False).search([('code', '=', 'wompi')])._wompi_sync_methods()


def _uninstall_hook(env):
    providers = env['payment.provider'].with_context(active_test=False).search([('code', '=', 'wompi')])
    providers.write({'capture_manually': False, 'allow_tokenization': False})
    providers.payment_method_ids.write({
        'support_tokenization': False, 'support_refund': 'none', 'support_manual_capture': 'none',
    })
