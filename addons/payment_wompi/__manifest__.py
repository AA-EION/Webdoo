# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Payment Provider: Wompi',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Accounting/Payment Providers',
    'sequence': 350,
    'summary': "Colombian payment provider (Bancolombia): cards, PSE, Nequi and Bancolombia transfers.",
    'description': " ",  # Non-empty string to avoid loading the README file.
    'depends': ['payment'],
    'data': [
        'views/payment_provider_views.xml',
        'data/payment_provider_data.xml',
        'data/payment_method_data.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'author': 'Issen Software Group',
    'license': 'LGPL-3',
}
