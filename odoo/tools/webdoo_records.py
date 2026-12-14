# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Registro de cambios de un módulo por versión (``upgrade/records/<version>.json``).

Cada versión publicada de un módulo de Webdoo lleva una instantánea de lo que
el módulo aporta a la base de datos: modelos, campos y xmlids. Con las
instantáneas de todas sus versiones, el actualizador sabe qué cambió entre
cualquier par de versiones (aunque se salten varias) y puede comprobar que los
renombres y borrados tienen su script de ``migrations/``.

Formato (``schemaVersion`` 1)::

    {
      "schemaVersion": 1,
      "module": "mi_modulo",
      "version": "20.0.1.2.0",
      "models": {
        "mi.modelo": {
          "transient": false,
          "fields": {
            "name": {"type": "char", "required": true, "store": true},
            "partner_id": {"type": "many2one", "relation": "res.partner", "store": true}
          }
        }
      },
      "xmlids": {"mi_modulo.vista_form": {"model": "ir.ui.view", "noupdate": false}},
      "renames": {"fields": {"mi.modelo": {"viejo": "nuevo"}}, "models": {}, "xmlids": {}}
    }

``renames`` lo escribe el autor a mano: sobrevive a una nueva instantánea.
Este archivo solo usa la biblioteca estándar salvo :func:`snapshot`, que
recibe un ``env`` de Odoo.
"""
import json
from pathlib import Path

SCHEMA_VERSION = 1
RECORDS_DIR = ('upgrade', 'records')
STRUCTURAL_MODELS = {
    'ir.model', 'ir.model.fields', 'ir.model.fields.selection',
    'ir.model.constraint', 'ir.model.relation',
}
FIELD_KEYS = ('type', 'relation', 'required', 'store', 'translate', 'company_dependent')


def records_dir(module_path):
    return Path(module_path).joinpath(*RECORDS_DIR)


def snapshot(env, module):
    """Instantánea de lo que ``module`` (instalado) aporta a la base de datos."""
    cr = env.cr
    cr.execute("SELECT latest_version FROM ir_module_module WHERE name=%s AND state='installed'", [module])
    row = cr.fetchone()
    if not row:
        raise ValueError(f'module {module!r} is not installed')
    version = row[0]

    cr.execute("""
        SELECT m.model, m.transient
          FROM ir_model_data d JOIN ir_model m ON m.id = d.res_id
         WHERE d.module = %s AND d.model = 'ir.model'
    """, [module])
    models = {name: {'transient': bool(transient), 'fields': {}} for name, transient in cr.fetchall()}

    cr.execute("""
        SELECT f.model, f.name, f.ttype, f.relation, f.required, f.store, f.translate, f.company_dependent
          FROM ir_model_data d JOIN ir_model_fields f ON f.id = d.res_id
         WHERE d.module = %s AND d.model = 'ir.model.fields'
    """, [module])
    for model, name, ttype, relation, required, store, translate, company_dependent in cr.fetchall():
        entry = {'type': ttype, 'store': bool(store)}
        if relation:
            entry['relation'] = relation
        if required:
            entry['required'] = True
        if translate:
            entry['translate'] = True
        if company_dependent:
            entry['company_dependent'] = True
        models.setdefault(model, {'extends': True, 'fields': {}})['fields'][name] = entry

    cr.execute("""
        SELECT name, model, noupdate FROM ir_model_data
         WHERE module = %s AND model NOT IN %s
    """, [module, tuple(STRUCTURAL_MODELS)])
    xmlids = {f'{module}.{name}': {'model': model, 'noupdate': bool(noupdate)}
              for name, model, noupdate in cr.fetchall()}

    return {
        'schemaVersion': SCHEMA_VERSION,
        'module': module,
        'version': version,
        'models': _sorted(models),
        'xmlids': _sorted(xmlids),
    }


def _sorted(value):
    if isinstance(value, dict):
        return {key: _sorted(value[key]) for key in sorted(value)}
    return value


def write_snapshot(data, module_path):
    """Escribe la instantánea conservando los ``renames`` que haya escrito el autor."""
    path = records_dir(module_path) / f"{data['version']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        previous = json.loads(path.read_text('utf-8'))
        if previous.get('renames'):
            data = dict(data, renames=previous['renames'])
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', 'utf-8')
    return path


def load(path):
    data = json.loads(Path(path).read_text('utf-8'))
    if data.get('schemaVersion') != SCHEMA_VERSION:
        raise ValueError(f'{path}: unsupported schemaVersion {data.get("schemaVersion")!r}')
    return data


def available_versions(module_path):
    """Versiones con instantánea, en orden."""
    from odoo.tools.webdoo_package import version_key  # noqa: PLC0415
    folder = records_dir(module_path)
    if not folder.is_dir():
        return []
    return sorted((p.stem for p in folder.glob('*.json')), key=version_key)


def diff(old, new):
    """Cambios de ``old`` a ``new`` (dos instantáneas del mismo módulo).

    Los renombres declarados en ``new['renames']`` se aplican antes de
    comparar, así que un campo renombrado no aparece como borrado + añadido.
    """
    renames = new.get('renames') or {}
    model_renames = renames.get('models') or {}
    field_renames = renames.get('fields') or {}
    xmlid_renames = renames.get('xmlids') or {}

    old_models = {model_renames.get(k, k): v for k, v in old.get('models', {}).items()}
    new_models = new.get('models', {})
    result = {
        'from': old.get('version'), 'to': new.get('version'),
        'models_added': sorted(set(new_models) - set(old_models)),
        'models_removed': sorted(set(old_models) - set(new_models)),
        'fields_added': {}, 'fields_removed': {}, 'fields_changed': {},
        'renames': renames,
    }
    for model in sorted(set(old_models) & set(new_models)):
        ren = field_renames.get(model, {})
        old_fields = {ren.get(k, k): v for k, v in old_models[model].get('fields', {}).items()}
        new_fields = new_models[model].get('fields', {})
        added = sorted(set(new_fields) - set(old_fields))
        removed = sorted(set(old_fields) - set(new_fields))
        changed = {}
        for name in sorted(set(old_fields) & set(new_fields)):
            delta = {
                key: [old_fields[name].get(key), new_fields[name].get(key)]
                for key in FIELD_KEYS
                if old_fields[name].get(key) != new_fields[name].get(key)
            }
            if delta:
                changed[name] = delta
        if added:
            result['fields_added'][model] = added
        if removed:
            result['fields_removed'][model] = removed
        if changed:
            result['fields_changed'][model] = changed

    old_xmlids = {xmlid_renames.get(k, k) for k in old.get('xmlids', {})}
    new_xmlids = set(new.get('xmlids', {}))
    result['xmlids_added'] = sorted(new_xmlids - old_xmlids)
    result['xmlids_removed'] = sorted(old_xmlids - new_xmlids)
    return result


def needs_migration_script(change):
    """``True`` si el cambio pierde datos sin un script de ``migrations/``.

    Borrar un modelo o un campo almacenado, o cambiar el tipo o la relación
    de un campo almacenado, exige un script; añadir nunca lo exige.
    """
    if change['models_removed'] or change['fields_removed']:
        return True
    for fields in change['fields_changed'].values():
        for delta in fields.values():
            if 'type' in delta or 'relation' in delta or delta.get('store') == [True, False]:
                return True
    return False


def has_migration_scripts(module_path, version):
    """Odoo acepta ``migrations/20.0.1.2.0`` y también ``migrations/1.2.0``."""
    short = version.split('.', 2)[2] if version.count('.') == 4 else version
    for name in {version, short}:
        folder = Path(module_path) / 'migrations' / name
        if folder.is_dir() and any(folder.glob('*.py')):
            return True
    return False


def check_chain(module_path):
    """Revisa que cada salto entre instantáneas consecutivas tenga lo necesario.

    Devuelve una lista de problemas (vacía si todo está bien).
    """
    versions = available_versions(module_path)
    problems = []
    if not versions:
        return [f'{module_path}: no upgrade/records/*.json snapshots']
    for previous, current in zip(versions, versions[1:]):
        change = diff(load(records_dir(module_path) / f'{previous}.json'),
                      load(records_dir(module_path) / f'{current}.json'))
        if needs_migration_script(change) and not has_migration_scripts(module_path, current):
            problems.append(f'{previous} -> {current}: data-losing change without migrations/{current}/*.py')
    return problems
