-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
-- agents connected to the real site have to connect to the copy again
UPDATE webdoo_mcp_token SET revoked = true;
