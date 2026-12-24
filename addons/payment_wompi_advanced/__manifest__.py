# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': "Wompi: refunds, saved methods and charges",
    'version': '1.0.0',
    'category': 'Accounting/Payment Providers',
    'summary': "Refund, save payment methods, charge them, and find lost payments with Wompi (Colombia)",
    'description': """
Completes the Wompi payment provider for any module that uses Webdoo's payments:

* Saved cards, Nequi, DaviPlata and Bancolombia accounts, and charges with them.
* Voids and refunds, and reversals made in Wompi's panel.
* Reserve an amount on a card and capture it later.
* Payments started from the server with any of Wompi's methods.
* Expiry and taxes on Wompi's payment page.
* A search every 30 minutes for payments that never got an answer.

Needs the private key of the Wompi account. Without it, payments work as before.
""",
    'author': "Issen Software Group",
    'website': 'https://issensoftware.com',
    'depends': ['payment_wompi', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'data/payment_method_data.xml',
        'data/ir_cron_data.xml',
        'wizards/wompi_manual_refund_views.xml',
        'views/payment_provider_views.xml',
        'views/payment_transaction_views.xml',
        'views/save_method_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': ['payment_wompi_advanced/static/src/**/*'],
    },
    'post_init_hook': '_post_init_hook',
    'uninstall_hook': '_uninstall_hook',
    'webdoo': {'versions': '>=20.0.0'},
    'license': 'LGPL-3',
}
