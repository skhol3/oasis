#!/usr/bin/env python3
"""oasis guard check (v0.34.0 S1): the decision a harness guard applies to a shell command its agent is about to run.

It classifies the command (tools/guard_bash.py, from the policy table tools/policy.py), derives the project facts
the way the adapter's guard did before it (its gate: the checkout root of the directory the
command runs in, [tooling].agent_destructive through tools/config.py, the setting files), and prints one JSON
decision: `allow`, `ask` (a person confirms it first) or `deny`. It runs no command, needs no database and works
from any directory. Only what the harness knows comes as options: the directory (`--cwd`) and, when its user started
it with OASIS_SCRATCH_ALLOW=1, its temporary directory (`--scratch-dir`). Whether the harness can show a dialog is
its own: an `ask` it cannot show is a refusal (docs/agent-contract.md "oasis guard check").

`--edit <absolute path>` (v0.35.0 S1) classifies an agent's file edit or write of that path instead, with the rules
an adapter's edit and write gate applied before v0.35.0 (check_edit): the same decision as a bash write to it.
"""
import functools
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

# No dataclasses or subprocess at start (tools/guard_bash.py): config.py and git load only when a decision
# needs a project.
_spec = importlib.util.spec_from_file_location('oasis_siblings', Path(__file__).with_name('siblings.py'))
_spec.loader.exec_module(siblings := importlib.util.module_from_spec(_spec))
bash = siblings.load('guard_bash', 'oasis_guard_bash')
scan = bash.scan

WORKSPACE_NAME = 'oasis-workspace.toml'
CHECKOUT_NAME = 'oasis-checkout.toml'
AGENT_DESTRUCTIVE = ('ask', 'deny', 'allow')
STRICTNESS = {'allow': 0, 'ask': 1, 'deny': 2}
SETTING_NAMES = frozenset((WORKSPACE_NAME,))
MACHINE_TAIL = 'oasis/config.toml'
NOTE = ' (it holds [tooling].agent_destructive)'
MACHINE_NOTE = ' (the machine file: setup copies its Odoo source paths into a converted workspace file)'
CHECKOUT_NOTE = ' (it sets checkout_slug, the database namespace, and the environment)'
ROOT_VARIABLE = re.compile(r'\bOASIS_PROJECT_ROOT\b', re.ASCII)
CDPATH = re.compile(r'\bCDPATH\b', re.ASCII)
GIT_TIMEOUT_SECONDS = 15
# The adapter's plainLine: CSI and OSC sequences, then any other control character (tabs become spaces first).
ESCAPES = re.compile('\x1b\\[[0-?]*[ -/]*[@-~]|\x1b\\][^\x07\x1b]*(?:\x07|\x1b\\\\)?')
CONTROLS = re.compile('[\x00-\x1f\x7f-\x9f]')
USAGE = 'guard check [--cwd <absolute directory>] [--scratch-dir <absolute directory>] (<command> | -)'
EDIT_USAGE = 'guard check [--cwd <absolute directory>] [--scratch-dir <absolute directory>] --edit <absolute path>'


def plain_line(line: str) -> str:
    return CONTROLS.sub('', ESCAPES.sub('', line).replace('\t', '    '))


def shown(command: str) -> str:
    """The command without terminal control sequences, line by line, as the adapter shows and reads it."""
    return '\n'.join(plain_line(line) for line in command.split('\n'))


def home_directory() -> str:
    """os.homedir(): HOME when set, else the user's entry."""
    home = os.environ.get('HOME', '')
    if home:
        return home
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_dir
    except (ImportError, KeyError, OSError):
        return ''


# ---------------------------------------------------------------------------------------------------------------
# Project facts as the adapter finds them (its findProjectRoot, findWorkspaceFile, linkedWorktree, machineFile).

def _real(path: str) -> str:
    try:
        return os.path.realpath(path, strict=True)
    except (OSError, ValueError):
        return bash.resolve(path)


def _ancestors(start: str) -> list[str]:
    directories = []
    current = bash.resolve(start)
    while True:
        directories.append(current)
        parent = bash.dirname(current)
        if parent == current:
            return directories
        current = parent


def _exists(path: str) -> bool:
    try:
        return os.path.exists(path)
    except (OSError, ValueError):
        return False


def _nearest_workspace(start: str) -> str | None:
    for directory in _ancestors(start):
        candidate = bash.join(directory, WORKSPACE_NAME)
        if _exists(candidate):
            return candidate
    return None


