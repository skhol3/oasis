"""`oasis setup` asks for the Python environment of a new workspace or series section on a terminal (v0.22.0 S5).

On a terminal (standard input and standard error), when neither --environment nor --answer environment is given,
setup asks the path of the environment, recommended at its place in the layout: Enter takes it, a typed path is
used as --environment uses it (an existing path must be a Python environment, else the error is shown and the
question asked again). It asks no Python and creates nothing. End of input or Ctrl-C at a question changes
nothing. Without a terminal the question is open with the same recommended answer until answered
(tests/test_setup_environment.py). The path questions of the version 3 section (v0.22.0 T8) are answered with the
recommended layout (tests/test_setup_version3.py asks them on a terminal).

The terminal is a pseudo-terminal (pty) that is the controlling terminal of the setup process, with
echo off so what is read from it is exactly what setup writes to standard error; every directory is
scratch, through the fixtures of tests/test_setup.py and tests/test_setup_series.py (fake uv,
scratch XDG_CONFIG_HOME and HOME, git without configuration).
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import errno
import fcntl
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import sys
import termios
import time
import unittest

import test_setup
import test_setup_series

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
DRY_RUN = 'dry run: nothing changed; run with --apply to set up\n'


def environment_prompt(series, directory, recommended):
    return (f'The Python environment of Odoo {series}: an existing one (a directory with pyvenv.cfg) or where you '
            f'will create it; a path relative to {directory}, or absolute [Enter: {recommended}]: ')


def development_prompt(workspace):
    """The question development of a new workspace on a terminal (v0.16.0 S6); Enter adds the table."""
    return (f"create-database needs a [development] table in {workspace}: add one with administrator_login = "
            "'admin' (its password: Odoo's default, or ODOO_ADMIN_PASSWORD of the env file)? (add/none) "
            "[Enter: add]: ")


NO_ANSWER = 'ERROR: No answer for environment (end of input): nothing changed; pass --environment <path>.\n'
INTERRUPTED = '\nERROR: Interrupted at a question: nothing changed.\n'


def on_terminal(arguments, env, cwd, steps):
    """Run oasis with a pseudo-terminal as its controlling terminal (stdin and stderr), echo and output
    translation off. steps: (text setup writes, bytes to type once it has) in order. Returns the exit
    status, standard output and everything written to the terminal."""
    master, slave = pty.openpty()
    attributes = termios.tcgetattr(slave)
    attributes[1] &= ~termios.ONLCR
    attributes[3] &= ~termios.ECHO
    termios.tcsetattr(slave, termios.TCSANOW, attributes)

    def controlling():
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    process = subprocess.Popen([sys.executable, '-B', str(CLI), *arguments], stdin=slave, stdout=subprocess.PIPE,
                               stderr=slave, env=env, cwd=cwd, text=True, preexec_fn=controlling)
    os.close(slave)
    written, position = b'', 0

    def read(timeout):
        nonlocal written
        if not select.select([master], [], [], timeout)[0]:
            return False
        try:
            chunk = os.read(master, 4096)
        except OSError as exc:
            if exc.errno != errno.EIO:
                raise
            chunk = b''
        written += chunk
        return bool(chunk)
    try:
        for expected, typed in steps:
            expected = expected.encode()
            deadline = time.monotonic() + 30
            while written.find(expected, position) < 0 and time.monotonic() < deadline and process.poll() is None:
                read(0.2)
            while read(0.1):
                pass
            found = written.find(expected, position)
            if found < 0:
                process.kill()
                stdout, _ = process.communicate(timeout=30)
                raise AssertionError(f'never asked {expected!r}; the terminal had {written!r}, stdout {stdout!r}')
            position = found + len(expected)
            os.write(master, typed)
        stdout, _ = process.communicate(timeout=60)
        while read(0.2):
            pass
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()
        os.close(master)
    return process.returncode, stdout, written.decode()


@unittest.skipUnless(shutil.which('git'), 'git is required')
class NewWorkspacePromptTests(unittest.TestCase):
    """A new workspace (Odoo 19.0, the shop checkout of tests/test_setup.py)."""
    setUp = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    setup_cmd = test_setup.SetupTests.setup_cmd
    tree = test_setup.SetupTests.tree
    compose_name = test_setup.SetupTests.compose_name
    plan = test_setup.SetupTests.plan
    port_of = test_setup.SetupTests.port_of
    assert_refused = test_setup.SetupTests.assert_refused
    existing_environment = test_setup.SetupTests.existing_environment

    def terminal(self, *arguments, steps=()):
        return on_terminal(['--project', str(self.checkout), 'setup', *arguments, *test_setup.PATHS], self.env,
                           self.scratch, steps)

    def prompt(self):
        return environment_prompt('19.0', self.checkout, '.oasis/venv/19.0')

    def development(self):
        return development_prompt(self.checkout / 'oasis-workspace.toml')

    def test_on_a_terminal_the_plan_asks_and_enter_gives_the_plan_of_the_recommended_answer(self):
        before = self.tree()
        status, stdout, written = self.terminal('--community', str(self.source), '--no-enterprise', steps=(
            (self.prompt(), b'\n'), (self.development(), b'\n')))
        self.assertEqual((status, stdout), (0, self.plan(self.port_of(stdout)) + DRY_RUN), written)
        self.assertEqual(written, self.prompt() + self.development())
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_on_a_terminal_a_typed_environment_is_used_as_environment_uses_it(self):
        environment = self.existing_environment('shop', '3.11.3')
        workspace = self.checkout / 'oasis-workspace.toml'
        status, stdout, written = self.terminal('--apply', '--community', str(self.source), '--no-enterprise', steps=(
            (self.prompt(), f'{environment}\n'.encode()), (self.development(), b'\n')))
        self.assertEqual((status, written), (0, self.prompt() + self.development()), stdout)
        self.assertIn(f'kept the environment {environment}\nverified: {self.checkout} loads', stdout)
        self.assertEqual(workspace.read_text(), test_setup.WORKSPACE.format(base='.oasis/', source=self.source).replace(
            "environment = '.oasis/venv/19.0'", f"environment = '{environment}'"))
        self.assertFalse((self.scratch / 'python-ran').exists())
        self.assertFalse(self.log.exists())

    def test_a_typed_path_that_is_not_an_environment_is_asked_again(self):
        plain = self.scratch / 'plain'
        plain.mkdir()
        before = self.tree()
        status, stdout, written = self.terminal('--community', str(self.source), '--no-enterprise', steps=(
            (self.prompt(), f'{plain}\n'.encode()), (self.prompt(), b'envs/shop\n'), (self.development(), b'\n')))
        self.assertEqual(status, 0, written)
        self.assertEqual(written, self.prompt() + f'The environment {plain} is not a Python environment (no '
                         'pyvenv.cfg): answer an existing environment, or a path where none exists yet.\n'
                         + self.prompt() + self.development())
        self.assertIn("  environment = 'envs/shop'\n", stdout)
        self.assertEqual(self.tree(), before)

    def test_the_development_question_takes_none_and_asks_again_after_another_answer(self):
        # v0.16.0 S6: Enter adds [development] (the tests above); none leaves it out, anything else is asked again.
        prompt = self.development()
        status, stdout, written = self.terminal('--apply', '--environment', '.oasis/venv/19.0', '--community',
                                                str(self.source), '--no-enterprise',
                                                steps=((prompt, b'maybe\n'), (prompt, b'none\n')))
        self.assertEqual(status, 0, written + stdout)
        self.assertEqual(written, prompt + 'Answer add or none, or Enter for add.\n' + prompt)
        self.assertEqual((self.checkout / 'oasis-workspace.toml').read_text(),
                         test_setup.WORKSPACE.format(base='.oasis/', source=self.source).replace(
                             test_setup.DEVELOPMENT, ''))
        self.assertIn("add these lines to", stdout)

    def test_end_of_input_or_ctrl_c_at_a_question_changes_nothing(self):
        before = self.tree()
        first = self.prompt()
        for name, steps, status, tail in (
                ('end of input, environment', ((first, b'\x04'),), 2, NO_ANSWER),
                ('ctrl-c, environment', ((first, b'\x03'),), 130, INTERRUPTED),
                # v0.16.0 S6: the question development, the same way.
                ('end of input, development', ((first, b'\n'), (self.development(), b'\x04')), 2,
                 'ERROR: No answer for development (end of input): nothing changed; pass --answer '
                 'development=<add|none>.\n'),
                ('ctrl-c, development', ((first, b'\n'), (self.development(), b'\x03')), 130, INTERRUPTED)):
            with self.subTest(name=name):
                code, stdout, written = self.terminal('--apply', '--community', str(self.source), '--no-enterprise',
                                                      steps=steps)
                self.assertEqual((code, stdout), (status, ''), written)
                self.assertEqual(written, ''.join(prompt for prompt, _typed in steps) + tail)
                self.assertNotIn('Traceback', written)
                self.assertEqual(self.tree(), before)
                self.assertFalse(self.log.exists())

    def test_help_and_usage_name_the_environment_and_no_python(self):
        result = self.setup_cmd('--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn('[--environment <path>]', result.stdout.splitlines()[0])
        self.assertNotIn('--python', result.stdout)
        self.assertIn('It never creates, syncs or changes the Python environment', ' '.join(result.stdout.split()))
        for arguments in (('--python',), ('--python', '3.12')):
            with self.subTest(arguments=arguments):
                usage = self.setup_cmd(*arguments)
                self.assertEqual((usage.returncode, usage.stdout), (2, ''))
                self.assertTrue(usage.stderr.startswith('Usage: '), usage.stderr)


@unittest.skipUnless(shutil.which('git'), 'git is required')
class SeriesPromptTests(unittest.TestCase):
    """A new series section (the 15.0 checkout of the corpus-cafe workspace of tests/test_setup_series.py)."""
    setUp = test_setup_series.SeriesSetupTests.setUp
    git = test_setup_series.SeriesSetupTests.git
    odoo_source = test_setup_series.SeriesSetupTests.odoo_source
    make_module = test_setup_series.SeriesSetupTests.make_module
    series_files = test_setup_series.SeriesSetupTests.series_files
    setup_cmd = test_setup_series.SeriesSetupTests.setup_cmd
    reader = test_setup_series.SeriesSetupTests.reader
    tree = test_setup_series.SeriesSetupTests.tree
    compose_name = test_setup_series.SeriesSetupTests.compose_name
    port_of = test_setup_series.SeriesSetupTests.port_of
    assert_refused = test_setup_series.SeriesSetupTests.assert_refused
    indented = test_setup_series.SeriesSetupTests.indented
    new_plan = test_setup_series.SeriesSetupTests.new_plan

    SOURCE = ('--exception', 'report_xlsx')

    def terminal(self, *arguments, steps=()):
        return on_terminal(['--project', str(self.checkout), 'setup', *arguments], self.env, self.scratch, steps)

    def prompt(self):
        return environment_prompt('15.0', self.project, 'venv/15.0')

    def sources(self):
        return ('--community', str(self.source15), '--no-enterprise', *self.SOURCE, *test_setup_series.PATHS)

    def test_on_a_terminal_the_plan_asks_and_enter_gives_the_plan_of_the_recommended_answer(self):
        before = self.tree()
        status, stdout, written = self.terminal(*self.sources(), steps=((self.prompt(), b'\n'),))
        self.assertEqual((status, stdout), (0, self.new_plan(self.port_of(stdout)) + DRY_RUN), written)
        self.assertEqual(written, self.prompt())
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_end_of_input_or_ctrl_c_at_a_question_changes_nothing(self):
        before = self.tree()
        for name, steps, status, tail in (
                ('end of input, environment', ((self.prompt(), b'\x04'),), 2, NO_ANSWER),
                ('ctrl-c, environment', ((self.prompt(), b'\x03'),), 130, INTERRUPTED)):
            with self.subTest(name=name):
                code, stdout, written = self.terminal('--apply', *self.sources(), steps=steps)
                self.assertEqual((code, stdout), (status, ''), written)
                self.assertEqual(written, ''.join(prompt for prompt, _typed in steps) + tail)
                self.assertEqual(self.tree(), before)
                self.assertFalse(self.log.exists())


if __name__ == '__main__':
    unittest.main()
