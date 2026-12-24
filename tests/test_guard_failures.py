import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / 'tools/guard.py'


def run(*arguments, stdin=b''):
    return subprocess.run([sys.executable, '-I', '-B', str(GUARD), *arguments], input=stdin,
                          capture_output=True, timeout=60)


class GuardFailureTests(unittest.TestCase):
    """A guard that cannot classify a command denies it (v0.34.0 S1): exit 0 with one JSON line, never a traceback."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='oasis-test-guard-failures-')
        self.addCleanup(scratch.cleanup)
        self.cwd = scratch.name

    def decision(self, result):
        self.assertEqual((result.returncode, result.stderr), (0, b''))
        lines = result.stdout.decode('utf-8').splitlines()
        self.assertEqual(len(lines), 1, result.stdout)
        return json.loads(lines[0])

    def test_a_command_that_is_not_utf8_is_denied(self):
        result = run('check', '--cwd', self.cwd, '-', stdin=b'psql \xff -l')
        self.assertEqual(self.decision(result), {
            'decision': 'deny', 'reason': 'oasis guard check could not read the command: it is not UTF-8 text',
            'operation': None, 'program': None, 'programs': [], 'asks': [], 'note': None})

    def test_stdin_keeps_carriage_returns_as_an_argument_does(self):
        for command in ('psql\r -l', 'cd /x\r && psql -l', 'echo a\r\nb'):
            with self.subTest(command=command):
                by_argument = self.decision(run('check', '--cwd', self.cwd, command))
                by_stdin = self.decision(run('check', '--cwd', self.cwd, '-', stdin=command.encode('utf-8')))
                self.assertEqual(by_stdin, by_argument)

    def test_an_internal_error_is_a_deny_naming_the_guard(self):
        # A recursion the classifier cannot finish stands for any unexpected error inside check().
        command = '$(' * 5000 + 'psql' + ')' * 5000
        decision = self.decision(run('check', '--cwd', self.cwd, command))
        self.assertEqual(decision['decision'], 'deny')
        self.assertTrue(decision['reason'].startswith('oasis guard check could not classify the command ('),
                        decision['reason'])
        self.assertEqual((decision['operation'], decision['asks']), (None, []))


if __name__ == '__main__':
    unittest.main()
