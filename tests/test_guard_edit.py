"""`oasis guard check --edit <path>` (v0.35.0 S1): the decision on an agent's file edit or write, through the entry point.

The rules are the ones the Gentle Shell layer's edit and write gate applied (pi/lib/destructive.ts agentFileGate,
settingFiles, checkoutFiles, machineFiles) and the ones the core already applies to a bash write (tools/guard.py
setting_files): a path that reaches a setting file asks (`[tooling].agent_destructive = "deny"` denies it, `allow`
never covers it); any other path is allowed. Synthetic projects under tests/fixturesroot; git stops below the scratch
directory and HOME and XDG_CONFIG_HOME are scratch, so nothing reads this repository, the user's configuration or a
database.

The differential compares the core with that TypeScript gate on a corpus of edit paths and session directories. Its
answers are frozen in tests/fixtures/guard/typescript-edit-decisions.json (paths as {base} and {fixtures}), recorded
by `python3 -B tests/test_guard_edit.py --record` (tests/fixtures/guard/edit-oracle.ts) while the TypeScript gate
still judged edits itself: v0.35.0 T4 makes the layer ask the core, and the fixture keeps what it decided before.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
FIXTURE = Path(__file__).resolve().parent / 'fixtures/guard/typescript-edit-decisions.json'
ORACLE = Path(__file__).resolve().parent / 'fixtures/guard/edit-oracle.ts'
KEYS = ['asks', 'decision', 'note', 'operation', 'program', 'programs', 'reason']
EDIT_USAGE = 'guard check [--cwd <absolute directory>] [--scratch-dir <absolute directory>] --edit <absolute path>'
NOTE = ' (it holds [tooling].agent_destructive)'
MACHINE_NOTE = ' (the machine file: setup copies its Odoo source paths into a converted workspace file)'
CHECKOUT_NOTE = ' (it sets checkout_slug, the database namespace, and the environment)'
ALLOW = {'decision': 'allow', 'reason': 'no Tier B or Tier C operation of the oasis policy', 'operation': None,
         'program': None, 'programs': [], 'asks': [], 'note': None}
_spec = importlib.util.spec_from_file_location('oasis_guard_edit', ROOT / 'tools/guard.py')
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def scrubbed_env(base: Path) -> dict:
    return {**{key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))},
            'HOME': str(base / 'home'), 'XDG_CONFIG_HOME': str(base / 'config'),
            'GIT_CEILING_DIRECTORIES': str(base.parent), 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
            'PYTHONDONTWRITEBYTECODE': '1'}


def build_layout(base: Path, env: dict) -> None:
    """The synthetic machine both sides judge: projects that ask (shop, a git checkout), allow (open) and deny
    (closed); a workspace (ws) whose git checkout ws/main has a linked worktree outside it (wt); a directory outside
    any project (plain) with links into shop and to the machine file; the machine file in {base}/config."""
    workspace = (ROOT / 'tests/fixture-workspace.toml').read_text(encoding='utf-8')

    def git(*args):
        subprocess.run(['git', *args], check=True, env=env, capture_output=True, timeout=60)

    def project(path: Path, setting: str | None):
        (path / 'addons/x').mkdir(parents=True)
        (path / 'addons/x/models.py').write_text('', encoding='utf-8')
        text = workspace if setting is None else workspace.replace(
            'workspace_version = 3\n', f"workspace_version = 3\n\n[tooling]\nagent_destructive = '{setting}'\n")
        (path / 'oasis-workspace.toml').write_text(text, encoding='utf-8')
    for name in ('home', 'plain', 'config/oasis'):
        (base / name).mkdir(parents=True)
    (base / 'config/oasis/config.toml').write_text('', encoding='utf-8')
    project(base / 'shop', 'ask')
    (base / 'shop/oasis-checkout.toml').write_text('', encoding='utf-8')
    git('init', '-q', str(base / 'shop'))
    project(base / 'open', 'allow')
    project(base / 'closed', 'deny')
    project(base / 'ws', None)
    (base / 'ws/main').mkdir()
    git('init', '-q', str(base / 'ws/main'))
    git('-C', str(base / 'ws/main'), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q',
        '--allow-empty', '-m', 'x')
    git('-C', str(base / 'ws/main'), 'worktree', 'add', '-q', '-b', 'feat', str(base / 'wt'))
    (base / 'plain/notes.txt').write_text('', encoding='utf-8')
    (base / 'plain/oasis-checkout.toml').write_text('', encoding='utf-8')
    (base / 'plain/link.toml').symlink_to(base / 'shop/oasis-workspace.toml')
    (base / 'plain/shoplink').symlink_to(base / 'shop')
    (base / 'plain/machine.toml').symlink_to(base / 'config/oasis/config.toml')


# The differential corpus: session directories and edit paths ({base}: the scratch directory; its parent is
# tests/fixturesroot).
SESSIONS = ('shop', 'shop/addons', 'open/addons', 'closed', 'closed/addons', 'plain', 'ws/main', 'wt', 'home')
PATHS = (
    '{base}/shop/oasis-workspace.toml', '{base}/shop/addons/../oasis-workspace.toml', '{base}/shop//oasis-workspace.toml',
    '{base}/shop/oasis-workspace.toml/', '{base}/shop/./addons/../oasis-workspace.toml',
    '{base}/shop/addons/oasis-workspace.toml', '{base}/oasis-workspace.toml', '{base}/../oasis-workspace.toml',
    '/oasis-workspace.toml', '{base}/open/oasis-workspace.toml', '{base}/closed/oasis-workspace.toml',
    '{base}/ws/oasis-workspace.toml', '{base}/ws/main/oasis-workspace.toml', '{base}/wt/oasis-workspace.toml',
    '{base}/plain/oasis-workspace.toml',
    '{base}/shop/oasis-checkout.toml', '{base}/shop/addons/oasis-checkout.toml', '{base}/open/oasis-checkout.toml',
    '{base}/open/addons/oasis-checkout.toml', '{base}/closed/oasis-checkout.toml',
    '{base}/closed/addons/oasis-checkout.toml', '{base}/plain/oasis-checkout.toml', '{base}/ws/main/oasis-checkout.toml',
    '{base}/ws/oasis-checkout.toml', '{base}/wt/oasis-checkout.toml', '{base}/home/oasis-checkout.toml',
    '{base}/config/oasis/config.toml', '{base}/config/oasis/../oasis/config.toml', '{base}/home/.config/oasis/config.toml',
    '{base}/home/.config/oasis/other.toml', '{base}/config/oasis/workspace.toml', '{base}/config/config.toml',
    '{base}/plain/link.toml', '{base}/plain/machine.toml', '{base}/plain/shoplink/oasis-workspace.toml',
    '{base}/plain/shoplink/oasis-checkout.toml', '{base}/plain/shoplink/addons/x/models.py',
    '{base}/plain/shoplink/addons/oasis-checkout.toml',
    '{base}/shop/addons/x/models.py', '{base}/plain/notes.txt', '{base}/shop', '{base}/plain/missing/dir/file.py', '/',
)


def localized(text: str, base: Path) -> str:
    return text.replace('{base}', str(base)).replace('{fixtures}', str(base.parent))


def templated(text: str, base: Path) -> str:
    return text.replace(str(base), '{base}').replace(str(base.parent), '{fixtures}')


def gate_answer(result: dict) -> dict:
    """What the oracle reports of the TypeScript gate, from a core decision."""
    if result['decision'] == 'ask':
        return {'decision': 'ask', 'prompts': [f"Type {ask['answer']} to allow {ask['label']}{ask['why']}"
                                               for ask in result['asks']]}
    if result['decision'] == 'deny':
        return {'decision': 'deny', 'reason': result['reason'], 'note': result['note']}
    return {'decision': 'allow', 'note': result['note']}


class Layout(unittest.TestCase):
    def setUp(self):
        fixture_root = Path(__file__).resolve().parent / 'fixturesroot'
        fixture_root.mkdir(exist_ok=True)
        self.addCleanup(fixture_root.rmdir)
        self.scratch = tempfile.TemporaryDirectory(dir=fixture_root)
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name).resolve()
        self.env = scrubbed_env(self.base)
        build_layout(self.base, self.env)

    def run_guard(self, *args):
        return subprocess.run([sys.executable, '-B', str(CLI), 'guard', *args], capture_output=True, text=True,
                              env=self.env, cwd=self.base / 'plain', timeout=60)

    def edit(self, path, cwd='shop', *options) -> dict:
        result = self.run_guard('check', '--cwd', str(self.base / cwd), *options, '--edit', str(path))
        self.assertEqual((result.returncode, result.stderr), (0, ''), path)
        self.assertTrue(result.stdout.endswith('}\n') and result.stdout.count('\n') == 1, result.stdout)
        decision = json.loads(result.stdout)
        self.assertEqual(sorted(decision), KEYS)
        return decision

    def asked(self, file, why) -> dict:
        return {'decision': 'ask', 'reason': f'editing {file} is Tier B in the oasis policy: a person confirms it first',
                'operation': 'edit a setting file', 'program': None, 'programs': [], 'note': None,
                'asks': [{'command': 'edit', 'file': str(file), 'operation': 'edit a setting file',
                          'label': f'editing {file}', 'answer': 'yes', 'why': why, 'nothing': 'nothing changed',
                          'user': 'make the change'}]}


class GuardEditTests(Layout):
    def test_a_file_that_is_no_setting_file_is_allowed(self):
        for path, cwd in (('shop/addons/x/models.py', 'shop'), ('plain/notes.txt', 'plain'),
                          ('open/oasis-workspace.toml', 'shop'), ('shop/addons/oasis-workspace.toml', 'shop'),
                          ('home/.config/oasis/other.toml', 'plain'), ('plain/missing/dir/file.py', 'plain')):
            with self.subTest(path=path):
                self.assertEqual(self.edit(self.base / path, cwd), ALLOW)

    def test_a_workspace_file_in_the_session_directory_or_above_asks_as_a_bash_write_does(self):
        shop = self.base / 'shop/oasis-workspace.toml'
        for cwd, path in (('shop', shop), ('shop/addons', shop), ('shop/addons', f'{self.base}/shop/addons/../oasis-workspace.toml'),
                          ('shop', f'{self.base}/shop//oasis-workspace.toml')):
            with self.subTest(cwd=cwd, path=path):
                self.assertEqual(self.edit(path, cwd), self.asked(shop, NOTE))
        above = self.base / 'oasis-workspace.toml'
        self.assertEqual(self.edit(above, 'plain'), self.asked(above, NOTE))
        # The asks entry is the one the bash write gate gives for the same file.
        bash = self.run_guard('check', '--cwd', str(self.base / 'shop/addons'), f'echo x > {shop}')
        self.assertEqual(json.loads(bash.stdout)['asks'], self.edit(shop, 'shop/addons')['asks'])

    def test_the_workspace_file_a_linked_worktree_reads_asks(self):
        file = self.base / 'ws/oasis-workspace.toml'
        self.assertEqual(self.edit(file, 'wt'), self.asked(file, NOTE))
        # From a session that is neither below it nor a worktree of its checkout, it is no setting file.
        self.assertEqual(self.edit(file, 'plain'), ALLOW)

    def test_the_machine_file_asks_from_any_session(self):
        for path in (self.base / 'config/oasis/config.toml', self.base / 'home/.config/oasis/config.toml'):
            for cwd in ('plain', 'shop', 'home'):
                with self.subTest(path=path, cwd=cwd):
                    self.assertEqual(self.edit(path, cwd), self.asked(path, MACHINE_NOTE))

    def test_a_link_that_reaches_a_setting_file_asks_for_the_file_it_names(self):
        shop = self.base / 'shop/oasis-workspace.toml'
        self.assertEqual(self.edit(self.base / 'plain/link.toml', 'shop'), self.asked(shop, NOTE))
        self.assertEqual(self.edit(self.base / 'plain/shoplink/oasis-workspace.toml', 'shop/addons'),
                         self.asked(shop, NOTE))
        machine = self.base / 'config/oasis/config.toml'
        self.assertEqual(self.edit(self.base / 'plain/machine.toml', 'plain'), self.asked(machine, MACHINE_NOTE))
        # A link to a file that is no setting file is allowed.
        self.assertEqual(self.edit(self.base / 'plain/shoplink/addons/x/models.py', 'shop'), ALLOW)

    def test_a_checkout_file_asks_at_a_checkout_root_only(self):
        for path, cwd in (('shop/oasis-checkout.toml', 'shop'), ('shop/oasis-checkout.toml', 'plain'),
                          ('ws/main/oasis-checkout.toml', 'wt'), ('wt/oasis-checkout.toml', 'wt')):
            with self.subTest(path=path, cwd=cwd):
                self.assertEqual(self.edit(self.base / path, cwd), self.asked(self.base / path, CHECKOUT_NOTE))
        # Below a checkout's root or outside any project it is never read.
        for path in ('shop/addons/oasis-checkout.toml', 'plain/oasis-checkout.toml', 'home/oasis-checkout.toml'):
            with self.subTest(path=path):
                self.assertEqual(self.edit(self.base / path, 'shop'), ALLOW)
        # Through a linked directory, its real directory is a checkout root; the file is named as written.
        linked = self.base / 'plain/shoplink/oasis-checkout.toml'
        self.assertEqual(self.edit(linked, 'plain'), self.asked(linked, CHECKOUT_NOTE))
        self.assertEqual(self.edit(self.base / 'plain/shoplink/addons/oasis-checkout.toml', 'plain'), ALLOW)

    def test_agent_destructive_deny_denies_and_allow_still_asks(self):
        closed = self.base / 'closed/oasis-workspace.toml'
        denied = self.edit(closed, 'closed/addons')
        self.assertEqual(denied, {**self.asked(closed, NOTE), 'decision': 'deny', 'note': 'agent_destructive = deny',
                                  'reason': f'editing {closed} is denied to agents by [tooling].agent_destructive = '
                                            '"deny" in this project\'s configuration; nothing changed. Ask the user to '
                                            'make the change.'})
        # The session project decides: the machine file from a deny session is denied too.
        self.assertEqual(self.edit(self.base / 'config/oasis/config.toml', 'closed')['decision'], 'deny')
        # allow never covers an edit: the agent may not change its own permission without the user.
        opened = self.base / 'open/oasis-workspace.toml'
        self.assertEqual(self.edit(opened, 'open/addons'), self.asked(opened, NOTE))
        # A file that is no setting file stays allowed in a deny project.
        self.assertEqual(self.edit(self.base / 'closed/addons/x/models.py', 'closed'), ALLOW)

    def test_the_scratch_directory_changes_no_edit(self):
        file = self.base / 'shop/oasis-workspace.toml'
        self.assertEqual(self.edit(file, 'shop', '--scratch-dir', str(self.base)), self.asked(file, NOTE))

    def test_usage_errors_exit_2_and_print_nothing_on_stdout(self):
        usage = f'Usage: {CLI.resolve()} {EDIT_USAGE}\n'
        cwd = str(self.base / 'shop')
        for args in (('check', '--cwd', cwd, '--edit', 'oasis-workspace.toml'), ('check', '--cwd', cwd, '--edit'),
                     ('check', '--edit', '~/x'), ('check', '--edit', '@/x'), ('check', '--edit', '-'),
                     ('check', '--edit', ''), ('check', '--cwd', cwd, '--edit', '/x', 'ls'),
                     ('check', '--cwd', cwd, 'ls', '--edit', '/x'), ('check', '--edit', '/x', '--edit', '/y'),
                     ('check', '--edit', '/x', '-'), ('check', '--cwd', 'relative', '--edit', '/x'),
                     ('check', '--edit=/x')):
            with self.subTest(args=args):
                result = self.run_guard(*args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', usage))

    def test_help_names_the_edit_form(self):
        result = self.run_guard('check', '--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        lines = result.stdout.splitlines()
        self.assertEqual(lines[1], f'   or: {CLI.resolve()} {EDIT_USAGE}')
        self.assertIn('--edit <path>', result.stdout)

    def test_the_default_directory_is_the_current_one(self):
        result = subprocess.run([sys.executable, '-B', str(CLI), 'guard', 'check', '--edit',
                                 str(self.base / 'shop/oasis-workspace.toml')], capture_output=True, text=True,
                                env=self.env, cwd=self.base / 'shop/addons', timeout=60)
        self.assertEqual((result.returncode, json.loads(result.stdout)['decision']), (0, 'ask'))

    def test_a_path_that_is_not_utf8_is_denied(self):
        result = subprocess.run([sys.executable, '-B', str(CLI), 'guard', 'check', '--cwd', str(self.base / 'shop'),
                                 '--edit', os.fsencode(str(self.base / 'shop')) + b'/oasis-\xff.toml'],
                                capture_output=True, env=self.env, cwd=self.base / 'plain', timeout=60)
        self.assertEqual((result.returncode, result.stderr), (0, b''))
        self.assertEqual(json.loads(result.stdout), {
            **ALLOW, 'decision': 'deny', 'reason': 'oasis guard check could not read the path: it is not UTF-8 text'})

    def test_an_internal_error_is_a_deny_naming_the_guard(self):
        out = io.StringIO()
        with mock.patch.object(guard, 'check_edit', side_effect=ValueError('broken\nfact')), \
                contextlib.redirect_stdout(out):
            status = guard.main(['check', '--cwd', str(self.base / 'shop'), '--edit', str(self.base / 'x')])
        self.assertEqual(status, 0)
        self.assertEqual(len(out.getvalue().splitlines()), 1, out.getvalue())
        self.assertEqual(json.loads(out.getvalue()), {
            **ALLOW, 'decision': 'deny', 'reason': 'oasis guard check could not classify the edit: broken fact (ValueError)'})

    def test_a_command_check_is_unchanged(self):
        # The shell form keeps its usage line and its decisions.
        result = self.run_guard('check', '--cwd', str(self.base / 'shop'), '--bogus', 'ls')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', f'Usage: {CLI.resolve()} {guard.USAGE}\n'))
        decision = json.loads(self.run_guard('check', '--cwd', str(self.base / 'shop'), 'git status').stdout)
        self.assertEqual(decision, ALLOW)


class GuardEditDifferentialTests(Layout):
    """The core against the TypeScript edit gate it replaces (frozen in FIXTURE)."""
    maxDiff = 4000

    def test_the_decision_is_the_typescript_gates(self):
        frozen = json.loads(FIXTURE.read_text(encoding='utf-8'))
        self.assertEqual((frozen['sessions'], frozen['paths']), (list(SESSIONS), list(PATHS)))
        ours = []
        with mock.patch.dict(os.environ, self.env, clear=True):
            effects = guard.real_effects(None)
            for session in SESSIONS:
                cwd = str(self.base / session)
                ours.append([gate_answer(guard.check_edit(localized(path, self.base), cwd, effects)) for path in PATHS])
        theirs = [[json.loads(localized(json.dumps(answer), self.base)) for answer in row] for row in frozen['answers']]
        differences = [(session, path, mine, other) for session, row_ours, row_theirs in zip(SESSIONS, ours, theirs)
                       for path, mine, other in zip(PATHS, row_ours, row_theirs) if mine != other]
        shown = '\n'.join(f'{session} {path}\n  python:     {mine}\n  typescript: {other}'
                          for session, path, mine, other in differences[:10])
        self.assertEqual(len(differences), 0, f'{len(differences)} of {len(SESSIONS) * len(PATHS)} differ:\n{shown}')
        decisions = {answer['decision'] for row in ours for answer in row}
        self.assertEqual(decisions, {'allow', 'ask', 'deny'})
        print(f'\nedit differential: {len(SESSIONS)} sessions x {len(PATHS)} paths, identical', file=sys.stderr)

    def test_oasis_guard_check_edit_prints_the_decision_the_typescript_gate_reached(self):
        frozen = json.loads(FIXTURE.read_text(encoding='utf-8'))
        session = SESSIONS.index('shop/addons')
        for index in range(0, len(PATHS), 4):
            path = localized(PATHS[index], self.base)
            with self.subTest(path=path):
                expected = json.loads(localized(json.dumps(frozen['answers'][session][index]), self.base))
                self.assertEqual(gate_answer(self.edit(path, 'shop/addons')), expected)


def record() -> None:
    """Freezes the TypeScript gate's answers on the corpus into FIXTURE (needs node and the TypeScript gate)."""
    fixture_root = Path(__file__).resolve().parent / 'fixturesroot'
    fixture_root.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=fixture_root) as scratch:
            base = Path(scratch).resolve()
            env = scrubbed_env(base)
            build_layout(base, env)
            requests = ''.join(json.dumps({'cwd': str(base / session), 'path': localized(path, base)}) + '\n'
                               for session in SESSIONS for path in PATHS)
            result = subprocess.run([shutil.which('node') or 'node', str(ORACLE)], input=requests, capture_output=True,
                                    text=True, env=env, cwd=ROOT, timeout=600, check=True)
            answers = [json.loads(templated(line, base)) for line in result.stdout.splitlines()]
            assert len(answers) == len(SESSIONS) * len(PATHS), (len(answers), result.stderr)
            assert not any('error' in answer for answer in answers), answers
            rows = [answers[k * len(PATHS):(k + 1) * len(PATHS)] for k in range(len(SESSIONS))]
            FIXTURE.write_text(json.dumps({'recorded': 'pi/lib/destructive.ts agentFileGate before v0.35.0 T4',
                                           'sessions': list(SESSIONS), 'paths': list(PATHS), 'answers': rows},
                                          indent=1) + '\n', encoding='utf-8')
    finally:
        fixture_root.rmdir()


if __name__ == '__main__':
    if sys.argv[1:] == ['--record']:
        record()
    else:
        unittest.main()
