# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': "Wompi: payment links",
    'version': '1.0.0',
    'category': 'Accounting/Payment Providers',
    'summary': "Create payment links with Wompi (Colombia) and see who paid them",
    'description': """
Payment links of Wompi that do not need an order:

* A fixed amount or the one the customer writes, for one payment or many.
* Expiry, taxes, delivery address, legal ID and up to two questions of your own.
* The list of payments of each link, with the customer's answers.

The payments are recorded here only for information: they create no invoice and no order.
""",
    'author': "Issen Software Group",
    'website': 'https://issensoftware.com',
    'depends': ['payment_wompi_advanced'],
    'data': [
        'security/wompi_payment_link_security.xml',
        'security/ir.access.csv',
        'views/wompi_payment_link_views.xml',
    ],
    'webdoo': {'versions': '>=20.0.0'},
    'license': 'LGPL-3',
}
