-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
-- stop sending form submissions to the webhook of the real site
DELETE FROM ir_config_parameter
 WHERE key IN ('webdoo_forms.webhook_url', 'webdoo_forms.webhook_secret');
