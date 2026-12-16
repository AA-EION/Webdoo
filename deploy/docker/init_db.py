# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Primera ejecución: instala Webdoo en la base vacía y la marca como de esta instancia.

La marca (``ir_config_parameter`` ``webdoo.instance``) la comprueba el
orquestador antes de tocar la base: nunca opera sobre una base ajena.
"""
import configparser
import os
import subprocess
import sys
from pathlib import Path

import psycopg2

conf_path = sys.argv[1]
parser = configparser.ConfigParser(interpolation=None)
parser.read(conf_path)
options = parser['options']
instance = os.environ.get('WEBDOO_INSTANCE', '')

conn = psycopg2.connect(host=options['db_host'], port=options['db_port'], user=options['db_user'],
                        password=options['db_password'], dbname=options['db_name'])
conn.autocommit = True
with conn.cursor() as cr:
    cr.execute("SELECT to_regclass('ir_module_module') IS NOT NULL")
    initialized = cr.fetchone()[0]
    if initialized:
        cr.execute("SELECT value FROM ir_config_parameter WHERE key = 'webdoo.instance'")
        row = cr.fetchone()
        if row and instance and row[0] != instance:
            sys.exit(f"database {options['db_name']} belongs to Webdoo instance {row[0]!r}, not {instance!r}")
    else:
        cr.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
        if cr.fetchone()[0]:
            sys.exit(f"database {options['db_name']} is not empty and is not a Webdoo database; refusing to use it")
conn.close()

if not initialized:
    subprocess.run([sys.executable, str(Path(__file__).resolve().parents[2] / 'odoo-bin'), '-c', conf_path, '-i', 'website',
                    '--stop-after-init', '--no-http'], check=True)

if instance:
    conn = psycopg2.connect(host=options['db_host'], port=options['db_port'], user=options['db_user'],
                            password=options['db_password'], dbname=options['db_name'])
    with conn, conn.cursor() as cr:
        cr.execute("""
            INSERT INTO ir_config_parameter (key, value, create_date, write_date)
            VALUES ('webdoo.instance', %s, now(), now())
            ON CONFLICT (key) DO NOTHING
        """, [instance])
    conn.close()
