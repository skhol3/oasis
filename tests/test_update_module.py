"""v0.33.0 S4: update-module --compact ends with the report of the update's logs (tools/test_summary.py
update-report): problems with the end of their tracebacks, grouped warnings, the control line and the log
locations, after its other lines, which keep their text and place.

Synthetic fixtures with the fake docker and python of test_lifecycle, through the oasis entry point."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
from pathlib import Path
import unittest

import test_lifecycle as lifecycle

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
_spec = importlib.util.spec_from_file_location('oasis_test_summary', TOOLS / 'test_summary.py')
_spec.loader.exec_module(summary_tool := importlib.util.module_from_spec(_spec))
MAX_CAP = summary_tool.MAX_CAP  # the one range of the report's caps (tools/test_summary.py)

STAMP = '2026-12-03 10:00:00,001 4242'
LOG = (
    f"{STAMP} INFO cc_dev_coffee odoo.modules.loading: loading 42 modules...\n"
    f"{STAMP} WARNING cc_dev_coffee odoo.models: coffee.bag: field weight has no string\n"
    f"{STAMP} ERROR cc_dev_coffee odoo.modules.registry: Failed to load registry\n"
    "Traceback (most recent call last):\n"
    "  frame 1\n"
    "ValueError: bad view\n"
    f"{STAMP} CRITICAL cc_dev_coffee odoo.service.server: Failed to initialize database `cc_dev_coffee`.\n")


class CompactUpdateReportTests(unittest.TestCase):
    setUp_fixture = lifecycle.LifecycleTests.setUp
    invoke = lifecycle.LifecycleTests.invoke
    unchanged = lifecycle.LifecycleTests.unchanged

    def setUp(self):
        self.setUp_fixture()
        self.env['FAKE_EXISTS'] = '1'
        self.fake_python = self.python.read_text()

    def update(self, stderr, code, *options):
        self.python.write_text(self.fake_python + 'case " $* " in *" -u "*) '
                               f"cat <<'EOF' >&2\n{stderr}EOF\nexit {code} ;; esac\n")
        result = self.invoke('update-module', '--compact', *options, 'coffee', 'cc_dev_coffee')
        lines = result.stdout.splitlines()
        logs = dict(line.split('=', 1) for line in lines[1:3])
        return result, logs

    def test_the_report_comes_after_the_other_lines(self):
        result, logs = self.update(LOG, 1)
        self.assertEqual((result.returncode, result.stderr), (1, ''))
        self.assertEqual(result.stdout, (
            f"phase=update database=cc_dev_coffee exit=1\nstdout_log={logs['stdout_log']}\n"
            f"stderr_log={logs['stderr_log']}\n"
            'problems: 2 (showing 2)\n'
            '- Failed to load registry [odoo.modules.registry]\n'
            '    Traceback (most recent call last):\n      frame 1\n    ValueError: bad view\n'
            '- Failed to initialize database `cc_dev_coffee`. [odoo.service.server]\n'
            'warnings: 1 (odoo.models ×1: coffee.bag: field weight has no string)\n'
            'log: 7 lines, 2 errors, 1 warnings\n'
            f"logs: {logs['stdout_log']} {logs['stderr_log']}\n"))

    def test_caps_limit_the_problems_shown(self):
        result, logs = self.update(LOG, 1, '--max-failures', '1', '--trace-lines', '1')
        self.assertEqual(result.returncode, 1)
        self.assertIn('problems: 2 (showing 1)\n- Failed to load registry [odoo.modules.registry]\n'
                      '    ValueError: bad view\nwarnings: 1', result.stdout)

    def test_a_quiet_update_reports_nothing_found(self):
        # PRESERVE: the first three lines keep their text and place.
        result, logs = self.update('', 0)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, (
            f"phase=update database=cc_dev_coffee exit=0\nstdout_log={logs['stdout_log']}\n"
            f"stderr_log={logs['stderr_log']}\nproblems: 0\nlog: 0 lines, 0 errors, 0 warnings\n"
            f"logs: {logs['stdout_log']} {logs['stderr_log']}\n"))

    def test_bad_caps_are_refused_before_any_effect(self):
        for args, message in (
                (('--compact', '--max-failures', 'x'), f'--max-failures takes a number from 0 to {MAX_CAP}.\n'),
                (('--compact', '--trace-lines', str(MAX_CAP + 1)),
                 f'--trace-lines takes a number from 0 to {MAX_CAP}.\n'),
                (('--max-failures', '3'), '--max-failures and --trace-lines need --compact.\n')):
            with self.subTest(args=args):
                result = self.invoke('update-module', *args, 'coffee', 'cc_dev_coffee')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', message))
                self.unchanged()
                self.assertFalse((self.root / 'logs').exists())

    def test_help_describes_the_report(self):
        result = self.invoke('update-module', '--help')
        self.assertEqual(result.returncode, 0)
        for text in ('[--compact] [--max-failures <n>] [--trace-lines <n>] <module>', 'problems: <n>', 'log: <lines> lines',
                     'logs: <stdout_log> <stderr_log>'):
            self.assertIn(text, result.stdout)


if __name__ == '__main__':
    unittest.main()
