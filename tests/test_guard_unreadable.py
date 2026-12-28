"""v0.36.0 S1-S4: the guard refuses what it cannot read with certainty (odd/tasks/v0.36.0.md).

S1: a line the guard cannot read with certainty that names something it protects is denied, with a reason that says
which construct and how to rewrite it. S2: the forms it misread before are read as bash reads them. S3: a command word
held in a variable is read when a literal assignment earlier on the same line tells it; any other command word with an
expansion is refused. S4: a write to a target the text does not tell asks when the line names a setting file.

Decisions come from tools/guard.py check with fake facts (an Odoo project at /work/shop, /srv/plain outside any), and
through `oasis guard check` on synthetic projects for the JSON a harness reads. Real bash confirms what the misread
forms run, with a fake `psql` on PATH in a scratch directory: no database is touched.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('oasis_guard_unreadable', ROOT / 'tools/guard.py')
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)
bash = guard.bash

PROJECT = '/work/shop'
INSIDE = '/work/shop/addons'
OUTSIDE = '/srv/plain'
DIRECTORIES = {'/work/shop', '/work/shop/addons', '/srv/plain', '/home/x/Projects/oasis', '/home/x/Projects/oasis/tools'}
SETTING = ' (it holds [tooling].agent_destructive)'
CHECKOUT = ' (it sets checkout_slug, the database namespace, and the environment)'

# Forms bash runs as `psql -l` that the reader got wrong before v0.36.0 (S2; L13 of v0.35.0 and this plan's
# exploration). Each was confirmed with real bash (test_bash_runs_what_the_guard_reads).
MISREAD = (
    'a[1 2]=x psql -l',
    'x=$(echo ")") psql -l',
    "x=$'\\'' psql -l",
    'echo "a\\"b" && psql -l',
    'echo "$(printf \'%s\' "a)b")" ; psql -l',
    "$'psql' -l",
    '$"psql" -l',
    "$'ps\\x71l' -l",
    'psql\\\n -l',
    'ps\\\nql -l',
    'echo x; \\\npsql -l',
    'x=$(echo "(" ) psql -l',
    'x=$(echo x # )\n) psql -l',
)
# Command words bash expands, so the text does not tell what runs (S3): (command, the word the reason names).
EXPANDED = (
    ('p?ql -l', 'p?ql'),
    ('{psql,-l}', '{psql,-l}'),
    ('P=ps; ${P}ql -l', '${P}ql'),
    ('for p in psql; do $p -l; done', '$p'),
    ('$(echo psql) -l', '$(...)'),
    ('"$(echo psql)" -l', '$(...)'),
    ('`echo psql` -l', '$(...)'),
    ('eval "$(echo psql) -l"', '$(...)'),
    ('eval "$CMD"', '$CMD'),
    ('bash -c "$CMD"', '$CMD'),
    ('sudo $X -l', '$X'),
    ('$HOME/.agents/skills/oasis/tools/trash empty --confirm /work/shop', '$HOME/.agents/skills/oasis/tools/trash'),
    ('$CD /work/other && oasis stop --postgres', '$CD'),
    ('$PYTHON -m unittest', '$PYTHON'),
    ('"$OASIS" status', '"$OASIS"'),
    ('ls; x[0]=1 ${x[0]}', '${x[0]}'),
)
# A variable whose value the line does not tell for certain (S3): its use as a command word is refused.
UNCERTAIN = (
    ('x=psql $x -l', '$x'),  # a prefix: $x is expanded before it applies
    ('true && x=psql; $x -l', '$x'),  # assigned only when true succeeds
    ('false || x=psql; $x -l', '$x'),
    ('x=psql | true; $x -l', '$x'),  # assigned in a pipe's subshell
    ('x=psql & $x -l', '$x'),  # in the background
    ('(x=psql); $x -l', '$x'),  # in a subshell
    ('{ x=psql; }; $x -l', '$x'),
    ('if true; then x=psql; fi; $x -l', '$x'),
    ('while false; do x=psql; done; $x -l', '$x'),
    ('f() { x=psql; }; f; $x -l', '$x'),
    ('x=psql; x=ls; $x -l', '$x'),
    ('x=psql; read x; $x -l', '$x'),
    ('read x; $x -l', '$x'),
    ('export x=psql; $x -l', '$x'),
    ('x=psql; export x; $x -l', '$x'),
    ('x=psql; unset x; $x -l', '$x'),
    ('x=psql; eval y=1; $x -l', '$x'),
    ('x=psql; : ${x:=ls}; $x -l', '$x'),
    ('x=psql; source ./env.sh; $x -l', '$x'),
    ('$x -l; x=psql', '$x'),
    ('x=$(echo psql); $x -l', '$x'),
    ('x="ps ql"; $x -l', '$x'),
    ('x=~/psql; $x -l', '$x'),
    ('x=ps; $x$x -l', '$x$x'),
)
# Lines the guard cannot read with certainty that name something it protects (S1): (command, construct, name).
UNREADABLE = (
    ("bash <(echo 'psql -l')", bash.SHELL_INPUT, '`psql`'),
    ("echo 'psql -l' | sh", bash.SHELL_INPUT, '`psql`'),
    ("echo 'psql -l' | bash -s", bash.SHELL_INPUT, '`psql`'),
    ("bash <<< 'psql -l'", bash.SHELL_INPUT, '`psql`'),
    ("sh < <(echo 'dropdb x')", bash.SHELL_INPUT, '`dropdb`'),
    ("echo 'oasis drop-database x' | sh", bash.SHELL_INPUT, '`oasis`'),
    ("echo '~/.agents/skills/oasis/tools/stop --postgres' | bash", bash.SHELL_INPUT,
     '`~/.agents/skills/oasis/tools/stop`'),
    ("echo 'echo x > oasis-workspace.toml' | sh", bash.SHELL_INPUT, '`oasis-workspace.toml`'),
    ("source <(echo 'psql -l')", bash.SOURCED_INPUT, '`psql`'),
    ("echo 'psql -l' | source /dev/stdin", bash.SOURCED_INPUT, '`psql`'),
    ("echo $'ps\\x71l -l' | sh", bash.SHELL_INPUT, '`psql`'),
    ('echo `echo \\`psql -l\\``', 'a backslash inside backquotes', '`psql`'),
    # The classifier finds no denied program in these (it would decide on it first): the name is in what they print.
    ('x=$(case a in a) echo psql;; esac)', 'a case command inside $(...)', '`psql`'),
    ('bash <<E"O"F\necho psql\nEOF', "a here-document delimiter in a form it does not read (write it as EOF or 'EOF')",
     '`psql`'),
    ('a["x y"]=1 echo psql', 'an array subscript with quotes, an expansion or no closing bracket', '`psql`'),
    ("echo 'psql", 'an unterminated single quote', '`psql`'),
)
# Ordinary lines that must keep their decision: allowed in a project and outside one.
ORDINARY = (
    'curl -s -d \'{"name": "a \\"b\\"", "n": [1, 2]}\' http://localhost:8069/x',
    'echo \'{"a": "b\\"c"}\' | jq -r .a',
    "awk -F'\"' '{print $2}' notes.txt",
    'sed -e "s/\\"//g" -e \'s/x/y/\' notes.txt',
    'jq -r \'.items[] | "\\(.name) \\(.id)"\' out.json',
    'python3 -c "import json; print(json.dumps({\\"a\\": 1}))"',
    'python3 -c \'print("a)b")\'',
    'git commit -m "say \\"psql\\""',
    'git commit -m "$(printf \'%s\' "fix: psql) note")"',
    'echo "\\"; psql -l; echo \\""',
    'grep -rn psql tools/ | head -5',
    'rg -n "oasis drop-database" docs/',
    'ls /home/x/Projects/oasis/README.md /home/x/Projects/oasis/tools/',
    'cat /home/x/Projects/oasis/README.md | sh',
    'cd /home/x/Projects/oasis && echo hi | sh',
    'x=ls; $x -la',
    'O=/x/oasis; echo "$O"',
    "cat > notes.md <<'EOF'\npsql -l and don't \"quote\"\nEOF",
    'git commit -F - <<EOF\nfix(guard): psql and $(date) in a message\nEOF',
    'echo hi | sh',
    'bash <(echo ls)',
    'for f in a b; do echo "$f"; done',
    'echo $((1 << 2))',
    'arr[1]=x; echo "${arr[1]}"',
    'test -f x && [ -d y ] && [[ -n z ]]',
)


def effects(**changes):
    """Fake facts: an Odoo project at /work/shop (agent_destructive ask), every other directory outside any."""
    settings = changes.pop('settings', {})

    def exists(path):
        return path in DIRECTORIES or (path.endswith('/.') and path[:-2] in DIRECTORIES)
    return guard.Effects(home='/home/u', exists=exists,
                         project_root=lambda directory: PROJECT if directory == PROJECT or directory.startswith(
                             f'{PROJECT}/') else None,
                         agent_destructive=lambda root: settings.get(root, 'ask'), realpath=None,
                         workspace_file=lambda cwd: None, environment={}, **changes)


def check(command: str, cwd: str = INSIDE) -> dict:
    return guard.check(command, cwd, effects())


def denied(reason: str, programs=()) -> dict:
    return {'decision': 'deny', 'reason': reason, 'operation': None, 'program': programs[0] if programs else None,
            'programs': list(programs), 'asks': [], 'note': None}


class MisreadFormsTests(unittest.TestCase):
    def test_the_misread_forms_are_read_as_bash_reads_them(self):
        # S2: the reader finds the psql bash runs; in a project it is denied as `psql -l` is, outside one it runs.
        for command in MISREAD:
            with self.subTest(command=command):
                self.assertEqual(bash.classify_bash(command)['programs'], ['psql'])
                self.assertEqual(check(command), check('psql -l'))
                self.assertEqual(check(command, OUTSIDE), check('psql -l', OUTSIDE))
                self.assertEqual(check(command, OUTSIDE)['decision'], 'allow')

    def test_a_string_that_only_contains_the_text_is_not_denied(self):
        # S2: `\"` inside double quotes does not end them, so `; psql -l;` is part of the string.
        command = 'echo "\\"; psql -l; echo \\""'
        self.assertEqual(bash.classify_bash(command)['programs'], [])
        self.assertEqual(check(command)['decision'], 'allow')
        self.assertEqual(bash.classify_bash("echo $'\\'; psql -l; \\''")['programs'], [])

    def test_ansi_c_quoting_is_decoded(self):
        self.assertEqual(bash.scan.ansi_c("ps\\x71l\\t\\'\\101\\u0042\\cA"), "psql\t'AB\x01")
        self.assertEqual(bash.classify_bash("$'oasis' drop-database x")['asks'],
                         [{'command': 'drop-database', 'database': 'x'}])

    @unittest.skipUnless(shutil.which('bash'), 'bash is not installed')
    def test_bash_runs_what_the_guard_reads(self):
        # Real bash, a fake psql that only records that it ran: each misread form runs it, the string does not.
        with tempfile.TemporaryDirectory() as scratch:
            marker = Path(scratch) / 'ran'
            fake = Path(scratch) / 'psql'
            fake.write_text(f'#!/bin/sh\necho ran >> {marker}\n', encoding='utf-8')
            fake.chmod(0o755)
            env = {'PATH': f'{scratch}:{os.environ.get("PATH", "/usr/bin:/bin")}', 'HOME': scratch, 'LC_ALL': 'C'}
            for command, runs in [*((command, True) for command in MISREAD),
                                  ('echo "\\"; psql -l; echo \\""', False)]:
                with self.subTest(command=command):
                    marker.unlink(missing_ok=True)
                    subprocess.run(['bash', '-c', command], cwd=scratch, env=env, capture_output=True, timeout=30)
                    self.assertEqual(marker.exists(), runs)


class ExpandedCommandWordTests(unittest.TestCase):
    def test_a_command_word_with_an_expansion_is_refused_in_and_outside_a_project(self):
        # S3: whatever the text names, the reason names the word and how to rewrite the line.
        for command, word in EXPANDED:
            for cwd in (INSIDE, OUTSIDE):
                with self.subTest(command=command, cwd=cwd):
                    result = check(command, cwd)
                    self.assertEqual((result['decision'], result['reason'], result['note'], result['operation']),
                                     ('deny', guard.word_refusal(word), None, None))

    def test_the_refusal_reads_as_written(self):
        self.assertEqual(check('$CMD -l'), denied(
            'oasis guard check cannot tell which program the command word $CMD runs: it is an expansion (a variable, '
            'a substitution, a glob or a brace expansion), so the text does not show what runs; nothing ran. Name the '
            'program literally (`psql`, `/x/oasis`), or assign it literally earlier on the same line (`O=/x/oasis; $O '
            'status` is read as `/x/oasis status`), or ask the user to run it.'))

    def test_a_line_already_denied_keeps_its_reason(self):
        self.assertEqual(check('psql -l; $CMD'), check('psql -l'))
        self.assertEqual(check('$HOME/.agents/skills/oasis/tools/menu')['reason'], bash.block_reason('menu', ''))

    def test_a_variable_a_literal_assignment_on_the_line_tells_is_read(self):
        # S3, both directions: the line is judged as the one with the value written in.
        pairs = (
            ('x=psql; $x -l', 'psql -l'),
            ('x=psql && $x -l', 'psql -l'),
            ('x=psql\n"$x" -l', 'psql -l'),
            ("x='psql'; ${x} -l", 'psql -l'),
            ('x=psql; ( $x -l )', 'psql -l'),
            ('a=1 x=psql; sudo $x -l', 'psql -l'),
            ('O=/x/oasis; $O drop-database y', '/x/oasis drop-database y'),
            ('O=/x/oasis; "$O" --project /work/shop stop --postgres', '/x/oasis --project /work/shop stop --postgres'),
            ('O=/x/oasis; $O status', '/x/oasis status'),
            ('x=/x/oasis\n$x stop --postgres', '/x/oasis stop --postgres'),  # x in /x/ is no use of the variable
            ('y=1 x=psql; $x -l', 'psql -l'),
            ('x=ls; $x -la', 'ls -la'),
        )
        for command, written in pairs:
            for cwd in (INSIDE, OUTSIDE):
                with self.subTest(command=command, cwd=cwd):
                    self.assertEqual(check(command, cwd), check(written, cwd))
        self.assertEqual(check('O=/x/oasis; $O drop-database y')['decision'], 'ask')
        self.assertEqual(check('x=psql; $x -l', OUTSIDE)['programs'], ['psql'])

    def test_a_variable_the_line_does_not_tell_for_certain_is_refused(self):
        for command, word in UNCERTAIN:
            for cwd in (INSIDE, OUTSIDE):
                with self.subTest(command=command, cwd=cwd):
                    self.assertEqual(check(command, cwd)['reason'], guard.word_refusal(word))


class UnreadableLineTests(unittest.TestCase):
    def test_a_line_it_cannot_read_that_names_something_protected_is_denied(self):
        # S1, in an Odoo project and outside one: the construct and the name, and how to rewrite it.
        for command, construct, name in UNREADABLE:
            for cwd in (INSIDE, OUTSIDE):
                with self.subTest(command=command, cwd=cwd):
                    result = check(command, cwd)
                    self.assertEqual((result['decision'], result['reason'], result['note'], result['operation']),
                                     ('deny', guard.unread_refusal(construct, name), None, None))

    def test_the_refusal_says_what_to_do(self):
        self.assertEqual(check("echo 'psql -l' | sh")['reason'],
                         'oasis guard check cannot read this command with certainty (a shell that reads its commands '
                         'from standard input, a pipe or a process substitution) and it names `psql`; nothing ran. '
                         'Write it as separate commands without that construct, with the program, the oasis command '
                         'and any setting file named literally and run directly (not piped into a shell), or ask the '
                         'user to run it.')

    def test_the_same_constructs_naming_nothing_protected_keep_their_decision(self):
        for command in ('echo hi | sh', 'bash <(echo ls)', 'echo `echo \\`date\\``', 'x=$(case a in a) echo;; esac)',
                        "echo 'ls", 'bash <<E"O"F\nls\nEOF', 'sh -s < script.txt'):
            for cwd in (INSIDE, OUTSIDE):
                with self.subTest(command=command, cwd=cwd):
                    self.assertEqual(check(command, cwd)['decision'], 'allow')

    def test_a_shell_fed_by_a_here_document_it_reads_is_read(self):
        # The classifier reads the body (as before), so the line is not unreadable.
        self.assertEqual(check("bash <<'EOF'\nls\nEOF")['decision'], 'allow')
        self.assertEqual(check("cat <<'EOF' | sh\nls\nEOF")['decision'], 'allow')
        self.assertEqual(check("bash <<'EOF'\npsql -l\nEOF"), check('psql -l'))

    def test_a_path_that_only_contains_a_protected_word_names_nothing(self):
        session = '/home/x/Projects/oasis'
        for command in ('cat /home/x/Projects/oasis/README.md | sh', 'cd /home/x/Projects/oasis && echo hi | sh',
                        'ls /home/x/Projects/oasis/ | sh', 'echo oasis-workspace.toml.bak | sh',
                        'echo /x/psql-notes/a | sh', 'echo tools/stopwatch | sh', 'echo stop | sh'):
            for cwd in (session, INSIDE):
                with self.subTest(command=command, cwd=cwd):
                    self.assertIsNone(guard.protected_name(command, cwd, effects()))
                    self.assertEqual(check(command, cwd)['decision'], 'allow')
        for command, name in (('echo ./oasis status | sh', '`./oasis`'), ('echo /x/oasis | sh', '`/x/oasis`'),
                              ('echo /usr/bin/psql | sh', '`psql`'), ('echo tools/stop | sh', '`tools/stop`'),
                              ('echo create-worktree | sh', '`create-worktree`'),
                              ('echo ~/.config/oasis/config.toml | sh', '`~/.config/oasis/config.toml`')):
            with self.subTest(command=command):
                self.assertEqual(guard.protected_name(command, session, effects()), name)

    def test_ordinary_lines_stay_allowed(self):
        for command in ORDINARY:
            for cwd in (INSIDE, OUTSIDE):
                with self.subTest(command=command, cwd=cwd):
                    result = check(command, cwd)
                    self.assertEqual((result['decision'], result['note']), ('allow', None), result['reason'])

    def test_the_scanner_reads_bash_quoting(self):
        scan = bash.scan
        for text in ORDINARY + MISREAD:
            with self.subTest(text=text):
                self.assertIsNone(scan.first_unreadable(text))
        self.assertEqual(scan.substitution_end('$(echo ")") x', 0), 11)
        self.assertEqual(scan.substitution_end('$(printf "%s" "a)b") x', 0), 20)
        self.assertEqual(scan.substitution_end('$(case a in a) x;; esac)', 0), -1)
        self.assertEqual(scan.first_unreadable('echo $(a'), 'an unterminated $(...)')
        self.assertEqual(scan.first_unreadable('echo "a'), 'an unterminated double quote')
        self.assertEqual(scan.first_unreadable('echo `a'), 'an unterminated backquote')


class VariableTargetTests(unittest.TestCase):
    def test_a_write_to_a_variable_target_asks_when_the_line_names_a_setting_file(self):
        # S4: as any edit of a setting file does, whatever agent_destructive says.
        for command, note in (('f=/x/oasis-workspace.toml; echo y >> "$f"', SETTING),
                              ('f=/x/oasis-workspace.toml; tee -a "$f" < new.toml', SETTING),
                              ('f=../oasis-checkout.toml; sed -i s/a/b/ "$f"', CHECKOUT)):
            with self.subTest(command=command):
                result = check(command)
                self.assertEqual(result['decision'], 'ask')
                self.assertEqual([(ask['command'], ask['why'], ask['answer']) for ask in result['asks']],
                                 [('edit', note, 'yes')])
                allowed = guard.check(command, INSIDE, effects(settings={PROJECT: 'allow'}))
                self.assertEqual(allowed['decision'], 'ask')
        self.assertEqual(check('f=/x/oasis-workspace.toml; echo y >> "$f"')['asks'][0]['label'], 'editing $f')

    def test_a_write_to_a_variable_target_that_names_no_setting_file_keeps_its_decision(self):
        for command in ('f=/x/notes.txt; echo y >> "$f"', 'echo y > "$OUT"', 'tee "$LOG" < in.txt'):
            with self.subTest(command=command):
                self.assertEqual(check(command)['decision'], 'allow')


class GuardCheckEntryPointTests(unittest.TestCase):
    """Through `oasis guard check`, on a synthetic project: the JSON a harness reads."""

    def setUp(self):
        fixture_root = Path(__file__).resolve().parent / 'fixturesroot'
        fixture_root.mkdir(exist_ok=True)
        self.addCleanup(fixture_root.rmdir)
        self.scratch = tempfile.TemporaryDirectory(dir=fixture_root)
        self.addCleanup(self.scratch.cleanup)
        base = Path(self.scratch.name).resolve()
        (base / 'shop/addons').mkdir(parents=True)
        (base / 'shop/oasis-workspace.toml').write_text(
            (ROOT / 'tests/fixture-workspace.toml').read_text(encoding='utf-8'), encoding='utf-8')
        (base / 'plain').mkdir()
        (base / 'home').mkdir()
        self.base = base
        self.env = {**{key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))},
                    'HOME': str(base / 'home'), 'GIT_CEILING_DIRECTORIES': str(base.parent),
                    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'PYTHONDONTWRITEBYTECODE': '1'}

    def decide(self, command: str, cwd: Path) -> dict:
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'oasis'), 'guard', 'check', '--cwd', str(cwd), '-'],
                                input=command, capture_output=True, text=True, env=self.env, cwd=self.base / 'plain',
                                timeout=60)
        self.assertEqual((result.returncode, result.stderr), (0, ''), command)
        return json.loads(result.stdout)

    def test_the_refusals_are_deny_decisions_without_a_note(self):
        for cwd in (self.base / 'shop/addons', self.base / 'plain'):
            with self.subTest(cwd=cwd):
                self.assertEqual(self.decide("echo 'psql -l' | sh", cwd),
                                 denied(guard.unread_refusal(bash.SHELL_INPUT, '`psql`')))
                self.assertEqual(self.decide('p?ql -l', cwd), denied(guard.word_refusal('p?ql')))
                self.assertEqual(self.decide('a[1 2]=x psql -l', cwd)['programs'], ['psql'])
        self.assertEqual(self.decide('x=psql; $x -l', self.base / 'shop/addons')['decision'], 'deny')
        self.assertEqual(self.decide('x=psql; $x -l', self.base / 'plain')['decision'], 'allow')
        self.assertEqual(self.decide(f'f={self.base}/shop/oasis-workspace.toml; echo y >> "$f"',
                                     self.base / 'plain')['decision'], 'ask')


if __name__ == '__main__':
    unittest.main()
