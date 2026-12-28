"""The Python guard against the TypeScript one it replaced (v0.34.0 S2, S3): tools/guard_bash.py and tools/guard.py are
a port of pi/lib/bash-guard.ts classifyBash and pi/lib/destructive.ts agentGate, and must decide every command alike.

The TypeScript classifier is gone (v0.34.0 S3: the Gentle Shell adapter calls `oasis guard check`); its answers are
frozen in tests/fixtures/guard/typescript-decisions.json.gz, recorded from it by pi/tests/guard-oracle.ts at commit
ce96002 (feat/v0.34.0, before S3), before it was removed. The corpus is every command the Gentle Shell guard tests
classified then (pi/tests/bash-guard, destructive, policy and scratch-wiring, recorded while they ran: the fixture's
`base`), plus variants of each (quoting, redirections, heredocs, `cd` chains, environment prefixes, wrappers, pipes,
substitutions, comments) built here; the fixture keeps the size and digest of the corpus it answered, so a change to
the variants fails until the fixture is recorded again. Compared: the classification without and with a session
context, the decision with fake effects in several sessions (an Odoo project, its setting allow or deny, outside any
project, scratch projects), and the decision with the real effects (git, tools/config.py, the file system) on
synthetic projects, through `oasis guard check` too (their paths are placeholders in the fixture).
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import functools
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).resolve().parent / 'fixtures/guard/typescript-decisions.json.gz'
_spec = importlib.util.spec_from_file_location('oasis_guard', ROOT / 'tools/guard.py')
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)
bash = guard.bash


@functools.cache
def frozen() -> dict:
    """The TypeScript answers (FIXTURE): `base` (the recorded commands), the size and digest of each corpus they answer,
    the index of each answer in `answers` per request, in the order the tests below build their requests."""
    return json.loads(gzip.decompress(FIXTURE.read_bytes()))


def frozen_answers(indexes) -> list[dict]:
    answers = frozen()['answers']
    return [answers[index] for index in indexes]


def digest(commands) -> dict:
    return {'size': len(commands), 'sha256': hashlib.sha256('\0'.join(commands).encode()).hexdigest()}


def recorded_corpus() -> tuple[str, ...]:
    """Every command the guard tests classified, in the order they first did (recorded with the TypeScript guard)."""
    return tuple(frozen()['base'])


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


def localized_answer(answer: dict, base: Path) -> dict:
    """A frozen answer of the synthetic projects with their paths ({base}, {config}: the machine file's directory).

    A path above {base} kept the fixtures directory of the checkout that recorded it; it becomes this one's."""
    text = re.sub(r'/[^\s"]*/tests/fixturesroot(?=/)', lambda _match: str(base.parent), json.dumps(answer))
    text = text.replace('{base}', str(base)).replace('{config}', os.environ['XDG_CONFIG_HOME'])
    return json.loads(text)


# v0.35.0 S5 (odd/tasks/v0.35.0.md L3): from a session outside any Odoo project, a denied program is judged in the
# directory it runs in, and one in a directory the command does not tell is denied (it may be an Odoo project); the
# TypeScript guard judged only the session's directory and let them run. Every frozen request where the two now differ,
# by session and command: each is denied with the unknown-directory reason of its program, and no other request differs.
# (The literal `cd <project> && psql -l` forms are not in the frozen corpus outside a project: tests/test_guard.py.)
S5_SOURCED = ("source /dev/stdin <<'EOF'\ndropdb x\nEOF", "> /dev/null source /dev/stdin <<'EOF'\ndropdb x\nEOF",
              'if true; then eval "$(cat)"; fi <<\'EOF\'\ndropdb x\nEOF')
S5_SUBSTITUTED = 'cat <<EOF\n$(psql)\nEOF '  # the open heredoc leaves `$(psql)` as a command word: it may be cd
S5_DIFFERENCES = {
    **{(session, command): 'dropdb' for command in S5_SOURCED for session in (
        'outside any project, unreadable setting', 'scratch with CDPATH, outside', 'plain')},
    **{(session, S5_SUBSTITUTED): 'psql' for session in (
        'outside any project, unreadable setting', 'scratch with CDPATH, outside')},
    # CDPATH is set: bash may look `cd dev` up there.
    ('scratch with CDPATH, outside', 'cd dev && PGPASSWORD=x psql -h localhost'): 'psql',
    # v0.35.0 L8 (the function-body fix): a function body runs where the function is called, not where it is written.
    **{(session, 'f(){ psql -l; }'): 'psql' for session in (
        'outside any project, unreadable setting', 'scratch with CDPATH, outside', 'plain')},
}


def s5_answer(program: str) -> dict:
    return {'decision': 'deny', 'reason': bash.unknown_directory_reason(program), 'note': None}


# v0.36.0 (odd/tasks/v0.36.0.md S1-S5): the guard refuses what it cannot read with certainty. Each frozen request whose
# answer changes is one of these intended differences, checked exactly (v036_kind), and their number per test is pinned
# (V036_COUNTS), so no other change hides among them:
# - S2: the line holds a form the TypeScript reader misread and the core now reads as bash does (a backslash-newline, an
#   escaped quote inside `$'...'` or double quotes); it decides exactly as the same line written without that form
#   (S2_REWRITES), which bash runs alike.
# - S3: a command word with an expansion the line does not tell (`$CD`, `c?`, `{cd,/x}`, `"$(echo cd)"`, `eval "$GO"`,
#   `$HOME/...`): the TypeScript guard allowed or asked; the core denies with the reason of that word, a word of the line.
# - S1: a line the core cannot read with certainty that names something protected (`echo $(...) | sh`, an unterminated
#   quote, a backslash inside backquotes, a here-document delimiter it does not read): denied with the reason of that
#   construct and the name the line holds.
# - L7: a command word that expands only before its last `/` decides as the same line with that directory written in
#   (l7_rewritten): `$OASIS/tools/actions.py` is the menu, `$HOME/...` is `~/...`.
# - S4: a write to a target the text does not tell on a line that names a setting file: the frozen dialogs, then one more
#   for each such target (`tee -a log.txt < ../oasis-workspace.toml "$x"`).
S2_REWRITES = (('\\\n', ''), ("$'it\\'s'", '"it\'s"'),
               ('eval "oasis --project /p create-database --plan --answers \\"$f\\""',
                'eval \'oasis --project /p create-database --plan --answers "$f"\''))
V036_CONSTRUCTS = (bash.SHELL_INPUT, bash.SOURCED_INPUT, 'an unterminated $(...)', 'an unterminated single quote',
                   'an unterminated double quote', 'an unterminated backquote', 'a backslash inside backquotes',
                   "a here-document delimiter in a form it does not read (write it as EOF or 'EOF')")
V036_COUNTS = {
    'test_the_classification_without_a_context_is_the_same': {'L7': 80, 'S2': 250},
    'test_the_classification_in_a_session_is_the_same': {'L7': 136, 'S2': 726},
    'test_the_decision_with_fake_effects_is_the_same': {'L7': 141, 'S1': 2317, 'S2': 729, 'S3': 1031, 'S4': 420},
    'test_the_decision_with_the_real_effects_is_the_same': {'L7': 4, 'S1': 1, 'S3': 34},
}


# L7 (odd/tasks/v0.36.0.md): a command word that expands only before its last `/` is judged by its literal last part, an
# oasis tool script name that asks or is denied in a directory the line does not tell is oasis's own, and `$HOME` is the
# home: the line decides as the same line with `~` for `$HOME`, `~/.agents/skills/oasis/tools/<name>` for such a tool
# and `/x/...` for any other directory (l7_rewritten).
L7_HOME = re.compile(r'\$\{?HOME\}?(?=/)')
L7_PREFIX = re.compile(r'\$\{?[A-Za-z_][A-Za-z0-9_]*\}?((?:/[^\s/;&|()<>$`\'"]+)*)/([A-Za-z0-9_.-]+)(?=[\s;&|)\'"`]|\Z)')


def l7_rewritten(command: str, home: bool = True) -> str:
    """home False: without a session context the home is not known, so `$HOME` is a directory the line does not tell."""
    def literal(match):
        name = match.group(2)
        return f'~/.agents/skills/oasis/tools/{name}' if name in bash.ASKING_TOOLS else f'/x{match.group(1)}/{name}'
    return L7_PREFIX.sub(literal, L7_HOME.sub('~', command) if home else command)


def s2_rewritten(command: str) -> str:
    for form, plain in S2_REWRITES:
        command = command.replace(form, plain)
    return command


def v036_kind(command: str, mine: dict, other: dict, recompute) -> str | None:
    """The v0.36.0 difference a request shows (S1, S2, S3, S4), checked exactly, or None when it is none of them."""
    plain = s2_rewritten(command)
    if plain != command and mine == recompute(plain):
        return 'S2'
    for literal in dict.fromkeys((l7_rewritten(command), l7_rewritten(command, home=False))):
        if literal != command and mine == recompute(literal):
            return 'L7'
    if 'decision' not in other or other['decision'] == 'deny':
        return None
    if mine.get('decision') == 'deny' and mine['note'] is None:
        reason = mine['reason']
        if reason.startswith('oasis guard check cannot tell which program the command word '):
            word = reason[len('oasis guard check cannot tell which program the command word '):].split(' runs: ')[0]
            if reason == guard.word_refusal(word) and (word in command or word == '$(...)'):
                return 'S3'
        for construct in V036_CONSTRUCTS:
            prefix = f'oasis guard check cannot read this command with certainty ({construct}) and it names '
            if reason.startswith(prefix):
                name = reason[len(prefix):].split('; nothing ran.')[0]
                if reason == guard.unread_refusal(construct, name) and name.strip('`') in command:
                    return 'S1'
    if mine.get('decision') == 'ask':
        before = other.get('prompts', [])
        prompts = mine['prompts']
        added = [prompt for prompt in prompts if prompt not in before]
        if [prompt for prompt in prompts if prompt in before] == before and added and all(
                re.fullmatch(r'Type yes to allow editing (\S+) \(.*\)', prompt)
                and guard.not_literal(prompt.split(' ')[5]) for prompt in added):
            return 'S4'
    return None


def split_intended(testcase, differences, session_of, recompute=None) -> list:
    """The differences that are not S5_DIFFERENCES nor a v0.36.0 one; each listed one must differ, as pinned. With
    recompute(request, command), the answer to the same request for another command, the v0.36.0 differences (v036_kind)
    are counted in testcase.v036."""
    rest, found = [], set()
    for request, mine, other in differences:
        key = (session_of(request), request['command'])
        kind = None if recompute is None or key in S5_DIFFERENCES else v036_kind(
            request['command'], mine, other, lambda command, request=request: recompute(request, command))
        if key in S5_DIFFERENCES:
            testcase.assertEqual(mine, s5_answer(S5_DIFFERENCES[key]), key)
            testcase.assertEqual(other['decision'], 'allow', key)
            found.add(key)
        elif kind is not None:
            testcase.v036[kind] = testcase.v036.get(kind, 0) + 1
        else:
            rest.append((request, mine, other))
    return rest, found


class GuardDifferentialTests(unittest.TestCase):
    maxDiff = 4000

    @classmethod
    def setUpClass(cls):
        cls.base = recorded_corpus()
        cls.corpus = corpus_with_variants(cls.base)

    def setUp(self):
        self.v036 = {}

    def assert_same(self, requests, ours, theirs, intended=frozenset(), recompute=None):
        theirs = [core_words(answer) for answer in theirs]
        self.assertEqual(len(ours), len(theirs))
        differences = [(request, mine, other) for request, mine, other in zip(requests, ours, theirs) if mine != other]
        differences, found = split_intended(self, differences, lambda request: request.get('fake'), recompute)
        self.assertEqual(found, set(intended))
        self.assertEqual(self.v036, V036_COUNTS[self._testMethodName])
        shown = '\n'.join(f'{json.dumps(request)}\n  python:     {json.dumps(mine)}\n  typescript: {json.dumps(other)}'
                          for request, mine, other in differences[:10])
        self.assertEqual(len(differences), 0, f'{len(differences)} of {len(requests)} differ:\n{shown}')

    def test_the_corpus_holds_every_command_of_the_guard_tests(self):
        # The recorded commands are the ones the tests passed (a few of them, checked here), every variant is in, and
        # the corpus is the one the frozen answers answer.
        for command in ('psql -l', 'oasis --project /work/shop drop-database shop_dev_old',
                        'oasis --project /p create-worktree feat feature/x --dry-run'):
            self.assertIn(command, self.base)
        self.assertEqual(len(self.base), 973)
        self.assertGreater(len(self.corpus), 20 * len(self.base))
        self.assertEqual(digest(self.corpus), frozen()['corpus'])
        self.assertEqual(digest(list(dict.fromkeys([*self.base, *EDGES]))), frozen()['short'])
        print(f'\nguard corpus: {len(self.base)} recorded commands, {len(self.corpus)} with variants',
              file=sys.stderr)

    def test_the_classification_without_a_context_is_the_same(self):
        requests = [{'mode': 'classify', 'command': command, 'context': None} for command in self.corpus]
        ours = [python_answer(lambda command=command: {'result': bash.classify_bash(command)})
                for command in self.corpus]
        self.assert_same(requests, ours, frozen_answers(frozen()['classify']),
                         recompute=lambda _request, command: {'result': bash.classify_bash(command)})

    def test_the_classification_in_a_session_is_the_same(self):
        sessions = {f'context {k}': spec for k, spec in enumerate(CONTEXTS)}
        requests = [{'mode': 'classify', 'command': command, 'context': name}
                    for name in sessions for command in self.corpus]

        def answer(request):
            context = fake_context(sessions[request['context']])
            changes = bash.directory_changes(request['command'], context)
            return {'result': bash.classify_bash(request['command'], context),
                    'directories': {'followed': changes.followed, 'targets': changes.targets,
                                    'searched': changes.searched}}
        ours = [python_answer(lambda request=request: answer(request)) for request in requests]
        theirs = [answer for name in sessions for answer in frozen_answers(frozen()['context'][name])]
        self.assert_same(requests, ours, theirs, recompute=lambda request, command: answer({**request, 'command': command}))

    def test_the_decision_with_fake_effects_is_the_same(self):
        short = list(dict.fromkeys([*self.base, *EDGES]))
        corpora = [self.corpus if k < 3 else short for k in range(len(SESSIONS))]
        requests = [{'mode': 'gate', 'command': command, 'cwd': cwd, 'fake': name}
                    for (name, cwd, _spec), corpus in zip(SESSIONS, corpora) for command in corpus]
        ours = []
        for (_name, cwd, spec), corpus in zip(SESSIONS, corpora):
            effects = fake_effects(spec)
            ours.extend(python_answer(lambda command=command: gate_answer(guard.check(command, cwd, effects)))
                        for command in corpus)
        theirs = [answer for name, _cwd, _spec in SESSIONS for answer in frozen_answers(frozen()['fake'][name])]
        names = {name for name, _cwd, _spec in SESSIONS}
        effects = {name: (cwd, fake_effects(spec)) for name, cwd, spec in SESSIONS}

        def recompute(request, command):
            cwd, session = effects[request['fake']]
            return gate_answer(guard.check(command, cwd, session))
        self.assert_same(requests, ours, theirs, {key for key in S5_DIFFERENCES if key[0] in names}, recompute)

    def test_the_one_known_difference_is_a_word_every_javascript_object_has(self):
        # pi/lib/bash-guard.ts took `constructor psql -l` for a wrapper running psql (or threw with an option
        # after it); bash runs a program named constructor, and the Python guard judges that one.
        commands = [f'{name} psql -l' for name in PROTOTYPE_NAMES]
        typescript = frozen_answers(frozen()['prototype'])
        self.assertTrue(all(answer == {'result': {'program': 'psql', 'programs': ['psql'], 'asks': []}}
                            for answer in typescript), typescript)
        self.assertEqual([bash.classify_bash(command)['programs'] for command in commands], [[]] * len(commands))
        self.assertIn('valueOptions.has is not a function', frozen()['prototype_option']['error'])
        self.assertEqual(bash.classify_bash('toString -x psql')['programs'], [])
        # Nothing else in the corpus names them in command position.
        self.assertFalse([command for command in self.corpus if any(
            re.search(f'(?:^|[\\s;&|(]){name}(?:\\s|$)', command) for name in PROTOTYPE_NAMES)])


# Forms bash runs that neither the TypeScript guard nor the Python one catches (v0.34.0 L8; docs/bash-guard.md "What it
# does not catch"): pinned with what the classifier finds today, so a change to any of them shows up here.
KNOWN_GAPS = (
    ('coproc psql -l', []), ('env -S "psql -l"', []),
    ('strace psql -l', []), ('flock /tmp/l psql -l', []), ('chrt 1 psql -l', []), ('unbuffer psql -l', []),
    ('firejail psql -l', []), ('systemd-run psql -l', []), ('chroot / psql -l', []), ('runuser -u u psql -l', []),
    ('script -c "psql -l"', []),
    ('python3 tools/adopt_database.py x', []), ('python3 tools/copy_database.py a b', []),
    ('python3 tools/trash.py purge', []),
    # Text a shell runs that the line builds without naming it (v0.36.0 S1 needs the name in the text).
    ("printf 'ps%sl -l' q | sh", []),
    # A directory part the line does not tell is not split (v0.36.0 L7): bash runs psql when f holds `psql -l /x`.
    ("S=$(cat f); $S/oasis", []),
)
# Gaps of v0.35.0 closed in v0.36.0: the classifier reads them as bash does (S2, S3: the program it finds), or `oasis
# guard check` refuses them (S1, S3: `deny` in an Odoo project and outside one).
CLOSED_GAPS = (
    ('psql\\\n -l', ['psql']), ('ps\\\nql -l', ['psql']), ("$'psql' -l", ['psql']), ('$"psql" -l', ['psql']),
    ('x=psql; $x -l', ['psql']), ('a[1 2]=x psql -l', ['psql']), ('x=$(echo ")") psql -l', ['psql']),
    ("x=$'\\'' psql -l", ['psql']),
)
REFUSED_GAPS = ('$(echo psql) -l', "echo 'oasis drop-database x' | sh", "bash <(echo 'psql -l')", 'eval "$(echo psql) -l"')


class GuardKnownGapTests(unittest.TestCase):
    def test_the_documented_gaps_are_what_the_classifier_finds_today(self):
        for command, programs in KNOWN_GAPS:
            with self.subTest(command=command):
                result = bash.classify_bash(command)
                self.assertEqual((result['programs'], result['asks']), (programs, []))
        # The same commands written plainly are caught: the gap is the form.
        self.assertEqual(bash.classify_bash('psql -l')['programs'], ['psql'])
        self.assertEqual(bash.classify_bash('psql \\\n -l')['programs'], ['psql'])
        self.assertEqual(bash.classify_bash('oasis drop-database x')['asks'], [{'command': 'drop-database', 'database': 'x'}])
        # A shell's input that names what it runs is refused (v0.36.0 S1); one that builds the name runs.
        self.assertEqual(guard.check("printf 'psql -l' | sh", '/work/shop', fake_effects(fake_spec()))['decision'],
                         'deny')
        self.assertEqual(guard.check("printf 'ps%sl -l' q | sh", '/work/shop', fake_effects(fake_spec()))['decision'],
                         'allow')

    def test_the_gaps_closed_in_v0_36_0_are_read_or_refused(self):
        for command, programs in CLOSED_GAPS:
            with self.subTest(command=command):
                self.assertEqual(bash.classify_bash(command)['programs'], programs)
        self.assertEqual(bash.classify_bash("$'oasis' drop-database x")['asks'],
                         [{'command': 'drop-database', 'database': 'x'}])
        for command in REFUSED_GAPS:
            for cwd in ('/work/shop/addons', '/srv/plain'):
                with self.subTest(command=command, cwd=cwd):
                    self.assertEqual(guard.check(command, cwd, fake_effects(fake_spec()))['decision'], 'deny')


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
        # One pass: a real path already put in (one under /tmp/ when the checkout is there) is not replaced again.
        pattern = '|'.join(f'(?<![\\w/.-]){re.escape(fake)}(?![\\w.-])' if fake == '/p' else re.escape(fake)
                           for fake in self.paths)
        return re.sub(pattern, lambda match: self.paths[match.group(0)], command)

    def test_localized_replaces_each_fake_path_once_when_the_checkout_is_under_tmp(self):
        # A checkout under /tmp gives real paths that start with /tmp/: they are not fake paths to replace again.
        self.paths = {'/work/shop': '/tmp/x/shop', '/work/other': '/tmp/x/other', '/tmp/': '/tmp/x/tmp/',
                      '/p': '/tmp/x/shop'}
        self.assertEqual(
            self.localized('cd /work/shop && cd /work/other; ls /tmp/scratch/p; oasis --project /p menu'),
            'cd /tmp/x/shop && cd /tmp/x/other; ls /tmp/x/tmp/scratch/p; oasis --project /tmp/x/shop menu')
        # A setting file above {base} (`../../oasis-workspace.toml`) was frozen with the fixtures directory of the
        # checkout that recorded it: it is this checkout's.
        here = Path('/tmp/x/oasis/tests/fixturesroot/tmpq')
        self.assertEqual(localized_answer({'reason': 'editing /src/oasis/tests/fixturesroot/oasis-workspace.toml is denied',
                                           'cwd': '{base}/other'}, here),
                         {'reason': 'editing /tmp/x/oasis/tests/fixturesroot/oasis-workspace.toml is denied',
                          'cwd': '/tmp/x/oasis/tests/fixturesroot/tmpq/other'})

    def test_the_decision_with_the_real_effects_is_the_same(self):
        base = recorded_corpus()
        commands = list(dict.fromkeys([*base, *map(self.localized, base)]))
        self.assertEqual(digest([command.replace(str(self.base), '{base}') for command in commands]),
                         {key: frozen()['real'][key] for key in ('size', 'sha256')})
        sessions = ((str(self.base / 'shop/addons'), None), (str(self.base / 'other'), None),
                    (str(self.base / 'plain'), None), (str(self.base / 'tmp/scratch/p'), str(self.base / 'tmp')))
        with mock.patch.dict(os.environ, self.env, clear=True):
            # The fixtures say what they should: allow, deny and the default.
            self.assertEqual([guard.configured_agent_destructive(str(self.base / name))
                              for name in ('shop', 'other', 'tmp/scratch/p')], ['allow', 'deny', 'ask'])
            requests = [{'mode': 'gate', 'command': command, 'cwd': cwd, 'real': {'scratchDir': scratch}}
                        for cwd, scratch in sessions for command in commands]
            ours = []
            for cwd, scratch in sessions:
                effects = guard.real_effects(scratch)
                for command in commands:
                    ours.append(python_answer(lambda: gate_answer(guard.check(command, cwd, effects))))
        theirs = [core_words(localized_answer(answer, self.base))
                  for indexes in frozen()['real']['sessions'] for answer in frozen_answers(indexes)]
        self.assertEqual(len(ours), len(theirs))
        differences = [(request, mine, other) for request, mine, other in zip(requests, ours, theirs) if mine != other]
        scratch_of = dict(sessions)

        def recompute(request, command):
            with mock.patch.dict(os.environ, self.env, clear=True):
                return gate_answer(guard.check(command, request['cwd'], guard.real_effects(scratch_of[request['cwd']])))
        self.v036 = {}
        differences, found = split_intended(self, differences, lambda request: Path(request['cwd']).name, recompute)
        self.assertEqual(found, {key for key in S5_DIFFERENCES if key[0] == 'plain'})
        self.assertEqual(self.v036, V036_COUNTS[self._testMethodName])
        shown = '\n'.join(f'{json.dumps(request)}\n  python:     {json.dumps(mine)}\n  typescript: {json.dumps(other)}'
                          for request, mine, other in differences[:10])
        self.assertEqual(len(differences), 0, f'{len(differences)} of {len(requests)} differ:\n{shown}')
        decisions = {answer['decision'] for answer in ours}
        self.assertEqual(decisions, {'allow', 'ask', 'deny'})

    def test_oasis_guard_check_prints_the_decision_the_typescript_guard_reached(self):
        cwd = str(self.base / 'shop/addons')
        commands = ('git status', 'psql -l', 'oasis --project /p menu', self.localized('oasis --project /p stop --postgres'),
                    self.localized('cd /work/other && oasis drop-database cc_dev_x --confirm cc_dev_x'),
                    'oasis drop-database "$DB"', 'echo x > ../oasis-workspace.toml')
        ours = []
        for command in commands:
            result = subprocess.run([sys.executable, '-B', str(ROOT / 'oasis'), 'guard', 'check', '--cwd', cwd, command],
                                    capture_output=True, text=True, env=self.env, cwd=self.base / 'plain', timeout=60)
            self.assertEqual((result.returncode, result.stderr), (0, ''), command)
            ours.append(gate_answer(json.loads(result.stdout)))
        self.assertEqual(ours, [core_words(localized_answer(answer, self.base))
                                for answer in frozen_answers(frozen()['cli'])])
        self.assertEqual([answer['decision'] for answer in ours], ['allow', 'deny', 'deny', 'allow', 'deny', 'allow', 'ask'])


if __name__ == '__main__':
    unittest.main()
