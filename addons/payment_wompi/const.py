# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.

# https://docs.wompi.co/docs/colombia/widget-checkout-web/
CHECKOUT_URL = 'https://checkout.wompi.co/p/'
API_URLS = {
    'test': 'https://sandbox.wompi.co/v1',
    'live': 'https://production.wompi.co/v1',
}

SUPPORTED_CURRENCIES = ['COP']

DEFAULT_PAYMENT_METHOD_CODES = {'card', 'pse', 'nequi', 'bancolombia'}

# Wompi payment_method_type -> code of the payment method in Webdoo
PAYMENT_METHODS_MAPPING = {
    'card': 'CARD',
    'pse': 'PSE',
    'nequi': 'NEQUI',
    'bancolombia': 'BANCOLOMBIA_TRANSFER',
}

# https://docs.wompi.co/docs/colombia/eventos/ (final states: APPROVED, VOIDED, DECLINED, ERROR)
STATUS_MAPPING = {
    'pending': ('PENDING',),
    'done': ('APPROVED',),
    'cancel': ('VOIDED',),
    'declined': ('DECLINED',),
    'error': ('ERROR',),
}
