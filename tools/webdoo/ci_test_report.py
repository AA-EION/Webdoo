#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Judge an Odoo test log against the list of known failures.

    tools/webdoo/ci_test_report.py /tmp/tests.log

Every failing test (``FAIL:``/``ERROR:`` lines of Odoo's test runner) is named
``<module>:<Class>.<test>``. The run fails if a test fails that is not in
``tools/webdoo/ci_known_failures.txt``, or if the log has an ERROR or CRITICAL
line that is not a test result (a module that does not install, a crash).
Known failures that passed are reported so that the list can shrink.

The list is for failures that Odoo's own code shows in Webdoo's reduced set
of modules and that are not yet understood or fixed; each line says why. It
must not hold failures caused by Webdoo's changes: fix those.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KNOWN = ROOT / 'tools' / 'webdoo' / 'ci_known_failures.txt'
RESULT_RE = re.compile(r' (?:ERROR|CRITICAL) \S+ odoo\.addons\.([a-z0-9_]+)\.\S*: (?:FAIL|ERROR): (?:Subtest )?(\S+)')
ERROR_RE = re.compile(r' (?:ERROR|CRITICAL) ')
# Summary lines the runner writes after failures; they are not extra problems.
SUMMARY_RE = re.compile(r'odoo\.tests\.result: \d+ failed|odoo\.modules\.loading: (?:Module \S+: \d+ failures|At least one test failed)'
                        r'|odoo\.tests\.suite: ERROR: setUpClass')


def known_failures():
    names = {}
    if KNOWN.is_file():
        for line in KNOWN.read_text(encoding='utf-8').splitlines():
            name, _, reason = line.partition('#')
            if name.strip():
                names[name.strip()] = reason.strip()
    return names


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    lines = Path(argv[0]).read_text(encoding='utf-8', errors='replace').splitlines()
    known = known_failures()
    failed, others = set(), []
    for line in lines:
        if match := RESULT_RE.search(line):
            module, test = match.groups()
            failed.add(f"{module}:{test.split('(')[0]}")
        elif ERROR_RE.search(line) and not SUMMARY_RE.search(line):
            others.append(line.strip()[:300])
    if failed:
        # A failing test logs the query it broke on; that line is part of the failure.
        others = [line for line in others if 'odoo.sql_db: bad query' not in line]
    new = sorted(f for f in failed if f not in known)
    for name in sorted(failed & known.keys()):
        print(f'known failure: {name} ({known[name]})')  # noqa: T201
    for line in others:
        print(f'::error::{line}')  # noqa: T201
    for name in new:
        print(f'::error::{name} fails and is not a known failure')  # noqa: T201
    print(f'{len(failed)} failing tests, {len(new)} new, {len(others)} other errors.')  # noqa: T201
    return 1 if new or others else 0


if __name__ == '__main__':
    sys.exit(main())
