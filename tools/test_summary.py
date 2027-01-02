#!/usr/bin/env python3
"""The skipped tests (v0.24.0 S8 F5), the failing tests (v0.26.0 S5) and the number of tests (v0.27.0 S2) of an
Odoo test run, for test-module --compact.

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

`failed` prints one line when the log says whether tests failed (v0.30.0 S1: `failed=0` included):

  failed=<n> failed_tests=<Class.method>...
  failed=0

<n> counts the failing tests, each named once, space-separated, in the order of the log: Odoo logs each failure or
error at ERROR as `FAIL: <description>` or `ERROR: <description>` (logError of odoo/tests/result.py, or
odoo/tests/runner.py in older series), with the logger of the test's module (`logging.getLogger(test.__module__)`).
Only these lines count (v0.27.0 S1): the logger is a test module's (`odoo.addons.<module>.tests...`, the description
`Class.method`, or `Subtest Class.method (<params>)` for a subtest, named as its test), the error holder's for an
error before the class's tests ran (`setUpClass (<module>.Class)`, named `Class.setUpClass`; odoo.tests.suite in the
newer series, unittest.suite in the older ones), or the test result's (TEST_RESULT_LOGGERS). A description of
another shape is named as written, its whitespace runs replaced by `_`, so failed_tests stays a space-separated list.
failed_tests follows only when <n> is not 0. Without such lines it prints `failed=0` when the log has Odoo's summary
(see `tests`) and every summary counts 0 failed and 0 errors; nothing when it has no summary (a run that failed
before any test, a module that does not load), or when a summary counts failures no line names, so `failed=0` never
claims a result the log does not give. Like `skipped`, it never changes the run's result.

`tests` prints how many tests ran (v0.27.0 S2):

  tests=<n>

from Odoo's summary `<f> failed, <e> error(s) of <n> tests when loading database ...`, logged by the test result's
logger (odoo.tests.result in the newer series, odoo.tests.runner in the older ones) once per database; the last one
when the log has several, nothing when it has none.

`test-report` and `update-report` (v0.33.0 S4) print the report that follows the lines above in test-module
--compact and update-module --compact; an adapter's tools and `oasis tui` show it without reading the logs:

  result: <the message of Odoo's last summary line, or not reported>
  stats: <message>                    at most MAX_STATS, odoo.tests.stats lines, trimmed
  problems: 0 | problems: <n> (showing <k>)
  - <message> [<logger>]              each ERROR or CRITICAL entry but the test result's, at most --max-failures
      <traceback line>                its last --trace-lines non-log lines, indented by four spaces
  warnings: <n> (<logger> ×<count>: <message>; ...; +<g> more groups)
  log: <lines> lines, <errors> errors, <warnings> warnings
  skipped: <n> (<reason>)             when tests were skipped (the facts of `skipped`)
  no tests ran: the run only installed|updated <module>
  no test matched only=<only>: check the class and method names
  logs: <stdout_log> <stderr_log>

update-report has no result, stats, skipped or no-tests lines. A warning (WARNING, not an odoo.tests.* logger) is
grouped by logger and message, the message without hex addresses, cut before its first ` <` or `(` and at most
WARNING_MESSAGE_CHARS characters (`…` marks a cut); groups go by count, then first seen, SHOWN_WARNING_GROUPS of
them, the line left out without warnings. The control line is never capped: <lines> counts the newlines of both
logs (`cat stdout stderr | wc -l`), <errors> the ERROR and CRITICAL lines but the test result's, <warnings> the
WARNING lines but odoo.tests.*'s. A no-tests note follows a summary of 0 tests: `no test matched` with --only.

Usage: test_summary.py skipped|failed|tests <log>...
       test_summary.py test-report [--module <m>] [--only <Class[.method]>] [--mode install|update]
                       [--max-failures <n>] [--trace-lines <n>] <stdout_log> <stderr_log>
       test_summary.py update-report [--max-failures <n>] [--trace-lines <n>] <stdout_log> <stderr_log>
       test_summary.py cap --max-failures|--trace-lines <n>

`cap` checks one cap for test-module and update-module before they run anything (tools/common.sh report_cap): it
prints nothing and exits 0 for a whole number from 0 to MAX_CAP, else `<option> takes a number from 0 to <MAX_CAP>.`
on stderr and exits 2.
"""
import re
import sys

