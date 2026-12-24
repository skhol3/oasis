"""The Python guard against the TypeScript one (v0.34.0 S2): tools/guard_bash.py and tools/guard.py are a port of
pi/lib/bash-guard.ts classifyBash and pi/lib/destructive.ts agentGate, and both must decide every command alike.

The corpus is every command the Gentle Shell guard tests classify (pi/tests/bash-guard, destructive, policy and
scratch-wiring, recorded while they run by pi/tests/guard-corpus.ts), plus variants of each (quoting, redirections,
heredocs, `cd` chains, environment prefixes, wrappers, pipes, substitutions, comments). pi/tests/guard-oracle.ts
answers for the TypeScript side. Compared: the classification without and with a session context, the decision with
fake effects in several sessions (an Odoo project, its setting allow or deny, outside any project, scratch projects),
and the decision with the real effects (git, tools/config.py, the file system) on synthetic projects, through
`oasis guard check` too. This test stays until the TypeScript classifier is removed. It needs node with
module.registerHooks (22.15+, 23.5+); without it, it is skipped with that reason.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import functools
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / 'pi/tests/guard-oracle.ts'
RECORDER = ROOT / 'pi/tests/guard-corpus.ts'
GUARD_TESTS = [ROOT / 'pi/tests' / name for name in
               ('bash-guard.test.ts', 'destructive.test.ts', 'policy.test.ts', 'scratch-wiring.test.ts')]
_spec = importlib.util.spec_from_file_location('oasis_guard', ROOT / 'tools/guard.py')
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)
bash = guard.bash
NODE = shutil.which('node')


def node_unavailable() -> str | None:
    """Why the oracle cannot run, or None."""
    if not NODE:
        return 'node is not installed'
    probe = subprocess.run([NODE, '-e', 'process.exit(require("node:module").registerHooks ? 0 : 1)'],
                           capture_output=True, timeout=60)
    return None if probe.returncode == 0 else 'node lacks module.registerHooks (Node 22.15+ or 23.5+)'


@functools.cache
def recorded_corpus() -> tuple[str, ...]:
    """Every command the guard tests classify, in the order they first do (recorded once per process)."""
    with tempfile.TemporaryDirectory() as scratch:
        corpus = Path(scratch) / 'corpus.jsonl'
        result = subprocess.run([NODE, '--test-isolation=none', '--import', str(RECORDER), '--test',
                                 *map(str, GUARD_TESTS)], cwd=ROOT, capture_output=True, text=True, timeout=600,
                                env={**os.environ, 'GUARD_CORPUS': str(corpus)})
        if result.returncode != 0:
            raise AssertionError(f'the guard tests failed while recording:\n{result.stdout[-4000:]}{result.stderr}')
        return tuple(dict.fromkeys(json.loads(line) for line in corpus.read_text(encoding='utf-8').splitlines()))


PLAIN_WORD = re.compile(r'[A-Za-z0-9_./=-]+')


def quoted_words(command: str, quote: str) -> str:
    return ' '.join(f'{quote}{word}{quote}' if PLAIN_WORD.fullmatch(word) else word for word in command.split(' '))


def variants(command: str):
    """The command as an agent might also write it, around, before or inside other shell syntax."""
    yield from (
        f'FOO=1 {command}', f'sudo -u postgres {command}', f'env -C /work/other {command}', f'timeout 5 {command}',
        f'OASIS_PROJECT_ROOT=/work/other {command}', f'nohup {command} &', f'watch -n 1 {command}',
        f'xargs -n 1 {command}', f'find . -name x -exec {command} \\;',
        f'cd /work/other && {command}', f'cd /tmp/scratch/p && {command}', f'cd "$DIR"; {command}',
        f'cd addons && {command}', f'pushd /work/shop >/dev/null && {command} && popd', f'builtin cd /x && {command}',
        f'{command} 2>&1 | tail -5', f'{command} > out.log', f'{command} >oasis-workspace.toml',
        f'{command} | tee oasis-checkout.toml', f'{command} || true', f'true; {command} &', f'( {command} )',
        f'{{ {command}; }}', f'if true; then {command}; fi', f'for x in a b; do {command} "$x"; done',
        f'echo "$({command})"', f'echo $({command}) | sh', f'bash -c {shlex.quote(command)}',
        f'eval {shlex.quote(command)}', f'sh -ec "{command}"',
        f"bash <<'EOF'\n{command}\nEOF", f'cat <<EOF\n{command}\nEOF', f"cat > notes.txt <<'EOF'\n{command}\nEOF",
        f'cat <<EOF | sh\n{command}\nEOF', f'# {command}', f'{command} # trailing',
        f'{command} "$X"', f'{command} $ARGS', f'{command} {{a,b}}', f'{command} --help',
        command.replace(' ', '\t'), command.replace(' ', ' \\\n', 1),
        quoted_words(command, '"'), quoted_words(command, "'"),
    )
    if '`' not in command:
        yield f'echo `{command}`'


# Text where JavaScript and Python differ unless the port says how JavaScript reads it: its whitespace (no-break and
# ideographic spaces, the BOM, not \x1c), line terminators (\r, U+2028), characters outside the BMP, non-ASCII digits,
# and substitutions, quotes or heredocs left open.
EDGES = (
    'psql\u00a0-l', 'echo x\u2028psql -l', 'a\u3000;psql', 'a\ufeff;psql', 'x\x1c;psql', '\U0001F600 x; psql',
    'psql\r', 'cd /x\r && oasis stop --postgres', 'cd /x && oasis stop --postgres\r\n',
    'oasis --project /p drop-database caf\u00e9', 'oasis --project /p drop-database \u0661\u0662',
    'oasis stop --\u00a0postgres', 'cat <<EOF\n$(psql)\nEOF ', 'echo `psql', 'echo $(psql', 'echo $(', 'x $(a $(b) psql',
    "echo 'psql", 'echo "psql', "echo $'a\\'b' psql", 'cat <<-\tEOF\n\tpsql\n\tEOF', 'sh <<\u00a0EOF\npsql\nEOF',
    'oasis --project=~/p drop-database x', 'oasis -- --project /p drop-database x', 'cd; oasis stop --postgres',
    'oasis --project //p//q/ stop --postgres', 'cd ./../.. && oasis stop --postgres', 'cd /a/b/../../.. && oasis stop --postgres',
)
# Words that name a property every JavaScript object has: pi/lib/bash-guard.ts looks its wrappers up in a plain
# object (`WRAPPERS[name]`), so it takes them for wrappers (and throws when an option follows); bash runs a command of
# that name, and so does the Python guard. The one known difference, kept until the TypeScript classifier goes.
PROTOTYPE_NAMES = ('constructor', '__proto__', 'hasOwnProperty', 'toString', 'valueOf', 'isPrototypeOf')


def corpus_with_variants(base) -> list[str]:
    return list(dict.fromkeys([*base, *EDGES, *(variant for command in base for variant in variants(command))]))


class Oracle:
    """The TypeScript answers to requests, from one oracle process that runs while the Python side computes."""

    def __init__(self, requests: list[dict], env=None, sessions: dict | None = None):
        self.count = len(requests)
        self.process = subprocess.Popen([NODE, str(ORACLE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, cwd=ROOT, env=env)
        self.output = {}
        # Sessions are sent once and named by the requests (guard-oracle.ts `define`).
        payload = ''.join(json.dumps({'define': name, 'value': value}) + '\n' for name, value in (sessions or {}).items())
        payload += ''.join(json.dumps(request) + '\n' for request in requests)
        self.thread = threading.Thread(target=self._talk, args=(payload,), daemon=True)
        self.thread.start()

    def _talk(self, payload):
        self.output['stdout'], self.output['stderr'] = self.process.communicate(payload, timeout=1800)

    def answers(self) -> list[dict]:
        self.thread.join()
        if self.process.returncode != 0:
            raise AssertionError(f'guard-oracle.ts failed: {self.output["stderr"][-4000:]}')
        answers = [json.loads(line) for line in self.output['stdout'].splitlines()]
        assert len(answers) == self.count, (len(answers), self.count)
        return answers


def oracle(requests: list[dict], env=None) -> list[dict]:
    return Oracle(requests, env).answers()


# ---------------------------------------------------------------------------------------------------------------
# The fake sessions, built alike on both sides (pi/tests/guard-oracle.ts fakeContext and fakeEffects).

SETTING_NAMES = ('oasis-workspace.toml', 'oasis-checkout.toml')
CONTEXTS = (
    {'cwd': '/work/shop/addons', 'home': '/home/u', 'files': [], 'settings': True},
    # A session inside an oasis tree, whose tools/menu and tools/stop are oasis's.
    {'cwd': '/work/oasis', 'home': '/home/u',
     'files': ['/work/oasis/oasis', '/work/oasis/tools/actions.py', '/work/shop/oasis', '/work/shop/tools/actions.py'],
     'settings': True},
)


def fake_context(spec: dict) -> bash.GuardContext:
    files = set(spec['files'])

    def setting_file(path, word):
        name = word if path is None else path
        return name if name[name.rfind('/') + 1:] in SETTING_NAMES or name.endswith('oasis/config.toml') else None
    return bash.GuardContext(cwd=spec['cwd'], home=spec['home'], exists=lambda path: path in files,
                             setting_file=setting_file if spec['settings'] else None)


def fake_spec(**changes) -> dict:
    spec = {'home': '/home/u', 'files': [], 'dirs': ['/work/shop', '/work/shop/addons', '/work/other', '/tmp/scratch/p',
                                                      '/tmp/scratch/q', '/tmp/scratch/p/addons'],
            'projects': ['/work/shop', '/work/other', '/tmp/scratch/p', '/tmp/scratch/q'],
            'settings': {}, 'links': {}, 'workspace': '/work/oasis-workspace.toml', 'environment': {}}
    spec.update(changes)
    return spec


# (name, session directory, fake effects). The first three decide the whole corpus; the others, which only change
# the facts the decision reads, the recorded commands and EDGES (the parsing is the same in every session).
SESSIONS = (
    ('in a project, ask', '/work/shop/addons', fake_spec()),
    ('in a project, allow; the other denies', '/work/shop/addons',
     fake_spec(settings={'/work/shop': 'allow', '/work/other': 'deny'})),
    ('scratch projects, a linked one', '/tmp/scratch/p',
     fake_spec(scratch='1', tmpdir='/tmp', links={'/tmp/scratch/q': '/work/shop'}, environment={},
               settings={'/tmp/scratch/p': 'ask'})),
    ('in a project, deny', '/work/shop', fake_spec(settings={'/work/shop': 'deny'})),
    ('outside any project, unreadable setting', '/srv/plain', fake_spec(settings={'/work/other': None})),
    ('scratch with CDPATH, outside', '/srv/plain', fake_spec(scratch='1', tmpdir='/tmp', environment={'CDPATH': '/x'})),
)


def fake_effects(spec: dict) -> 'guard.Effects':
    files, dirs = set(spec['files']), set(spec['dirs'])

    def exists(path):
        return path in files or path in dirs or (path.endswith('/.') and path[:-2] in dirs)

    def under(path, base):
        return path == base or path.startswith(base + '/')

    def project_root(directory):
        found = None
        for project in spec['projects']:
            if under(directory, project) and (found is None or len(project) > len(found)):
                found = project
        return found

    def realpath(path):
        if not exists(path):
            raise OSError(f'ENOENT: {path}')
        best = ''
        for source in spec['links']:
            if under(path, source) and len(source) > len(best):
                best = source
        return spec['links'][best] + path[len(best):] if best else path
    return guard.Effects(home=spec['home'], exists=exists, project_root=project_root,
                         agent_destructive=lambda root: spec['settings'].get(root, 'ask'),
                         realpath=realpath, workspace_file=lambda cwd: spec['workspace'],
                         environment=spec['environment'], scratch_allow=spec.get('scratch'), tmpdir=spec.get('tmpdir'))


# The core names no harness (tests/test_bundle.py): where the TypeScript block reasons name the Gentle Shell panel and
# its tools, the core's say `the oasis panel` and `the oasis tools`. The one difference in a message; the adapter keeps
# its wording (a decision gives the program and the operation).
HARNESS_WORDS = ((' or to open the oasis panel in Gentle Shell.', ' or to open the oasis panel.'),
                 ('Use the oasis tools (oasis_test_module, oasis_module_state) or ', 'Use the oasis tools or '))


def core_words(answer: dict) -> dict:
    """A TypeScript answer with its block reason in the core's words (HARNESS_WORDS)."""
    if 'reason' not in answer:
        return answer
    reason = answer['reason']
    for adapter, core in HARNESS_WORDS:
        reason = reason.replace(adapter, core)
    return {**answer, 'reason': reason}


