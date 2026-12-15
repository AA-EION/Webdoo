# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
from odoo import _, api, models
from odoo.exceptions import UserError


def _no_chat():
    raise UserError(_("Chat, channels and calls are not available in Webdoo."))


class DiscussChannel(models.Model):
    """Webdoo no tiene chat, canales ni llamadas entre usuarios."""
    _inherit = 'discuss.channel'

    @api.model
    def _get_or_create_chat(self, *args, **kwargs):
        _no_chat()

    @api.model
    def _create_channel(self, *args, **kwargs):
        _no_chat()

    @api.model
    def _create_group(self, *args, **kwargs):
        _no_chat()


class DiscussChannelMember(models.Model):
    _inherit = 'discuss.channel.member'

    def _rtc_join_call(self, *args, **kwargs):
        _no_chat()
