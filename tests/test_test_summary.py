"""v0.24.0 S8 F5: test-module --compact says when Odoo skipped tests, and why.

Odoo ends a run with skipped tests as a passing one (exit 0, `0 failed, 0 error(s) of <n> tests`): a tour skipped
because websocket-client is missing looked like a pass. The compact output keeps its lines and adds, last, the line
`skipped=<n> skip_reason=<reason>` when the run's logs have skipped tests (tools/test_summary.py). v0.26.0 S5 adds the
failing tests (`failed=`), v0.27.0 S1 counts only the test runner's failure lines and S2 adds `tests=<n>`.
v0.30.0 S1 prints `failed=0` when the log has Odoo's summary and no failing test.

Synthetic fixtures with the fake docker and python of test_lifecycle, through the oasis entry point."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import unittest

import test_lifecycle as lifecycle

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
_spec = importlib.util.spec_from_file_location('oasis_test_summary', TOOLS / 'test_summary.py')
_spec.loader.exec_module(summary_tool := importlib.util.module_from_spec(_spec))
MAX_CAP = summary_tool.MAX_CAP  # the one range of the report's caps (tools/test_summary.py)
STAMP = '2026-12-03 10:00:00,001 4242'

# 19.0 (odoo/tests/result.py addSkip): `skipped <test> : <reason>`; the browser warns first.
ODOO19 = (
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_ui: Starting TestCoffeeUi.test_tour ...\n"
    f"{STAMP} WARNING cc_test_shared odoo.addons.coffee.tests.test_ui.TestCoffeeUi.test_tour: "
    "websocket-client module is not installed\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_ui: skipped TestCoffeeUi.test_tour : "
    "websocket-client module is not installed\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_order: Starting TestOrder.test_later ...\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_order: skipped TestOrder.test_later : not ready\n"
    f"{STAMP} INFO cc_test_shared odoo.tests.result: 0 failed, 0 error(s) of 3 tests when loading database "
    "'cc_test_shared'\n")
# 15.0 (odoo/tests/runner.py addSkip): `skipped <test>` without the reason; the browser's warning, logged by the
# test class's logger during the test, says it.
ODOO15 = (
    f"{STAMP} WARNING cc_test_shared odoo.addons.coffee.tests.test_ui.TestCoffeeUi: an earlier warning\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_ui: Starting TestCoffeeUi.test_tour ...\n"
    f"{STAMP} WARNING cc_test_shared odoo.models: another logger's warning\n"
    f"{STAMP} WARNING cc_test_shared odoo.addons.coffee.tests.test_ui.TestCoffeeUi: "
    "websocket-client module is not installed\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_ui: skipped TestCoffeeUi.test_tour\n"
    f"{STAMP} INFO cc_test_shared odoo.tests.runner: 0 failed, 0 error(s) of 1 tests when loading database "
    "'cc_test_shared'\n")
# A 15.0 skip whose test logged no warning of its own (unittest.skip): the reason is not in the log.
UNLOGGED = (
    f"{STAMP} WARNING cc_test_shared odoo.addons.coffee.tests.test_order: before the test\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_order: Starting TestOrder.test_later ...\n"
    f"{STAMP} WARNING cc_test_shared odoo.models: another logger's warning\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_order: skipped TestOrder.test_later\n"
    "Traceback text that says skipped TestOrder.test_other is not a log line\n")
PASSED = (f"{STAMP} INFO cc_test_shared odoo.tests.result: 0 failed, 0 error(s) of 3 tests when loading database "
          "'cc_test_shared'\n")
# v0.26.0 S5: the failing tests of a run. Both series log each one at ERROR as `<FAIL|ERROR>: <description>` and the
# traceback on the next lines (logError of odoo/tests/result.py in 19.0, odoo/tests/runner.py in 15.0), with the
# logger of the test's module (`logging.getLogger(test.__module__)`): the test module's for `Class.method` and
# `Subtest Class.method (<params>)` (a subtest is logged as its test), the error holder's for
# `setUpClass (<module>.Class)`, an error before the class's tests ran (odoo.tests.suite in 19.0, whose suite.py has
# its own _ErrorHolder; unittest.suite in 15.0, common.py OdooSuite). v0.27.0 S1: only these loggers count.
FAILED = (
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_order: Starting TestOrder.test_total ...\n"
    f"{STAMP} INFO cc_test_shared odoo.addons.coffee.tests.test_order: " + '=' * 70 + "\n"
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.tests.test_order: FAIL: TestOrder.test_total\n"
    "Traceback (most recent call last):\n"
    "AssertionError: 3 != 4\n"
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.tests.test_order: ERROR: TestOrder.test_tax\n"
    "Traceback (most recent call last):\n"
    "FAIL: TestNotALogLine.test_text\n"
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.tests.test_order: "
    "FAIL: Subtest TestOrder.test_lines (line=1)\n"
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.tests.test_order: "
    "FAIL: Subtest TestOrder.test_lines (line=2)\n"
    f"{STAMP} ERROR cc_test_shared odoo.tests.suite: "
    "ERROR: setUpClass (odoo.addons.coffee.tests.test_ui.TestCoffeeUi)\n"
    f"{STAMP} ERROR cc_test_shared odoo.modules.loading: Module coffee: 3 failures, 2 errors of 5 tests\n"
    f"{STAMP} ERROR cc_test_shared odoo.tests.result: 3 failed, 2 error(s) of 5 tests when loading database "
    "'cc_test_shared'\n")
FAILED_LINE = ('failed=4 failed_tests=TestOrder.test_total TestOrder.test_tax TestOrder.test_lines '
               'TestCoffeeUi.setUpClass\n')
# 15.0: the same lines, the class error with unittest.suite's logger and the summary with odoo.tests.runner's.
FAILED15 = (
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.tests.test_order: FAIL: TestOrder.test_total\n"
    f"{STAMP} ERROR cc_test_shared unittest.suite: "
    "ERROR: setUpClass (odoo.addons.coffee.tests.test_ui.TestCoffeeUi)\n"
    f"{STAMP} ERROR cc_test_shared odoo.tests.runner: 1 failed, 1 error(s) of 2 tests when loading database "
    "'cc_test_shared'\n")
# v0.27.0 S1: ERROR lines that start like a failure but are not the test runner's (another logger).
OTHER_LOGGERS = (
    f"{STAMP} ERROR cc_test_shared odoo.sql_db: ERROR: bad query\n"
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.models.order: FAIL: TestOrder.test_model\n"
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.testsuite: FAIL: TestOrder.test_prefix\n"
    f"{STAMP} ERROR cc_test_shared odoo.tests.common: ERROR: TestOrder.test_common\n"
    f"{STAMP} INFO cc_test_shared odoo.tests.stats: 9 failed, 0 error(s) of 9 tests\n"
    f"{STAMP} ERROR cc_test_shared odoo.modules.loading: 8 failed, 0 error(s) of 8 tests\n")
# v0.27.0 S2: the number of tests that ran, from Odoo's summary line (`<f> failed, <e> error(s) of <n> tests`).
TESTS3, TESTS5 = 'tests=3\n', 'tests=5\n'
# v0.30.0 S1: `failed=0` when Odoo's summary was read and no test failed.
NONE_FAILED = 'failed=0\n'
# A summary that counts failures the log has no failure line for: failed=0 would claim what oasis did not read.
USAGE = ('Usage: test_summary.py skipped|failed|tests <log>...\n'
         '       test_summary.py test-report [--module <m>] [--only <Class[.method]>] [--mode install|update]\n'
         '                       [--max-failures <n>] [--trace-lines <n>] <stdout_log> <stderr_log>\n'
         '       test_summary.py update-report [--max-failures <n>] [--trace-lines <n>] <stdout_log> <stderr_log>\n'
         '       test_summary.py cap --max-failures|--trace-lines <n>\n')
UNNAMED = (f"{STAMP} ERROR cc_test_shared odoo.tests.result: 1 failed, 0 error(s) of 3 tests when loading database "
           "'cc_test_shared'\n")

# v0.33.0 S4: the report follows the key=value lines (one helper for every compact test).
split_report = lifecycle.split_report


class CompactSkippedTests(unittest.TestCase):
    setUp_fixture = lifecycle.LifecycleTests.setUp
    invoke = lifecycle.LifecycleTests.invoke
    configure_test_database = lifecycle.LifecycleTests.configure_test_database

    def setUp(self):
        self.setUp_fixture()
        self.configure_test_database()
        self.fake_python = self.python.read_text()

    def run_tests(self, stderr, stdout='', code=0):
        """test-module --compact with an Odoo run that prints these logs and exits with code."""
        self.python.write_text(self.fake_python
                               + f"cat <<'EOF'\n{stdout}EOF\ncat <<'EOF' >&2\n{stderr}EOF\nexit {code}\n")
        result = self.invoke('test-module', '--compact', 'coffee')
        match = re.fullmatch(r'phase=tests database=cc_test_shared exit=\d+\nstdout_log=([^\n]*)\nstderr_log=([^\n]*)\n(.*)',
                             result.stdout, re.DOTALL)
        self.assertIsNotNone(match, result.stdout)
        out, err, rest = match.groups()
        self.assertEqual((Path(out).read_text(), Path(err).read_text()), (stdout, stderr))
        self.assertTrue(Path(out).is_relative_to(self.root / 'logs/main'))
        # v0.33.0 S4: the report follows the lines below, which keep their text and place; these tests read them.
        head, report = split_report(result.stdout)
        rest = split_report(rest)[0]
        self.report = report
        return subprocess.CompletedProcess(result.args, result.returncode, head, result.stderr), out, err, rest

    def test_the_skipped_tests_and_the_first_reason_come_last(self):
        for stdout, stderr, code in (('', ODOO19, 0), (ODOO19, '', 0), ('', ODOO19, 1)):
            with self.subTest(stdout=bool(stdout), code=code):
                result, out, err, _rest = self.run_tests(stderr, stdout, code)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (code, (
                    f'phase=tests database=cc_test_shared exit={code}\nstdout_log={out}\nstderr_log={err}\n'
                    + TESTS3 + NONE_FAILED + 'skipped=2 skip_reason=websocket-client module is not installed\n'), ''))

    def test_odoo15_gives_the_warning_its_test_logged(self):
        result, out, err, _rest = self.run_tests(ODOO15)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n'
            'tests=1\nfailed=0\nskipped=1 skip_reason=websocket-client module is not installed\n'), ''))

    def test_a_skip_without_a_logged_reason_says_so(self):
        result, out, err, _rest = self.run_tests(UNLOGGED)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n'
            'skipped=1 skip_reason=not logged\n'), ''))

    def test_a_run_without_skipped_tests_keeps_its_lines(self):
        # PRESERVE: the compact output of a run without skips is the one before v0.24.0, with its number of tests
        # (v0.27.0 S2) and, since v0.30.0 S1, `failed=0` after it.
        result, out, err, rest = self.run_tests(PASSED)
        self.assertEqual((result.returncode, result.stdout, result.stderr, rest), (
            0, f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n' + TESTS3
            + NONE_FAILED, '', TESTS3 + NONE_FAILED))

    def test_a_log_without_odoos_summary_has_no_tests_line(self):
        # v0.27.0 S2: `tests=<n>` only when the log has Odoo's summary line; v0.30.0 S1: nor `failed=` without it
        # and without a failure line.
        result, out, err, rest = self.run_tests(UNLOGGED)
        self.assertEqual((result.returncode, result.stdout, result.stderr, rest), (0, (
            f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n'
            'skipped=1 skip_reason=not logged\n'), '', 'skipped=1 skip_reason=not logged\n'))


class CompactFailedTests(unittest.TestCase):
    """v0.26.0 S5: a --compact run that fails names each failing test (Class.method) in its summary."""
    setUp_fixture = CompactSkippedTests.setUp_fixture
    invoke = CompactSkippedTests.invoke
    configure_test_database = CompactSkippedTests.configure_test_database
    setUp = CompactSkippedTests.setUp
    run_tests = CompactSkippedTests.run_tests

    def test_the_failing_tests_are_named_once_each(self):
        for stdout, stderr in (('', FAILED), (FAILED, '')):
            with self.subTest(stdout=bool(stdout)):
                result, out, err, _rest = self.run_tests(stderr, stdout, 1)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, (
                    f'phase=tests database=cc_test_shared exit=1\nstdout_log={out}\nstderr_log={err}\n'
                    + TESTS5 + FAILED_LINE), ''))

    def test_only_the_test_runners_failure_lines_count(self):
        # v0.27.0 S1: an ERROR line of another logger that starts with FAIL:/ERROR: is not a failing test.
        result, out, err, _rest = self.run_tests(OTHER_LOGGERS + FAILED, code=1)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, (
            f'phase=tests database=cc_test_shared exit=1\nstdout_log={out}\nstderr_log={err}\n'
            + TESTS5 + FAILED_LINE), ''))

    def test_odoo15_failures_and_summary_count(self):
        result, out, err, _rest = self.run_tests(FAILED15, code=1)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, (
            f'phase=tests database=cc_test_shared exit=1\nstdout_log={out}\nstderr_log={err}\n'
            'tests=2\nfailed=2 failed_tests=TestOrder.test_total TestCoffeeUi.setUpClass\n'), ''))

    def test_the_skipped_line_stays_last_after_the_failing_tests(self):
        # Two summary lines (FAILED's `of 5 tests`, then ODOO19's `of 3 tests`): the last one gives tests=.
        result, out, err, _rest = self.run_tests(FAILED + ODOO19, code=1)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, (
            f'phase=tests database=cc_test_shared exit=1\nstdout_log={out}\nstderr_log={err}\n'
            + TESTS3 + FAILED_LINE + 'skipped=2 skip_reason=websocket-client module is not installed\n'), ''))

    def test_a_summary_without_failures_says_failed_0_in_both_series(self):
        # v0.30.0 S1: `failed=0` between `tests=` and `skipped=`, never with failed_tests=.
        for logger in ('odoo.tests.result', 'odoo.tests.runner'):
            with self.subTest(logger=logger):
                result, out, err, rest = self.run_tests(PASSED.replace('odoo.tests.result', logger))
                self.assertEqual((result.returncode, result.stdout, result.stderr, rest), (
                    0, f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n'
                    'tests=3\nfailed=0\n', '', 'tests=3\nfailed=0\n'))

    def test_a_summary_with_unnamed_failures_adds_no_failed_line(self):
        # v0.30.0 S1: the summary counts a failure the log names nowhere: no `failed=0`, which oasis did not read.
        result, out, err, rest = self.run_tests(UNNAMED, code=1)
        self.assertEqual((result.returncode, result.stdout, result.stderr, rest), (
            1, f'phase=tests database=cc_test_shared exit=1\nstdout_log={out}\nstderr_log={err}\n' + TESTS3, '',
            TESTS3))

    def test_a_failure_without_a_failing_test_adds_no_line(self):
        # PRESERVE: a run that fails before any test (a module that does not load) keeps its lines.
        log = f"{STAMP} ERROR cc_test_shared odoo.modules.loading: Failed to load module coffee\n"
        result, out, err, rest = self.run_tests(log, code=1)
        self.assertEqual((result.returncode, result.stdout, result.stderr, rest), (
            1, f'phase=tests database=cc_test_shared exit=1\nstdout_log={out}\nstderr_log={err}\n', '', ''))


# v0.33.0 S4: the report test-module --compact prints after its other lines (what the adapter tools showed by reading
# the logs themselves): Odoo's summary, stats, problems with the end of their tracebacks, grouped warnings, the
# control line, skips, the no-tests note and the log locations.
STATS = f"{STAMP} INFO cc_test_shared odoo.tests.stats: coffee: 5 tests 0.52s 300 queries   \n"
WARNINGS = (f"{STAMP} WARNING cc_test_shared odoo.fields: Field coffee.order.state (selection) has an invalid "
            "default\n" * 2 + f"{STAMP} WARNING cc_test_shared odoo.models: object at 0xdeadbeef reused\n"
            f"{STAMP} WARNING cc_test_shared odoo.tests.common: a test helper's warning, not counted\n")
PROBLEMS = [
    ('- FAIL: TestOrder.test_total [odoo.addons.coffee.tests.test_order]',
     ['    Traceback (most recent call last):', '    AssertionError: 3 != 4']),
    ('- ERROR: TestOrder.test_tax [odoo.addons.coffee.tests.test_order]',
     ['    Traceback (most recent call last):', '    FAIL: TestNotALogLine.test_text']),
    ('- FAIL: Subtest TestOrder.test_lines (line=1) [odoo.addons.coffee.tests.test_order]', []),
    ('- FAIL: Subtest TestOrder.test_lines (line=2) [odoo.addons.coffee.tests.test_order]', []),
    ('- ERROR: setUpClass (odoo.addons.coffee.tests.test_ui.TestCoffeeUi) [odoo.tests.suite]', []),
    ('- Module coffee: 3 failures, 2 errors of 5 tests [odoo.modules.loading]', []),
]
REPORT_WARNINGS = 'warnings: 3 (odoo.fields ×2: Field coffee.order.state…; odoo.models ×1: object at reused)\n'
NO_TESTS = (f"{STAMP} WARNING cc_test_shared odoo.tests.result: 0 failed, 0 error(s) of 0 tests when loading "
            "database 'cc_test_shared'\n")


def problems(shown, trace_lines):
    lines = []
    for header, trace in PROBLEMS[:shown]:
        lines += [header, *(trace[-trace_lines:] if trace_lines else [])]
    return ''.join(line + '\n' for line in lines)


class CompactReportTests(unittest.TestCase):
    """v0.33.0 S4: test-module --compact ends with the report of the run's logs, from tools/test_summary.py."""
    setUp_fixture = CompactSkippedTests.setUp_fixture
    invoke = CompactSkippedTests.invoke
    configure_test_database = CompactSkippedTests.configure_test_database
    setUp = CompactSkippedTests.setUp
    unchanged = lifecycle.LifecycleTests.unchanged

    def run_report(self, stderr, code=0, *options):
        self.python.write_text(self.fake_python + f"cat <<'EOF' >&2\n{stderr}EOF\nexit {code}\n")
        result = self.invoke('test-module', '--compact', *options, 'coffee')
        head, report = split_report(result.stdout)
        return result, head, report, lifecycle.compact_values(result.stdout)

    def test_the_report_comes_after_the_other_lines(self):
        result, head, report, logs = self.run_report(FAILED + STATS + WARNINGS, 1)
        self.assertEqual((result.returncode, result.stderr), (1, ''))
        self.assertEqual(head, f"phase=tests database=cc_test_shared exit=1\nstdout_log={logs['stdout_log']}\n"
                               f"stderr_log={logs['stderr_log']}\n" + TESTS5 + FAILED_LINE)
        self.assertEqual(report, (
            "result: 3 failed, 2 error(s) of 5 tests when loading database 'cc_test_shared'\n"
            'stats: coffee: 5 tests 0.52s 300 queries\n'
            'problems: 6 (showing 6)\n' + problems(6, 6) + REPORT_WARNINGS
            + 'log: 18 lines, 6 errors, 3 warnings\n'
            f"logs: {logs['stdout_log']} {logs['stderr_log']}\n"))

    def test_max_failures_and_trace_lines_cap_what_the_report_shows(self):
        for options, shown, trace in ((('--max-failures', '2', '--trace-lines', '1'), 2, 1),
                                      (('--trace-lines', '0'), 6, 0), (('--max-failures', '0'), 0, 6)):
            with self.subTest(options=options):
                result, _head, report, _logs = self.run_report(FAILED, 1, *options)
                self.assertEqual(result.returncode, 1)
                self.assertIn(f'problems: 6 (showing {shown})\n' + problems(shown, trace)
                              + 'log: 13 lines, 6 errors, 0 warnings\n', report)

    def test_skips_and_a_run_without_tests_are_said(self):
        result, _head, report, logs = self.run_report(ODOO19)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(report.splitlines()[-2:], ['skipped: 2 (websocket-client module is not installed)',
                                                    f"logs: {logs['stdout_log']} {logs['stderr_log']}"])
        result, _head, report, logs = self.run_report(NO_TESTS)
        self.assertEqual(report, (
            "result: 0 failed, 0 error(s) of 0 tests when loading database 'cc_test_shared'\nproblems: 0\n"
            'log: 1 lines, 0 errors, 0 warnings\nno tests ran: the run only installed coffee\n'
            f"logs: {logs['stdout_log']} {logs['stderr_log']}\n"))
        result, _head, report, _logs = self.run_report(NO_TESTS, 0, '--only', 'TestNope')
        self.assertEqual(report.splitlines()[-2], 'no test matched only=TestNope: check the class and method names')

    def test_the_result_line_ends_without_a_space(self):
        # Odoo's log format ends every line with ' %(perf_info)s', empty outside a request (15.0 odoo/netsvc.py:165,
        # :123; 19.0 odoo/netsvc.py:255, :180), so the summary line ends with a space the result line drops.
        result, _head, report, _logs = self.run_report(PASSED.replace("'\n", "' \n"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(report.splitlines()[0],
                         "result: 0 failed, 0 error(s) of 3 tests when loading database 'cc_test_shared'")

    def test_a_log_without_odoo_lines_reports_nothing_found(self):
        # PRESERVE: a run that stopped before any test (a module that does not load) still gets every line.
        result, head, report, logs = self.run_report('', 3)
        self.assertEqual((result.returncode, result.stderr), (3, ''))
        self.assertEqual(head, f"phase=tests database=cc_test_shared exit=3\nstdout_log={logs['stdout_log']}\n"
                               f"stderr_log={logs['stderr_log']}\n")
        self.assertEqual(report, 'result: not reported\nproblems: 0\nlog: 0 lines, 0 errors, 0 warnings\n'
                                 f"logs: {logs['stdout_log']} {logs['stderr_log']}\n")

    def test_bad_caps_are_refused_before_any_effect(self):
        logs = self.root / 'logs'
        for args, message in (
                (('--compact', '--max-failures', 'x'), f'--max-failures takes a number from 0 to {MAX_CAP}.\n'),
                (('--compact', '--max-failures', str(MAX_CAP + 1)),
                 f'--max-failures takes a number from 0 to {MAX_CAP}.\n'),
                (('--compact', '--trace-lines', '-1'), f'--trace-lines takes a number from 0 to {MAX_CAP}.\n'),
                (('--compact', '--trace-lines'), f'--trace-lines takes a number from 0 to {MAX_CAP}.\n'),
                (('--max-failures', '3'), '--max-failures and --trace-lines need --compact.\n'),
                (('--trace-lines', '3'), '--max-failures and --trace-lines need --compact.\n')):
            with self.subTest(args=args):
                result = self.invoke('test-module', *args, 'coffee')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', message))
                self.unchanged()
                self.assertFalse(logs.exists())

    def test_help_describes_the_report(self):
        result = self.invoke('test-module', '--help')
        self.assertEqual(result.returncode, 0)
        for text in ('[--max-failures <n>] [--trace-lines <n>]', 'result: <', 'log: <lines> lines',
                     'no tests ran: the run only', 'logs: <stdout_log> <stderr_log>'):
            self.assertIn(text, result.stdout)


class SummaryHelperTests(unittest.TestCase):
    def summary(self, *paths):
        return subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'skipped', *paths],
                              capture_output=True, text=True)

    def test_a_long_reason_is_cut_and_a_missing_log_reads_as_empty(self):
        import tempfile
        with tempfile.TemporaryDirectory() as scratch:
            log = Path(scratch) / 'stderr.log'
            log.write_text(f"{STAMP} INFO db odoo.addons.coffee.tests.test_ui: skipped TestCoffeeUi.test_tour : "
                           + 'x' * 300 + '\n')
            result = self.summary(str(Path(scratch) / 'missing.log'), str(log))
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (0, 'skipped=1 skip_reason=' + 'x' * 199 + '…\n', ''))
            result = self.summary(str(Path(scratch) / 'missing.log'))
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))

    def test_the_failed_summary_reads_the_logs_and_never_fails(self):
        import tempfile
        with tempfile.TemporaryDirectory() as scratch:
            log = Path(scratch) / 'stderr.log'
            log.write_text(FAILED)
            run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'failed',
                                  str(Path(scratch) / 'missing.log'), str(log)], capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout, run.stderr), (0, FAILED_LINE, ''))
            # v0.30.0 S1: failed=0 with a summary and no failure line; nothing without either, or when the summary
            # counts failures the log does not name.
            for text, expected in ((PASSED, NONE_FAILED), (FAILED15 + PASSED, 'failed=2 failed_tests='
                                   'TestOrder.test_total TestCoffeeUi.setUpClass\n'), (UNLOGGED, ''), (UNNAMED, ''),
                                   (PASSED + UNNAMED, ''), ('', '')):
                with self.subTest(expected=expected, text=text[-40:]):
                    log.write_text(text)
                    run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'failed',
                                          str(log)], capture_output=True, text=True)
                    self.assertEqual((run.returncode, run.stdout, run.stderr), (0, expected, ''))

    def test_other_loggers_failure_lines_name_no_test(self):
        # v0.27.0 S1: only the test runner's lines count, in the helper too.
        import tempfile
        with tempfile.TemporaryDirectory() as scratch:
            log = Path(scratch) / 'stderr.log'
            log.write_text(OTHER_LOGGERS)
            for summary in ('failed', 'tests'):
                with self.subTest(summary=summary):
                    run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), summary,
                                          str(log)], capture_output=True, text=True)
                    self.assertEqual((run.returncode, run.stdout, run.stderr), (0, '', ''))

    def test_a_description_of_another_shape_is_named_as_written(self):
        # v0.27.0 S1: a description that is not Class.method, a subtest or a class error keeps its words, joined by
        # `_` so that failed_tests stays a space-separated list.
        import tempfile
        with tempfile.TemporaryDirectory() as scratch:
            log = Path(scratch) / 'stderr.log'
            log.write_text(f"{STAMP} ERROR db odoo.addons.coffee.tests.test_doc: ERROR: check  the totals\n")
            run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'failed', str(log)],
                                 capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout, run.stderr),
                             (0, 'failed=1 failed_tests=check_the_totals\n', ''))

    def test_the_tests_summary_reads_the_logs_and_never_fails(self):
        # v0.27.0 S2: tests=<n> from the summary line of 19.0 (odoo.tests.result) or 15.0 (odoo.tests.runner).
        import tempfile
        with tempfile.TemporaryDirectory() as scratch:
            log = Path(scratch) / 'stderr.log'
            for text, expected in ((FAILED, TESTS5), (FAILED15, 'tests=2\n'), (PASSED, TESTS3), (UNLOGGED, ''),
                                   (f"{STAMP} WARNING db odoo.tests.runner: 0 failed, 0 error(s) of 0 tests when "
                                    "loading database 'db'\n", 'tests=0\n')):
                with self.subTest(expected=expected):
                    log.write_text(text)
                    run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'tests',
                                          str(Path(scratch) / 'missing.log'), str(log)],
                                         capture_output=True, text=True)
                    self.assertEqual((run.returncode, run.stdout, run.stderr), (0, expected, ''))

    def test_an_unknown_summary_is_a_usage_error(self):
        run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'other'],
                             capture_output=True, text=True)
        self.assertEqual((run.returncode, run.stdout, run.stderr), (2, '', USAGE))

    def report(self, *arguments):
        return subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), *arguments],
                              capture_output=True, text=True)

    def test_the_test_report_reads_two_logs_and_never_fails(self):
        # v0.33.0 S4: the report oasis_test_summary asks for a background run; a log that cannot be read is empty.
        import tempfile
        with tempfile.TemporaryDirectory() as scratch:
            out, err = Path(scratch) / 'stdout.log', Path(scratch) / 'stderr.log'
            out.write_text(NO_TESTS)
            err.write_text('trace without a log line\n')
            run = self.report('test-report', '--module', 'coffee', '--mode', 'update', str(out), str(err))
            self.assertEqual((run.returncode, run.stderr), (0, ''))
            self.assertEqual(run.stdout, (
                "result: 0 failed, 0 error(s) of 0 tests when loading database 'cc_test_shared'\nproblems: 0\n"
                f'log: 2 lines, 0 errors, 0 warnings\nno tests ran: the run only updated coffee\nlogs: {out} {err}\n'))
            run = self.report('test-report', '--module', 'coffee', str(Path(scratch) / 'missing.log'), '')
            self.assertEqual((run.returncode, run.stderr), (0, ''))
            self.assertEqual(run.stdout, 'result: not reported\nproblems: 0\nlog: 0 lines, 0 errors, 0 warnings\n'
                                         f"logs: {Path(scratch) / 'missing.log'}\n")

    def test_the_update_report_has_no_test_lines(self):
        import tempfile
        with tempfile.TemporaryDirectory() as scratch:
            out, err = Path(scratch) / 'stdout.log', Path(scratch) / 'stderr.log'
            out.write_text(FAILED + STATS + WARNINGS)
            err.write_text('')
            run = self.report('update-report', '--max-failures', '1', '--trace-lines', '2', str(out), str(err))
            self.assertEqual((run.returncode, run.stderr), (0, ''))
            self.assertEqual(run.stdout, 'problems: 6 (showing 1)\n' + problems(1, 2) + REPORT_WARNINGS
                             + f'log: 18 lines, 6 errors, 3 warnings\nlogs: {out} {err}\n')

    def test_cap_checks_one_report_cap_for_the_shell_tools(self):
        # T4: test-module and update-module check --max-failures and --trace-lines here, the one place of their range,
        # 0 to MAX_CAP: the range comes from the code (v0.34.0 S4).
        for option in ('--max-failures', '--trace-lines'):
            for value in ('0', '6', str(MAX_CAP)):
                with self.subTest(option=option, value=value):
                    run = self.report('cap', option, value)
                    self.assertEqual((run.returncode, run.stdout, run.stderr), (0, '', ''))
            for value in ('', 'x', '-1', str(MAX_CAP + 1), f'0{MAX_CAP}', '5\n', '1.5'):
                with self.subTest(option=option, value=value):
                    run = self.report('cap', option, value)
                    self.assertEqual((run.returncode, run.stdout, run.stderr),
                                     (2, '', f'{option} takes a number from 0 to {MAX_CAP}.\n'))
        for arguments in (('cap',), ('cap', '--max-failures'), ('cap', '--only', '3'), ('cap', '--trace-lines', '3', '4')):
            with self.subTest(arguments=arguments):
                run = self.report(*arguments)
                self.assertEqual((run.returncode, run.stdout, run.stderr), (2, '', USAGE))

    def test_a_report_with_bad_arguments_is_a_usage_error(self):
        for arguments in (('test-report', 'one.log'), ('test-report', '--max-failures', 'x', 'a', 'b'),
                          ('test-report', '--mode', 'other', 'a', 'b'), ('update-report', '--module', 'm', 'a', 'b'),
                          ('update-report', '--trace-lines'), ('test-report', '--other', 'a', 'b')):
            with self.subTest(arguments=arguments):
                run = self.report(*arguments)
                self.assertEqual((run.returncode, run.stdout, run.stderr), (2, '', USAGE))


if __name__ == '__main__':
    unittest.main()
