#!/usr/bin/env python3
"""The skipped tests (v0.24.0 S8 F5) and the failing tests (v0.26.0 S5) of an Odoo test run, for test-module
--compact.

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

`failed` prints one line when tests failed:

  failed=<n> failed_tests=<Class.method>...

<n> counts the failing tests, each named once, space-separated, in the order of the log: Odoo logs each failure or
error at ERROR as `FAIL: <description>` or `ERROR: <description>` (logError of odoo/tests/result.py, or
odoo/tests/runner.py in older series), where the description is `Class.method`, `Subtest Class.method (<params>)` for a
subtest (named as its test), or `setUpClass (<module>.Class)` for an error before the class's tests ran (named
`Class.setUpClass`). Nothing is printed without such lines; a run that failed before any test (a module that does
not load) has none. Like `skipped`, it never changes the run's result.

Usage: test_summary.py skipped|failed <log>...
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
# A failing test's ERROR line (logError): its flavour and description.
FAILURE = re.compile(r'^(?:FAIL|ERROR): (.+)$')
# Class.method, optionally as a subtest (`Subtest Class.method (<params>)`).
TEST = re.compile(r'^(?:Subtest )?([A-Za-z_][\w.]*\.[A-Za-z_]\w*)(?: .*)?$')
# A class-level error (unittest's _ErrorHolder): `setUpClass (odoo.addons.<module>...Class)`.
CLASS_ERROR = re.compile(r'^(\w+) \((?:[\w.]+\.)?(\w+)\)$')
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


def failed(paths: list[str]) -> list[str]:
    """The failing tests (Class.method), each once, in the order of the log."""
    names: list[str] = []
    for line in lines(paths):
        match = LOG_LINE.match(line.rstrip('\n'))
        if not match or match.group(1) != 'ERROR':
            continue
        failure = FAILURE.match(match.group(3))
        if not failure:
            continue
        description = failure.group(1).strip()
        class_error = CLASS_ERROR.match(description)
        test = TEST.match(description)
        if class_error:
            name = f'{class_error.group(2)}.{class_error.group(1)}'
        elif test:
            name = test.group(1)
        else:
            name = '_'.join(description.split())
        if name not in names:
            names.append(name)
    return names


def main(arguments: list[str]) -> int:
    if not arguments or arguments[0] not in ('skipped', 'failed'):
        print('Usage: test_summary.py skipped|failed <log>...', file=sys.stderr)
        return 2
    if arguments[0] == 'failed':
        names = failed(arguments[1:])
        if names:
            print(f'failed={len(names)} failed_tests={" ".join(names)}')
        return 0
    count, reason = skipped(arguments[1:])
    if count:
        print(f'skipped={count} skip_reason={reason or NOT_LOGGED}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
