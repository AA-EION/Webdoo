# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': "Wompi: payouts",
    'version': '1.0.0',
    'category': 'Accounting/Payment Providers',
    'summary': "Pay suppliers and employees with Wompi (Colombia), to bank accounts or Bre-B keys",
    'description': """
Wompi's payouts to third parties ("Pagos a Terceros"), a product with its own contract and its own keys:

* Payouts to bank accounts and to Bre-B keys, now, on a date or repeated, written here or from a bank file.
* The holder of a Bre-B key is checked before paying.
* One person prepares and another approves. Nobody can do either until an administrator allows it.
* A payout without an answer is never sent again: it is looked for by its reference.
* Balances, daily limits, reports, and the state of each payment.

It is off until an administrator writes the keys and turns it on.
""",
    'author': "Issen Software Group",
    'website': 'https://issensoftware.com',
    'depends': ['payment_wompi_advanced', 'mail'],
    'data': [
        'security/wompi_payouts_security.xml',
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'wizards/wompi_payout_report_views.xml',
        'views/wompi_payout_views.xml',
        'views/wompi_payout_connection_views.xml',
    ],
    'webdoo': {'versions': '>=20.0.0'},
    'license': 'LGPL-3',
}
