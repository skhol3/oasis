#!/usr/bin/env python3
"""The skipped tests of an Odoo test run (v0.24.0 S8 F5), for test-module --compact.

Odoo ends a run whose tests were skipped as a passing one: exit 0 and `0 failed, 0 error(s) of <n> tests`, the
skips only in its log, so a tour skipped because websocket-client is missing (recipes/odoo-testing/tours.md) looked
like a pass. This reads the run's logs and prints one line when tests were skipped:

  skipped=<n> skip_reason=<reason>

<n> counts Odoo's skip lines, INFO lines whose message starts with `skipped ` (addSkip of odoo/tests/result.py in
the newer series, odoo/tests/runner.py in the older ones). <reason> is the first one the log gives: the newer
series write it in the skip line (`skipped <test> : <reason>`); the older ones do not (`skipped <test>`), so it is
the last warning that the skip's logger, or one below it (the test class's logger, which the browser warns with),
wrote since that test started (its `Starting <test> ...` line); `not logged` when no skip has one. The reason is one line of at most REASON_CHARS
characters (`…` marks a cut). Nothing is printed without skipped tests, and a log that cannot be read counts as
empty: the summary never changes the run's result.

Usage: test_summary.py skipped <log>...
"""
import re
import sys

# Odoo's log format (odoo/netsvc.py): `<date> <time>,<ms> <pid> <level> <database> <logger>: <message>`, as
# pi/lib/output.ts reads it.
LOG_LINE = re.compile(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \d+ (\w+) \S+ ([\w.]+): (.*)$')
SKIPPED = 'skipped '
STARTING = 'Starting '
REASON_SEPARATOR = ' : '
NOT_LOGGED = 'not logged'
REASON_CHARS = 200


def lines(paths: list[str]):
    for path in paths:
        try:
            with open(path, encoding='utf-8', errors='replace') as stream:
                yield from stream
        except OSError:
            continue


def one_line(text: str) -> str:
    text = ' '.join(text.split())
    return text if len(text) <= REASON_CHARS else text[:REASON_CHARS - 1] + '…'


def skipped(paths: list[str]) -> tuple[int, str | None]:
    """(number of skipped tests, the first reason the log gives or None)."""
    count, reason = 0, None
    # The warnings (logger, message) of the test that is running: since the last `Starting` line.
    warnings: list[tuple[str, str]] = []
    for line in lines(paths):
        match = LOG_LINE.match(line.rstrip('\n'))
        if not match:
            continue
        level, logger, message = match.groups()
        if level == 'WARNING':
            warnings.append((logger, message))
        elif level == 'INFO' and message.startswith(STARTING):
            warnings = []
        elif level == 'INFO' and message.startswith(SKIPPED):
            count += 1
            if reason is None:
                _test, separator, given = message.partition(REASON_SEPARATOR)
                if separator and given.strip():
                    reason = one_line(given)
                else:
                    found = [text for name, text in warnings if name == logger or name.startswith(logger + '.')]
                    if found and found[-1].strip():
                        reason = one_line(found[-1])
    return count, reason


def main(arguments: list[str]) -> int:
    if not arguments or arguments[0] != 'skipped':
        print('Usage: test_summary.py skipped <log>...', file=sys.stderr)
        return 2
    count, reason = skipped(arguments[1:])
    if count:
        print(f'skipped={count} skip_reason={reason or NOT_LOGGED}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
