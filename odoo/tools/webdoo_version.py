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


# -- Compatibility of modules ------------------------------------------------
#
# Every Webdoo module says which releases it works with in its manifest:
#
#     'webdoo': {'source': '...', 'versions': '>=20.0.1'}
#
# The series (major version) comes from the module version (``20.0.1.2.0``);
# ``versions`` names the releases of that series (the intermediate versions)
# that the module supports. A spec is a comma-separated list of clauses that
# must all hold: ``>=20.0.3``, ``>=20.0.3,<20.0.9``, ``!=20.0.5``. A bare series
# in a clause means its release 0 (``<21.0`` is ``<21.0.0``). Releases of
# another series never match, whatever the spec says: moving series needs a
# release of the module for the new series.

SPEC_CLAUSE_RE = re.compile(r'^(>=|<=|==|!=|>|<)\s*(\d{2}\.\d)(?:\.(\d{1,4}))?$')
_OPS = {
    '>=': lambda a, b: a >= b, '>': lambda a, b: a > b,
    '<=': lambda a, b: a <= b, '<': lambda a, b: a < b,
    '==': lambda a, b: a == b, '!=': lambda a, b: a != b,
}


def parse_spec(spec):
    """``[(op, (major, minor, n)), ...]`` of a compatibility spec, or ValueError."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError('compatibility spec must be a non-empty string such as ">=20.0.1"')
    clauses = []
    for raw in spec.split(','):
        match = SPEC_CLAUSE_RE.match(raw.strip())
        if not match:
            raise ValueError(f'invalid clause {raw.strip()!r} in compatibility spec {spec!r}')
        op, series, number = match.groups()
        clauses.append((op, key(f'{series}.{number or 0}')))
    if not any(op in ('>=', '>', '==') for op, _v in clauses):
        raise ValueError(f'compatibility spec {spec!r} needs a lower bound (">=<series>.<n>")')
    return clauses


def matches(spec, version, series=None):
    """Whether release ``version`` satisfies ``spec`` (and is of ``series``, if given)."""
    if series and series_of(version) != series:
        return False
    target = key(version)
    return all(_OPS[op](target, bound) for op, bound in parse_spec(spec))


def check_spec(spec, series):
    """Validate a module's spec for ``series``; return the first release it accepts."""
    clauses = parse_spec(spec)
    major, minor = (int(x) for x in series.split('.'))
    # The smallest release of the series that satisfies every clause, if any.
    for number in range(0, 10000):
        if all(_OPS[op]((major, minor, number), bound) for op, bound in clauses):
            return f'{series}.{number}'
    raise ValueError(f'compatibility spec {spec!r} accepts no release of Webdoo {series}')
