# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Subir un respaldo de Webdoo y restaurarlo (migrándolo si es de una serie anterior)."""
import hashlib
import io
import json
import os
import tarfile
import tempfile

from odoo import _, fields, models, release
from odoo.exceptions import UserError
from odoo.tools import webdoo_runtime

BACKUP_FILES = {'manifest.json', 'db.dump', 'filestore.tar.gz'}
MAX_BACKUP_BYTES = 20 * 1024 * 1024 * 1024


def inspect_backup(data):
    """Valida un respaldo ``webdoo-backup`` (.tar). Devuelve su manifest.

    Rechaza los respaldos de Odoo (zip con ``dump.sql``) y cualquier otra cosa.
    """
    if data[:2] == b'PK':
        raise UserError(_("This looks like an Odoo backup (zip). Webdoo only restores Webdoo backups."))
    try:
        archive = tarfile.open(fileobj=io.BytesIO(data))
    except tarfile.TarError as e:
        raise UserError(_("This file is not a Webdoo backup.")) from e
    with archive:
        members = {m.name: m for m in archive.getmembers()}
        if set(members) != BACKUP_FILES or not all(m.isfile() for m in members.values()):
            raise UserError(_("A Webdoo backup holds exactly manifest.json, db.dump and filestore.tar.gz."))
        try:
            manifest = json.loads(archive.extractfile(members['manifest.json']).read())
        except ValueError as e:
            raise UserError(_("The backup manifest is not valid JSON.")) from e
        if manifest.get('format') != 'webdoo-backup' or manifest.get('schemaVersion') != 1:
            raise UserError(_("This is not a Webdoo backup."))
        for name, sha in (manifest.get('files') or {}).items():
            if name not in members:
                raise UserError(_("The backup is incomplete (%s).", name))
            digest = hashlib.sha256(archive.extractfile(members[name]).read()).hexdigest()
            if digest != sha:
                raise UserError(_("The backup is corrupted (%s).", name))
    current = int(release.serie.split('.')[0])
    try:
        series = int(str(manifest.get('series', '')).split('.')[0])
    except ValueError as e:
        raise UserError(_("The backup does not say which Webdoo series it comes from.")) from e
    if series > current:
        raise UserError(_("This backup comes from Webdoo %(backup)s, newer than this Webdoo (%(current)s).",
                          backup=manifest['series'], current=release.serie))
    return manifest


class WebdooBackupRestore(models.TransientModel):
    _name = 'webdoo.backup.restore'
    _description = 'Restore a Webdoo backup'

    file = fields.Binary(string='Backup (.tar)', required=True)
    filename = fields.Char()
    summary = fields.Text(readonly=True)
    confirm = fields.Boolean(string='I understand that the current site will be replaced')

    def action_restore(self):
        self.ensure_one()
        if not webdoo_runtime.is_managed():
            raise UserError(_("Restoring backups needs the Webdoo Orchestrator (Docker or direct install)."))
        if not self.confirm:
            raise UserError(_("Confirm that the current site will be replaced."))
        data = bytes(self.file.content)
        if len(data) > MAX_BACKUP_BYTES:
            raise UserError(_("The backup is too large to upload here; restore it with the orchestrator CLI."))
        manifest = inspect_backup(data)
        sha = hashlib.sha256(data).hexdigest()
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(data)
        try:
            Orchestrator = self.env['webdoo.orchestrator']
            Orchestrator._to_outbox(tmp.name, f'{sha}.tar')
        finally:
            os.unlink(tmp.name)
        imported = Orchestrator._request('POST', '/v1/import', {'sha256': sha})
        job = Orchestrator._request('POST', '/v1/rollback', {'backup_id': imported['id']})
        record = self.env['webdoo.orchestrator.job']._track(job, 'rollback')
        record.result = _("Restoring the backup of %(instance)s (Webdoo %(series)s).",
                          instance=manifest.get('instance'), series=manifest.get('series'))
        return {'type': 'ir.actions.act_window', 'res_model': 'webdoo.orchestrator.job', 'res_id': record.id,
                'view_mode': 'form', 'target': 'current'}
