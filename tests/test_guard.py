"""`oasis guard check` (v0.34.0 S1): the decision a harness guard applies to a shell command, through the entry point.

Synthetic projects under tests/fixturesroot (their workspace file says ask, allow or deny); git stops below the
scratch directory and HOME is scratch, so nothing reads this repository, the user's configuration or a database.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
KEYS = ['asks', 'decision', 'note', 'operation', 'program', 'programs', 'reason']
USAGE = ('guard check [--cwd <absolute directory>] [--scratch-dir <absolute directory>] (<command> | -)')
SETTING_NOTE = ' (it holds [tooling].agent_destructive)'


class GuardCheckTests(unittest.TestCase):
    def setUp(self):
        fixture_root = Path(__file__).resolve().parent / 'fixturesroot'
        fixture_root.mkdir(exist_ok=True)
        self.addCleanup(fixture_root.rmdir)
        self.scratch = tempfile.TemporaryDirectory(dir=fixture_root)
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name).resolve()
        self.workspace = (ROOT / 'tests/fixture-workspace.toml').read_text(encoding='utf-8')
        self.shop = self.project('shop', 'ask')
        self.plain = self.base / 'plain'
        self.plain.mkdir()
        (self.base / 'home').mkdir()
        self.env = {**{key: value for key, value in os.environ.items()
                       if not key.startswith(('GIT_', 'OASIS_'))},
                    'HOME': str(self.base / 'home'), 'GIT_CEILING_DIRECTORIES': str(self.base.parent),
                    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'PYTHONDONTWRITEBYTECODE': '1'}

    def project(self, name: str, setting: str) -> Path:
        path = self.base / name
        (path / 'addons').mkdir(parents=True)
        (path / 'oasis-workspace.toml').write_text(self.workspace.replace(
            'workspace_version = 3\n', f"workspace_version = 3\n\n[tooling]\nagent_destructive = '{setting}'\n"),
            encoding='utf-8')
        return path

    def run_guard(self, *args, input=None, cwd=None):
        return subprocess.run([sys.executable, '-B', str(CLI), 'guard', *args], capture_output=True, text=True,
                              input=input, env=self.env, cwd=cwd or self.plain, timeout=60)

    def decide(self, command: str, cwd: Path | None = None, *options) -> dict:
        result = self.run_guard('check', '--cwd', str(cwd or self.shop / 'addons'), *options, command)
        self.assertEqual((result.returncode, result.stderr), (0, ''), command)
        self.assertTrue(result.stdout.endswith('}\n') and result.stdout.count('\n') == 1, result.stdout)
        decision = json.loads(result.stdout)
        self.assertEqual(sorted(decision), KEYS)
        return decision

    def test_a_tier_a_command_is_allowed(self):
        for command in ('git status', f'oasis --project {self.shop} status',
                        f'oasis --project {self.shop} create-worktree feat feature/x --dry-run',
                        f'oasis --project {self.shop} drop-database --help', "echo 'psql -l'"):
            with self.subTest(command=command):
                self.assertEqual(self.decide(command), {
                    'decision': 'allow', 'reason': 'no Tier B or Tier C operation of the oasis policy',
                    'operation': None, 'program': None, 'programs': [], 'asks': [], 'note': None})

    def test_a_tier_b_command_asks_with_what_a_dialog_shows(self):
        decision = self.decide(f'oasis --project {self.shop} drop-database cc_dev_old --confirm cc_dev_old')
        self.assertEqual(decision, {
            'decision': 'ask',
            'reason': 'drop-database cc_dev_old is Tier B in the oasis policy: a person confirms it first',
            'operation': 'drop-database', 'program': None, 'programs': [], 'note': None,
            'asks': [{'command': 'drop-database', 'database': 'cc_dev_old', 'project': str(self.shop),
                      'operation': 'drop-database', 'label': 'drop-database cc_dev_old', 'answer': 'cc_dev_old',
                      'why': '', 'nothing': 'nothing ran', 'user': 'run it'}]})
        # Every Tier B command asks, whether or not the line has its --confirm; one dialog each, in order.
        both = self.decide(f'oasis --project {self.shop} stop --postgres && oasis trash empty --confirm {self.shop}')
        self.assertEqual((both['decision'], [ask['operation'] for ask in both['asks']], both['asks'][0]['answer']),
                         ('ask', ['stop --postgres', 'trash empty --confirm'], 'yes'))

    def test_a_tier_c_command_is_denied(self):
        menu = self.decide('oasis menu', self.plain)
        self.assertEqual((menu['decision'], menu['operation'], menu['program'], menu['reason']),
                         ('deny', 'menu', 'menu',
                          "menu is the user's interactive action menu; ask the user to run `oasis --project <root> "
                          "menu` in a terminal or to open the oasis panel."))

    def test_a_blocked_program_is_denied_in_an_odoo_project_only(self):
        inside = self.decide('PGPASSWORD=x psql -h localhost -l')
        self.assertEqual((inside['decision'], inside['operation'], inside['programs']), ('deny', 'psql', ['psql']))
        self.assertEqual(inside['reason'],
                         'Direct psql is blocked in this Odoo project: it bypasses the database prefix guards. Use the '
                         f'oasis tools or `oasis --project {self.shop / "addons"}'
                         ' <command>` (test-module, update-module, install-module, odoo-shell, create-database, '
                         'drop-database). If the user explicitly needs raw access, ask them to run it.')
        outside = self.decide('PGPASSWORD=x psql -h localhost -l', self.plain)
        self.assertEqual((outside['decision'], outside['program'], outside['operation'], outside['reason']),
                         ('allow', 'psql', None, f'psql is denied only in an Odoo project, and {self.plain} is in none'))

    def test_a_write_to_a_setting_file_asks_whatever_the_setting(self):
        allow = self.project('open', 'allow')
        for cwd in (self.shop / 'addons', allow):
            with self.subTest(cwd=cwd):
                decision = self.decide("sed -i 's/ask/allow/' ../oasis-workspace.toml", cwd)
                [ask] = decision['asks']
                self.assertEqual((decision['decision'], decision['operation'], ask['command'], ask['why'], ask['answer'],
                                  ask['nothing']),
                                 ('ask', 'edit a setting file', 'edit', SETTING_NOTE, 'yes', 'nothing changed'))
                self.assertEqual(ask['file'], str(cwd.parent / 'oasis-workspace.toml'))
        # Reading it is no change.
        self.assertEqual(self.decide('cat ../oasis-workspace.toml')['decision'], 'allow')

    def test_agent_destructive_decides_a_tier_b_command(self):
        allow, deny = self.project('open', 'allow'), self.project('closed', 'deny')
        allowed = self.decide('oasis stop --postgres --confirm odoo', allow / 'addons')
        self.assertEqual((allowed['decision'], allowed['note'], allowed['operation']),
                         ('allow', 'agent_destructive = allow', 'stop --postgres'))
        denied = self.decide('oasis stop --postgres --confirm odoo', deny / 'addons')
        self.assertEqual((denied['decision'], denied['note'], denied['reason']),
                         ('deny', 'agent_destructive = deny',
                          'stop --postgres is denied to agents by [tooling].agent_destructive = "deny" in this '
                          "project's configuration; nothing ran. Ask the user to run it."))
        # The stricter of the session's project and the one the command targets.
        target = self.decide(f'oasis --project {deny} stop --postgres', allow / 'addons')
        self.assertEqual((target['decision'], target['reason']),
                         ('deny', 'stop --postgres is denied to agents by [tooling].agent_destructive = "deny" in '
                                  f'the configuration of {deny}; nothing ran. Ask the user to run it.'))

    def test_a_database_name_that_is_not_literal_is_denied(self):
        decision = self.decide('oasis drop-database "$DB" --confirm "$DB"')
        self.assertEqual((decision['decision'], decision['note'], decision['asks'][0]['database']),
                         ('deny', 'database name not literal', None))

    def test_scratch_projects_run_without_a_dialog_only_with_the_scratch_directory(self):
        scratch = self.base / 'tmp'
        project = scratch / 'clone'
        (project / 'addons').mkdir(parents=True)
        (project / 'oasis-workspace.toml').write_text(self.workspace, encoding='utf-8')
        command = f'oasis --project {project} copy-database cc_dev_a cc_dev_b --confirm cc_dev_b'
        self.assertEqual(self.decide(command, self.plain)['decision'], 'ask')
        decision = self.decide(command, self.plain, '--scratch-dir', str(scratch))
        self.assertEqual((decision['decision'], decision['note']), ('allow', 'OASIS_SCRATCH_ALLOW = 1'))
        # Never a setting file, even in a scratch project.
        edit = self.decide('echo x > oasis-workspace.toml', project, '--scratch-dir', str(scratch))
        self.assertEqual(edit['decision'], 'ask')

    def test_the_command_comes_from_standard_input_with_a_dash_and_nothing_runs(self):
        marker = self.base / 'ran'
        result = self.run_guard('check', '--cwd', str(self.shop), '-',
                                input=f'touch {marker}\noasis drop-database cc_dev_x\n')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(json.loads(result.stdout)['decision'], 'ask')
        self.assertFalse(marker.exists())
        # The default directory is the current one; it needs no workspace file and no --project.
        here = self.run_guard('check', 'psql -l', cwd=self.shop / 'addons')
        self.assertEqual((here.returncode, json.loads(here.stdout)['decision']), (0, 'deny'))
        # A command that starts with a dash comes after --.
        dash = self.run_guard('check', '--cwd', str(self.plain), '--', '-psql')
        self.assertEqual((dash.returncode, json.loads(dash.stdout)['decision']), (0, 'allow'))

    def test_help(self):
        for args in (('--help',), ('-h',), ('check', '--help')):
            with self.subTest(args=args):
                result = self.run_guard(*args)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                lines = result.stdout.splitlines()
                self.assertEqual(lines[0], f'Usage: {CLI.resolve()} {USAGE}')
                self.assertIn('--scratch-dir', result.stdout)
                self.assertIn('exit 0 for\nany decision, 2 for a usage error', result.stdout)

    def test_usage_errors_exit_2_and_print_nothing_on_stdout(self):
        usage = f'Usage: {CLI.resolve()} {USAGE}\n'
        for args in ((), ('check',), ('verify', 'ls'), ('check', 'ls', 'extra'), ('check', '--bogus', 'ls'),
                     ('check', '--cwd', 'relative', 'ls'), ('check', '--cwd'), ('check', '--scratch-dir', 'tmp', 'ls'),
                     ('check', '--cwd=/tmp', 'ls')):
            with self.subTest(args=args):
                result = self.run_guard(*args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', usage))
        bad = subprocess.run([sys.executable, '-B', str(CLI), '--project', 'relative', 'guard', 'check', 'ls'],
                             capture_output=True, text=True, env=self.env, cwd=self.plain, timeout=60)
        self.assertEqual((bad.returncode, bad.stdout, bad.stderr),
                         (2, '', 'ERROR: --project requires an absolute existing project directory.\n'))

    def test_it_is_tier_a_and_a_typical_check_is_quick(self):
        self.assertEqual(self.decide(f'oasis guard check --cwd {self.shop} "oasis menu"')['decision'], 'allow')
        start = time.monotonic()
        for _ in range(5):
            self.decide('git status && oasis --project /p test-module coffee')
        self.assertLess((time.monotonic() - start) / 5, 2.0)


if __name__ == '__main__':
    unittest.main()
