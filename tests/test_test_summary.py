"""v0.24.0 S8 F5: test-module --compact says when Odoo skipped tests, and why.

Odoo ends a run with skipped tests as a passing one (exit 0, `0 failed, 0 error(s) of <n> tests`): a tour skipped
because websocket-client is missing looked like a pass. The compact output keeps its lines and adds, last, the line
`skipped=<n> skip_reason=<reason>` when the run's logs have skipped tests (tools/test_summary.py).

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
# v0.26.0 S5: the failing tests of a run. Both series log each one at ERROR, with the test module's logger, as
# `<FAIL|ERROR>: <description>` and the traceback on the next lines (logError of odoo/tests/result.py in 19.0,
# odoo/tests/runner.py in 15.0): the description is `Class.method`, `Subtest Class.method (<params>)` for a
# subtest, and `setUpClass (<module>.Class)` for an error before the class's tests ran.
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
    f"{STAMP} ERROR cc_test_shared odoo.addons.coffee.tests.test_ui: "
    "ERROR: setUpClass (odoo.addons.coffee.tests.test_ui.TestCoffeeUi)\n"
    f"{STAMP} ERROR cc_test_shared odoo.modules.loading: Module coffee: 4 failures\n"
    f"{STAMP} ERROR cc_test_shared odoo.tests.result: 3 failed, 2 error(s) of 5 tests when loading database "
    "'cc_test_shared'\n")
FAILED_LINE = ('failed=4 failed_tests=TestOrder.test_total TestOrder.test_tax TestOrder.test_lines '
               'TestCoffeeUi.setUpClass\n')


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
                    'skipped=2 skip_reason=websocket-client module is not installed\n'), ''))

    def test_odoo15_gives_the_warning_its_test_logged(self):
        result, out, err, _rest = self.run_tests(ODOO15)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n'
            'skipped=1 skip_reason=websocket-client module is not installed\n'), ''))

    def test_a_skip_without_a_logged_reason_says_so(self):
        result, out, err, _rest = self.run_tests(UNLOGGED)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n'
            'skipped=1 skip_reason=not logged\n'), ''))

    def test_a_run_without_skipped_tests_keeps_its_lines(self):
        # PRESERVE: the compact output of a run without skips is the one before v0.24.0.
        result, out, err, rest = self.run_tests(PASSED)
        self.assertEqual((result.returncode, result.stdout, result.stderr, rest), (
            0, f'phase=tests database=cc_test_shared exit=0\nstdout_log={out}\nstderr_log={err}\n', '', ''))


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
                    + FAILED_LINE), ''))

    def test_the_skipped_line_stays_last_after_the_failing_tests(self):
        result, out, err, _rest = self.run_tests(FAILED + ODOO19, code=1)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, (
            f'phase=tests database=cc_test_shared exit=1\nstdout_log={out}\nstderr_log={err}\n'
            + FAILED_LINE + 'skipped=2 skip_reason=websocket-client module is not installed\n'), ''))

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
            log.write_text(PASSED)
            run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'failed', str(log)],
                                 capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout, run.stderr), (0, '', ''))

    def test_an_unknown_summary_is_a_usage_error(self):
        run = subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'test_summary.py'), 'other'],
                             capture_output=True, text=True)
        self.assertEqual((run.returncode, run.stdout, run.stderr),
                         (2, '', 'Usage: test_summary.py skipped|failed <log>...\n'))


if __name__ == '__main__':
    unittest.main()
