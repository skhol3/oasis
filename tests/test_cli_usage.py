"""Every usage line names the command as the user typed it (v0.26.0 S5 rule 1): `Usage: <entry point> <command> ...`,
the convention of `usage_name()` (tools/oasis_env.sh, tools/config.py) that docs/architecture.md describes.

Each public command's --help, or a usage error, runs through the entry point on the lifecycle fixture (fake docker and
Python, private runtime directory); nothing reaches a database.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import subprocess
import unittest

import test_lifecycle as lifecycle

PROGRAM = str((lifecycle.STAGE / 'oasis').resolve())
# (command, arguments that print its usage line): its --help, or a usage error before anything runs.
USAGES = (
    ('adopt-database', ('--help',)), ('adopt-database', ()),
    ('copy-database', ('--help',)), ('copy-database', ('a',)),
    ('create-database', ('--help',)), ('create-database', ('coffee',)),
    ('doctor', ('--help',)), ('doctor', ('--bogus',)),
    ('drop-database', ()), ('drop-database', ('--help',)),
    ('export-translations', ('--help',)), ('export-translations', ()),
    ('find-module', ('--help',)), ('find-module', ()),
    ('guard', ('--help',)), ('guard', ()), ('guard', ('check',)),
    ('install-module', ('--help',)), ('install-module', ('coffee', 'cc_dev_coffee', 'extra')),
    ('lint-module', ('--help',)), ('lint-module', ()),
    ('list-databases', ('unexpected',)), ('list-databases', ('--help',)),
    ('load-translations', ('--help',)), ('load-translations', ()),
    ('menu', ('--help',)), ('menu', ('--bogus',)),
    ('model-info', ('--help',)), ('model-info', ()),
    ('module-info', ('--help',)), ('module-info', ()),
    ('module-state', ()), ('module-state', ('--help',)),
    ('odoo-shell', ('--help',)), ('odoo-shell', ()),
    ('policy', ('--bogus',)),
    ('prune-test-databases', ('--help',)), ('prune-test-databases', ('--force',)),
    ('recreate-postgres-volume', ('--help',)), ('recreate-postgres-volume', ('--bogus',)),
    ('restart', ('--help',)),
    ('scaffold', ('--help',)), ('scaffold', ()),
    ('setup', ('--bogus',)),
    ('start', ('--help',)),
    ('start-postgres', ('--help',)), ('start-postgres', ('unexpected',)),
    ('status', ('--json', 'extra')), ('status', ('--help',)), ('status', ('extra',)),
    ('stop', ('--help',)), ('stop', ('--p',)),
    ('test-module', ('--help',)),
    ('trash', ('--help',)), ('trash', ('bogus',)),
    ('update-module', ('--help',)), ('update-module', ('coffee',)),
    ('verify-module', ('--help',)), ('verify-module', ()),
    ('view-info', ('--help',)), ('view-info', ()),
    ('create-worktree', ('--help',)), ('create-worktree', ()),
    ('xmlid-info', ('--help',)), ('xmlid-info', ()),
)


class CliUsageTests(unittest.TestCase):
    setUp = lifecycle.LifecycleTests.setUp
    invoke = lifecycle.LifecycleTests.invoke

    def usage_words(self, output):
        """The words after `Usage:` on the first line that has it (an `ERROR: ` prefix allowed), else None."""
        for line in output.splitlines():
            if 'Usage:' in line:
                return line.split('Usage:', 1)[1].split()
        return None

    def assert_usage(self, result, command):
        output = result.stdout + result.stderr
        words = self.usage_words(output)
        self.assertIsNotNone(words, output)
        self.assertEqual(words[:1 + len(command.split())], [PROGRAM, *command.split()], output)

    def test_every_usage_line_names_the_entry_point_and_the_command(self):
        for command, args in USAGES:
            with self.subTest(command=command, args=args):
                result = self.invoke(command, *args)
                self.assertIn(result.returncode, (0, 2), result.stdout + result.stderr)
                self.assert_usage(result, command)

    def test_create_database_names_its_plan_form_with_the_entry_point(self):
        # Its help and its usage error also show the --plan form: that line names the command the same way.
        for args in (('--help',), ('coffee',)):
            with self.subTest(args=args):
                result = self.invoke('create-database', *args)
                output = result.stdout + result.stderr
                lines = [line for line in output.splitlines() if 'create-database --plan' in line]
                self.assertTrue(lines, output)
                for line in lines:
                    self.assertIn(f'{PROGRAM} create-database --plan', line)

    def test_the_environment_checks_name_doctor_environment(self):
        # environment_checks.sh runs only through `doctor --environment`, which checks its options first; run
        # directly with the variables the entry point sets, its usage line names that command.
        result = subprocess.run(['bash', str(lifecycle.STAGE / 'tools/environment_checks.sh'), '--bogus'], text=True,
                                cwd=self.root, capture_output=True,
                                env={**self.env, 'OASIS_PROJECT_ROOT': str(self.root), 'OASIS_ENTRYPOINT': PROGRAM})
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', f'Usage: {PROGRAM} doctor --environment [--quick|--full]\n'))


if __name__ == '__main__':
    unittest.main()
