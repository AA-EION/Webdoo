# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import Command
from odoo.tests import HttpCase, new_test_user


class TestUi(HttpCase):

    def test_01_mail_tour(self):
        self.start_tour("/odoo", 'discuss_channel_tour', login="admin")

    def test_02_mail_create_channel_no_mail_tour(self):
        self.env['res.users'].create({
            'email': '', # User should be able to create a channel even if no email is defined
            'group_ids': [Command.set([self.ref('base.group_user'), self.ref('base.group_user_regular')])],
            'name': 'Test User',
            'login': 'testuser',
            'password': 'testuser',
        })
        self.start_tour("/odoo", 'discuss_channel_tour', login='testuser')

    # basic rendering test of the configuration menu in Discuss
    def test_03_mail_discuss_configuration_tour(self):
        self.start_tour("/odoo", "discuss_configuration_tour", login="admin")

    def test_05_can_create_channel_tour(self):
        self.env["discuss.channel"].create({"name": "Sports"})
        test_user = new_test_user(self.env, login="test_user", password="test_user")
        settings = test_user.res_users_settings_id
        settings.set_res_users_settings({"channel_notifications": "all"})
        self.start_tour("odoo/discuss", "can_create_channel_from_form_view", login=test_user.login)
