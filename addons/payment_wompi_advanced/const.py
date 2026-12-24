# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.payment_wompi import const as wompi_const

# Payment methods that payment_wompi does not know. Wompi's page offers the ones active in the account.
PAYMENT_METHODS = {
    'daviplata': 'DAVIPLATA',
    'bancolombia_qr': 'BANCOLOMBIA_QR',
    'bancolombia_collect': 'BANCOLOMBIA_COLLECT',
    'bancolombia_bnpl': 'BANCOLOMBIA_BNPL',
    'puntos_colombia': 'PCOL',
    'su_plus': 'SU_PLUS',
}
wompi_const.PAYMENT_METHODS_MAPPING.update(PAYMENT_METHODS)

# Methods that can be saved here: code in Webdoo -> (type of payment source, resource of its token)
SAVED_METHODS = {
    'card': ('CARD', 'cards'),
    'nequi': ('NEQUI', 'nequi'),
    'bancolombia': ('BANCOLOMBIA_TRANSFER', 'bancolombia_transfer'),
    'daviplata': ('DAVIPLATA', 'daviplata'),
}
# Wompi documents disconnecting a saved method only for these.
SOURCES_WITH_VOID = ('DAVIPLATA', 'BANCOLOMBIA_TRANSFER')

# What each method needs to start a payment from the server. Wompi checks the rest.
REQUIRED_DETAILS = {
    'CARD': ('token', 'installments'),
    'NEQUI': ('phone_number',),
    'PSE': ('user_type', 'user_legal_id_type', 'user_legal_id', 'financial_institution_code', 'payment_description'),
    'BANCOLOMBIA_TRANSFER': ('payment_description',),
    'BANCOLOMBIA_QR': ('payment_description',),
    'BANCOLOMBIA_COLLECT': (),
    'BANCOLOMBIA_BNPL': (),
    'PCOL': (),
    'DAVIPLATA': (),
    'SU_PLUS': (),
}
# Card data must go from the browser to Wompi. It is refused here, even if a module sends it.
CARD_DATA = {'number', 'card_number', 'cvc', 'cvv', 'exp_month', 'exp_year', 'card_holder'}
# What Wompi signs in its notices of payments
SIGNED_IN_PAYMENTS = ('transaction.id', 'transaction.status', 'transaction.amount_in_cents')

TAXES = ('VAT', 'CONSUMPTION')
WIDGET_URL = 'https://checkout.wompi.co/widget.js'

REQUEST_TIMEOUT = 20
# Wompi only voids recent payments and does not publish the limit.
VOID_HOURS = 24
# Its last notice arrives after 24 hours. Only then "Wompi does not have it" is final.
FINAL_HOURS = 25
CHECK_DRAFT_DAYS = 2
CHECK_PENDING_DAYS = 30