def _read_text(path: str) -> str | None:
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            return handle.read()
    except (OSError, ValueError):
        return None


GITDIR = re.compile('(?:^|(?<=[\n\r\u2028\u2029]))gitdir: ([^\n\r\u2028\u2029]+)(?=[\n\r\u2028\u2029]|\\Z)')


def linked_worktree(start: str) -> tuple[str, str] | None:
    """(top level, main checkout) of the linked git worktree holding start, read from its `.git` file."""
    entry = None
    for directory in _ancestors(_real(start)):
        if _exists(bash.join(directory, '.git')):
            entry = bash.join(directory, '.git')
            break
    if entry is None:
        return None
    try:
        if not os.path.isfile(entry):
            return None
    except (OSError, ValueError):
        return None
    pointer = GITDIR.search(_read_text(entry) or '')
    if not pointer:
        return None
    git_dir = bash.resolve(bash.dirname(entry), bash.js_trim(pointer.group(1)))
    common = _read_text(bash.join(git_dir, 'commondir'))
    if common is None or not bash.js_trim(common):
        return None
    return bash.dirname(entry), _real(bash.dirname(bash.resolve(git_dir, bash.js_trim(common))))


def find_workspace_file(start: str) -> str | None:
    nearest = _nearest_workspace(start)
    if nearest:
        return nearest
    linked = linked_worktree(start)
    return _nearest_workspace(linked[1]) if linked else None


def machine_file(environment, home: str) -> str:
    configured = environment.get('XDG_CONFIG_HOME') or ''
    return bash.join(configured if configured.startswith('/') else bash.join(home, '.config'), 'oasis', 'config.toml')


def _nearest_holding(name: str, start: str, last: str | None = None) -> str | None:
    for directory in _ancestors(start):
        if _exists(bash.join(directory, name)):
            return directory
        if directory == last:
            break
    return None


def _inside(base: str, path: str) -> bool:
    return base == '/' or path == base or path.startswith(base + '/')


def find_project_root(start: str, git_top_level) -> str | None:
    """The checkout root of start (the adapter's findProjectRoot), None outside an Odoo project."""
    fallback = _real(start)
    workspace = _nearest_workspace(fallback)
    if not workspace:
        linked = linked_worktree(fallback)
        return linked[0] if linked and _nearest_workspace(linked[1]) else None
    base = _real(bash.dirname(workspace))
    top = git_top_level(fallback)
    if not top:
        return _nearest_holding('.git', fallback, base) or fallback
    checkout = _real(top)
    return checkout if _inside(base, checkout) else (_nearest_holding('.git', fallback, base) or fallback)


