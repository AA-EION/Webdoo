-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
-- stop telling the search engines about page changes
UPDATE website SET webdoo_seo_indexnow = false;
