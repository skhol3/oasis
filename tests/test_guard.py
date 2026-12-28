"""`oasis guard check` (v0.34.0 S1): the decision a harness guard applies to a shell command, through the entry point.

Synthetic projects under tests/fixturesroot (their workspace file says ask, allow or deny); git stops below the
scratch directory and HOME is scratch, so nothing reads this repository, the user's configuration or a database.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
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
_spec = importlib.util.spec_from_file_location('oasis_guard_bash', ROOT / 'tools/guard_bash.py')
bash = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bash)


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

    def psql_blocked(self, root) -> str:
        return ('Direct psql is blocked in this Odoo project: it bypasses the database prefix guards. Use the oasis tools '
                f'or `oasis --project {root} <command>` (test-module, update-module, install-module, odoo-shell, '
                'create-database, drop-database). If the user explicitly needs raw access, ask them to run it.')

    def test_a_blocked_program_is_judged_in_the_directory_it_runs_in(self):
        # v0.35.0 S5: from a session outside any Odoo project, a literal cd, pushd, env -C or sudo -D into one denies
        # it, naming that project's root.
        for command in (f'cd {self.shop} && psql -l', f'pushd {self.shop} >/dev/null && psql -l',
                        f'env -C {self.shop} psql -l', f'env --chdir={self.shop} psql -l',
                        f'sudo -D {self.shop} psql -l', f'cd {self.base} && cd shop && psql -l',
                        f'git status; cd {self.shop}; PGPASSWORD=x psql -l'):
            with self.subTest(command=command):
                decision = self.decide(command, self.plain)
                self.assertEqual((decision['decision'], decision['operation'], decision['program'],
                                  decision['programs'], decision['reason'], decision['note']),
                                 ('deny', 'psql', 'psql', ['psql'], self.psql_blocked(self.shop), None))
        # The first program that runs in a project decides; dropdb in the session's directory still runs.
        mixed = self.decide(f'dropdb x; cd {self.shop} && psql -l', self.plain)
        self.assertEqual((mixed['decision'], mixed['operation'], mixed['program'], mixed['programs']),
                         ('deny', 'psql', 'dropdb', ['dropdb', 'psql']))
        # A directory outside any project, and no cd at all, still run.
        other = self.base / 'elsewhere'
        other.mkdir()
        for command, where in ((f'cd {other} && psql -l', other), (f'env -C {other} psql -l', other),
                               ('psql -l', self.plain), (f'cd {self.plain} && psql -l', self.plain)):
            with self.subTest(command=command):
                decision = self.decide(command, self.plain)
                self.assertEqual((decision['decision'], decision['operation'], decision['program'], decision['reason']),
                                 ('allow', None, 'psql', f'psql is denied only in an Odoo project, and {where} is in none'))
        both = self.decide(f'psql -l; cd {other} && psql -l', self.plain)
        self.assertEqual((both['decision'], both['reason']),
                         ('allow', f'psql is denied only in an Odoo project, and none of {self.plain}, {other} is in one'))
        # The menu still decides first outside a project.
        menu = self.decide(f'cd {self.shop} && psql -l; oasis menu', self.plain)
        self.assertEqual((menu['decision'], menu['operation']), ('deny', 'menu'))

    def test_a_session_inside_a_project_denies_a_blocked_program_as_before(self):
        # The session's project is the stricter: a cd elsewhere changes nothing, and the reason names the session's.
        other = self.project('other', 'ask')
        for command in ('psql -l', f'cd {self.plain} && psql -l', f'cd {other} && psql -l', 'cd "$DIR" && psql -l'):
            with self.subTest(command=command):
                decision = self.decide(command)
                self.assertEqual((decision['decision'], decision['reason']),
                                 ('deny', self.psql_blocked(self.shop / 'addons')))

    def test_a_blocked_program_in_a_directory_the_command_does_not_tell_is_denied(self):
        # Fail-safe: from a session outside any project, a directory the guard cannot follow may be an Odoo project.
        unknown = bash.unknown_directory_reason('psql')
        for command in ('cd "$DIR" && psql -l', 'env -C "$DIR" psql -l', f'builtin cd {self.shop} && psql -l',
                        f'pushd {self.shop} && popd && psql -l', 'eval "$GO"; psql -l', 'source ./env.sh && psql -l',
                        '$CD /x && psql -l', f'cd {self.shop} && echo "$(psql -l)"',
                        f'CDPATH={self.base}; cd shop && psql -l'):
            with self.subTest(command=command):
                decision = self.decide(command, self.plain)
                self.assertEqual((decision['decision'], decision['operation'], decision['program'], decision['reason']),
                                 ('deny', 'psql', 'psql', unknown))
        # CDPATH in the environment counts too, for a relative cd bash may look up; ./shop is not looked up.
        self.env['CDPATH'] = str(self.base)
        self.assertEqual(self.decide('cd shop && psql -l', self.plain)['reason'], unknown)
        self.assertEqual(self.decide('cd ./elsewhere && psql -l', self.plain)['decision'], 'allow')
        # A substitution on a line without a cd runs in the session's directory.
        self.assertEqual(self.decide('echo "$(psql -l)"', self.plain)['decision'], 'allow')
        # Only ./ and ../ (and . and ..) skip the lookup: .hidden is looked up in CDPATH; ./shop keeps its directory.
        self.assertEqual(self.decide('cd .hidden && psql -l', self.plain)['reason'], unknown)
        self.assertEqual(self.decide('cd ./shop && psql -l', self.base)['reason'], self.psql_blocked(self.shop))

    def test_a_function_defined_before_a_cd_into_a_project_is_denied(self):
        # v0.35.0 L8: a function body runs where the function is called, not where it is written, so from a session
        # outside any project its denied program runs in a directory the command does not tell.
        unknown = bash.unknown_directory_reason
        for command, program in ((f'f(){{ psql -l; }}; cd {self.shop}; f', 'psql'),
                                 (f'function f {{ dropdb x; }}; cd {self.shop} && f', 'dropdb'),
                                 (f'function f() {{ dropdb x; }}; cd {self.shop} && f', 'dropdb'),
                                 (f'f ()\n{{\n  psql -l\n}}\ncd {self.shop}\nf', 'psql'),
                                 (f'f() ( psql -l ); cd {self.shop}; f', 'psql'),
                                 (f'f() {{ case $1 in a) :;; b) psql -l;; esac; }}; cd {self.shop}; f x', 'psql'),
                                 ('f(){ psql -l; }; f', 'psql')):
            with self.subTest(command=command):
                decision = self.decide(command, self.plain)
                self.assertEqual((decision['decision'], decision['operation'], decision['reason']),
                                 ('deny', program, unknown(program)))
        # A body that changes directory leaves the rest of the line in a directory the command does not tell.
        for command in (f'f(){{ cd {self.shop}; }}; f; psql -l', f'cd {self.shop}; f(){{ cd {self.plain}; }}; psql -l'):
            with self.subTest(command=command):
                self.assertEqual(self.decide(command, self.plain)['reason'], unknown('psql'))
        # A line with no denied program still runs. v0.35.0 L11: the guard does not look for a body's end, so a
        # denied program anywhere after a definition counts as in an unknown directory, even past the body.
        self.assertEqual(self.decide(f'f(){{ git status; }}; cd {self.shop}; f', self.plain)['decision'], 'allow')
        for command in ('f(){ git status; }; psql -l', f'cd {self.shop}; f(){{ :; }}; psql -l'):
            with self.subTest(command=command):
                self.assertEqual(self.decide(command, self.plain)['reason'], unknown('psql'))
        # A denied program before the definition is judged where it runs.
        self.assertEqual(self.decide(f'cd {self.shop}; psql -l; f(){{ :; }}', self.plain)['reason'],
                         self.psql_blocked(self.shop))
        # A session inside a project denies it as before, naming the session's project.
        for command in (f'f(){{ psql -l; }}; cd {self.plain}; f', 'function f { dropdb x; }; f'):
            with self.subTest(command=command):
                decision = self.decide(command)
                self.assertEqual(decision['decision'], 'deny')
                self.assertEqual(decision['reason'], self.psql_blocked(self.shop / 'addons').replace(
                    'psql', decision['operation']))

    def test_a_function_defined_after_a_reserved_word_or_prefix_is_denied(self):
        # v0.35.0 L8: a definition after a reserved word (if, then, do, while, until, !, time, ...) is one too.
        shop = self.shop
        lines = (f'if true; then f(){{ psql -l; }}; fi; cd {shop}; f',
                 f'if true; then function f {{ psql -l; }}; fi; cd {shop}; f',
                 f'if false; then :; else f(){{ psql -l; }}; fi; cd {shop}; f',
                 f'if false; then :; elif f(){{ psql -l; }}; then :; fi; cd {shop}; f',
                 f'! f(){{ psql -l; }}; cd {shop}; f',
                 f'for i in 1; do f(){{ psql -l; }}; done; cd {shop}; f',
                 f'time f(){{ psql -l; }}; cd {shop}; f',
                 f'time -p f(){{ psql -l; }}; cd {shop}; f',
                 f'until g(){{ psql -l; }}; do :; done; cd {shop}; g',
                 f'while g(){{ psql -l; }}; false; do :; done; cd {shop}; g',
                 f'while true; do f(){{ psql -l; }}; break; done; cd {shop}; f',
                 f'{{ f(){{ psql -l; }}; }}; cd {shop}; f',
                 # A quoted or escaped closer does not end the body.
                 f'f() {{ echo "}}"; psql -l; }}; cd {shop}; f',
                 f"f() {{ echo '}}'; psql -l; }}; cd {shop}; f",
                 f'f() {{ echo \\}}; psql -l; }}; cd {shop}; f',
                 f'f() ( echo ")"; psql -l ); cd {shop}; f',
                 f"f() ( echo ')' \\); psql -l ); cd {shop}; f",
                 # v0.35.0 L11: a closer in an array, a [[ ]] pattern or an assignment does not end it either.
                 f'f() {{ a=(}}); psql -l; }}; cd {shop}; f',
                 f'f() {{ local -a a=( }} ); psql -l; }}; cd {shop}; f',
                 f'f() {{ a=( x ) }}; psql -l; }}; cd {shop}; f',
                 f'f() {{ [[ x =~ (}}) ]]; psql -l; }}; cd {shop}; f',
                 f'f() {{ x=( }} ) psql -l; }}; cd {shop}; f')
        for command in lines:
            with self.subTest(command=command):
                decision = self.decide(command, self.plain)
                self.assertEqual((decision['decision'], decision['operation'], decision['reason']),
                                 ('deny', 'psql', bash.unknown_directory_reason('psql')))
        # A body without a denied program still runs.
        self.assertEqual(self.decide(f'if true; then f(){{ ls; }}; fi; cd {shop}; f', self.plain)['decision'], 'allow')
        # A session inside a project denies them as before, naming the session's project.
        for command in lines:
            with self.subTest(command=command, session='project'):
                self.assertEqual(self.decide(command)['reason'], self.psql_blocked(self.shop / 'addons'))

    def test_a_function_keyword_with_any_compound_body_is_a_definition(self):
        # v0.35.0 L12: `function NAME` is a definition whatever compound command follows it (and whatever the name), so
        # the rest of the line counts as running in a directory the command does not tell (L11).
        shop = self.shop
        lines = (f'function f if true; then psql -l; fi; cd {shop}; f',
                 f'function f while true; do psql -l; break; done; cd {shop}; f',
                 f'function f until psql -l; do :; done; cd {shop}; f',
                 f'function f for i in 1; do psql -l; done; cd {shop}; f',
                 f'function f case x in x) psql -l;; esac; cd {shop}; f',
                 f'function f [[ -n x ]]; cd {shop}; psql -l',
                 f'function a-b {{ psql -l; }}; cd {shop}; a-b',
                 f'function é if true; then psql -l; fi; cd {shop}; é',
                 f'if true; then function f while :; do psql -l; done; fi; cd {shop}; f')
        for command in lines:
            with self.subTest(command=command):
                decision = self.decide(command, self.plain)
                self.assertEqual((decision['decision'], decision['operation'], decision['reason']),
                                 ('deny', 'psql', bash.unknown_directory_reason('psql')))
            with self.subTest(command=command, session='project'):
                self.assertEqual(self.decide(command)['reason'], self.psql_blocked(self.shop / 'addons'))
        # A body without a denied program still runs.
        self.assertEqual(self.decide(f'function f if true; then ls; fi; cd {shop}; f', self.plain)['decision'],
                         'allow')

    def test_an_assignment_prefix_never_hides_the_command_word(self):
        # v0.35.0 L12: the command word after assignments is found whatever their values hold: substitutions, quotes,
        # arrays, `+=`, subscripts, several of them.
        prefixes = ('x=$( : )', 'x=`:`', 'x=$(true)', 'x=$(:)$(:)', 'x=$(:)y', "x='a b'$(:)", 'x="$(:)"',
                    'a=(1 2)', 'a+=x', 'a+=$(:)', 'a[0]=x', 'a[$(:)]=x', 'a=1 b=$(:) c=`:`', 'env x=$(:)')
        for prefix in prefixes:
            for program, command in (('psql', f'{prefix} psql -l'), ('dropdb', f'{prefix} dropdb x')):
                with self.subTest(command=command, session='project'):
                    decision = self.decide(command)
                    self.assertEqual((decision['decision'], decision['operation'], decision['reason']),
                                     ('deny', program, self.psql_blocked(self.shop / 'addons').replace('psql', program)))
            command = f'cd {self.shop}; {prefix} psql -l'
            with self.subTest(command=command):
                decision = self.decide(command, self.plain)
                self.assertEqual((decision['decision'], decision['operation'], decision['reason']),
                                 ('deny', 'psql', self.psql_blocked(self.shop)))
        # An ask command after such a prefix still asks.
        ask = self.decide(f'x=$(:) oasis --project {self.shop} stop --postgres', self.plain)
        self.assertEqual((ask['decision'], ask['operation']), ('ask', 'stop --postgres'))
        # OASIS_PROJECT_ROOT appended to names a target the text does not tell.
        for prefix, project in ((f'OASIS_PROJECT_ROOT+={self.shop}', None), (f'OASIS_PROJECT_ROOT={self.shop}',
                                                                            str(self.shop))):
            with self.subTest(prefix=prefix):
                ask = self.decide(f'{prefix} {ROOT}/tools/stop --postgres', self.plain)
                self.assertEqual((ask['decision'], ask['asks'][0]['project']), ('ask', project))
        # The substitution's own commands are still classified.
        self.assertEqual(self.decide('x=$(psql -l) ls')['reason'], self.psql_blocked(self.shop / 'addons'))
        self.assertEqual(self.decide(f'cd {self.shop}; x=$(psql -l) ls', self.plain)['reason'],
                         bash.unknown_directory_reason('psql'))
        # Assignments before a program that is not denied still run.
        for command in ('x=1 ls', 'x=$(date) ls', 'a=(1 2) ls', 'a+=x ls', 'x=$(:)'):
            for cwd in (self.shop / 'addons', self.plain):
                with self.subTest(command=command, cwd=cwd):
                    self.assertEqual(self.decide(command, cwd)['decision'], 'allow')

    def test_the_unknown_directory_reason_reads_as_written(self):
        self.assertEqual(bash.unknown_directory_reason('psql'), (
            'Direct psql is blocked here: it runs in a directory the guard cannot tell from the command (after '
            '`cd "$DIR"`, `popd`, `builtin cd`, `eval`, `source`, a cd that CDPATH may redirect, or in a substitution '
            'on a line that changes directory), which may be an Odoo project, where it bypasses the database prefix '
            'guards. Use the oasis tools or `oasis --project <root> <command>` (test-module, update-module, '
            'install-module, odoo-shell, create-database, drop-database), or name the directory literally. If the '
            'user explicitly needs raw access, ask them to run it.'))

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