# Odoo's log format (odoo/netsvc.py): `<date> <time>,<ms> <pid> <level> <database> <logger>: <message>`.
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
# The loggers of the test runner's failure lines: a test module's, the error holder's (odoo/tests/suite.py
# _ErrorHolder in the newer series, unittest.suite's in the older ones) and the test result's.
TEST_LOGGER = re.compile(r'^odoo\.addons\.\w+\.tests(?:\.\w+)*$')
ERROR_HOLDER_LOGGERS = ('odoo.tests.suite', 'unittest.suite')
TEST_RESULT_LOGGERS = ('odoo.tests.result', 'odoo.tests.runner')
# Odoo's summary of a database's tests (the test result's __str__): `<f> failed, <e> error(s) of <n> tests`.
SUMMARY = re.compile(r'^(\d+) failed, (\d+) error\(s\) of (\d+) tests\b')
REASON_CHARS = 200
# The report (v0.33.0 S4).
STATS_LOGGER = 'odoo.tests.stats'
MAX_STATS = 5
SHOWN_WARNING_GROUPS = 3
WARNING_MESSAGE_CHARS = 80
HEX_ADDRESS = re.compile(r'0x[0-9a-fA-F]+')
NO_TESTS = re.compile(r'.* of 0 tests\b')
DEFAULT_MAX_FAILURES, DEFAULT_TRACE_LINES = 10, 6
# The one range of the report's caps; test-module and update-module check theirs with `cap` (tools/common.sh).
CAPS = ('--max-failures', '--trace-lines')
MAX_CAP = 999
CAP_ERROR = '{} takes a number from 0 to %d.' % MAX_CAP
USAGE = ('Usage: test_summary.py skipped|failed|tests <log>...\n'
         '       test_summary.py test-report [--module <m>] [--only <Class[.method]>] [--mode install|update]\n'
         '                       [--max-failures <n>] [--trace-lines <n>] <stdout_log> <stderr_log>\n'
         '       test_summary.py update-report [--max-failures <n>] [--trace-lines <n>] <stdout_log> <stderr_log>\n'
         '       test_summary.py cap --max-failures|--trace-lines <n>')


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


def runner_logger(logger: str) -> bool:
    """Whether the test runner writes its failure lines with this logger."""
    return bool(TEST_LOGGER.match(logger)) or logger in ERROR_HOLDER_LOGGERS or logger in TEST_RESULT_LOGGERS


def summaries(paths: list[str]) -> list[tuple[int, int, str]]:
    """Odoo's summary lines, in the order of the log: (failed, errors, number of tests)."""
    found = []
    for line in lines(paths):
        match = LOG_LINE.match(line.rstrip('\n'))
        if match and match.group(2) in TEST_RESULT_LOGGERS:
            summary = SUMMARY.match(match.group(3))
            if summary:
                found.append((int(summary.group(1)), int(summary.group(2)), summary.group(3)))
    return found


def tests(paths: list[str]) -> str | None:
    """The number of tests of Odoo's last summary line, or None without one."""
    found = summaries(paths)
    return found[-1][2] if found else None


def failed(paths: list[str]) -> list[str]:
    """The failing tests (Class.method), each once, in the order of the log."""
    names: list[str] = []
    for line in lines(paths):
        match = LOG_LINE.match(line.rstrip('\n'))
        if not match or match.group(1) != 'ERROR' or not runner_logger(match.group(2)):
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


def read(path: str) -> str:
    """A whole log, its newlines as written (a log that cannot be read is empty)."""
    try:
        with open(path, encoding='utf-8', errors='replace', newline='') as stream:
            return stream.read()
    except OSError:
        return ''


def warning_key(message: str) -> str:
    """The text a warning is grouped by: no hex addresses, cut before ` <` or `(`, at most WARNING_MESSAGE_CHARS."""
    clean = ' '.join(HEX_ADDRESS.sub('', message).split())
    details = [at for at in (clean.find(' <'), clean.find('(')) if at > 0]
    cut = min(min(details) if details else len(clean), WARNING_MESSAGE_CHARS)
    return clean if cut >= len(clean) else clean[:cut].rstrip() + '…'


