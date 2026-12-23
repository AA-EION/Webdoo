-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
-- disconnect the AI provider: the copy would spend the credit of the real site
UPDATE webdoo_ai_engine
   SET api_key = NULL,
       access_token = NULL,
       refresh_token = NULL,
       token_expiry = NULL,
       oauth_state = NULL,
       oauth_verifier = NULL,
       oauth_pending = false,
       account = NULL;
