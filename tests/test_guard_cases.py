"""The guard's decisions as a table (v0.37.0 S5): each case is a command, the session it runs in and the decision
written beside it, grouped by the rule of docs/bash-guard.md it shows.

It replaces the comparison with the TypeScript guard of v0.34.0 and its frozen answers. Each expected decision is the
documented rule's and today's (v0.36.0 froze the guard). Cases already in tests/test_guard.py (through `oasis guard
check`), tests/test_guard_unreadable.py (v0.36.0: what the guard cannot read, the misread forms, the variables a line
tells, the gaps closed or refused in v0.36.0) and tests/test_guard_edit.py (`--edit`) are not repeated here.

The sessions are fake facts, decided in process (tools/guard.py check): SESSIONS. A few cases run with the real facts
(git, tools/config.py, the file system) on synthetic projects, and through the real `oasis guard check`
(RealEffectsTests).
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('oasis_guard_cases', ROOT / 'tools/guard.py')
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)
bash = guard.bash

# The fake machine: Odoo projects (by path) and the directories and files that exist. /tmp/scratch/q is a link to
# /work/shop; /work/oasis is an oasis tree (its `oasis` and tools/actions.py exist), outside any project.
PROJECTS = ('/work/shop', '/work/other', '/tmp/scratch/p', '/tmp/scratch/q', '/tmpx/p')
EXISTING = {'/work/shop', '/work/shop/addons', '/work/other', '/srv/plain', '/tmp/scratch/p', '/tmp/scratch/p/addons',
            '/tmp/scratch/q', '/tmpx/p', '/work/oasis', '/work/oasis/tools', '/work/oasis/oasis',
            '/work/oasis/tools/actions.py'}
LINKS = {'/tmp/scratch/q': '/work/shop'}
SCRATCH = {'scratch_allow': '1', 'tmpdir': '/tmp'}  # Gentle Shell started with OASIS_SCRATCH_ALLOW=1, TMPDIR /tmp
# name: (session directory, its facts). agent_destructive is `ask` unless settings say otherwise.
SESSIONS = {
    'shop': ('/work/shop/addons', {}),
    'shop allow': ('/work/shop/addons', {'settings': {'/work/shop': 'allow', '/work/other': 'deny'}}),
    'shop deny': ('/work/shop', {'settings': {'/work/shop': 'deny'}}),
    'plain': ('/srv/plain', {}),
    'plain, CDPATH set': ('/srv/plain', {'environment': {'CDPATH': '/x'}}),
    'oasis tree': ('/work/oasis', {}),
    'scratch': ('/tmp/scratch/p', SCRATCH),
    'scratch, home in tmp': ('/tmp/scratch/p', {**SCRATCH, 'home': '/tmp/u'}),
    'linked': ('/tmp/scratch/q', {}),
}


def fake_effects(home='/home/u', settings=None, environment=None, **scratch) -> guard.Effects:
    def under(path, base):
        return path == base or path.startswith(f'{base}/')

    def exists(path):
        return path in EXISTING or (path.endswith('/.') and path[:-2] in EXISTING)

    def realpath(path):
        if not exists(path):
            raise OSError(f'ENOENT: {path}')
        link = next((source for source in LINKS if under(path, source)), None)
        return path if link is None else LINKS[link] + path[len(link):]
    return guard.Effects(
        home=home, exists=exists, realpath=realpath, workspace_file=lambda cwd: None, environment=environment or {},
        project_root=lambda directory: max((p for p in PROJECTS if under(directory, p)), key=len, default=None),
        agent_destructive=lambda root: (settings or {}).get(root, 'ask'), **scratch)


ROOT_IN_REASON = re.compile(r'`oasis --project (\S+) <command>`')
WORD_IN_REASON = re.compile(r'the command word (.+?) runs: ')
NAME_IN_REASON = re.compile(r'with certainty \((.+)\) and it names (\S+); nothing ran')


def summary(result: dict) -> str:
    """A decision as the table writes it: allow, `ask <what each dialog asks for>`, or why it is denied."""
    decision, note, reason, operation = result['decision'], result['note'], result['reason'], result['operation']
    labels = '; '.join(ask['label'] for ask in result['asks'])
    if decision == 'allow':
        return {'agent_destructive = allow': 'allow (setting)', 'OASIS_SCRATCH_ALLOW = 1': 'allow (scratch)'}.get(
            note, 'allow')
    if decision == 'ask':
        return f'ask {labels}'
    if note == 'agent_destructive = deny':
        source = re.search(r'in the configuration of (\S+);', reason)
        return f"deny (setting{f' of {source.group(1)}' if source else ''}): {labels}"
    if note == 'database name not literal':
        return 'deny (name not literal)'
    if operation and reason == bash.unknown_directory_reason(operation):
        return f'deny {operation} (unknown directory)'
    root = ROOT_IN_REASON.search(reason)
    if operation and root and reason == bash.block_reason(operation, root.group(1)):
        return f'deny {operation} in {root.group(1)}'
    if operation and reason == bash.block_reason(operation, ''):
        return f'deny {operation}'
    word = WORD_IN_REASON.search(reason)
    if word and reason == guard.word_refusal(word.group(1)):
        return f'refuse word {word.group(1)}'
    unread = NAME_IN_REASON.search(reason)
    if unread and reason == guard.unread_refusal(unread.group(1), unread.group(2)):
        return f'refuse unreadable {unread.group(2)}'
    return f'deny: {reason}'


def decide(command: str, session: str) -> str:
    cwd, facts = SESSIONS[session]
    return summary(guard.check(command, cwd, fake_effects(**facts)))


SHOP_WORKSPACE = 'ask editing /work/shop/oasis-workspace.toml'
# rule (docs/bash-guard.md) -> (command, session, decision)
CASES = {
    'Tiers: A runs, B asks, C is denied (menu everywhere; odoo-bin, dropdb and psql in Odoo projects)': (
        ('oasis --project /p status', 'shop', 'allow'),
        ('oasis --project /p stop --postgres', 'shop', 'ask stop --postgres'),
        ('oasis --project /p drop-database cc_dev_x', 'shop', 'ask drop-database cc_dev_x'),
        ('oasis --project /p menu', 'plain', 'deny menu'),
        ('constructor psql -l', 'shop', 'allow'),  # bash runs a program named constructor
    ),
    "Any command's --help or -h alone runs": (
        ('oasis --project /p menu --help', 'plain', 'allow'),
        ('oasis --project /p menu --help --catalog', 'plain', 'deny menu'),
    ),
    "The entry point's command word comes after its own options (--project and its prefixes, --help, --)": (
        ('oasis --proj /p drop-database cc_dev_x', 'shop', 'ask drop-database cc_dev_x'),
        ('oasis -- --project /p drop-database x', 'shop', 'ask drop-database x'),
        ('oasis --p /p -- status create-worktree', 'shop', 'allow'),
        ('oasis --x y create-worktree feat feature/x', 'shop', 'ask create-worktree'),
        ('oasis $CMD', 'shop', 'allow'),
        ('oasis --project=~/p drop-database x', 'shop', 'ask drop-database x'),
        ('oasis --project ~/shop stop --postgres', 'shop', 'ask stop --postgres'),
        ('oasis --foo status create-worktree feat feature/x', 'shop', 'ask create-worktree'),
    ),
    'An argument that is not literal takes the strictest row; a quoted variable that cannot be an option does not': (
        ('oasis --project /p stop {--postgres,}', 'shop', 'ask stop --postgres'),
        ('oasis --project /p trash empty {--confirm,/p}', 'shop', 'ask trash empty --confirm'),
        ('oasis --project /p stop "$x"', 'shop', 'ask stop --postgres'),
        ('oasis create-worktree f b --dry-run $EXTRA', 'shop', 'ask create-worktree'),
        ('oasis --project /p create-worktree "feat_$x" b --dry-run', 'shop', 'allow'),
        ('oasis setup $ARGS', 'shop', 'allow'),
        ('oasis --project /p create-worktree feat b --path "$p" --confirm="$c" --dry-run', 'shop', 'allow'),
        ('oasis --project /p stop "`echo --postgres`"', 'shop', 'ask stop --postgres'),
        ('oasis --project /p trash empty --older-than "$d"', 'shop', 'allow'),
        ('oasis --project /p stop "--$x"', 'shop', 'ask stop --postgres'),
        ('oasis --project /p trash e"$x" --confirm /p', 'shop', 'ask trash empty --confirm'),
        ('oasis --project /p trash empty --confirm "$c"', 'shop', 'ask trash empty --confirm'),
    ),
    'An abbreviated option counts as the full one': (
        ('oasis trash empty --conf /p', 'shop', 'ask trash empty --confirm'),
        ('oasis create-worktree f b --dry', 'shop', 'ask create-worktree'),
    ),
    'A redirection is no argument and hides no program; an escaped one is an argument': (
        ('oasis --project /p drop-database cc_dev_x 2>&1', 'shop', 'ask drop-database cc_dev_x'),
        ('oasis --project /p create-database --plan --json > "$OUT"', 'shop', 'allow'),
        ('2>/dev/null psql -l', 'shop', 'deny psql in /work/shop'),
        ('oasis --project /p trash empty \\> --confirm /p', 'shop', 'ask trash empty --confirm'),
        ('>&2 psql -l', 'shop', 'deny psql in /work/shop'),
        ('>| /tmp/f psql -l', 'shop', 'deny psql in /work/shop'),
        ('A=1 > /tmp/x env B=2 dropdb x', 'shop', 'deny dropdb in /work/shop'),
    ),
    "oasis's tool scripts: the bundle's anywhere, an oasis tree's when the path resolves to it": (
        ('tools/menu', 'shop', 'allow'),
        ('tools/menu', 'oasis tree', 'deny menu'),
        ('~/.agents/skills/oasis/tools/menu', 'plain', 'deny menu'),
        ('tools/stop --postgres', 'shop', 'allow'),
        ('/work/oasis/tools/stop --postgres', 'plain', 'ask stop --postgres'),
        ('tools/create-worktree feat x', 'shop', 'ask create-worktree'),
        ('python3 tools/dev_users.py x', 'shop', 'ask create-database'),
        ('cd $(mktemp -d) && tools/menu', 'oasis tree', 'deny menu'),
        ('cd $DIR && tools/menu', 'shop', 'allow'),
        ('$HOME/.agents/skills/odoo19/tools/actions.py --catalog', 'shop', 'allow'),
    ),
    'Wrappers, eval and shells run the command they are given': (
        ('timeout 60 oasis --project /p menu', 'plain', 'deny menu'),
        ('nohup psql -l &', 'shop', 'deny psql in /work/shop'),
        ('sudo -u postgres psql -l', 'shop', 'deny psql in /work/shop'),
        ('xargs -n 1 psql -l', 'shop', 'deny psql in /work/shop'),
        ("find . -name '*.sql' -exec psql -f {} \\;", 'shop', 'deny psql in /work/shop'),
        ('docker compose run db psql -l', 'shop', 'deny psql in /work/shop'),
        ('.venv/bin/python -B ../odoo/odoo-bin -i coffee', 'shop', 'deny odoo-bin in /work/shop'),
        ("eval 'dropdb x'", 'shop', 'deny dropdb in /work/shop'),
        ("bash -c 'psql -l'", 'shop', 'deny psql in /work/shop'),
        ("echo 'psql -l'", 'shop', 'allow'),
        ('command -v psql', 'shop', 'allow'),
        ('docker compose stop db', 'shop', 'allow'),
        ('command -pv cd && oasis stop --postgres', 'shop', 'ask stop --postgres'),
        ('docker exec -it corpus-db dropdb -U odoo x', 'shop', 'deny dropdb in /work/shop'),
        ('timeout 5 xargs oasis --project /p stop "cc_$x"', 'shop', 'ask stop --postgres'),
        ('command -V odoo-bin', 'shop', 'allow'),
        ("sh -ec 'dropdb x'", 'shop', 'deny dropdb in /work/shop'),
    ),
    'A heredoc body is checked only when a command on its opening line runs what it reads': (
        ("git commit -F - <<'EOF'\npsql -l\nEOF", 'shop', 'allow'),
        ('cat <<-\tEOF\n\tpsql\n\tEOF', 'shop', 'allow'),
        ("cat <<'EOF' |\npsql -l\nEOF\nsh", 'shop', 'deny psql in /work/shop'),
        ("xargs -I{} {} <<'EOF'\npsql -l\nEOF", 'shop', 'deny psql in /work/shop'),
        ('if true; then eval "$(cat)"; fi <<\'EOF\'\ndropdb x\nEOF', 'shop', 'deny dropdb in /work/shop'),
        ("source /dev/stdin <<'EOF'\ndropdb x\nEOF", 'plain', 'deny dropdb (unknown directory)'),
        ("time su postgres <<'EOF'\ndropdb x\nEOF", 'plain', 'allow'),
        ('git commit -m "fix ssh" -F - <<\'EOF\'\ndropdb x\nEOF', 'shop', 'allow'),
        ("cat <<'EOF' \\\n| sh\npsql -l\nEOF", 'oasis tree', 'allow'),
        ("bash \\\n<<'EOF'\npsql -l\nEOF", 'shop', 'deny psql in /work/shop'),
        ("podman exec -i db bash <<'EOF'\ndropdb x\nEOF", 'shop', 'deny dropdb in /work/shop'),
        ("cat <<-EOF\n\tx\n\tEOF\necho 'psql", 'shop', 'refuse unreadable `psql`'),
    ),
    'A substitution is judged as a command; a line already denied keeps its reason': (
        ("echo hi;# don't\necho $(psql -l)", 'shop', 'deny psql in /work/shop'),
        ('echo `psql', 'shop', 'deny psql in /work/shop'),
        ('cat <<EOF\n$(psql)\nEOF ', 'plain', 'deny psql (unknown directory)'),
        ('echo a\\ #$(psql -l)', 'shop', 'deny psql in /work/shop'),
        ('echo $(psql', 'shop', 'refuse unreadable `psql`'),
        ('echo "it\'s $(dropdb x)"', 'shop', 'deny dropdb in /work/shop'),
        ("true &&# don't\necho $(dropdb x)", 'plain', 'allow'),
    ),
    'A command is judged in the directory it runs in; one the text does not tell may be a project': (
        ('pushd +1 && psql -l', 'plain', 'deny psql (unknown directory)'),
        ('cd dev && PGPASSWORD=x psql -h localhost', 'plain, CDPATH set', 'deny psql (unknown directory)'),
        ('cd ./dev && psql -l', 'plain, CDPATH set', 'allow'),
        ('f(){ psql -l; }', 'plain', 'deny psql (unknown directory)'),
        ('command cd -- -v && oasis stop --postgres', 'shop', 'ask stop --postgres'),
        ('cd /a/b/../../.. && oasis stop --postgres', 'shop', 'ask stop --postgres'),
        ('ls; sudo -u postgres dropdb x', 'oasis tree', 'allow'),
        ('. ./go.sh; oasis stop --postgres', 'shop', 'ask stop --postgres'),
        ('env --chdir=/work/other oasis stop --postgres', 'shop', 'ask stop --postgres'),
        ('env --chdir /work/other A=1 oasis stop --postgres', 'shop', 'ask stop --postgres'),
        ('builtin cd /work/other && echo $(oasis stop --postgres)', 'shop', 'ask stop --postgres'),
    ),
    "agent_destructive: the stricter of the session's project and the target; an unknown target counts as ask": (
        ('cd /work/other && oasis stop --postgres', 'shop allow', 'deny (setting of /work/other): stop --postgres'),
        ('OASIS_PROJECT_ROOT=/work/other ~/.agents/skills/oasis/tools/stop --postgres', 'shop allow',
         'deny (setting of /work/other): stop --postgres'),
        ('oasis --project "$DIR" stop --postgres', 'shop allow', 'ask stop --postgres'),
        ('oasis --project /srv/plain stop --postgres', 'shop allow', 'ask stop --postgres'),
        ('cd; oasis stop --postgres', 'shop allow', 'ask stop --postgres'),  # cd alone: the home, in no project
        ('[ -d addons ] && oasis stop --postgres', 'shop allow', 'allow (setting)'),
        ('OASIS_PROJECT_ROOT= ODOO19_PROJECT_ROOT=/work/other '
         'bash ~/.agents/skills/oasis/tools/trash empty --confirm /p', 'shop allow',
         'ask trash empty --confirm'),
    ),
    'A write to a setting file asks: a redirection, tee, sed -i, cp or mv onto it, through the real path too': (
        ('sed --in-place s/a/b/ ../oasis-workspace.toml', 'shop', SHOP_WORKSPACE),
        ('echo x >&../oasis-workspace.toml', 'shop', SHOP_WORKSPACE),
        ('echo x >\n../oasis-workspace.toml', 'shop', SHOP_WORKSPACE),  # bash refuses the line; the guard asks
        ('cp -t.. new/oasis-workspace.toml', 'shop', SHOP_WORKSPACE),
        ('echo x > /work/shop/oasis-workspace.toml', 'linked', SHOP_WORKSPACE),  # the session's real path
        ('echo x > ../oasis-checkout.toml', 'shop', 'ask editing /work/shop/oasis-checkout.toml'),
        ('echo x > oasis-checkout.toml', 'shop', 'allow'),  # below a checkout's root it is never read
        ('echo x > ~/.config/oasis/config.toml', 'plain', 'ask editing /home/u/.config/oasis/config.toml'),
        ('cp other.toml "$XDG_CONFIG_HOME"/oasis/config.toml', 'shop allow',
         'ask editing $XDG_CONFIG_HOME/oasis/config.toml'),
        ('echo x > "$ROOT"/oasis-checkout.toml', 'shop', 'ask editing $ROOT/oasis-checkout.toml'),
        ('cp -t /work /tmp/oasis-workspace.toml', 'shop', 'ask editing /work/oasis-workspace.toml'),
    ),
    'Scratch projects run an ask command without a dialog only when every project is under the temporary directory': (
        ('oasis --project /tmp/scratch/p stop --postgres', 'scratch', 'allow (scratch)'),
        ('cd /tmp/scratch/p && oasis stop --postgres', 'scratch', 'allow (scratch)'),
        ('oasis --project /tmp/scratch/q stop --postgres', 'scratch', 'ask stop --postgres'),  # links to /work/shop
        ('oasis --project /tmpx/p stop --postgres', 'scratch', 'ask stop --postgres'),
        ('oasis --project /tmp/scratch/p stop --postgres', 'scratch, home in tmp', 'ask stop --postgres'),
        ('cd /tmp/scratch/p/typo && oasis --project /tmp/scratch/p stop --postgres', 'scratch', 'ask stop --postgres'),
        ('echo | cat; cd /tmp/scratch/p && oasis stop --postgres', 'scratch', 'ask stop --postgres'),
        ('CDPATH=/x; cd addons && oasis stop --postgres', 'scratch', 'ask stop --postgres'),
    ),
}

# Forms bash runs that the guard does not catch (docs/bash-guard.md "What it does not catch"): pinned with what the
# classifier finds today, so a change to any of them shows up here.
KNOWN_GAPS = (
    'coproc psql -l', 'env -S "psql -l"', 'strace psql -l', 'flock /tmp/l psql -l', 'chrt 1 psql -l',
    'unbuffer psql -l', 'firejail psql -l', 'systemd-run psql -l', 'chroot / psql -l', 'runuser -u u psql -l',
    'script -c "psql -l"', 'python3 tools/adopt_database.py x', 'python3 tools/copy_database.py a b',
    'python3 tools/trash.py purge',
    # Text a shell runs that the line builds without naming it (v0.36.0 S1 needs the name in the text).
    "printf 'ps%sl -l' q | sh",
    # A directory part the line does not tell is not split (v0.36.0 L7): bash runs psql when f holds `psql -l /x`.
    'S=$(cat f); $S/oasis',
)


class GuardCaseTests(unittest.TestCase):
    def test_each_case_decides_as_written(self):
        for rule, cases in CASES.items():
            for command, session, expected in cases:
                with self.subTest(rule=rule, command=command, session=session):
                    self.assertEqual(decide(command, session), expected)

    def test_the_documented_gaps_are_what_the_classifier_finds_today(self):
        for command in KNOWN_GAPS:
            with self.subTest(command=command):
                result = bash.classify_bash(command)
                self.assertEqual((result['programs'], result['asks']), ([], []))
        # The same programs written plainly are caught: the gap is the form. A shell's input that names what it runs
        # is refused (v0.36.0 S1); one that builds the name runs.
        self.assertEqual(decide('psql -l', 'shop'), 'deny psql in /work/shop')
        self.assertEqual(decide("printf 'psql -l' | sh", 'shop'), 'refuse unreadable `psql`')
        self.assertEqual(decide("printf 'ps%sl -l' q | sh", 'shop'), 'allow')


class RealEffectsTests(unittest.TestCase):
    """The facts the guard reads on a machine (git, tools/config.py, the file system), on synthetic projects under
    tests/fixturesroot: shop says allow, other deny (a git checkout), bad an invalid value, tmp/scratch/p nothing."""

    def setUp(self):
        fixture_root = Path(__file__).resolve().parent / 'fixturesroot'
        fixture_root.mkdir(exist_ok=True)
        self.addCleanup(fixture_root.rmdir)
        scratch = tempfile.TemporaryDirectory(dir=fixture_root)
        self.addCleanup(scratch.cleanup)
        self.base = base = Path(scratch.name).resolve()
        self.env = {**{key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))},
                    'HOME': str(base / 'home'), 'GIT_CEILING_DIRECTORIES': str(base.parent),
                    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
        workspace = (ROOT / 'tests/fixture-workspace.toml').read_text(encoding='utf-8')
        for name, setting in (('shop', 'allow'), ('other', 'deny'), ('bad', 'maybe'), ('tmp/scratch/p', None)):
            (base / name / 'addons').mkdir(parents=True)
            (base / name / 'oasis-workspace.toml').write_text(workspace if setting is None else workspace.replace(
                'workspace_version = 3\n', f"workspace_version = 3\n\n[tooling]\nagent_destructive = '{setting}'\n"),
                encoding='utf-8')
        subprocess.run(['git', 'init', '-q', str(base / 'other')], check=True, env=self.env, timeout=60)
        (base / 'home').mkdir()
        (base / 'plain').mkdir()

    def test_the_decision_reads_the_real_facts(self):
        base = self.base
        cases = (
            ('oasis stop --postgres', 'shop/addons', None, 'allow (setting)'),
            (f'cd {base}/other && oasis stop --postgres', 'shop/addons', None,
             f'deny (setting of {base}/other): stop --postgres'),
            ('psql -l', 'other/addons', None, f'deny psql in {base}/other'),  # the git checkout's root
            (f'oasis --project {base}/bad stop --postgres', 'plain', None, 'ask stop --postgres'),  # unreadable: ask
            (f'oasis --project {base}/shop stop --postgres', 'tmp/scratch/p', base / 'tmp', 'ask stop --postgres'),
        )
        with mock.patch.dict(os.environ, self.env, clear=True):
            for command, session, scratch, expected in cases:
                with self.subTest(command=command, session=session):
                    effects = guard.real_effects(None if scratch is None else str(scratch))
                    self.assertEqual(summary(guard.check(command, str(base / session), effects)), expected)

    def test_oasis_guard_check_prints_the_decision(self):
        base = self.base
        cases = (('git status', 'allow'), ('psql -l', f'deny psql in {base}/shop/addons'),
                 ('oasis --project /p menu', 'deny menu'), (f'oasis --project {base}/shop stop --postgres',
                                                            'allow (setting)'),
                 (f'cd {base}/other && oasis drop-database cc_dev_x --confirm cc_dev_x',
                  f'deny (setting of {base}/other): drop-database cc_dev_x'),
                 ('oasis drop-database "$DB"', 'allow (setting)'),
                 ('echo x > ../oasis-workspace.toml', f'ask editing {base}/shop/oasis-workspace.toml'))
        for command, expected in cases:
            with self.subTest(command=command):
                result = subprocess.run([sys.executable, '-B', str(ROOT / 'oasis'), 'guard', 'check', '--cwd',
                                         str(base / 'shop/addons'), command], capture_output=True, text=True,
                                        env=self.env, cwd=base / 'plain', timeout=60)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertEqual(summary(json.loads(result.stdout)), expected)


if __name__ == '__main__':
    unittest.main()
