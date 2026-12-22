"""Discovery through the entry point (v0.32.0 S1-S3, S7): `oasis help`, the `--help` of status, drop-database,
list-databases and module-state, the next command of plain `oasis status`, and the `--confirm` rule each `--help` of a
command that takes `--confirm` says. The lifecycle fixture (fake docker and Python, private runtime directory);
nothing reaches a database. The refusals that name the rule are pinned next to each command's own tests."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import shlex
import subprocess
import sys
import tempfile
import unittest

import test_lifecycle as lifecycle

ENTRY = str(lifecycle.STAGE / 'oasis')
RULE = '--confirm repeats what is deleted or created: '
# (command and arguments, the line its --help says): the value --confirm asks for and what it names.
CONFIRM_HELP = (
    (('drop-database',), RULE + '<database> (the database it moves to the trash).'),
    (('adopt-database',), RULE + '<old database> (the database it renames).'),
    (('copy-database',), RULE + '<target> (the new database it creates).'),
    (('create-database',), RULE + '<database> (the database it creates).'),
    (('trash',), RULE + '<project root> (the project whose expired trash entries empty drops).'),
    (('stop',), RULE + '<compose project> (the compose project whose database service --postgres stops).'),
    (('recreate-postgres-volume',), RULE + '<compose project> (the compose project whose volume it deletes).'),
    (('create-worktree',), RULE + '<worktree path> (the worktree create-worktree creates).'),
    # v0.32.0 S6: worktree-init, the old name of create-worktree, prints its help as before.
    (('worktree-init',), RULE + '<worktree path> (the worktree it creates).'),
)


class DiscoveryTests(unittest.TestCase):
    setUp = lifecycle.LifecycleTests.setUp
    invoke = lifecycle.LifecycleTests.invoke
    unchanged = lifecycle.LifecycleTests.unchanged

    def bare(self, *args, cwd=None):
        """The entry point without --project, from cwd (the scratch project by default)."""
        return subprocess.run([sys.executable, '-B', ENTRY, *args], text=True, cwd=cwd or self.root, env=self.env,
                              capture_output=True)

    def test_help_prints_what_the_help_option_prints(self):
        expected = self.bare('--help')
        self.assertEqual((expected.returncode, expected.stderr), (0, ''))
        self.assertTrue(expected.stdout.startswith('usage: oasis '), expected.stdout)
        for result in (self.bare('help'), self.invoke('help')):
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected.stdout, ''))
        # Like --help, also where no workspace file is.
        with tempfile.TemporaryDirectory() as elsewhere:
            result = self.bare('help', cwd=elsewhere)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected.stdout, ''))
        self.unchanged()

    def test_help_takes_no_arguments(self):
        result = self.invoke('help', 'status')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', 'Usage: oasis help\n'))
        self.unchanged()

    def test_an_unknown_command_is_still_refused(self):
        result = self.invoke('helps')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'ERROR: Unsupported oasis command: helps\n'))

    def test_status_answers_help_with_its_usage_and_reads_nothing(self):
        result = self.invoke('status', '--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, (
            f'Usage: {ENTRY} status [--json]\n'
            "Prints this checkout's Odoo server (server: running pid <pid> port <port>, server: stopped or\n"
            'server: unknown (<reason>)), in a git checkout the servers of every checkout of the repository, then\n'
            'docker compose ps, and last next: <command>, the next oasis command (next: none when everything is\n'
            'ready). --json prints what is ready, what is missing and the next command as one JSON object, also in a\n'
            'checkout without a workspace file. It only reads.\n'))
        self.unchanged()

    def test_status_refuses_an_unknown_argument_before_any_read(self):
        for args in (('--bogus',), ('extra',), ('--help', 'extra')):
            with self.subTest(args=args):
                result = self.invoke('status', *args)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', f'Usage: {ENTRY} status [--json]\n'))
                self.unchanged()

    def test_drop_database_list_databases_and_module_state_answer_help(self):
        for args, usage in (
                (('drop-database',), f'Usage: {ENTRY} drop-database <cc_dev_*|cc_test_*> [--terminate] '
                                     '[--confirm <database>]\n'),
                (('list-databases',), f'Usage: {ENTRY} list-databases\n'),
                (('module-state',), f'Usage: {ENTRY} module-state <module> <cc_dev_*|cc_test_*>\n')):
            with self.subTest(command=args[0]):
                result = self.invoke(*args, '--help')
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertTrue(result.stdout.startswith(usage), result.stdout)
                self.assertGreater(result.stdout.count('\n'), 1, result.stdout)
                self.unchanged()

    def test_plain_status_prints_the_next_command_last(self):
        project = shlex.join(['oasis', '--project', str(self.root)])
        result = self.invoke('status')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'server: stopped\nnext: {project} start-postgres\n', ''))
        # The same command status --json names.
        self.assertEqual(json.loads(self.invoke('status', '--json').stdout)['next'], f'{project} start-postgres')

    def test_status_json_is_unchanged(self):
        result = self.invoke('status', '--json')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout.count('\n'), 1)
        self.assertNotIn('next:', result.stdout)

    def test_each_help_of_a_command_with_confirm_says_which_value_it_repeats(self):
        for args, line in CONFIRM_HELP:
            with self.subTest(command=args[0]):
                result = self.invoke(*args, '--help')
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertIn('\n' + line + '\n', '\n' + result.stdout)
                self.unchanged()


if __name__ == '__main__':
    unittest.main()
