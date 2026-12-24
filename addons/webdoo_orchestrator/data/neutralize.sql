-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
-- this database is another site: it must not identify itself as the original,
-- nor accept the sessions and the signed links of the original
UPDATE ir_config_parameter SET value = gen_random_uuid()::text
 WHERE key IN ('database.uuid', 'database.secret');
DELETE FROM ir_config_parameter
 WHERE key = 'web.base.url.freeze';

-- these two only talk to the orchestrator of this server
UPDATE ir_cron SET active = true
 WHERE id IN (SELECT res_id FROM ir_model_data
               WHERE model = 'ir.cron' AND module = 'webdoo_orchestrator'
                 AND name IN ('ir_cron_poll_orchestrator_jobs', 'ir_cron_sync_backups'));