def git_top_level(start: str) -> str | None:
    import subprocess
    try:
        result = subprocess.run(['git', '-C', start, 'rev-parse', '--show-toplevel'], cwd=start, text=True,
                                capture_output=True, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return (result.returncode == 0 and bash.js_trim(result.stdout)) or None


# ---------------------------------------------------------------------------------------------------------------
# The facts (the adapter's GateEffects): the real ones, or a test's.

class Effects:
    """What the decision reads (the adapter's GateEffects): home, exists(path), project_root(directory) (None
    outside an Odoo project), agent_destructive(root) (None when unreadable), realpath(path) (raises when missing),
    workspace_file(cwd), the environment (XDG_CONFIG_HOME, CDPATH), scratch_allow ('1' or None) and tmpdir."""

    def __init__(self, home, exists, project_root, agent_destructive, realpath=None, workspace_file=None,
                 environment=None, scratch_allow=None, tmpdir=None):
        self.home, self.exists, self.project_root, self.agent_destructive = home, exists, project_root, agent_destructive
        self.realpath, self.workspace_file, self.scratch_allow, self.tmpdir = realpath, workspace_file, scratch_allow, tmpdir
        self.environment = {} if environment is None else environment


@functools.cache
def _config():
    """tools/config.py, loaded when an ask command needs a project's setting."""
    return siblings.load('config', 'oasis_config')


def configured_agent_destructive(root: str) -> str | None:
    """AGENT_DESTRUCTIVE of tools/config.py for root; None when the configuration cannot be read, also when root is
    no existing directory (the adapter runs config.py there, which then cannot start)."""
    if not os.path.isdir(root):
        return None
    try:
        return _config().load(Path(root).resolve()).get('AGENT_DESTRUCTIVE')
    except (Exception, SystemExit):
        return None


def real_effects(scratch_dir: str | None) -> Effects:
    """The facts of this machine, read as the adapter reads them (git, config.py, the file system)."""
    tops: dict[str, str] = {}

    def top_level(start):
        if start not in tops:
            top = git_top_level(start)
            if not top:
                return None
            tops[start] = top
        return tops[start]

    def realpath(path):
        return os.path.realpath(path, strict=True)

    return Effects(home=home_directory(), exists=_exists, project_root=lambda cwd: find_project_root(cwd, top_level),
                   agent_destructive=configured_agent_destructive, realpath=realpath,
                   workspace_file=find_workspace_file, environment=os.environ,
                   scratch_allow='1' if scratch_dir is not None else None, tmpdir=scratch_dir)


# ---------------------------------------------------------------------------------------------------------------
# The decision (the adapter's agentGate and asker, without the dialog).

def label(action: dict) -> str:
    """The ask command as a person reads it (the adapter's label; a name that is not literal reads `null`)."""
    if action['command'] == 'edit':
        return f"editing {action['file']}"
    if action['command'] == 'drop-database':
        return f"drop-database {'null' if action['database'] is None else action['database']}"
    return action['command']


def expected(action: dict) -> str:
    return action['database'] if action['command'] == 'drop-database' and action['database'] is not None else 'yes'


def outcome(action: dict) -> tuple[str, str]:
    return ('nothing changed', 'make the change') if action['command'] == 'edit' else ('nothing ran', 'run it')


def setting(value) -> str:
    return value if value in AGENT_DESTRUCTIVE else 'ask'


def real_of(effects: Effects):
    def real(path):
        if not effects.realpath:
            return path
        try:
            return effects.realpath(path)
        except Exception:
            try:
                return bash.join(effects.realpath(bash.dirname(path)), bash.posix_basename(path))
            except Exception:
                return path
    return real


def strictest_mode(effects: Effects, asks: list[dict], root, text: str) -> tuple[str, str | None]:
    read: dict[str, str] = {}

    def mode_of(project):
        if project not in read:
            read[project] = setting(effects.agent_destructive(project))
        return read[project]
    mode = mode_of(root) if root else 'ask'
    source = None
    unknown_root = bool(ROOT_VARIABLE.search(text))
    for action in asks:
        if action['command'] == 'edit':
            continue
        target = action.get('project', bash.UNDEFINED)
        if target is bash.UNDEFINED:
            if not unknown_root:
                continue
            target = None
        project = None if target is None else effects.project_root(target)
        if project is not None and project == root:
            continue
        candidate = 'ask' if project is None else mode_of(project)
        if STRICTNESS[candidate] > STRICTNESS[mode]:
            mode = candidate
            source = project
    return mode, source


def scratch_area(effects: Effects) -> str | None:
    given = effects.tmpdir
    if not (given or '').startswith('/') or not effects.home.startswith('/'):
        return None
    real = real_of(effects)

    def trimmed(path):
        return re.sub(r'/+\Z', '', bash.normalize(real(path)))
    tmp = trimmed(given)
    home = trimmed(effects.home)
    if not tmp.startswith('/'):
        return None
    return None if home == tmp or home.startswith(f'{tmp}/') else tmp


def scratch_only(effects: Effects, asks: list[dict], root, text: str, directories) -> bool:
    if effects.scratch_allow != '1' or directories is None or not directories.followed:
        return False
    if any(action['command'] == 'edit' for action in asks):
        return False
    tmp = scratch_area(effects)
    if tmp is None:
        return False
    cdpath = effects.environment.get('CDPATH')
    if directories.searched and (cdpath or CDPATH.search(text)):
        return False

    def directory(path):
        return effects.exists(re.sub(r'/+\Z', '', path) + '/.')
    if not all(target is not None and directory(target) for target in directories.targets):
        return False
    real = real_of(effects)
    projects = [] if root is None else [root]
    unknown_root = bool(ROOT_VARIABLE.search(text))
    for action in asks:
        target = action.get('project', bash.UNDEFINED)
        if target is bash.UNDEFINED:
            if unknown_root or root is None:
                return False
            project = root
        else:
            if target is None or not directory(target):
                return False
            project = effects.project_root(target)
        if project is None:
            return False
        projects.append(project)
    return all(bash.normalize(real(project)).startswith(f'{tmp}/') for project in projects)


def machine_files(effects: Effects) -> set[str]:
    real = real_of(effects)
    files = [machine_file(effects.environment, effects.home), machine_file({}, effects.home)]
    return {path for file in files for path in (bash.normalize(file), real(file))}


def setting_name(word: str) -> str | None:
    """The setting file a word names by its name, whatever its directory: WORKSPACE_NAME or CHECKOUT_NAME (its last
    part), MACHINE_TAIL (its last two parts), else None."""
    name = bash.posix_basename(word)
    if name in SETTING_NAMES or name == CHECKOUT_NAME:
        return name
    return MACHINE_TAIL if word == MACHINE_TAIL or word.endswith(f'/{MACHINE_TAIL}') else None


def not_literal(word: str) -> bool:
    """Whether a word holds an expansion (a variable, a substitution, a glob): its value is not in the text."""
    return bool(bash.NOT_LITERAL.search(word) or bash.SUBSTITUTED.search(word))


def setting_files(effects: Effects, cwd: str, named: str | None = None):
    """The setting file a write reaches from a session in cwd (the adapter's settingFiles), computed when first
    asked: most commands write no file. named: the setting file the command's text names (named_setting); a write
    to a target the text does not tell (`> "$f"`) then reaches it too (v0.36.0 S4)."""
    known = {}

    def facts():
        if not known:
            real = real_of(effects)
            exact = machine_files(effects)
            governed = (effects.workspace_file or find_workspace_file)(cwd)
            if governed:
                exact.update((bash.normalize(governed), real(governed)))
            governing = set()
            for start in (bash.normalize(cwd), real(cwd)):
                directory = start
                while True:
                    governing.add(directory)
                    if directory == bash.dirname(directory):
                        break
                    directory = bash.dirname(directory)
            known.update(real=real, exact=exact, governing=governing)
        return known

    def setting_file(path, word):
        if path is None:
            # A last part spelled out tells the file's name whatever its directory is; the machine file's is common.
            last = bash.posix_basename(word)
            unknown = not_literal(last) or last == bash.posix_basename(MACHINE_TAIL)
            return word if setting_name(word) or (named is not None and not_literal(word) and unknown) else None
        found = facts()
        candidates = [path, found['real'](path)]
        for candidate in candidates:
            if candidate in found['exact']:
                return candidate
            if bash.posix_basename(candidate) in SETTING_NAMES and bash.dirname(candidate) in found['governing']:
                return candidate
        return next((candidate for candidate in candidates if bash.posix_basename(candidate) == CHECKOUT_NAME), None)
    return setting_file


def checkout_files(effects: Effects, asks: list[dict]) -> list[dict]:
    real = real_of(effects)
    kept = []
    for action in asks:
        if (action['command'] == 'edit' and action['file'].startswith('/')
                and bash.posix_basename(action['file']) == CHECKOUT_NAME):
            dirs = list(dict.fromkeys((bash.dirname(action['file']), bash.dirname(real(action['file'])))))
            root = False
            for directory in dirs:
                found = effects.project_root(directory)
                if found is not None and (found == directory or found == real(directory)):
                    root = True
            if not root:
                continue
        kept.append(action)
    return kept


def operation(action: dict) -> str:
    return bash.EDIT_SETTING if action['command'] == 'edit' else action['command']


def decision(kind: str, reason: str, *, operation_name=None, program=None, programs=(), asks=(), note=None) -> dict:
    return {'decision': kind, 'reason': reason, 'operation': operation_name, 'program': program,
            'programs': list(programs), 'asks': list(asks), 'note': note}


def ask_entry(action: dict, machine: set[str], named: str | None = None) -> dict:
    """An ask action with what a dialog shows: the operation, the answer that allows it, its label and its note. A
    write to a target the text does not tell gets the note of the setting file the text names (named)."""
    file = action.get('file', '')
    if action['command'] == 'edit' and named is not None and not file.startswith('/') and not_literal(file) \
            and setting_name(file) is None:
        file = named
    if action['command'] != 'edit':
        why = ''
    elif file in machine or (not file.startswith('/') and file.endswith(MACHINE_TAIL)):
        why = MACHINE_NOTE
    elif bash.posix_basename(file) == CHECKOUT_NAME:
        why = CHECKOUT_NOTE
    else:
        why = NOTE
    nothing, user = outcome(action)
    return {**action, 'operation': operation(action), 'label': label(action), 'answer': expected(action),
            'why': why, 'nothing': nothing, 'user': user}


def program_directories(effects: Effects, cwd: str, command: str, programs: list[str], places: list):
    """From a session outside any Odoo project, where its odoo-bin, dropdb and psql run (v0.35.0 S5): the first one
    that runs in a project, or in a directory the command does not tell, as {'program', 'reason'}; else the distinct
    directories they run in, the session's as cwd. A directory is unknown when the classifier lost it (`cd "$DIR"`,
    `popd`, `builtin cd`, `eval`, `source`, a command word that is not literal, a substitution on a line that changes
    directory) or bash may look its relative cd up in CDPATH (set, or named on the line): fail-safe, it may be a
    project, as an ask command's unknown target counts as `ask`."""
    session = bash.normalize(cwd)
    cdpath = bool(effects.environment.get('CDPATH') or CDPATH.search(shown(command)))
    seen: list[str] = []
    for program, place in zip(programs, places):
        if bash.blocked_everywhere(program):
            continue
        directory, searched = (cwd, False) if place is bash.UNDEFINED else place
        if directory is None or (searched and cdpath):
            return {'program': program, 'reason': bash.unknown_directory_reason(program)}
        if bash.normalize(directory) == session:
            directory = cwd
        else:
            project = effects.project_root(directory)
            if project:
                return {'program': program, 'reason': bash.block_reason(program, project)}
        if directory not in seen:
            seen.append(directory)
    return seen


# ---------------------------------------------------------------------------------------------------------------
# What the guard cannot read (v0.36.0 S1, S3): a refusal the agent can act on.

# The oasis tool scripts a line names as `tools/<name>`, and those it names anywhere (guard_bash.script_command).
TOOL_SCRIPTS = frozenset((*bash.SCRIPT_NAMES, *bash.MENU_NAMES))
ANYWHERE_SCRIPTS = frozenset((*bash.WORKTREE_SCRIPTS, *bash.CREATE_DATABASE_SCRIPTS))


def named_setting(command: str) -> str | None:
    """The first setting file the command's text names: WORKSPACE_NAME, CHECKOUT_NAME or MACHINE_TAIL, or None."""
    return next((name for name in map(setting_name, scan.tokens(command)) if name), None)


def protected_name(command: str, cwd: str, effects: Effects) -> str | None:
    """The first thing the guard protects that the command's text names as a word of its own (v0.36.0 S1): a denied
    program (`psql`, `/usr/bin/psql`), the `oasis` entry point or one of its tool scripts (`tools/stop`,
    `create-worktree`), or a setting file; None when it names none. A path is judged by its last component, so
    `/x/oasis/README.md` names nothing, and `oasis` as a directory (the session's project path or one of its parents,
    or an existing directory) is no entry point."""
    session = bash.normalize(cwd)

    def directory(token):
        path = effects.home + token[1:] if token == '~' or token.startswith('~/') else token
        path = bash.normalize(path if path.startswith('/') else bash.join(cwd, path))
        stem = re.sub(r'/+\Z', '', path) or '/'
        return (token.endswith('/') or stem == session or session.startswith(f'{stem}/')
                or effects.exists(f'{stem}/.'))
    for token in scan.tokens(command):
        name = bash.basename(token)
        if name in bash.BLOCKED:
            return f'`{name}`'
        if name in bash.ENTRY_POINTS and not directory(token):
            return f'`{token}`'
        if name in ANYWHERE_SCRIPTS or (name in TOOL_SCRIPTS and bash.spelled_in(token, 'tools')):
            return f'`{token}`'
        if setting_name(token):
            return f'`{token}`'
    return None


ARGUMENTS_WORD = re.compile(r'"?\$(?:[@*0-9]|\{[@*0-9]\})"?')
ARRAY_WORD = re.compile(r'"?\$\{[A-Za-z_][A-Za-z0-9_]*\[[^]]*\]\}"?')


def word_refusal(word: str) -> str:
    """Why a command word with an expansion is refused (v0.36.0 S3), and how to rewrite it: the rewrite that fits the
    word (v0.36.0 L9): an array's command written out, a function's calls written out, the printed command run as
    written, else the program named or assigned literally on the line."""
    if ARRAY_WORD.fullmatch(word):
        rewrite = 'write the command out instead of running an array (`psql -l`, not `"${cmd[@]}"`)'
    elif ARGUMENTS_WORD.fullmatch(word):
        rewrite = ('write the calls out instead of a function or script that runs its arguments (`oasis --project /p '
                   'doctor`, not `run() { "$@"; }; run oasis ...`)')
    elif word == '$(...)':
        rewrite = 'run the command it prints as its own written-out command (not `eval "$(...)"` or `$(...) args`)'
    else:
        rewrite = ('name the program literally (`psql`, `/x/oasis`), or assign it literally earlier on the same line '
                   '(`O=/x/oasis; $O status` is read as `/x/oasis status`)')
    return (f'oasis guard check cannot tell which program the command word {word} runs: it is an expansion (a '
            'variable, a substitution, a glob or a brace expansion), so the text does not show what runs; nothing '
            f'ran. {rewrite[0].upper()}{rewrite[1:]}, or ask the user to run it.')


def unread_refusal(construct: str, name: str) -> str:
    """Why a line the guard cannot read with certainty is refused when it names something protected (v0.36.0 S1)."""
    return (f'oasis guard check cannot read this command with certainty ({construct}) and it names {name}; nothing '
            'ran. Write it as separate commands without that construct, with the program, the oasis command and any '
            'setting file named literally and run directly (not piped into a shell), or ask the user to run it.')


def refusal(command: str, cwd: str, effects: Effects, unread: list[dict]) -> str | None:
    """The reason to deny a line the guard cannot read with certainty, or None: a command word with an expansion in
    any case (S3); a construct the classifier or the scanner does not read when the text names something protected
    (S1)."""
    for item in unread:
        if item['unreadable'] == 'command word':
            return word_refusal(item['word'])
    constructs = [item['unreadable'] for item in unread]
    constructs.append(scan.first_unreadable(command, bash.heredocs(command)[2]))
    constructs = [construct for construct in constructs if construct]
    if not constructs:
        return None
    name = protected_name(command, cwd, effects)
    return None if name is None else unread_refusal(constructs[0], name)


def check(command: str, cwd: str, effects: Effects) -> dict:
    """The decision on one shell command run in cwd (the adapter's agentGate, then asker up to its dialog); a line
    the guard cannot read with certainty is denied instead of an allow or an ask (refusal: v0.36.0 S1, S3)."""
    named = named_setting(command)
    context = bash.GuardContext(cwd=cwd, home=effects.home, exists=effects.exists,
                                setting_file=setting_files(effects, cwd, named))
    found, places, unread = bash.classified(command, context)
    result = decided(command, cwd, effects, found, places, named)
    if result['decision'] == 'deny':
        return result
    reason = refusal(command, cwd, effects, unread)
    if reason is None:
        return result
    return decision('deny', reason, program=found['program'], programs=found['programs'])


def decided(command: str, cwd: str, effects: Effects, found: dict, places: list, named: str | None) -> dict:
    """The decision on a classified command, as before v0.36.0."""
    programs = found['programs']
    root = bash.UNDEFINED
    ran_in = []
    if programs:
        first = programs[0]
        if bash.blocked_everywhere(first):
            return decision('deny', bash.block_reason(first, ''), operation_name=first, program=first,
                            programs=programs)
        root = effects.project_root(cwd)
        if root:
            return decision('deny', bash.block_reason(first, root), operation_name=first, program=first,
                            programs=programs)
        user_run = next((program for program in programs if bash.blocked_everywhere(program)), None)
        if user_run:
            return decision('deny', bash.block_reason(user_run, ''), operation_name=user_run, program=first,
                            programs=programs)
        denied = program_directories(effects, cwd, command, programs, places)
        if isinstance(denied, dict):
            return decision('deny', denied['reason'], operation_name=denied['program'], program=first,
                            programs=programs)
        ran_in = denied
    asks = checkout_files(effects, found['asks'])
    if not asks:
        if not programs:
            reason = 'no Tier B or Tier C operation of the oasis policy'
        elif len(ran_in) == 1:
            reason = f'{programs[0]} is denied only in an Odoo project, and {ran_in[0]} is in none'
        else:
            listed = ', '.join(ran_in)
            reason = f'{programs[0]} is denied only in an Odoo project, and none of {listed} is in one'
        return decision('allow', reason, program=found['program'], programs=programs)
    directories = None
    if effects.scratch_allow == '1':
        directories = bash.directory_changes(command, bash.GuardContext(cwd=cwd, home=effects.home,
                                                                        exists=effects.exists))
    text = shown(command)
    if root is bash.UNDEFINED:
        root = effects.project_root(cwd)
    mode, source = strictest_mode(effects, asks, root, text)
    first = label(asks[0])
    nothing, user = outcome(asks[0])
    machine = machine_files(effects)
    entries = [ask_entry(action, machine, named) for action in asks]
    common = {'operation_name': operation(asks[0]), 'program': found['program'], 'programs': programs, 'asks': entries}
    if mode == 'allow' and not any(action['command'] == 'edit' for action in asks):
        return decision('allow', f'{first} is allowed to agents by [tooling].agent_destructive = "allow"',
                        note='agent_destructive = allow', **common)
    if mode == 'deny':
        where = "this project's configuration" if source is None else f'the configuration of {source}'
        return decision('deny', f'{first} is denied to agents by [tooling].agent_destructive = "deny" in {where}; '
                                f'{nothing}. Ask the user to {user}.', note='agent_destructive = deny', **common)
    if any(action['command'] == 'drop-database' and action['database'] is None for action in asks):
        return decision('deny', 'drop-database needs the database name written literally as its first argument, so '
                                'the user can confirm it; nothing ran. Rewrite the command with the name, or ask the '
                                'user to run it.', note='database name not literal', **common)
    if mode == 'ask' and scratch_only(effects, asks, root, text, directories):
        return decision('allow', f'{first} runs on scratch projects only (OASIS_SCRATCH_ALLOW=1)',
                        note='OASIS_SCRATCH_ALLOW = 1', **common)
    return decision('ask', f'{first} is Tier B in the oasis policy: a person confirms it first', **common)


def check_edit(path: str, cwd: str, effects: Effects) -> dict:
    """The decision on an agent's edit or write of path (absolute) from a session in cwd (v0.35.0 S1; the adapter's
    agentFileGate up to its dialog): a path that reaches a setting file (setting_files, then checkout_files, as for a
    bash write) asks; the session project's [tooling].agent_destructive = deny denies it and allow never covers it.
    Any other path is allowed. No scratch rule applies: a setting file never runs without a dialog."""
    target = bash.resolve(path)
    file = setting_files(effects, cwd)(target, target)
    asks = [] if file is None else checkout_files(effects, [{'command': 'edit', 'file': file}])
    if not asks:
        return decision('allow', 'no Tier B or Tier C operation of the oasis policy')
    mode, _source = strictest_mode(effects, asks, effects.project_root(cwd), '')
    first = label(asks[0])
    nothing, user = outcome(asks[0])
    machine = machine_files(effects)
    common = {'operation_name': operation(asks[0]), 'asks': [ask_entry(action, machine) for action in asks]}
    if mode == 'deny':
        return decision('deny', f'{first} is denied to agents by [tooling].agent_destructive = "deny" in this '
                                f"project's configuration; {nothing}. Ask the user to {user}.",
                        note='agent_destructive = deny', **common)
    return decision('ask', f'{first} is Tier B in the oasis policy: a person confirms it first', **common)


# ---------------------------------------------------------------------------------------------------------------
# The command line.

def usage_name() -> str:
    return os.environ.get('OASIS_ENTRYPOINT') or 'oasis'


HELP = '''Classifies a shell command an agent is about to run and prints one JSON decision: decision (allow, ask
or deny), reason, operation (the policy row that decided, null when none), program, programs, asks (each
Tier B operation with what a confirmation shows) and note. It runs nothing and changes nothing; exit 0 for
any decision, 2 for a usage error.

  <command>             the command text; - reads it from standard input, as it is
  --edit <path>         instead of a command: the absolute path of a file the agent is about to edit or write
                        (asks for a setting file, as a bash write to it does)
  --cwd <directory>     the absolute directory the command runs in, or the session's (default: the current one)
  --scratch-dir <dir>   the harness's temporary directory, given only when its user set OASIS_SCRATCH_ALLOW=1
                        (an ask command on projects under it runs without a dialog; it changes no edit)

Example: oasis guard check --cwd /work/shop 'oasis drop-database shop_dev_old'
Example: oasis guard check --cwd /work/shop --edit /work/shop/oasis-workspace.toml
See docs/agent-contract.md (oasis guard check) and docs/bash-guard.md.'''


def edit_form(argv: list[str]) -> bool:
    """Whether argv asks for the --edit form (its usage line is EDIT_USAGE)."""
    # Words after `--` are the command text (`check -- --edit` classifies the command `--edit`, as before v0.35.0).
    words = argv[1:argv.index('--')] if '--' in argv else argv[1:]
    return any(word == '--edit' or word.startswith('--edit=') for word in words)


def parse_edit(argv: list[str]) -> tuple[str, str, str | None] | None:
    """(path, cwd, scratch) of `check [--cwd <dir>] [--scratch-dir <dir>] --edit <absolute path>`, None when it
    is not that."""
    if not argv or argv[0] != 'check':
        return None
    values = {}
    i = 1
    while i < len(argv):
        word = argv[i]
        if word not in ('--cwd', '--scratch-dir', '--edit') or word in values:
            return None
        if i + 1 >= len(argv) or not argv[i + 1].startswith('/'):
            return None
        values[word] = argv[i + 1]
        i += 2
    if '--edit' not in values:
        return None
    cwd = values.get('--cwd')
    if cwd is None:
        try:
            cwd = os.getcwd()
        except OSError:
            return None
    return values['--edit'], cwd, values.get('--scratch-dir')


def parse(argv: list[str]) -> tuple[str, str, str | None] | None:
    if not argv or argv[0] != 'check':
        return None
    cwd = None
    scratch = None
    command = None
    i = 1
    while i < len(argv):
        word = argv[i]
        if word in ('--cwd', '--scratch-dir'):
            if i + 1 >= len(argv) or not argv[i + 1].startswith('/'):
                return None
            if word == '--cwd':
                cwd = argv[i + 1]
            else:
                scratch = argv[i + 1]
            i += 2
        elif word == '--' and command is None and i + 2 == len(argv):
            command = argv[i + 1]
            i += 2
        elif word.startswith('-') and word != '-':
            return None
        elif command is None:
            command = word
            i += 1
        else:
            return None
    if command is None:
        return None
    if command == '-':
        # Bytes, so no newline translation changes the text (a \r stays a \r, as in an argument).
        command = sys.stdin.buffer.read()
    if cwd is None:
        try:
            cwd = os.getcwd()
        except OSError:
            return None
    return command, cwd, scratch


# The most of an internal error's message a deny reason repeats (on one line).
ERROR_MAX = 120


def internal_error(error: BaseException, what: str = 'the command') -> str:
    """The deny reason of an error inside check() or check_edit(): its message, on one line and short, and its
    type."""
    try:
        message = ' '.join(str(error).split())
    except Exception:  # noqa: BLE001  a message that cannot be shown is left out
        message = ''
    if len(message) > ERROR_MAX:
        message = message[:ERROR_MAX - 3] + '...'
    return f"oasis guard check could not classify {what}{': ' + message if message else ''} ({type(error).__name__})"


def main_edit(argv: list[str]) -> int:
    """`check --edit <absolute path>`: the decision on an edit, one JSON line; a path it cannot judge is a deny."""
    parsed = parse_edit(argv)
    if parsed is None:
        print(f'Usage: {usage_name()} {EDIT_USAGE}', file=sys.stderr)
        return 2
    path, cwd, _scratch = parsed
    try:
        path.encode('utf-8')
    except UnicodeEncodeError:
        result = decision('deny', 'oasis guard check could not read the path: it is not UTF-8 text')
    else:
        try:
            result = check_edit(path, cwd, real_effects(None))
        except Exception as error:  # noqa: BLE001  any failure must deny, never allow or crash
            result = decision('deny', internal_error(error, 'the edit'))
    sys.stdout.write(json.dumps(result) + '\n')
    return 0


def main(argv: list[str]) -> int:
    usage = f'Usage: {usage_name()} {USAGE}'
    if argv in (['--help'], ['-h'], ['check', '--help'], ['check', '-h']):
        print(usage)
        print(f'   or: {usage_name()} {EDIT_USAGE}')
        print(HELP)
        return 0
    if edit_form(argv):
        return main_edit(argv)
    parsed = parse(argv)
    if parsed is None:
        print(usage, file=sys.stderr)
        return 2
    command, cwd, scratch = parsed
    # A guard that cannot classify a command denies it, with the one JSON line of any decision (v0.34.0 S1).
    if isinstance(command, bytes):
        try:
            command = command.decode('utf-8')
        except UnicodeDecodeError:
            result = decision('deny', 'oasis guard check could not read the command: it is not UTF-8 text')
            sys.stdout.write(json.dumps(result) + '\n')
            return 0
    try:
        result = check(command, cwd, real_effects(scratch))
    except Exception as error:  # noqa: BLE001  any failure must deny, never allow or crash
        result = decision('deny', internal_error(error))
    sys.stdout.write(json.dumps(result) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
