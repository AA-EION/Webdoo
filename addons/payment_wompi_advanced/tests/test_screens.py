# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo.tests import tagged

from odoo.addons.payment_wompi_advanced.tests.common import WompiCase


@tagged('post_install', '-at_install')
class TestWompiScreens(WompiCase):

    def test_my_account_offers_the_methods_that_can_be_saved(self):
        self.wompi.write({'allow_tokenization': True, 'is_published': True})
        self.authenticate(self.portal_user.login, self.portal_user.login)
        page = self.url_open(self._build_url('/my/payment_method')).text
        self.assertIn('data-payment-method-code="card"', page)
        self.assertNotIn('data-payment-method-code="pse"', page)