def gate_answer(result: dict) -> dict:
    """What the oracle reports of a TypeScript gate, from a Python decision."""
    if result['decision'] == 'ask':
        return {'decision': 'ask', 'prompts': [f"Type {ask['answer']} to allow {ask['label']}{ask['why']}"
                                               for ask in result['asks']]}
    if result['decision'] == 'deny':
        return {'decision': 'deny', 'reason': result['reason'], 'note': result['note']}
    return {'decision': 'allow', 'note': result['note']}


def python_answer(function):
    try:
        return function()
    except Exception as exc:  # the oracle reports a TypeScript exception the same way
        return {'error': f'{type(exc).__name__}: {exc}'}


@unittest.skipIf(node_unavailable(), node_unavailable() or '')
class GuardDifferentialTests(unittest.TestCase):
    maxDiff = 4000

    @classmethod
    def setUpClass(cls):
        cls.base = recorded_corpus()
        cls.corpus = corpus_with_variants(cls.base)

    def assert_same(self, requests, ours, theirs):
        theirs = [core_words(answer) for answer in theirs]
        differences = [(request, mine, other) for request, mine, other in zip(requests, ours, theirs) if mine != other]
        shown = '\n'.join(f'{json.dumps(request)}\n  python:     {json.dumps(mine)}\n  typescript: {json.dumps(other)}'
                          for request, mine, other in differences[:10])
        self.assertEqual(len(differences), 0, f'{len(differences)} of {len(requests)} differ:\n{shown}')

    def test_the_corpus_holds_every_command_of_the_guard_tests(self):
        # The recorded commands are the ones the tests pass (a few of them, checked here), and every variant is in.
        for command in ('psql -l', 'oasis --project /work/shop drop-database shop_dev_old',
                        'oasis --project /p create-worktree feat feature/x --dry-run'):
            self.assertIn(command, self.base)
        self.assertGreater(len(self.base), 500)
        self.assertGreater(len(self.corpus), 20 * len(self.base))
        print(f'\nguard corpus: {len(self.base)} recorded commands, {len(self.corpus)} with variants',
              file=sys.stderr)

    def test_the_classification_without_a_context_is_the_same(self):
        requests = [{'mode': 'classify', 'command': command, 'context': None} for command in self.corpus]
        theirs = Oracle(requests)
        ours = [python_answer(lambda command=command: {'result': bash.classify_bash(command)})
                for command in self.corpus]
        self.assert_same(requests, ours, theirs.answers())

    def test_the_classification_in_a_session_is_the_same(self):
        sessions = {f'context {k}': spec for k, spec in enumerate(CONTEXTS)}
        requests = [{'mode': 'classify', 'command': command, 'context': name}
                    for name in sessions for command in self.corpus]
        theirs = Oracle(requests, sessions=sessions)

        def answer(request):
            context = fake_context(sessions[request['context']])
            changes = bash.directory_changes(request['command'], context)
            return {'result': bash.classify_bash(request['command'], context),
                    'directories': {'followed': changes.followed, 'targets': changes.targets,
                                    'searched': changes.searched}}
        ours = [python_answer(lambda request=request: answer(request)) for request in requests]
        self.assert_same(requests, ours, theirs.answers())

    def test_the_decision_with_fake_effects_is_the_same(self):
        short = list(dict.fromkeys([*self.base, *EDGES]))
        corpora = [self.corpus if k < 3 else short for k in range(len(SESSIONS))]
        requests = [{'mode': 'gate', 'command': command, 'cwd': cwd, 'fake': name}
                    for (name, cwd, _spec), corpus in zip(SESSIONS, corpora) for command in corpus]
        theirs = Oracle(requests, sessions={name: spec for name, _cwd, spec in SESSIONS})
        ours = []
        for (_name, cwd, spec), corpus in zip(SESSIONS, corpora):
            effects = fake_effects(spec)
            ours.extend(python_answer(lambda command=command: gate_answer(guard.check(command, cwd, effects)))
                        for command in corpus)
        self.assert_same(requests, ours, theirs.answers())

    def test_the_one_known_difference_is_a_word_every_javascript_object_has(self):
        # pi/lib/bash-guard.ts takes `constructor psql -l` for a wrapper running psql (or throws with an option
        # after it); bash runs a program named constructor, and the Python guard judges that one.
        commands = [f'{name} psql -l' for name in PROTOTYPE_NAMES]
        requests = [{'mode': 'classify', 'command': command, 'context': None} for command in commands]
        typescript = oracle(requests)
        self.assertTrue(all(answer == {'result': {'program': 'psql', 'programs': ['psql'], 'asks': []}}
                            for answer in typescript), typescript)
        self.assertEqual([bash.classify_bash(command)['programs'] for command in commands], [[]] * len(commands))
        self.assertIn('valueOptions.has is not a function',
                      oracle([{'mode': 'classify', 'command': 'toString -x psql', 'context': None}])[0]['error'])
        # Nothing else in the corpus names them in command position.
        self.assertFalse([command for command in self.corpus if any(
            re.search(f'(?:^|[\\s;&|(]){name}(?:\\s|$)', command) for name in PROTOTYPE_NAMES)])


