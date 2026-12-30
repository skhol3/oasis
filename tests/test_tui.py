"""v0.38.0 S7: `oasis tui`, the command that runs the Go program (tui/), with a fake program in its place."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
from pathlib import Path
import os
import subprocess
import sys

import test_lifecycle as lifecycle
import test_menu


class TuiCommandTests(test_menu.MenuFixture):
    def setUp(self):
        super().setUp()
        bundle = Path(self.scratch.name).resolve() / 'bundle'
        self.entry = lifecycle.staged_bundle(bundle)
        self.binary = bundle / 'bin/oasis-tui'
        self.usage = f'Usage: {self.entry} tui\n'

    def build(self):
        self.binary.parent.mkdir()
        self.binary.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\nexit 5\n')
        self.binary.chmod(0o755)

    def tui(self, *args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, project=None):
        project = str(project or self.root)
        return subprocess.run([sys.executable, '-B', str(self.entry), '--project', project, 'tui', *args],
                              text=True, cwd=self.root, env=self.env, stdin=stdin, stdout=stdout,
                              stderr=subprocess.PIPE, timeout=60)

    def on_a_terminal(self, project=None):
        """(exit code, what the terminal showed, stderr) with a pseudo-terminal on stdin and stdout."""
        master, slave = os.openpty()
        try:
            result = self.tui(stdin=slave, stdout=slave, project=project)
            os.set_blocking(master, False)
            try:
                shown = os.read(master, 65536).decode()
            except BlockingIOError:
                shown = ''
        finally:
            os.close(slave)
            os.close(master)
        return result.returncode, shown.replace('\r\n', '\n'), result.stderr

    def test_it_runs_the_program_with_the_entry_point_and_the_checkout(self):
        self.build()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True, env=self.env, capture_output=True)
        self.assertEqual(self.on_a_terminal(), (5, f'--oasis\n{self.entry}\n--project\n{self.project}\n', ''))
        self.unchanged()

    def test_it_refuses_without_a_terminal(self):
        self.build()
        result = self.tui()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            2, '', 'oasis tui needs a terminal; run it yourself.\n'))
        master, slave = os.openpty()
        try:
            result = self.tui(stdin=slave)
        finally:
            os.close(slave)
            os.close(master)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            2, '', 'oasis tui needs a terminal; run it yourself.\n'))
        self.unchanged()

    def test_without_the_program_it_says_how_to_get_it(self):
        self.assertEqual(self.on_a_terminal(), (2, '', (
            f'oasis tui is not built: {self.binary} is missing. Install Go and run install.sh again; every other '
            'command works without it.\n')))
        self.unchanged()

    def test_help_and_unknown_arguments(self):
        result = self.tui('--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(self.usage), result.stdout)
        self.assertGreater(result.stdout.count('\n'), 1)
        for args in (('--bogus',), ('extra',), ('--help', 'extra')):
            with self.subTest(args=args):
                result = self.tui(*args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', self.usage))
        self.unchanged()

    def repository(self, path):
        path.mkdir(parents=True)
        commit = ('-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '--allow-empty', '-m', 'one')
        for args in (('init', '-q', '-b', 'main'), commit):
            subprocess.run(['git', '-C', str(path), *args], check=True, env=self.env, capture_output=True)
        return path

    def test_it_opens_from_the_directory_that_holds_the_checkouts(self):
        # v0.38.0 S2: codigo/ holds the main checkout and its worktrees, and is no checkout itself.
        self.build()
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        top = Path(self.scratch.name).resolve() / 'a project'
        code = top / 'code'
        main = self.repository(code / 'shop')
        subprocess.run(['git', '-C', str(main), 'worktree', 'add', '-q', '-b', 'fix', str(code / 'a-fix')], check=True,
                       env=self.env, capture_output=True)
        (top / 'oasis-workspace.toml').write_text((self.root / 'oasis-workspace.toml').read_text())
        self.repository(main / 'vendored')  # inside a checkout: not another project
        for directory in (code, top):
            with self.subTest(directory=directory.name):
                self.assertEqual(self.on_a_terminal(directory), (
                    5, f'--oasis\n{self.entry}\n--project\n{main}\n', ''))
        docs = self.repository(top / 'docs')  # beside the directory of the checkouts, one level above them
        self.assertEqual(self.on_a_terminal(top), (2, '', (
            f'{top} holds more than one repository; run oasis tui in one of them:\n  {main}\n  {docs}\n')))
        other = self.repository(code / 'tools')
        self.assertEqual(self.on_a_terminal(code), (2, '', (
            f'{code} holds more than one repository; run oasis tui in one of them:\n  {main}\n  {other}\n')))
        empty = top / 'data'
        empty.mkdir()
        self.assertEqual(self.on_a_terminal(empty), (2, '', (
            f'No git checkout in {empty} or in the two levels below it; run oasis tui in a checkout.\n')))
