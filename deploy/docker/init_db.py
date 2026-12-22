# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Primera ejecución: instala Webdoo en la base vacía y la marca como de esta instancia.

El usuario ``admin`` nace con la contraseña ``admin`` (así lo crea Odoo): aquí se
cambia por la que generó la instalación (``admin_password``), antes de que el
sitio atienda la primera visita.

La marca (``ir_config_parameter`` ``webdoo.instance``) la comprueba el
orquestador antes de tocar la base: nunca opera sobre una base ajena.
"""
import configparser
import os
import subprocess
import sys
from pathlib import Path

import psycopg2
from passlib.hash import pbkdf2_sha512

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

conn = psycopg2.connect(host=options['db_host'], port=options['db_port'], user=options['db_user'],
                        password=options['db_password'], dbname=options['db_name'])
secret = options.get('admin_passwd', '')
if secret:
    # Comprueba la contraseña, no si la base es nueva: así también cubre una
    # primera instalación que se interrumpió antes de llegar aquí.
    with conn, conn.cursor() as cr:
        cr.execute("""
            SELECT u.id, u.password FROM res_users u
              JOIN ir_model_data d ON d.model = 'res.users' AND d.res_id = u.id
             WHERE d.module = 'base' AND d.name = 'user_admin' AND u.active
        """)
        row = cr.fetchone()
        stored = (row and row[1]) or ''
        if stored == 'admin' or (pbkdf2_sha512.identify(stored) and pbkdf2_sha512.verify('admin', stored)):
            cr.execute('UPDATE res_users SET password = %s WHERE id = %s', [pbkdf2_sha512.hash(secret), row[0]])
            print('The "admin" user now has the password generated for this deployment.', flush=True)  # noqa: T201

if instance:
    with conn, conn.cursor() as cr:
        cr.execute("""
            INSERT INTO ir_config_parameter (key, value, create_date, write_date)
            VALUES ('webdoo.instance', %s, now(), now())
            ON CONFLICT (key) DO NOTHING
        """, [instance])
conn.close()