@unittest.skipIf(node_unavailable(), node_unavailable() or '')
class GuardRealEffectsDifferentialTests(unittest.TestCase):
    """Both guards with the effects they run with (git, tools/config.py, the file system) on synthetic projects."""
    maxDiff = 4000

    def setUp(self):
        fixture_root = Path(__file__).resolve().parent / 'fixturesroot'
        fixture_root.mkdir(exist_ok=True)
        self.addCleanup(fixture_root.rmdir)
        self.scratch = tempfile.TemporaryDirectory(dir=fixture_root)
        self.addCleanup(self.scratch.cleanup)
        base = Path(self.scratch.name).resolve()
        self.base = base
        workspace = (ROOT / 'tests/fixture-workspace.toml').read_text(encoding='utf-8')

        def project(path: Path, setting: str | None, git: bool = False):
            (path / 'addons').mkdir(parents=True)
            text = workspace if setting is None else workspace.replace(
                'workspace_version = 3\n', f"workspace_version = 3\n\n[tooling]\nagent_destructive = '{setting}'\n")
            (path / 'oasis-workspace.toml').write_text(text, encoding='utf-8')
            if git:
                subprocess.run(['git', 'init', '-q', str(path)], check=True, env=self.env, timeout=60)
        self.env = {**{key: value for key, value in os.environ.items() if not key.startswith('GIT_')},
                    'HOME': str(base / 'home'), 'GIT_CEILING_DIRECTORIES': str(base.parent),
                    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
        (base / 'home').mkdir()
        (base / 'plain').mkdir()
        project(base / 'shop', 'allow')
        project(base / 'other', 'deny', git=True)
        project(base / 'tmp/scratch/p', None)
        self.paths = {'/work/shop': str(base / 'shop'), '/work/other': str(base / 'other'),
                      '/tmp/': str(base / 'tmp') + '/', '/p': str(base / 'shop')}

    def localized(self, command: str) -> str:
        """A command of the corpus on the synthetic projects: /work/shop, /work/other, /tmp/ and /p replaced."""
        for fake, real in self.paths.items():
            command = re.sub(f'(?<![\\w/.-]){re.escape(fake)}(?![\\w.-])' if fake == '/p' else re.escape(fake),
                             real, command)
        return command

    def test_the_decision_with_the_real_effects_is_the_same(self):
        base = recorded_corpus()
        commands = list(dict.fromkeys([*base, *map(self.localized, base)]))
        sessions = ((str(self.base / 'shop/addons'), None), (str(self.base / 'other'), None),
                    (str(self.base / 'plain'), None), (str(self.base / 'tmp/scratch/p'), str(self.base / 'tmp')))
        with mock.patch.dict(os.environ, self.env, clear=True):
            # The fixtures say what they should: allow, deny and the default.
            self.assertEqual([guard.configured_agent_destructive(str(self.base / name))
                              for name in ('shop', 'other', 'tmp/scratch/p')], ['allow', 'deny', 'ask'])
            requests = [{'mode': 'gate', 'command': command, 'cwd': cwd, 'real': {'scratchDir': scratch}}
                        for cwd, scratch in sessions for command in commands]
            theirs = Oracle(requests, env=self.env)
            ours = []
            for cwd, scratch in sessions:
                effects = guard.real_effects(scratch)
                for command in commands:
                    ours.append(python_answer(lambda: gate_answer(guard.check(command, cwd, effects))))
        theirs = [core_words(answer) for answer in theirs.answers()]
        differences = [(request, mine, other) for request, mine, other in zip(requests, ours, theirs) if mine != other]
        shown = '\n'.join(f'{json.dumps(request)}\n  python:     {json.dumps(mine)}\n  typescript: {json.dumps(other)}'
                          for request, mine, other in differences[:10])
        self.assertEqual(len(differences), 0, f'{len(differences)} of {len(requests)} differ:\n{shown}')
        decisions = {answer['decision'] for answer in ours}
        self.assertEqual(decisions, {'allow', 'ask', 'deny'})

    def test_oasis_guard_check_prints_the_decision_the_typescript_guard_reaches(self):
        cwd = str(self.base / 'shop/addons')
        commands = ('git status', 'psql -l', 'oasis --project /p menu', self.localized('oasis --project /p stop --postgres'),
                    self.localized('cd /work/other && oasis drop-database cc_dev_x --confirm cc_dev_x'),
                    'oasis drop-database "$DB"', 'echo x > ../oasis-workspace.toml')
        requests = [{'mode': 'gate', 'command': command, 'cwd': cwd, 'real': {'scratchDir': None}}
                    for command in commands]
        ours = []
        for command in commands:
            result = subprocess.run([sys.executable, '-B', str(ROOT / 'oasis'), 'guard', 'check', '--cwd', cwd, command],
                                    capture_output=True, text=True, env=self.env, cwd=self.base / 'plain', timeout=60)
            self.assertEqual((result.returncode, result.stderr), (0, ''), command)
            ours.append(gate_answer(json.loads(result.stdout)))
        self.assertEqual(ours, [core_words(answer) for answer in oracle(requests, env=self.env)])
        self.assertEqual([answer['decision'] for answer in ours], ['allow', 'deny', 'deny', 'allow', 'deny', 'allow', 'ask'])


if __name__ == '__main__':
    unittest.main()
