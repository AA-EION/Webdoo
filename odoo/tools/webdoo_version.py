# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Webdoo release numbers (standard library only: the orchestrator loads it too).

Odoo numbers its series (``20.0``) and never its fixes. Webdoo publishes every
change that lands on a series branch as a release ``<series>.<n>``
(``20.0.1``, ``20.0.2``...). Moving inside a series is a minor update; moving
to another series (``20.0`` -> ``21.0``) is a major upgrade with OpenUpgrade.

The number of a build is in the ``WEBDOO_VERSION`` file at the root of the
code, written by the release workflow (``tools/webdoo/release_manifest.py``).
A checkout without that file is a development build: ``version()`` returns
``None``.
"""
import re
from pathlib import Path

VERSION_RE = re.compile(r'^(\d{2}\.\d)\.(\d{1,4})$')
ROOT = Path(__file__).resolve().parents[2]


def is_version(value):
    return bool(VERSION_RE.match(value or ''))


def check(value):
    if not is_version(value):
        raise ValueError(f'invalid Webdoo version {value!r} (expected <series>.<n>, e.g. 20.0.3)')
    return value


def series_of(value):
    return VERSION_RE.match(check(value)).group(1)


def key(value):
    """Sort key: ``20.0.10`` comes after ``20.0.9`` and before ``21.0.0``."""
    series, number = VERSION_RE.match(check(value)).groups()
    major, minor = series.split('.')
    return (int(major), int(minor), int(number))


def is_minor_update(current, target):
    """Same series and newer: an update that only needs ``-u`` of changed modules."""
    return series_of(current) == series_of(target) and key(target) > key(current)


def version(root=ROOT):
    """Version of this build, or ``None`` for a development checkout."""
    path = Path(root) / 'WEBDOO_VERSION'
    try:
        value = path.read_text(encoding='utf-8').strip()
    except OSError:
        return None
    return value if is_version(value) else None