def report(stdout: str, stderr: str, max_failures: int, trace_lines: int, tests: bool) -> tuple[list[str], str]:
    """(the result, stats, problems, warnings and control lines of these logs, the result message)."""
    result = 'not reported'
    problems: list[tuple[str, list[str]]] = []
    stats: list[str] = []
    warnings: dict[tuple[str, str], int] = {}
    errors = warning_count = 0
    current: list[str] | None = None
    for line in f'{stdout}\n{stderr}'.split('\n'):
        match = LOG_LINE.match(line)
        if not match:
            if current is not None and line.strip():
                current.append(line)
            continue
        level, logger, message = match.groups()
        current = None
        if level in ('ERROR', 'CRITICAL') and logger not in TEST_RESULT_LOGGERS:
            errors += 1
        if level == 'WARNING' and not logger.startswith('odoo.tests.'):
            warning_count += 1
        if logger in TEST_RESULT_LOGGERS:
            # Odoo's log format ends each line with ' %(perf_info)s', empty here: drop the trailing space.
            result = message.rstrip()
        elif logger == STATS_LOGGER:
            if len(stats) < MAX_STATS:
                stats.append(f'stats: {message.strip()}')
        elif level == 'WARNING':
            if not logger.startswith('odoo.tests.'):
                key = (logger, warning_key(message))
                warnings[key] = warnings.get(key, 0) + 1
        elif level in ('ERROR', 'CRITICAL'):
            current = []
            problems.append((f'- {message} [{logger}]', current))
    lines = [f'result: {result}', *stats] if tests else []
    if not problems:
        lines.append('problems: 0')
    else:
        shown = problems[:max(0, max_failures)]
        lines.append(f'problems: {len(problems)} (showing {len(shown)})')
        for header, trace in shown:
            lines.append(header)
            lines.extend(f'    {text}' for text in (trace[-trace_lines:] if trace_lines > 0 else []))
    if warnings:
        # sorted() is stable: equal counts keep their first-seen order.
        ordered = sorted(warnings.items(), key=lambda item: -item[1])
        shown_groups = [f'{logger} ×{count}: {text}' for (logger, text), count in ordered[:SHOWN_WARNING_GROUPS]]
        if len(ordered) > SHOWN_WARNING_GROUPS:
            shown_groups.append(f'+{len(ordered) - SHOWN_WARNING_GROUPS} more groups')
        lines.append(f'warnings: {sum(warnings.values())} ({"; ".join(shown_groups)})')
    lines.append(f"log: {stdout.count(chr(10)) + stderr.count(chr(10))} lines, {errors} errors, "
                 f"{warning_count} warnings")
    return lines, result


def valid_cap(value: str) -> bool:
    """Whether value is a cap: a whole number from 0 to MAX_CAP, written in at most MAX_CAP's digits."""
    return re.fullmatch(r'[0-9]+', value) is not None and len(value) <= len(str(MAX_CAP)) and int(value) <= MAX_CAP


def report_options(arguments: list[str], names: tuple[str, ...]) -> dict[str, str] | None:
    """The options of a report mode and its two logs (`logs`), or None for anything else."""
    values = {'--max-failures': str(DEFAULT_MAX_FAILURES), '--trace-lines': str(DEFAULT_TRACE_LINES)}
    rest = list(arguments)
    while rest and rest[0].startswith('--'):
        if rest[0] not in names or len(rest) < 2:
            return None
        values[rest[0]] = rest[1]
        rest = rest[2:]
    if len(rest) != 2 or not all(valid_cap(values[name]) for name in CAPS):
        return None
    if values.get('--mode', 'install') not in ('install', 'update'):
        return None
    return {**values, 'stdout': rest[0], 'stderr': rest[1]}


def print_report(mode: str, values: dict[str, str]) -> None:
    lines, result = report(read(values['stdout']), read(values['stderr']), int(values['--max-failures']),
                           int(values['--trace-lines']), mode == 'test-report')
    if mode == 'test-report':
        count, reason = skipped([values['stdout'], values['stderr']])
        if count:
            lines.append(f'skipped: {count} ({reason or NOT_LOGGED})')
        if NO_TESTS.match(result):
            only, module = values.get('--only', ''), values.get('--module', '')
            lines.append(f'no test matched only={only}: check the class and method names' if only else
                         f"no tests ran: the run only {'updated' if values.get('--mode') == 'update' else 'installed'}"
                         f' {module}')
    lines.append(f"logs: {values['stdout']} {values['stderr']}".rstrip())
    print('\n'.join(lines))


def main(arguments: list[str]) -> int:
    if arguments and arguments[0] == 'cap':
        if len(arguments) != 3 or arguments[1] not in CAPS:
            print(USAGE, file=sys.stderr)
            return 2
        if not valid_cap(arguments[2]):
            print(CAP_ERROR.format(arguments[1]), file=sys.stderr)
            return 2
        return 0
    if arguments and arguments[0] in ('test-report', 'update-report'):
        names = CAPS
        if arguments[0] == 'test-report':
            names += ('--module', '--only', '--mode')
        values = report_options(arguments[1:], names)
        if values is None:
            print(USAGE, file=sys.stderr)
            return 2
        print_report(arguments[0], values)
        return 0
    if not arguments or arguments[0] not in ('skipped', 'failed', 'tests'):
        print(USAGE, file=sys.stderr)
        return 2
    if arguments[0] == 'tests':
        count = tests(arguments[1:])
        if count is not None:
            print(f'tests={count}')
        return 0
    if arguments[0] == 'failed':
        names = failed(arguments[1:])
        if names:
            print(f'failed={len(names)} failed_tests={" ".join(names)}')
        else:
            found = summaries(arguments[1:])
            if found and all(failures == errors == 0 for failures, errors, _count in found):
                print('failed=0')
        return 0
    count, reason = skipped(arguments[1:])
    if count:
        print(f'skipped={count} skip_reason={reason or NOT_LOGGED}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
