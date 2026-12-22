"""v0.24.0 S8 F5: test-module --compact says when Odoo skipped tests, and why.

Odoo ends a run with skipped tests as a passing one (exit 0, `0 failed, 0 error(s) of <n> tests`): a tour skipped
because websocket-client is missing looked like a pass. The compact output keeps its lines and adds, last, the line
`skipped=<n> skip_reason=<reason>` when the run's logs have skipped tests (tools/test_summary.py). v0.26.0 S5 adds the
failing tests (`failed=`), v0.27.0 S1 counts only the test runner's failure lines and S2 adds `tests=<n>`.
v0.30.0 S1 prints `failed=0` when the log has Odoo's summary and no failing test.

Synthetic fixtures with the fake docker and python of test_lifecycle, through the oasis entry point."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
from pathlib import Path
import re
import subprocess
import sys
import unittest

import test_lifecycle as lifecycle

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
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
UNNAMED = (f"{STAMP} ERROR cc_test_shared odoo.tests.result: 1 failed, 0 error(s) of 3 tests when loading database "
           "'cc_test_shared'\n")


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
        return result, out, err, rest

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
        self.assertEqual((run.returncode, run.stdout, run.stderr),
                         (2, '', 'Usage: test_summary.py skipped|failed|tests <log>...\n'))


if __name__ == '__main__':
    unittest.main()
