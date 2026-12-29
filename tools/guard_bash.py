"""The bash classifier of the oasis guard (v0.34.0 S2): which commands of a shell line bypass the oasis guards (the
deny tier, Tier C) or need a person's confirmation first (the ask tier, Tier B), from the core policy table
(tools/policy.py).

A port of the adapter's TypeScript classifier (classifyBash) and what it needs (tokenizing, quotes, heredocs, substitutions, program
and oasis command detection, setting-file writes, `cd` tracking), with the same names in snake_case;
tests/test_guard_differential.py runs both on the same corpus and requires identical results while the TypeScript
classifier exists, but for the differences v0.36.0 pins (it reads as bash does what that reader misread, and reports
what it cannot read: an expanded command word, a shell reading commands the text does not show; tools/guard_scan.py
reports the rest). It reads no file but through the context's `exists` and runs nothing. Only programs in command
position count, so searching or printing their names stays allowed. This is a guard rail for agents, not a sandbox.

JavaScript semantics kept on purpose, so both classifiers agree: `\\s` is JavaScript's whitespace (JS_SPACE), `$` in
a pattern is the end of the text (`\\Z`), `\\d` is ASCII, an index outside a text reads as nothing (at()), and paths
are normalized as node's path.posix does (normalize, join, dirname, basename).
"""
import importlib.util
import os
from pathlib import Path
import re

# The guard runs on every agent shell call: no dataclasses, typing or subprocess import (each costs
# milliseconds at start).
_spec = importlib.util.spec_from_file_location('oasis_siblings', Path(__file__).with_name('siblings.py'))
_spec.loader.exec_module(siblings := importlib.util.module_from_spec(_spec))
policy = siblings.load('policy', 'oasis_guard_policy')
# The strict scanner (v0.36.0 S1, S2): the end of a `$(...)` and the text of a `$'...'`, read alike by both.
scan = siblings.load('guard_scan', 'oasis_guard_scan')

# JavaScript's `\s` (WhiteSpace and LineTerminator): Python's differs (it has \x1c-\x1f, not ﻿).
JS_SPACE = '\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff'
# JavaScript's `.` outside the s flag: anything but a line terminator.
JS_DOT = '[^\n\r\u2028\u2029]'


def js_trim(text: str) -> str:
    """String.prototype.trim."""
    return re.sub(f'^[{JS_SPACE}]+|[{JS_SPACE}]+\\Z', '', text)


def at(text, index: int):
    """text[index] as JavaScript reads it: '' (undefined) outside the text, also for a negative index."""
    return text[index] if 0 <= index < len(text) else ''


# ---------------------------------------------------------------------------------------------------------------
# node's path.posix, as the TypeScript classifier and gate use it.

def _normalize_string(path: str, allow_above_root: bool) -> str:
    parts: list[str] = []
    for segment in path.split('/'):
        if segment in ('', '.'):
            continue
        if segment == '..':
            if parts and parts[-1] != '..':
                parts.pop()
            elif allow_above_root:
                parts.append('..')
        else:
            parts.append(segment)
    return '/'.join(parts)


def normalize(path: str) -> str:
    """path.posix.normalize: `//a` is `/a`, a trailing slash stays, '' is '.'."""
    if path == '':
        return '.'
    absolute = path.startswith('/')
    trailing = path.endswith('/')
    path = _normalize_string(path, not absolute)
    if path == '':
        if absolute:
            return '/'
        return './' if trailing else '.'
    if trailing:
        path += '/'
    return '/' + path if absolute else path


def join(*parts: str) -> str:
    """path.posix.join."""
    joined = '/'.join(part for part in parts if part)
    return normalize(joined) if joined else '.'


def dirname(path: str) -> str:
    """path.posix.dirname."""
    if path == '':
        return '.'
    root = path[0] == '/'
    end = -1
    matched = True
    for i in range(len(path) - 1, 0, -1):
        if path[i] == '/':
            if not matched:
                end = i
                break
        else:
            matched = False
    if end == -1:
        return '/' if root else '.'
    if root and end == 1:
        return '//'
    return path[:end]


def posix_basename(path: str) -> str:
    """path.posix.basename (trailing slashes ignored)."""
    start, end, matched = 0, -1, True
    for i in range(len(path) - 1, -1, -1):
        if path[i] == '/':
            if not matched:
                start = i + 1
                break
        elif end == -1:
            matched = False
            end = i + 1
    return '' if end == -1 else path[start:end]


def resolve(*paths: str, cwd=None) -> str:
    """path.posix.resolve: the last absolute path joined with what follows it, from the process's directory
    otherwise; no trailing slash."""
    resolved = ''
    absolute = False
    for path in reversed(paths):
        if not path:
            continue
        resolved = f'{path}/{resolved}'
        absolute = path.startswith('/')
        if absolute:
            break
    if not absolute:
        current = (cwd or os.getcwd)()
        resolved = f'{current}/{resolved}'
        absolute = current.startswith('/')
    resolved = _normalize_string(resolved, not absolute)
    if absolute:
        return '/' + resolved
    return resolved or '.'


# ---------------------------------------------------------------------------------------------------------------
# The policy table, as the adapter reads it (operationOf, stricter, tierOf).

STRICTNESS = {'A': 0, 'B': 1, 'C': 2}
POLICY = policy.operations()
BY_OPERATION = {entry['operation']: entry for entry in POLICY}
BY_COMMAND: dict[str, list[dict]] = {}
for _entry in POLICY:
    if _entry['kind'] == 'oasis':
        BY_COMMAND.setdefault(_entry['operation'].split(' ')[0], []).append(_entry)
# The oasis commands the table lists, and the programs outside oasis (odoo-bin, dropdb, psql).
COMMANDS = frozenset(BY_COMMAND)
PROGRAMS = frozenset(entry['operation'] for entry in POLICY if entry['kind'] == 'program')


def find_entry(operation: str) -> dict | None:
    return BY_OPERATION.get(operation)


def policy_entry(operation: str) -> dict:
    entry = find_entry(operation)
    if entry is None:
        raise KeyError(f'{operation} is not in the oasis policy table (tools/policy.py)')
    return entry


def tier_of(operation: str) -> str:
    return policy_entry(operation)['tier']


def _strictest(rows: list[dict]) -> dict:
    found = rows[0]
    for row in rows[1:]:
        if STRICTNESS[row['tier']] > STRICTNESS[found['tier']]:
            found = row
    return found


def stricter(first: dict, second: dict) -> dict:
    """The stricter of two entries; the first on a tie."""
    return second if STRICTNESS[second['tier']] > STRICTNESS[first['tier']] else first


def _names(arg: str, word: str, loose: bool) -> bool:
    if arg == word:
        return True
    return loose and (arg.startswith(f'{word}=') or (len(arg) >= 3 and arg.startswith('--') and word.startswith(arg)))


def _matching_row(rows: list[dict], args: list[str], loose: bool) -> dict:
    def words(row):
        return row['operation'].split(' ')[1:]
    matching = [row for row in rows if all(any(_names(arg, word, loose) for arg in args) for word in words(row))]
    if not matching:
        return _strictest(rows)
    most = max(len(words(row)) for row in matching)
    return _strictest([row for row in matching if len(words(row)) == most])


def operation_of(command: str, args: list[str], literal: bool) -> dict | None:
    """The operation an oasis command runs with these arguments (the adapter's operationOf)."""
    rows = BY_COMMAND.get(command)
    if not rows:
        return None
    if not literal:
        return _strictest(rows)
    return stricter(_matching_row(rows, args, False), _matching_row(rows, args, True))


# ---------------------------------------------------------------------------------------------------------------
# The classifier.

BLOCKED = frozenset(program for program in PROGRAMS if tier_of(program) != 'A')
WORKTREE_SCRIPTS = {'create-worktree': 'create-worktree', 'worktree_init.py': 'create-worktree'}
CREATE_DATABASE = 'create-database'
CREATE_DATABASE_SCRIPTS = frozenset(('dev_users.py', 'dev_users_runtime.py'))
CREATE_DATABASE_SCRIPT_ENTRY = {**policy_entry(CREATE_DATABASE), 'tier': 'B'}
MENU = 'menu'
MENU_NAMES = frozenset((MENU, 'actions.py'))
SCRIPT_NAMES = frozenset((*COMMANDS, 'setup.py'))
DATABASE_NAME = re.compile(r'[A-Za-z0-9_]+')
NOT_LITERAL = re.compile(r'[$*?\[\]{}`\\]')
CHANGE_DIRECTORY = frozenset(('cd', 'pushd'))
VALUE_OPTIONS = {
    'create-database': frozenset(('--lang', '--country', '--confirm', '--answer', '--answers')),
    'trash': frozenset(('restore', '--older-than', '--confirm')),
    'create-worktree': frozenset(('--path', '--confirm')),
}
FIRST_ONLY = {'create-database': frozenset(('--plan',))}
SELECTED_BY_FIRST = frozenset(('trash',))
QUOTED_VARIABLE = re.compile(r'\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})')
SUBSTITUTED = re.compile(f'(?:^|[{JS_SPACE}])_(?:[{JS_SPACE}]|\\Z)')
REREADING_WRAPPERS = frozenset(('watch', 'xargs'))
ENTRY_POINTS = frozenset(('oasis',))
BUNDLE_TOOLS = ('skills/oasis/tools',)
SHELLS = frozenset(('bash', 'sh', 'zsh', 'dash'))
HEREDOC_SHELLS = frozenset((*SHELLS, 'ksh', 'mksh', 'ash', 'fish', 'csh', 'tcsh'))
HEREDOC_READERS = frozenset((*HEREDOC_SHELLS, 'source', '.', 'eval', 'ssh', 'su'))
HELP_FLAGS = frozenset(('--help', '-h'))
REDIRECTION = re.compile(r'(?:[0-9]*|&)[<>]')
OPERATOR = re.compile(r'(?:[0-9]*|&)(?:<<<|<<-|<<|<>|<&|<|>>|>\||>&|>)')
OPERATOR_PREFIX = re.compile(r'(?:[0-9]*|&)[<>]*')
LITERAL_PATH = re.compile(r'/[A-Za-z0-9_./-]*')
# A variable assignment before a command word, or as an argument (`x=1`, `x+=1`, `a[0]=1`; v0.35.0 L12).
ASSIGNMENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\+?=')
# A subscripted assignment's name and subscript, spaces included (`a[1 2]=`; v0.36.0 S2).
SUBSCRIPTED = re.compile(r'([A-Za-z_][A-Za-z0-9_]*\[[^\]\n]*\])\+?=')
# A word that has begun as an assignment (its name, a subscript or `=` written): a substitution in it stays in it.
ASSIGNING = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\[|\+?=)')
# What a substitution inside an assignment's value leaves: one word that is not literal (NOT_LITERAL).
IN_WORD = '$_'
KEYWORDS = frozenset(('if', 'then', 'else', 'elif', 'while', 'until', 'do', '!'))
SHELL_COMMAND_FLAG = re.compile(r'-[A-Za-z]*c[A-Za-z]*')
WRAPPERS = {
    'sudo': frozenset(('-u', '-g', '-h', '-p', '-C', '-D', '-U', '--user', '--group', '--chdir')),
    'env': frozenset(('-u', '-C', '--unset', '--chdir')),
    'time': frozenset(),
    'nohup': frozenset(),
    'exec': frozenset(('-a',)),
    'command': frozenset(),
    'nice': frozenset(('-n',)),
    'timeout': frozenset(('-s', '-k', '--signal', '--kill-after')),
    'xargs': frozenset(('-I', '-n', '-P', '-d', '-L', '-s', '-E')),
    'watch': frozenset(('-n', '--interval', '-d', '--differences')),
    'setsid': frozenset(),
    'stdbuf': frozenset(('-i', '-o', '-e')),
    'ionice': frozenset(('-c', '-n', '-p')),
    'doas': frozenset(('-u', '-C')),
    'builtin': frozenset(),  # `builtin command psql`, `builtin exec psql` (v0.36.0 L9)
}
CHANGE_DIRECTORY_OPTIONS = {'env': ('-C', '--chdir'), 'sudo': ('-D', '--chdir')}
DOCKER_VALUE_OPTIONS = frozenset((
    '-f', '--file', '-p', '--project-name', '--project-directory', '--env-file', '--profile',
    '-u', '--user', '-w', '--workdir', '-e', '--env', '--index',
))
PYTHON_VALUE_OPTIONS = frozenset(('-X', '-W', '-c', '-m'))
WORD_END = re.compile(f'[{JS_SPACE};&|()<>]?')
WORD_BREAK = re.compile(f'[{JS_SPACE};&|()<>]')
CLOSERS = frozenset(('done', 'fi', 'esac'))
ROOT_VARIABLE = 'OASIS_PROJECT_ROOT'
EDIT_SETTING = 'edit a setting file'
BUILTIN_RUNNERS = frozenset(('builtin', 'command', 'time'))
SHELL_RUNNERS = frozenset(('eval', 'source', '.'))
HEREDOC = re.compile(f'<<(-?)[{JS_SPACE}]*(\\\\?)([\'"]?)([A-Za-z_][A-Za-z0-9_]*)\\3')
TRAILING_PIPE = re.compile(f'\\|[{JS_SPACE}]*\\Z')
AND_ONLY = re.compile(f'&&[{JS_SPACE}]*')


class GuardContext:
    """Where the session runs: its cwd, the home directory and a file check (exists(path)). setting_file(path, word)
    names the setting file a bash write reaches (path None when the text does not tell it), or None; without it no
    write asks."""
    __slots__ = ('cwd', 'home', 'exists', 'setting_file')

    def __init__(self, cwd: str, home: str, exists, setting_file=None):
        self.cwd, self.home, self.exists, self.setting_file = cwd, home, exists, setting_file


class DirectoryChanges:
    """How a line changes the shell's directory, as far as the guard follows it (the adapter's DirectoryChanges)."""
    __slots__ = ('followed', 'targets', 'searched')

    def __init__(self):
        self.followed, self.targets, self.searched = True, [], False


class Where:
    """The session context and the directory the next command runs in (None when unknown); `unsure`: inside a
    substitution of a line that changes directory; `trace` collects the line's directory changes; `searched`: the
    directory comes from a relative cd or pushd bash may look up in CDPATH (v0.35.0 S5)."""
    __slots__ = ('context', 'dir', 'unsure', 'trace', 'searched')

    def __init__(self, context: GuardContext, directory, unsure: bool = False, trace=None, searched: bool = False):
        self.context, self.dir, self.unsure, self.trace, self.searched = context, directory, unsure, trace, searched


def replace(where: Where, **changes) -> Where:
    """`{ ...where, key: value }`: a copy that shares the context and the trace."""
    copy = Where(where.context, where.dir, where.unsure, where.trace, where.searched)
    for key, value in changes.items():
        setattr(copy, key, value)
    return copy


def basename(word: str) -> str:
    return word[word.rfind('/') + 1:]


def literal_path(word: str, where: Where) -> str | None:
    """The absolute path a word names, or None when it depends on expansion or an unknown directory."""
    if word == '_' or NOT_LITERAL.search(word):
        return None
    path = word
    if path == '~' or path.startswith('~/'):
        path = where.context.home + path[1:]
    elif path.startswith('~'):
        return None
    if not path.startswith('/'):
        if where.dir is None:
            return None
        path = join(where.dir, path)
    return normalize(path)


def oasis_tree(directory: str, context: GuardContext) -> bool:
    return context.exists(join(directory, 'oasis')) and context.exists(join(directory, 'tools/actions.py'))


def inside_oasis_tree(directory: str, context: GuardContext) -> bool:
    current = normalize(directory)
    while True:
        if oasis_tree(current, context):
            return True
        if current == dirname(current):
            return False
        current = dirname(current)


def spelled_in(word: str, directory: str) -> bool:
    tail = f'{directory}/{basename(word)}'
    return word == tail or word.endswith(f'/{tail}')


def oasis_script(word: str, names, where: Where | None) -> bool:
    if basename(word) not in names:
        return False
    bundled = any(spelled_in(word, directory) for directory in BUNDLE_TOOLS)
    if bundled or where is None:
        return bundled
    path = literal_path(word, where)
    if path is None:
        return spelled_in(word, 'tools') and inside_oasis_tree(where.context.cwd, where.context)
    tools = dirname(path)
    return posix_basename(tools) == 'tools' and oasis_tree(dirname(tools), where.context)


def menu_script(word: str, where: Where | None) -> bool:
    return oasis_script(word, MENU_NAMES, where)


def change_target(args: list[str]) -> str | None:
    rest = [word for word in args if not REDIRECTION.match(word)]
    i = 0
    while i < len(rest) and re.fullmatch(r'-[LPe@]+', rest[i]):
        i += 1
    if at(rest, i) == '--':
        i += 1
    return rest[i] if i < len(rest) else None


def changed_directory(args: list[str], where: Where) -> str | None:
    target = change_target(args)
    if target is None:
        return where.context.home
    if target == '-' or re.fullmatch(r'[+-][0-9]+', target):
        return None
    return literal_path(target, where)


DOT_RELATIVE = re.compile(r'\.\.?(?:/|\Z)')  # `.`, `..`, `./...`, `../...`: bash looks them up in no CDPATH


def searched_target(target: str | None) -> bool:
    return target is not None and not (target.startswith(('/', '~')) or DOT_RELATIVE.match(target))


# A function definition's start up to its body's opening `{` or `(` (group 1; absent when the body is another
# compound command), in the operators after `name` (FUNCTION_PARENS) or `function name` (FUNCTION_KEYWORD).
FUNCTION_PARENS = re.compile(f'[{JS_SPACE}]*\\([{JS_SPACE}]*\\)[{JS_SPACE}]*([{{(])?')
FUNCTION_KEYWORD = re.compile(f'[{JS_SPACE}]*(?:\\([{JS_SPACE}]*\\)[{JS_SPACE}]*)?([{{(])?')


def defined_at(words: list[str]) -> int:
    """Where a function definition's words start in a segment: past the reserved words and the wrappers the classifier
    skips to find its command word (`if`, `then`, `do`, `while`, `!`, `time -p`, ...)."""
    i = command_index(words)
    while i < len(words):
        following = unwrap(words, i)
        if following is UNDEFINED or following is None:
            return i
        i = following + command_index(words[following:])
    return i


def function_bodies(parsed: 'list[Segment]', lines: list[list[str]]) -> set[int]:
    """The indexes of the segments a function definition may hold (v0.35.0 L8, L11): its body runs where the function
    is called, later on the line or not at all, not where it is written. A definition may follow a reserved word or a
    wrapper (defined_at). Every segment after the first definition counts: where a body ends depends on quoting,
    arrays, `[[ ]]` patterns and case patterns, and a body judged too short let a denied program through, so the guard
    does not try to find its end (a denied program after the body is judged as unknown too, the safe direction)."""
    for k, words in enumerate(lines):
        at_word = defined_at(words)
        # `function NAME` is a definition whatever its body (`{`, `(`, `if`, `while`, `case`, ...: v0.35.0 L12).
        if at_word + 1 < len(words) and words[at_word] == 'function':
            return set(range(k, len(parsed)))
        name = at_word if len(parsed[k].words) == len(words) else -1
        if name < 0:
            continue
        if name == len(words) - 1:
            match = FUNCTION_PARENS.match(parsed[k].after)
        elif name == len(words) - 2 and words[name] == 'function':
            match = FUNCTION_KEYWORD.match(parsed[k].after)
        else:
            match = None
        if match is not None:
            return set(range(k + 1, len(parsed)))
    return set()


def deferred(found: dict) -> dict:
    """A denied program in a function body: it runs in a directory the command does not tell (v0.35.0 L8)."""
    return {**found, 'directory': None} if 'directory' in found else found


def starts_comment(text: str, index: int, escaped_at: int) -> bool:
    return index == 0 or (escaped_at != index - 1 and bool(re.fullmatch(f'[{JS_SPACE};&|(]', text[index - 1])))


def substitutions(command: str, quotes: bool = True) -> tuple[str, list[str]]:
    """Pull out $(...) and `...` bodies so they are classified as commands too (single quotes kept when quotes). Each
    leaves ` _ ` in the text, or IN_WORD inside an assignment's word (`x=$(...)` is one word: v0.35.0 L12)."""
    inner: list[str] = []
    outer = []
    in_double = False
    escaped_at = -1
    word = ''  # the current word outside double quotes, as far as an assignment needs it
    n = len(command)
    i = 0
    while i < n:
        c = command[i]
        start = len(outer)
        if quotes and c == '\\' and i + 1 < n:
            i += 1
            outer.append(c + command[i])
            escaped_at = i
        elif not quotes and c == '\\' and at(command, i + 1) in ('$', '`', '\\'):
            i += 1  # in a here-document's text `\$`, `` \` `` and `\\` are escapes (v0.36.0 L8)
            outer.append(c + command[i])
        elif quotes and not in_double and c == '#' and starts_comment(command, i, escaped_at):
            end = command.find('\n', i)
            i = (n if end < 0 else end) - 1
        elif quotes and not in_double and c == '$' and at(command, i + 1) == "'":
            j = i + 2
            while j < n and command[j] != "'":
                j += 2 if command[j] == '\\' else 1
            outer.append(command[i:j + 1])
            i = j
        elif quotes and c == '"':
            in_double = not in_double
            outer.append(c)
        elif quotes and c == "'" and not in_double:
            end = command.find("'", i + 1)
            stop = n - 1 if end < 0 else end
            outer.append(command[i:stop + 1])
            i = stop
        elif c == '$' and at(command, i + 1) == '(':
            # Its end as bash finds it, quotes and comments inside included (v0.36.0 S2); counting the parentheses
            # only where the scanner cannot tell, which first_unreadable reports.
            j = scan.substitution_end(command, i)
            if j < 0:
                depth = 1
                j = i + 2
                while j < n and depth:
                    if command[j] == '(':
                        depth += 1
                    elif command[j] == ')':
                        depth -= 1
                    j += 1
            inner.append(command[i + 2:j - 1])
            outer.append(IN_WORD if not in_double and ASSIGNING.match(word) else ' _ ')
            i = j - 1
        elif c == '`':
            end = command.find('`', i + 1)
            stop = n if end < 0 else end
            inner.append(command[i + 1:stop])
            outer.append(IN_WORD if not in_double and ASSIGNING.match(word) else ' _ ')
            i = stop
        else:
            outer.append(c)
        added = ''.join(outer[start:])
        word = '' if not in_double and (added == ' _ ' or (len(added) == 1 and WORD_BREAK.fullmatch(added))) \
            else word + added
        i += 1
    return ''.join(outer), inner


def heredocs_opened(line: str) -> list[tuple[str, bool, bool]]:
    """The heredocs a line opens (delimiter, strip tabs, quoted), ignoring `<<` inside quotes and `<<<`."""
    found = []
    quote = ''
    escaped_at = -1
    i = 0
    while i < len(line):
        c = line[i]
        if quote:
            if c == quote:
                quote = ''
            elif c == '\\' and quote == '"':
                i += 1
        elif c == '$' and at(line, i + 1) == "'":
            end = scan.ansi_end(line, i + 2)  # `$'...'` with its escapes (v0.36.0 S2)
            i = len(line) if end < 0 else end
        elif c in ("'", '"'):
            quote = c
        elif c == '\\':
            i += 1
            escaped_at = i
        elif c == '#' and starts_comment(line, i, escaped_at):
            break
        elif c == '<' and at(line, i + 1) == '<' and at(line, i + 2) != '<' and at(line, i - 1) != '<':
            match = HEREDOC.match(line, i)
            if match:
                found.append((match.group(4), match.group(1) == '-', bool(match.group(2) or match.group(3))))
                i += len(match.group(0)) - 1
        i += 1
    return found


def reads_commands(opener: str) -> bool:
    """Whether a command on a heredoc's opening line runs what it reads."""
    for segment in parse_segments(opener):
        words = command_words(segment)
        if any(basename(word) in HEREDOC_SHELLS for word in words):
            return True
        i = 0
        while True:
            while i < len(words) and (ASSIGNMENT.match(words[i]) or words[i] in KEYWORDS):
                i += 1
            if i >= len(words):
                found = False
                break
            if basename(words[i]) == 'xargs':
                return True
            following = unwrap(words, i)
            if following is UNDEFINED:
                found = basename(words[i]) in HEREDOC_READERS
                break
            if following is None:
                found = False
                break
            i = following
        if found:
            return True
    return False


def heredocs(command: str) -> tuple[str, list[str], bool]:
    """Separate heredoc bodies from commands (text, the bodies of unquoted heredocs, whether a body is read)."""
    lines = command.split('\n')
    text: list[str] = []
    data: list[str] = []
    read = False
    i = 0
    while i < len(lines):
        line = lines[i]
        text.append(line)
        opener = line
        k = i - 1
        while k >= 0 and lines[k].endswith('\\'):
            opener = f'{lines[k][:-1]} {opener}'
            k -= 1
        opened = heredocs_opened(line)
        while opened and lines[i].endswith('\\') and i + 1 < len(lines):
            i += 1
            opener = f'{opener[:-1]} {lines[i]}'
            text.append(lines[i])
        for delimiter, strip_tabs, quoted in opened:
            def matches(candidate, delimiter=delimiter, strip_tabs=strip_tabs):
                return (re.sub(r'^\t+', '', candidate) if strip_tabs else candidate) == delimiter
            end = next((index for index in range(i + 1, len(lines)) if matches(lines[index])), -1)
            if end < 0:
                break
            body = lines[i + 1:end]
            piped = f' {lines[end + 1] if end + 1 < len(lines) else ""}' if TRAILING_PIPE.search(opener) else ''
            if reads_commands(opener + piped):
                text.extend(body)
                read = True
            elif not quoted:
                data.append('\n'.join(body))
            i = end
        i += 1
    return '\n'.join(text), data, read


class Segment:
    """A simple command's words, as written (raws), the indexes of its redirections, and the control operators before
    and after it."""
    __slots__ = ('words', 'raws', 'redirections', 'before', 'after')

    def __init__(self, words, raws, redirections, before):
        self.words, self.raws, self.redirections, self.before, self.after = words, raws, redirections, before, ''


ARRAY_START = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\+?=')


def array_end(command: str, start: int) -> int:
    """The index of the `)` that closes the compound assignment opened at start (quotes honored), or the last index."""
    depth = 0
    i = start
    while i < len(command):
        c = command[i]
        if c == '\\':
            i += 1
        elif c == "'":
            end = command.find("'", i + 1)
            i = len(command) - 1 if end < 0 else end
        elif c == '"':
            j = i + 1
            while j < len(command) and command[j] != '"':
                j += 2 if command[j] == '\\' else 1
            i = j
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(command) - 1


def brace_end(command: str, start: int) -> int:
    """The index after the `}` that closes the `${` at start, as the scanner reads it; past `${` when it cannot."""
    try:
        return scan._brace(command, start + 2)
    except scan.Unreadable:
        return start + 2


def pattern_end(command: str, start: int) -> int:
    """The index of the `)` that ends a case pattern starting at start (quotes and escapes honored), or the last one."""
    i = start
    while i < len(command) and command[i] != ')':
        if command[i] == '\\':
            i += 1
        elif command[i] in ('"', "'"):
            end = command.find(command[i], i + 1)
            i = len(command) if end < 0 else end
        i += 1
    return min(i, len(command) - 1)


def parse_segments(command: str) -> list[Segment]:
    """Split into simple commands, honoring quotes and control operators (the adapter's parseSegments)."""
    result: list[Segment] = []
    state = {'words': [], 'raws': [], 'redirections': set(), 'word': '', 'raw': '', 'in_word': False, 'plain': 0,
             'operators': ''}
    # The case commands open around the reader (v0.36.0 L9): 'word' (its subject and `in` to come), 'pattern' (a
    # clause's pattern comes: no command word) or 'body' (a clause's commands); `in` just read (patterns follow).
    cases: list[str] = []
    opened = [False]

    def end_word():
        if state['in_word']:
            operator = OPERATOR.match(state['word'])
            if operator and len(operator.group(0)) <= state['plain']:
                state['redirections'].add(len(state['words']))
            state['words'].append(state['word'])
            state['raws'].append(state['raw'])
            words = state['words']
            leading = all(word in KEYWORDS for word in words[:-1])
            if words[-1] == 'case' and leading:
                cases.append('word')
            elif words[-1] == 'esac' and leading and cases:
                cases.pop()
            elif words[-1] == 'in' and cases and cases[-1] == 'word' and len(words) >= 3 and words[-3] == 'case':
                opened[0] = True
        state['word'] = ''
        state['raw'] = ''
        state['in_word'] = False
        state['plain'] = 0

    def end_segment():
        end_word()
        if state['words']:
            if result:
                result[-1].after = state['operators']
            result.append(Segment(state['words'], state['raws'], state['redirections'], state['operators']))
            state['operators'] = ''
        state['words'] = []
        state['raws'] = []
        state['redirections'] = set()

    def add(text: str, quoted: bool, source: str | None = None):
        if not quoted and state['plain'] == len(state['word']):
            state['plain'] += len(text)
        state['word'] += text
        state['raw'] += text if source is None else source
        state['in_word'] = True

    def operator_so_far():
        return state['plain'] == len(state['word']) and OPERATOR_PREFIX.fullmatch(state['word']) is not None

    def assigning():
        return not state['in_word'] and all(ASSIGNMENT.match(word) or word in KEYWORDS for word in state['words'])

    n = len(command)
    i = 0
    while i < n:
        c = command[i]
        if opened[0]:
            end_segment()  # `case x in` is a command of its own; the patterns follow
            cases[-1] = 'pattern'
            opened[0] = False
        if cases and cases[-1] == 'pattern' and not state['in_word'] and c not in ' \t\n':
            cases[-1] = 'body'
            if not (command.startswith('esac', i) and WORD_END.fullmatch(at(command, i + 4))):
                i = pattern_end(command, i + 1 if c == '(' else i) + 1  # `a|b*)`, `(*)`: no command word
                continue
        subscript = SUBSCRIPTED.match(command, i) if assigning() else None
        if subscript:
            # `a[1 2]=x` is one assignment word: bash reads its subscript to the `]` (v0.36.0 S2).
            add(subscript.group(1), True)
            i += len(subscript.group(1)) - 1
        elif c == "'":
            end = command.find(c, i + 1)
            stop = n if end < 0 else end
            add(command[i + 1:stop], True, command[i:stop + 1])
            i = stop
        elif c == '"' or (c == '$' and at(command, i + 1) == '"'):
            # `\"`, `\\`, `\$` and `` \` `` are escapes inside double quotes, a backslash-newline is removed (v0.36.0
            # S2); `$"..."` reads as `"..."`.
            j = i + (2 if c == '$' else 1)
            text = []
            while j < n and command[j] != '"':
                if command[j] == '\\' and j + 1 < n and command[j + 1] in '"\\$`\n':
                    if command[j + 1] != '\n':
                        text.append(command[j + 1])
                    j += 2
                else:
                    text.append(command[j])
                    j += 1
            stop = min(j, n)
            add(''.join(text), True, command[i:stop + 1])
            i = stop
        elif c == '(' and ARRAY_START.fullmatch(state['word']):
            # `M=(a "b c")`, `declare -A M=([k]="v")`: a compound assignment is one word (v0.36.0 L8).
            stop = array_end(command, i)
            add(command[i:stop + 1], True)
            i = stop
        elif c == '$' and at(command, i + 1) == '{':
            # `${x%% *}`: a parameter expansion is part of its word, blanks and all (v0.36.0 L8).
            stop = brace_end(command, i)
            add(command[i:stop], True)
            i = stop - 1
        elif c == '$' and at(command, i + 1) == "'":
            end = scan.ansi_end(command, i + 2)  # `$'...'`, decoded as bash does (v0.36.0 S2)
            stop = n if end < 0 else end
            add(scan.ansi_c(command[i + 2:stop]), True, command[i:stop + 1])
            i = stop
        elif c == '\\' and at(command, i + 1) == '\n':
            i += 1  # a line continuation: bash removes it, inside a word too (`ps\<newline>ql`; v0.36.0 S2)
        elif c == '\\' and i + 1 < n:
            i += 1
            add(command[i], True, f'\\{command[i]}')
        elif c in ('<', '>'):
            if not operator_so_far():
                end_word()
            add(c, False)
        elif c == '&' and state['in_word'] and operator_so_far() and state['word'][-1:] in ('<', '>'):
            add(c, False)
        elif c == '&' and at(command, i + 1) == '>' and at(command, i - 1) != '&':
            end_word()
            add(c, False)
        elif c == '|' and state['in_word'] and state['plain'] == len(state['word']) \
                and re.fullmatch(r'[0-9]*>', state['word']):
            add(c, False)
        elif c == ';' and cases and cases[-1] == 'body' and at(command, i + 1) in (';', '&'):
            operator = ';;&' if command.startswith(';;&', i) else command[i:i + 2]  # a clause ends: `;;`, `;&`, `;;&`
            end_segment()
            state['operators'] += operator
            cases[-1] = 'pattern'
            i += len(operator) - 1
        elif (c in ';&|\n()'
              or (c == '{' and not state['in_word'] and WORD_END.fullmatch(at(command, i + 1)))
              or (c == '}' and not state['in_word']
                  and (len(state['words']) == 0 or (len(state['words']) == 1 and state['words'][0] in CLOSERS))
                  and WORD_END.fullmatch(at(command, i + 1)))):
            end_segment()
            state['operators'] += c
        elif c in (' ', '\t'):
            end_word()
            if len(state['words']) == 0 and state['operators'] and not state['operators'].endswith(' '):
                state['operators'] += ' '
        else:
            add(c, False)
        i += 1
    end_segment()
    if result:
        result[-1].after = state['operators']
    return result


def command_indexes(segment: Segment) -> list[int]:
    kept = []
    k = 0
    while k < len(segment.words):
        word = segment.words[k]
        if k not in segment.redirections:
            kept.append(k)
        elif len(OPERATOR.match(word).group(0)) == len(word):
            k += 1
        k += 1
    return kept


def command_words(segment: Segment) -> list[str]:
    return [segment.words[k] for k in command_indexes(segment)]


def command_raws(segment: Segment) -> list[str]:
    return [segment.raws[k] for k in command_indexes(segment)]


def skip_options(words: list[str], index: int, value_options) -> int:
    while index < len(words) and words[index].startswith('-'):
        option = words[index]
        index += 2 if option in value_options and '=' not in option else 1
    return index


def project_option(word: str) -> bool:
    return len(word) >= 3 and '--project'.startswith(word)


def help_option(word: str) -> bool:
    return word == '-h' or (len(word) >= 3 and '--help'.startswith(word))


def entry_point_options(words: list[str], index: int) -> tuple[int, str | None, bool, bool]:
    """(the index of the command word, the --project value or None, whether it was joined, unknown option)."""
    i = index + 1
    project = None
    joined = False
    unknown = False
    while i < len(words) and words[i].startswith('-'):
        word = words[i]
        equals = word.find('=')
        if equals > 0 and project_option(word[:equals]):
            project = word[equals + 1:]
            joined = True
            i += 1
        elif project_option(word):
            project = words[i + 1] if i + 1 < len(words) else None
            joined = False
            i += 2
        else:
            if word != '--' and not help_option(word):
                unknown = True
            i += 1
    return i, project, joined, unknown


def strictest_present(words: list[str]) -> dict | None:
    found = None
    for word in words:
        entry = operation_of(word, [], False) if word in COMMANDS else None
        if entry:
            found = stricter(found, entry) if found else entry
    return found


def only_help(args: list[str]) -> bool:
    rest = [word for word in args if not REDIRECTION.match(word)]
    return len(rest) == 1 and rest[0] in HELP_FLAGS


def literal_arguments(args: list[str]) -> bool:
    return all(not SUBSTITUTED.search(word) and not NOT_LITERAL.search(word)
               for word in args if not REDIRECTION.match(word))


def quoted_word(raw: str, word: str) -> tuple[str, bool] | None:
    """(the literal prefix before the first expansion, whether it expands), or None unless bash passes it as one word."""
    if SUBSTITUTED.search(word):
        return None
    prefix = []
    expanded = False
    quote = ''
    i = 0
    while i < len(raw):
        c = raw[i]
        if quote == "'":
            if c == "'":
                quote = ''
            elif not expanded:
                prefix.append(c)
        elif quote == '"':
            if c == '"':
                quote = ''
            elif c in ('\\', '`'):
                return None
            elif c == '$':
                variable = QUOTED_VARIABLE.match(raw, i)
                if not variable:
                    return None
                expanded = True
                i += len(variable.group(0)) - 1
            elif not expanded:
                prefix.append(c)
        elif c in ("'", '"'):
            quote = c
        elif NOT_LITERAL.search(c):
            return None
        elif not expanded:
            prefix.append(c)
        i += 1
    return None if quote else (''.join(prefix), expanded)


def quiet_selectors(tool: str, args: list[str], raws: list[str]) -> list[str] | None:
    values = VALUE_OPTIONS.get(tool, frozenset())
    first = FIRST_ONLY.get(tool, frozenset())
    selectors = []
    value = False
    for k, word in enumerate(args):
        taken = value
        value = False
        literal = not SUBSTITUTED.search(word) and not NOT_LITERAL.search(word)
        shape = (word, False) if literal else quoted_word(raws[k], word)
        if shape is None:
            return None
        if taken:
            continue
        prefix, expanded = shape
        if not expanded:
            if word in values:
                value = True
            elif k == 0 or word not in first:
                selectors.append(word)
            continue
        if k == 0 and tool in SELECTED_BY_FIRST:
            return None
        if prefix == '':
            return None
        if prefix.startswith('-'):
            equals = prefix.find('=')
            if equals < 0 or prefix[:equals] not in values:
                return None
    return selectors


def script_command(word: str, where: Where | None) -> str | None:
    name = basename(word)
    worktree = WORKTREE_SCRIPTS.get(name)
    if worktree:
        return worktree
    if name in CREATE_DATABASE_SCRIPTS:
        return CREATE_DATABASE
    if menu_script(word, where):
        return MENU
    if oasis_script(word, SCRIPT_NAMES, where):
        return 'setup' if name == 'setup.py' else name
    return None


def target_path(value: str, where: Where | None, tilde: bool) -> str | None:
    if (not tilde and value.startswith('~')) or SUBSTITUTED.search(value):
        return None
    if where is not None:
        return literal_path(value, where)
    return normalize(value) if LITERAL_PATH.fullmatch(value) else None


def target_of(words: list[str], index: int, where: Where | None) -> dict:
    """The project the ask command at words[index] targets: {} (the session's), {'project': path or None}."""
    if basename(words[index]) in ENTRY_POINTS:
        _command, project, joined, _unknown = entry_point_options(words, index)
        if project is not None:
            return {'project': target_path(project, where, not joined)}
        if where is None:
            return {}
        if where.unsure or where.dir is None:
            return {'project': None}
        return {} if where.dir == normalize(where.context.cwd) else {'project': where.dir}
    value = None
    for word in words[:index]:
        equals = word.find('=')
        if ASSIGNMENT.match(word) and word[:equals] == ROOT_VARIABLE:
            value = word[equals + 1:]
        elif ASSIGNMENT.match(word) and word.startswith((f'{ROOT_VARIABLE}+=', f'{ROOT_VARIABLE}[')):
            value = '_'  # appended to or subscripted: a value the text does not tell (v0.35.0 L12)
    return {} if value is None or value == '' else {'project': target_path(value, where, True)}


def tool_finding(words: list[str], index: int, where: Where | None = None, raws: list[str] | None = None) -> list[dict]:
    """What the oasis command words[index] runs, by its tier: nothing (A), an ask (B) or a denied program (C)."""
    undetermined = False
    if basename(words[index]) in ENTRY_POINTS:
        command, _project, _joined, unknown = entry_point_options(words, index)
        tool = words[command] if command < len(words) else None
        args = words[command + 1:]
        written = raws[command + 1:] if raws is not None else None
        undetermined = tool is not None and (unknown or bool(NOT_LITERAL.search(tool)) or tool == '_'
                                             or tool not in COMMANDS)
    else:
        tool = script_command(words[index], where)
        args = words[index + 1:]
        written = raws[index + 1:] if raws is not None else None
    rest = [arg for arg in args if not REDIRECTION.match(arg)]
    rest_written = [raw for k, raw in enumerate(written) if not REDIRECTION.match(args[k])] \
        if written is not None else None
    creating = basename(words[index]) not in ENTRY_POINTS and basename(words[index]) in CREATE_DATABASE_SCRIPTS
    if not tool or (not undetermined and not creating and only_help(rest)):
        return []
    literal = literal_arguments(rest)
    if creating:
        entry = CREATE_DATABASE_SCRIPT_ENTRY
    elif undetermined:
        entry = strictest_present([word for word in words[index + 1:] if not REDIRECTION.match(word)])
    else:
        entry = operation_of(tool, rest, literal)
    selectors = quiet_selectors(tool, rest, rest_written) \
        if (not creating and not undetermined and not literal and entry is not None and entry['tier'] != 'A'
            and rest_written is not None) else None
    if selectors is not None:
        by_words = operation_of(tool, rest, True)
        read = operation_of(tool, selectors, True)
        if by_words and read and stricter(by_words, read)['tier'] == 'A':
            entry = read
    if entry is None or entry['tier'] == 'A':
        return []
    if entry['tier'] == 'C':
        return [{'program': entry['operation']}]
    target = target_of(words, index, where)
    if entry['operation'] == 'drop-database':
        database = None if undetermined else (rest[0] if rest else None)
        literal_name = database is not None and DATABASE_NAME.fullmatch(database) is not None
        return [{'ask': {'command': entry['operation'], 'database': database if literal_name else None, **target}}]
    return [{'ask': {'command': entry['operation'], **target}}]


def redirections(words: list[str]) -> tuple[list[str], list[str]]:
    """(the files a simple command's redirections write, its other words)."""
    targets: list[str] = []
    rest: list[str] = []
    k = 0
    while k < len(words):
        operator = OPERATOR.match(words[k])
        if not operator:
            rest.append(words[k])
            k += 1
            continue
        target = words[k][len(operator.group(0)):]
        if target == '':
            k += 1
            target = words[k] if k < len(words) else None
        kind = re.sub(r'^(?:[0-9]*|&)', '', operator.group(0), count=1)
        k += 1
        if target is None or kind.startswith('<'):
            continue
        if kind == '>&' and re.fullmatch(r'(?:[0-9]+-?|-)', target):
            continue
        targets.append(target)
    return targets, rest


def operands(args: list[str]) -> list[str]:
    end = args.index('--') if '--' in args else -1
    before = [word for word in (args if end < 0 else args[:end]) if not word.startswith('-')]
    return before if end < 0 else [*before, *args[end + 1:]]


SED_VALUE_LONG = ('--expression', '--file', '--line-length')


def sed_files(args: list[str]) -> list[str]:
    """The files sed edits (v0.36.0 L8): its file operands, not its script (the first operand when no -e or -f gives
    one, and the values of -e, -f and -l)."""
    files: list[str] = []
    scripted = False
    ended = False
    k = 0
    while k < len(args):
        word = args[k]
        if not ended and word == '--':
            ended = True
        elif not ended and word.startswith('--'):
            option, equals, _value = word.partition('=')
            if option in SED_VALUE_LONG:
                scripted = scripted or option != '--line-length'
                k += 0 if equals else 1
        elif not ended and word.startswith('-') and word != '-':
            for j in range(1, len(word)):
                if word[j] == 'i':
                    break  # -i[SUFFIX]: the rest is its suffix
                if word[j] in 'efl':
                    scripted = scripted or word[j] != 'l'
                    k += 1 if j == len(word) - 1 else 0
                    break
        else:
            files.append(word)
        k += 1
    return files if scripted else files[1:]


def written_files(words: list[str], index: int) -> list[str]:
    """The files `tee`, `sed -i`, `mv` and `cp` at words[index] write."""
    name = basename(words[index])
    args = words[index + 1:]
    if name == 'tee':
        return operands(args)
    if name == 'sed':
        in_place = any(re.match(r'-[A-Za-z]*i', word) or word.startswith('--in-place') for word in args)
        return sed_files(args) if in_place else []
    if name not in ('mv', 'cp'):
        return []
    target = None
    rest = []
    k = 0
    while k < len(args):
        word = args[k]
        if word in ('-S', '--suffix'):
            k += 1  # the backup suffix, no file (v0.36.0 L8)
        elif word.startswith(('--suffix=', '-S')) and word != '-S':
            pass
        elif word in ('-t', '--target-directory'):
            k += 1
            target = args[k] if k < len(args) else None
        elif word.startswith('--target-directory='):
            target = word[len('--target-directory='):]
        elif re.match(f'-t{JS_DOT}', word):
            target = word[2:]
        else:
            rest.append(word)
        k += 1
    files = operands(rest)
    destination = target if target is not None else (files.pop() if files else None)
    if destination is None:
        return []
    stem = re.sub(r'/+\Z', '', destination)
    return [destination, *(f'{stem}/{basename(source)}' for source in files)]


def setting_writes(words: list[str], where: Where | None, carried: str | None) -> list[dict]:
    setting_file = where.context.setting_file if where is not None else None
    if where is None or not setting_file:
        return []
    targets, rest = redirections(words)
    if carried is not None:
        targets.insert(0, carried)
    i = 0
    while True:
        while i < len(rest) and (ASSIGNMENT.match(rest[i]) or rest[i] in KEYWORDS):
            i += 1
        if i >= len(rest):
            break
        following = unwrap(rest, i)
        if following is UNDEFINED:
            targets.extend(written_files(rest, i))
        if not isinstance(following, int) or following is UNDEFINED:
            break
        i = following
    found = []
    for word in targets:
        file = setting_file(literal_path(word, where), word)
        if file is None:
            continue
        tier = tier_of(EDIT_SETTING)
        if tier == 'B':
            found.append({'ask': {'command': 'edit', 'file': file}})
        elif tier == 'C':
            found.append({'program': EDIT_SETTING})
    return found


class _Undefined:
    """unwrap's `undefined`: the word is not a wrapper (None is `null`: it runs no further command)."""

    def __repr__(self):
        return 'UNDEFINED'


UNDEFINED = _Undefined()


def unwrap(words: list[str], index: int):
    """The index of the command a wrapper at words[index] runs; UNDEFINED when it is no wrapper, None when it runs
    no further command."""
    name = basename(words[index])
    wrapper = WRAPPERS.get(name)
    if wrapper is not None:
        following = skip_options(words, index + 1, wrapper)
        return following + 1 if name == 'timeout' and following < len(words) else following
    if name != 'docker':
        return UNDEFINED
    i = skip_options(words, index + 1, DOCKER_VALUE_OPTIONS)
    if at(words, i) == 'compose':
        i = skip_options(words, i + 1, DOCKER_VALUE_OPTIONS)
    if at(words, i) not in ('exec', 'run'):
        return None
    return skip_options(words, i + 1, DOCKER_VALUE_OPTIONS) + 1


def wrapper_directory(words: list[str], index: int, following: int, where: Where):
    """The directory the wrapped command runs in (env -C, sudo -D): a path, None when not literal, UNDEFINED when the
    wrapper does not change it."""
    option = CHANGE_DIRECTORY_OPTIONS.get(basename(words[index]))
    if option is None:
        return UNDEFINED
    short, long = option
    value = None
    k = index + 1
    while k < following:
        word = at(words, k)
        if word == short or word == long:
            k += 1
            value = words[k] if k < len(words) else ''
        elif word.startswith(f'{long}='):
            value = word[len(long) + 1:]
        elif word.startswith(short) and not word.startswith('--'):
            value = word[len(short):]
        k += 1
    return UNDEFINED if value is None else literal_path(value, where)


def program_found(name: str, where: Where | None) -> dict:
    """A denied program and the directory it runs in (v0.35.0 S5): `directory` is the tracked path, None when the text
    does not tell it (a change the guard does not follow, or a substitution on a line that changes directory); absent
    without a session context."""
    if where is None:
        return {'program': name}
    return {'program': name, 'directory': None if where.unsure else where.dir, 'searched': where.searched}


def expanded(word: str, raw: str | None) -> bool:
    """Whether bash may run a command word other than its text: a variable, a substitution, a glob or a brace
    expansion that is not quoted (v0.36.0 S3); raw is the word as written (None: judged by its text)."""
    if SUBSTITUTED.search(word):
        return True
    if raw is None:
        return unknown_command(word)
    if raw in ('[', '[['):
        return False
    quote = ''
    i = 0
    while i < len(raw):
        c = raw[i]
        if quote == "'":
            quote = '' if c == "'" else quote
        elif quote == '"':
            if c == '"':
                quote = ''
            elif c == '\\':
                i += 1
            elif c in '$`':
                return True
        elif c == '\\':
            i += 1
        elif c == '$' and at(raw, i + 1) in ("'", '"'):
            quote = at(raw, i + 1)
            i += 1
            if quote == "'":
                end = scan.ansi_end(raw, i + 1)
                i = len(raw) if end < 0 else end
                quote = ''
        elif c in ("'", '"'):
            quote = c
        elif c in '$`*?[{}':
            return True
        i += 1
    return False


USED_VARIABLE = re.compile(r'"?\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})"?')
VARIABLE = re.compile(r'\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})')
# In an expanded word: a part the line does not tell (a substitution, a variable it does not give, `$1`, ...).
UNKNOWN = '\x00'
IN_DIRECTORY = '$_'  # the directory of a command word the line does not tell (v0.36.0 L7)
SPLIT_UNKNOWN = '\x00IFS'  # in the variables of a line that names IFS: no expanded command word is told


def _tool_name_asks(name: str) -> bool:
    command = 'setup' if name == 'setup.py' else MENU if name in MENU_NAMES else name
    return any(row['tier'] != 'A' for row in BY_COMMAND.get(command, ()))


# The oasis tool scripts whose name asks or is denied: in a directory the line does not tell, they are oasis's own.
ASKING_TOOLS = frozenset(name for name in (*SCRIPT_NAMES, *MENU_NAMES) if _tool_name_asks(name))


class Expanded(list):
    """expand_raw's characters: next to each other, parts the line does not tell are one (doubling values stay small)."""

    def append(self, char):
        if not (char[1] == 'unk' and self and self[-1][1] == 'unk'):
            super().append(char)

    def extend(self, chars):
        for char in chars:
            self.append(char)


def expand_raw(raw: str, variables, assignment: bool = False) -> list | None:
    """A word as written, expanded as far as the line tells it (v0.36.0 L7): (char, kind, splits, globs) for each
    character, kind 'lit' (written), 'told' (a variable's value the line gives) or 'unk' (UNKNOWN: a part it does not
    tell); splits and globs: an unquoted variable's blank or glob character, an unquoted written glob. None when it
    holds a brace expansion. assignment: an assignment's value (no splitting, globbing or brace expansion)."""
    out = Expanded()
    unknown = (UNKNOWN, 'unk', False, False)
    if raw == '_':
        return [unknown]

    def value(name, quoted):
        chars = variables.get(name)
        if chars is None:
            out.append(unknown)
            return
        loose = not quoted and not assignment
        for char, kind in chars:
            out.append(unknown if kind == 'unk' else (char, 'told', loose and char in ' \t\n', loose and char in '*?['))

    def dollar(i, quoted):
        match = VARIABLE.match(raw, i)
        if match:
            value(match.group(1) or match.group(2), quoted)
            return match.end()
        if at(raw, i + 1) == '{':
            end = raw.find('}', i)
            out.append(unknown)
            return len(raw) if end < 0 else end + 1
        if at(raw, i + 1) and at(raw, i + 1) in '0123456789@*#?$!-':
            out.append(unknown)
            return i + 2
        out.append(('$', 'lit', False, False))
        return i + 1
    quote = ''
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if quote:
            if c == '"':
                quote = ''
                i += 1
            elif c == '\\' and i + 1 < n and raw[i + 1] in '"\\$`\n':
                out.append((raw[i + 1], 'lit', False, False))
                i += 2
            elif raw.startswith(' _ ', i):  # a substitution's placeholder (substitutions())
                out.append(unknown)
                i += 3
            elif c == '$':
                i = dollar(i, True)
            elif c == '`':
                out.append(unknown)
                i = n
            else:
                out.append((c, 'lit', False, False))
                i += 1
        elif c == "'":
            end = raw.find("'", i + 1)
            end = n if end < 0 else end
            out.extend((char, 'lit', False, False) for char in raw[i + 1:end])
            i = end + 1
        elif c == '$' and at(raw, i + 1) == "'":
            end = scan.ansi_end(raw, i + 2)
            end = n if end < 0 else end
            out.extend((char, 'lit', False, False) for char in scan.ansi_c(raw[i + 2:end]))
            i = end + 1
        elif c == '$' and at(raw, i + 1) == '"':
            quote = '"'
            i += 2
        elif c == '"':
            quote = '"'
            i += 1
        elif c == '\\':
            out.append((at(raw, i + 1), 'lit', False, False))
            i += 2
        elif c == '$':
            i = dollar(i, False)
        elif c in '{}' and not assignment:
            return None
        elif c == '`':
            out.append(unknown)
            i = n
        elif c == '~' and i == 0 and (n == 1 or raw[1] == '/'):
            value('HOME', True)  # `~` is the home the line tells (v0.36.0 L7)
            i += 1
        else:
            out.append((c, 'lit', False, not assignment and c in '*?['))
            i += 1
    return out


def judged_word(raw: str, variables: dict) -> list[str] | None:
    """The words a command word with an expansion stands for, as far as the text tells them (v0.36.0 S3, L7), or
    None when it does not tell the program. A word that is one variable the line gives is its value, split as bash
    splits it unquoted (`S="psql -l /x"; $S/oasis` runs psql). Any other word may expand only before its last `/`:
    its literal last part names the program, in a directory the line does not tell (IN_DIRECTORY; an oasis tool
    script name that asks or is denied there is oasis's own: `$X/tools/drop-database`). `${P}ql`, `$S/$T`,
    `$S/ps${q}l`, `p?ql`, `$S/{psql,x}` and a glob in the last part tell no program."""
    if SPLIT_UNKNOWN in variables:
        return None
    single = USED_VARIABLE.fullmatch(raw) is not None and raw.startswith('"') == raw.endswith('"') and raw != '"'
    if not single:
        tail = raw[raw.rfind('/') + 1:]
        if '/' not in raw or re.search(r'[$`*?\[\]{}]', tail) or tail == '_' or ' _ ' in tail:
            return None
    chars = expand_raw(raw, variables)
    if chars is None:
        return None
    words: list[list] = [[]]
    for char in chars:
        if char[2]:
            if words[-1]:
                words.append([])
        else:
            words[-1].append(char)
    words = [word for word in words if word]
    if not words:
        return []
    rest = [''.join(IN_DIRECTORY if kind == 'unk' else char for char, kind, _s, _g in word) for word in words[1:]]
    first = words[0]
    if not any(kind == 'unk' or globs for _c, kind, _s, globs in first):
        return [''.join(char for char, *_ in first), *rest]
    slash = max((k for k, (char, kind, _s, _g) in enumerate(first) if char == '/' and kind != 'unk'), default=-1)
    last = first[slash + 1:]
    if slash < 0 or not last or any(kind == 'unk' or globs for _c, kind, _s, globs in last):
        return None
    name = ''.join(char for char, *_ in last)
    return [f'{IN_DIRECTORY}/skills/oasis/tools/{name}' if name in ASKING_TOOLS else f'{IN_DIRECTORY}/{name}', *rest]


def unread_word(raw: str) -> dict:
    """A command word with an expansion (v0.36.0 S3): the text does not tell which program it runs."""
    return {'unreadable': 'command word', 'word': '$(...)' if SUBSTITUTED.search(raw) else raw}


def unread_input(construct: str) -> dict:
    """Commands the text does not show, run by a shell or `source` (v0.36.0 S1)."""
    return {'unreadable': construct}


STDIN_SCRIPTS = re.compile(r'-|/dev/stdin|/dev/fd/[0-9]+|/proc/(?:self|[0-9]+)/fd/[0-9]+')
SHELL_INPUT = 'a shell that reads its commands from standard input, a pipe or a process substitution'
SOURCED_INPUT = 'source or . of a file the text does not tell'


def maybe_names(raw: str | None, variables: dict) -> list[str]:
    """The variables a command word uses whose assignment may not have run (MAYBE)."""
    maybe = variables.get(MAYBE) or {}
    if raw is None or not maybe:
        return []
    used = {match.group(1) or match.group(2) for match in VARIABLE.finditer(raw)}
    return sorted(name for name in used if name in maybe and name not in variables)


MAYBE_MOST = 3  # the most variables that may not be set one command word is judged through (2**n readings)


def both_ways(words, start, raws, sources, variables, fed, i, unsure) -> list[dict]:
    """The findings of a command whose word i uses variables that may not be set (v0.36.0 L8): those of every reading,
    each such variable its value or empty (the word then gone, so the next is the command), without repeats; the
    stricter decision follows from them."""
    maybe = variables[MAYBE]
    if len(unsure) > MAYBE_MOST:
        return [*classify_segment(words, start, raws, sources, variables, fed, i), unread_word(sources[i])]
    found: list[dict] = []
    for mask in range(2 ** len(unsure)):
        reading = Reading(variables, {name: maybe[name] if mask >> k & 1 else [] for k, name in enumerate(unsure)})
        judged = judged_word(sources[i], reading)
        if judged is None:
            results = [*classify_segment(words, start, raws, sources, reading, fed, i), unread_word(sources[i])]
        else:
            results = classify_segment([*words[:i], *judged, *words[i + 1:]], start,
                                       None if raws is None else [*raws[:i], *judged, *raws[i + 1:]],
                                       [*sources[:i], *judged, *sources[i + 1:]], reading, fed)
        found.extend(result for result in results if result not in found)
    return found


def classify_segment(words: list[str], start: Where | None = None, raws: list[str] | None = None,
                     sources: list[str] | None = None, variables: dict | None = None, fed: bool = False,
                     unread_at: int = -1) -> list[dict]:
    """What one simple command runs: at most one finding, or the findings of a command it runs (eval, sh -c).
    sources: its words as written (the command word's expansions, v0.36.0 S3); variables: the literal values the
    line gives here; fed: a here-document the classifier reads is its standard input. A command word with an
    expansion the line does not tell adds an unreadable finding to what the classifier finds without it (a bundled
    tool's path after `$HOME` is still that tool); unread_at: the index already judged so."""
    where = start
    written = raws
    variables = {} if variables is None else variables
    i = 0
    while True:
        while i < len(words) and (ASSIGNMENT.match(words[i]) or words[i] in KEYWORDS):
            i += 1
        if i >= len(words):
            return []
        if words[i] == 'function':
            # A definition's body may start in its own segment (`function f if psql -l; then ...`: v0.35.0 L12).
            i += 2
            continue
        source = sources[i] if sources is not None and i < len(sources) else None
        if i != unread_at and expanded(words[i], source):
            unsure = maybe_names(source, variables)
            if unsure:
                return both_ways(words, start, raws, sources, variables, fed, i, unsure)
            judged = judged_word(source, variables) if source is not None else None
            if judged is None:
                return [*classify_segment(words, start, raws, sources, variables, fed, i),
                        unread_word(source if source is not None else words[i])]
            words = [*words[:i], *judged, *words[i + 1:]]
            sources = [*sources[:i], *judged, *sources[i + 1:]]
            if written is not None:
                written = [*written[:i], *judged, *written[i + 1:]]
            if not judged:
                unread_at = -1
                continue  # an empty value: the next word is the command word
        name = basename(words[i])
        if name == 'command' and any(w in ('-v', '-V') for w in words[i + 1:]):
            return []
        if name == 'eval':
            return findings_in(' '.join(words[i + 1:]), where, False)
        if name in ('source', '.'):
            if i + 1 >= len(words) or STDIN_SCRIPTS.fullmatch(words[i + 1]) or expanded(
                    words[i + 1], sources[i + 1] if sources is not None and i + 1 < len(sources) else None):
                return [] if fed else [unread_input(SOURCED_INPUT)]
            sourced = basename(words[i + 1])
            return [program_found(sourced, where)] if sourced in BLOCKED else []
        if name == 'find':
            execute = next((k for k, w in enumerate(words) if k > i and w in ('-exec', '-execdir', '-ok')), -1)
            rest = sources[execute + 1:] if sources is not None else None
            return classify_segment(words[execute + 1:], where, None, rest, variables) if execute > 0 else []
        following = unwrap(words, i)
        if following is None:
            return []
        if following is not UNDEFINED:
            moved = wrapper_directory(words, i, following, where) if where is not None else UNDEFINED
            if where is not None and moved is not UNDEFINED:
                where = replace(where, dir=moved)
            if name in REREADING_WRAPPERS:
                written = None
            i = following
            continue
        if name in BLOCKED:
            return [program_found(name, where)]
        found = tool_finding(words, i, where, written)
        if found:
            return found
        if re.fullmatch(r'python[0-9.]*', name):
            target = skip_options(words, i + 1, PYTHON_VALUE_OPTIONS)
            if any(w in ('-c', '-m') for w in words[i + 1:target]):
                return []
            if target >= len(words):
                return []
            if basename(words[target]) == 'odoo-bin':
                return [program_found('odoo-bin', where)]
            return tool_finding(words, target, where, written)
        if name in SHELLS:
            flag = next((k for k, w in enumerate(words) if k > i and SHELL_COMMAND_FLAG.fullmatch(w)), -1)
            if flag > 0:
                return findings_in(words[flag + 1], where, False) if flag + 1 < len(words) else []
            script = skip_options(words, i + 1, frozenset())
            reads_input = script >= len(words) or STDIN_SCRIPTS.fullmatch(words[script]) is not None \
                or '-s' in words[i + 1:script] or any(re.fullmatch(r'-[A-Za-z]*s[A-Za-z]*', word)
                                                       for word in words[i + 1:script])
            if reads_input and not fed:
                return [unread_input(SHELL_INPUT)]
            return tool_finding(words, script, where, written) if script < len(words) else []
        return []


def blocked_everywhere(program: str) -> bool:
    """Whether a blocked program is the user's in every session (a Tier C oasis command such as the menu); odoo-bin,
    dropdb and psql are blocked only in Odoo projects."""
    return program not in PROGRAMS


def command_index(words: list[str]) -> int:
    i = 0
    while i < len(words) and (ASSIGNMENT.match(words[i]) or words[i] in KEYWORDS):
        i += 1
    return i


def unknown_command(word: str) -> bool:
    return bool(SUBSTITUTED.search(word) or re.search(r'[$`*?{}]', word)
                or ('[' in word and word not in ('[', '[[')))


def named_path(word: str) -> bool:
    """Whether a command word is a path with a literal last part (`$S/bin/x`): a program, never the cd builtin."""
    tail = word[word.rfind('/') + 1:]
    return '/' in word and tail != '' and not SUBSTITUTED.search(tail) and not re.search(r'[$`*?{}\[\]]', tail)


def untracked_change(words: list[str], index: int) -> bool:
    i = index
    behind = False
    while i < len(words) and words[i] in BUILTIN_RUNNERS:
        following = skip_options(words, i + 1, frozenset())
        options = words[i + 1:following]
        own = options[:options.index('--')] if '--' in options else options
        if words[i] == 'command' and any(re.match(r'-[A-Za-z]*[vV]', word) for word in own):
            return False
        i = following
        behind = True
    if i >= len(words):
        return False
    word = words[i]
    if behind and (word in CHANGE_DIRECTORY or word == 'popd'):
        return True
    return word in SHELL_RUNNERS or (unknown_command(word) and not named_path(word))


def followable(parsed: list[Segment], lines: list[list[str]]) -> bool:
    operators = [parsed[0].before if parsed else '', *(segment.after for segment in parsed)]
    if any(re.search(r'[(){}|]', text) or '&' in text.replace('&&', '') for text in operators):
        return False
    for k, words in enumerate(lines):
        i = command_index(words)
        if at(words, i) not in CHANGE_DIRECTORY and at(words, i) != 'popd':
            continue
        if not (i == 0 and AND_ONLY.fullmatch(parsed[k].after) and k + 1 < len(parsed)):
            return False
    return True


PLAIN_ASSIGNMENT = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)=(.*)', re.S)
# Commands that may set a variable the line does not name at all.
HIDDEN_SETTERS = frozenset(('eval', 'source', '.'))
OPENERS = frozenset(('if', 'then', 'else', 'elif', 'while', 'until', 'for', 'select', 'case', 'do', 'function', '!',
                     'time', 'coproc'))


def bare_names(name: str, command: str) -> list[str]:
    """The places a line names a variable as a word of its own or a word's start, where it may be assigned or
    declared (not `$x`, `${x}`, nor the `x` of `/x/`)."""
    return re.findall(f'(?<![^\\s;&|(){{}}<>!`"\'=])(?<!\\$\\{{){name}(?![A-Za-z0-9_])', command)


# Variables the shell sets itself (cd sets PWD, read sets REPLY, ...): an assignment on the line does not hold.
DYNAMIC = frozenset(('PWD', 'OLDPWD', 'REPLY', 'OPTARG', 'OPTIND', 'RANDOM', 'SRANDOM', 'SECONDS', 'LINENO', 'MAPFILE',
                     'PIPESTATUS', 'BASHPID', 'PPID', 'UID', 'EUID', 'GROUPS', 'FUNCNAME', 'BASH_REMATCH',
                     'EPOCHSECONDS', 'EPOCHREALTIME', 'COPROC', '_', 'IFS'))
# In the variables of a segment: those whose assignment may not have run there (name -> value), judged both ways.
MAYBE = '\x00maybe'


# Bounds on what a line tells (v0.36.0 L9), so reading its variables stays linear: past them a variable is not told
# by the line, and a command word that uses it is refused.
VALUE_MOST = 1024  # characters of one value
NAMES_MOST = 1000  # variables one line tells
# A variable named as a word of its own or a word's start (bare_names, for every name at once).
BARE_NAME = re.compile('(?<![^\\s;&|(){}<>!`"\'=])(?<!\\$\\{)([A-Za-z_][A-Za-z0-9_]*)(?![A-Za-z0-9_])')
BRACED_NAME = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)[^}]')
# Commands that set or unset the variables they name (`declare "$n"=x` may set any name: v0.36.0 L9).
NAME_SETTERS = frozenset(('declare', 'typeset', 'local', 'export', 'readonly', 'read', 'mapfile', 'readarray',
                          'getopts', 'unset', 'let', 'printf'))


class Told:
    """The variables a line tells at one segment (literal_variables), as a read-only mapping: a view of one table of
    (segment, value, sure) per name, so a line of n assignments costs n, not n * n. sure False: the view of the
    variables whose assignment may not have run (MAYBE)."""
    __slots__ = ('table', 'at', 'sure', 'first_maybe')

    def __init__(self, table: dict, at: int, sure: bool = True, first_maybe: list | None = None):
        self.table, self.at, self.sure = table, at, sure
        self.first_maybe = first_maybe if first_maybe is not None else [1 << 30]

    def get(self, name, default=None):
        if name == MAYBE:
            return Told(self.table, self.at, False, self.first_maybe) if self.sure and self.first_maybe[0] < self.at \
                else default
        entry = self.table.get(name)
        return entry[1] if entry is not None and entry[0] < self.at and entry[2] == self.sure else default

    def __contains__(self, name):
        return self.get(name) is not None

    def __getitem__(self, name):
        value = self.get(name)
        if value is None:
            raise KeyError(name)
        return value

    def items(self):
        return [(name, entry[1]) for name, entry in self.table.items() if entry[0] < self.at and entry[2] == self.sure]


class Reading:
    """Told with some variables given a value (both_ways): those first, then the table's sure ones; no MAYBE."""
    __slots__ = ('base', 'given')

    def __init__(self, base, given: dict):
        self.base, self.given = base, given

    def get(self, name, default=None):
        if name == MAYBE:
            return default
        if name in self.given:
            return self.given[name]
        return self.base.get(name, default)

    def __contains__(self, name):
        return self.get(name) is not None

    def items(self):
        return [*self.given.items(), *((name, value) for name, value in self.base.items() if name not in self.given)]


def name_from_expansion(lines: list[list[str]], raws: list[list[str]]) -> bool:
    """Whether a command of the line sets or unsets a variable whose name is itself an expansion (`declare "$n"=x`,
    `printf -v "$n"`, `read "$n"`, `unset "$n"`): it may be any variable of the line."""
    for words, written in zip(lines, raws):
        i = 0
        while i < len(words) and (words[i] in KEYWORDS or words[i] in ('builtin', 'command')):
            i += 1
        if i >= len(words) or words[i] not in NAME_SETTERS:
            continue
        args = written[i + 1:]
        if words[i] == 'printf':
            names = [args[k + 1] for k, arg in enumerate(args[:-1]) if arg == '-v'] + \
                [arg[2:] for arg in args if arg.startswith('-v') and arg != '-v']
        else:
            names = [arg.split('=', 1)[0] for arg in args]
        if any(re.search(r'[$`*?]', name) or name.strip('"\'') == '_' or ' _ ' in name for name in names):
            return True
    return False


def literal_variables(command: str, parsed: 'list[Segment]', lines: list[list[str]], raws: list[list[str]],
                      bodies: set[int], home: str | None = None) -> list:
    """The variables whose value the line tells, per segment (v0.36.0 S3, L7, L8, L9): `x=psql; $x -l` runs psql, and
    `S=$(cat f); O=$S/oasis; $O` runs a program named oasis. The value is its characters as expand_raw reads the
    assignment, with the parts it does not tell as UNKNOWN; HOME is home (`$HOME`, `~`) unless the line names it.

    A variable counts only when the line assigns it once, by a plain `NAME=value` command (not an array `x=(...)`),
    and names it nowhere else as a word (no second assignment, prefix `x=1 cmd`, `x+=`, `for x`, `read x`, `export x`,
    `unset x`, `printf -v x`, no `${x:=...}`), the line runs no eval, source or `.` and no `declare`, `read`, `printf
    -v`, `unset`, ... whose name is an expansion (they may set any variable unseen), names no IFS (bash may then split a
    value anywhere), and the shell does not set the name itself (DYNAMIC). It is told from the segment after the
    assignment on, wherever that is (a subshell, loop, pipe or function body included); before it, never. When the
    assignment may not have run there (it is after `&&`, `||` or `|`, in a pipe, the background, a group, a subshell,
    a compound command or a function body, or after one of them), the value is under MAYBE: either that value or
    empty. Past VALUE_MOST characters or NAMES_MOST variables the line tells no more."""
    if bare_names('IFS', command) or re.search(r'\$\{IFS[^}]', command):
        return [{SPLIT_UNKNOWN: []} for _ in parsed]  # bash may split a value anywhere
    hidden = any(word in HIDDEN_SETTERS for words in lines for word in words) or name_from_expansion(lines, raws)
    bare = {}
    for name in BARE_NAME.findall(command):
        bare[name] = bare.get(name, 0) + 1
    braced = set(BRACED_NAME.findall(command))
    table: dict = {}
    first_maybe = [len(parsed) + 1]
    # HOME is the home everywhere on the line, unless the line names it or runs what may set it unseen.
    if home and not hidden and 'HOME' not in bare and 'HOME' not in braced:
        table['HOME'] = (-1, [(char, 'lit') for char in home], True)
    found = [Told(table, k, True, first_maybe) for k in range(len(parsed))]
    if hidden:
        return found
    first_body = min(bodies) if bodies else len(parsed)
    top = True  # no group, subshell, compound command or function body yet: an assignment here always runs
    for k, segment in enumerate(parsed):
        if k >= first_body or re.search(r'[(){}]', segment.before) or (lines[k] and lines[k][0] in OPENERS):
            top = False
        words = lines[k]
        lead = 0
        while lead < len(words) and words[lead] in KEYWORDS:  # `then x=1`, `do x=1`
            lead += 1
        if len(segment.words) != len(words):
            continue  # a redirection: not a plain assignment
        assigned = [PLAIN_ASSIGNMENT.fullmatch(raw) for raw in raws[k][lead:]]
        if not assigned or not all(assigned):
            continue  # not a command of assignments only (`x=1 cmd` is a prefix)
        # It always runs: at the top, not after `&&`, `||` or `|`, not in a pipe or the background (a subshell).
        after = segment.after.replace('||', '').replace('&&', '')
        sure = top and lead == 0 and not re.search(r'[&|]', segment.before) and not re.search(r'[&|]', after)
        for match in assigned:  # left to right: `a=1 b=$a` gives b the new a
            name, value = match.group(1), match.group(2)
            if name in DYNAMIC or bare.get(name) != 1 or name in braced or value.startswith('('):
                continue  # named again, set by the shell, or an array
            if len(table) >= NAMES_MOST or len(value) > VALUE_MOST:
                continue  # past the bounds
            # Told before this one (on this segment too); one that may not be set reads as a part it does not tell.
            chars = expand_raw(value, Told(table, k + 1, True, first_maybe), assignment=True)
            if chars is None or len(chars) > VALUE_MOST:
                continue
            table[name] = (k, [(char, kind) for char, kind, _s, _g in chars], sure)
            if not sure:
                first_maybe[0] = min(first_maybe[0], k)
    return found


def known_at(command: str, home: str | None = None) -> dict[str, str]:
    """The variables a line tells at its end, as text (UNKNOWN for a part it does not tell): for tests."""
    text, _data, _read = heredocs(command)
    parsed = parse_segments(substitutions(text)[0])
    lines = [command_words(segment) for segment in parsed]
    raws = [command_raws(segment) for segment in parsed]
    every = literal_variables(command, [*parsed, Segment([], [], set(), ';')], [*lines, []], [*raws, []],
                              function_bodies(parsed, lines), home)
    return {name: ''.join(char for char, _kind in chars) for name, chars in every[-1].items() if name != MAYBE}


def findings_in(command: str, start: Where | None, once: bool = True) -> list[dict]:
    """Every finding of a command in the order bash would reach it: substitutions first, then the segments."""
    findings: list[dict] = []
    text, data, read = heredocs(command)
    written = once and not read
    outer, inner = substitutions(text)
    for body in data:
        inner.extend(substitutions(body, False)[1])
    parsed = parse_segments(outer)
    lines = [command_words(segment) for segment in parsed]
    raws = [command_raws(segment) for segment in parsed]

    def moving(words):
        word = at(words, command_index(words))
        return word in CHANGE_DIRECTORY or word == 'popd' or untracked_change(words, command_index(words))
    moves = any(moving(words) for words in lines)
    if start is not None and start.trace is not None and moves and not followable(parsed, lines):
        start.trace.followed = False
    substituted = replace(start, unsure=True) if start is not None and moves else start
    for body in inner:
        findings.extend(findings_in(body, substituted, written))
    where = start
    carried = None
    defined = function_bodies(parsed, lines)
    bodies = defined if start is not None else set()
    variables = literal_variables(command, parsed, lines, raws, defined, start.context.home if start else None)

    def heredoc_fed(k):
        segment = parsed[k]
        return any(re.match(r'(?:[0-9]*)<<-?(?!<)', segment.words[r]) for r in segment.redirections)
    fed = [heredoc_fed(k) or (k > 0 and parsed[k].before.strip() == '|' and heredoc_fed(k - 1))
           for k in range(len(parsed))]
    before_body = None  # the directory before a function body, which bash does not run there
    for index, words in enumerate(lines):
        if index in bodies and before_body is None:
            before_body, body_moves = where, False
        elif index not in bodies and before_body is not None:
            # After a body that changes directory, a call to the function may have moved the shell anywhere.
            where = replace(before_body, dir=None, searched=False) if body_moves else before_body
            before_body = None
        if index in bodies and moving(words):
            body_moves = True
        every = parsed[index].words
        target = carried
        carried = '' if re.fullmatch(r'[0-9]*>>?', every[-1]) else None
        own = every if target is None else every[1:]
        i = command_index(words)
        if where is not None and at(words, i) in CHANGE_DIRECTORY:
            directory = changed_directory(words[i + 1:], where)
            target = change_target(words[i + 1:])
            searched = searched_target(target)
            if where.trace is not None:
                where.trace.targets.append(directory)
                if searched:
                    where.trace.searched = True
            # A relative ./ or ../ target keeps a lookup made before it; an absolute one, ~ or none ends it.
            looked_up = searched or (where.searched and target is not None and DOT_RELATIVE.match(target) is not None)
            where = replace(where, dir=directory, searched=looked_up)
            continue
        if where is not None and at(words, i) == 'popd':
            where = replace(where, dir=None, searched=False)
            continue
        if words:
            found = classify_segment(words, where, raws[index] if written else None, raws[index], variables[index],
                                     fed[index])
            findings.extend(map(deferred, found) if index in bodies else found)
        findings.extend(setting_writes(own, where, None if target is None else every[0]))
        if where is not None and untracked_change(words, i):
            where = replace(where, dir=None)
    return findings


def classify_bash(command: str, context: GuardContext | None = None) -> dict:
    """The tiers of a bash command: `programs`, the denied programs it runs in order, `program` the first or None, and
    `asks`, the ask commands it runs in order (a setting file once)."""
    return classified(command, context)[0]


def classified(command: str, context: GuardContext | None = None, trace: DirectoryChanges | None = None):
    """(classify_bash's result, the directory each of its programs runs in, as program_found tells it)."""
    findings = findings_in(command, Where(context, context.cwd, trace=trace) if context is not None else None)
    programs: list[str] = []
    places: list = []  # (directory or None, searched), UNDEFINED without a context
    asks: list[dict] = []
    edited: set[str] = set()
    unread: list[dict] = []
    for found in findings:
        if 'unreadable' in found:
            unread.append(found)
        elif 'ask' not in found:
            programs.append(found['program'])
            places.append((found['directory'], found['searched']) if 'directory' in found else UNDEFINED)
        elif found['ask']['command'] != 'edit':
            asks.append(found['ask'])
        elif found['ask']['file'] not in edited:
            edited.add(found['ask']['file'])
            asks.append(found['ask'])
    return {'program': programs[0] if programs else None, 'programs': programs, 'asks': asks}, places, unread


def directory_changes(command: str, context: GuardContext) -> DirectoryChanges:
    """How a bash command changes the shell's directory from the session's, as classify_bash follows it."""
    directories = DirectoryChanges()
    findings_in(command, Where(context, context.cwd, trace=directories))
    return directories


def unknown_directory_reason(program: str) -> str:
    """Why odoo-bin, dropdb or psql is denied from a session outside any Odoo project when the command does not tell
    the directory it runs in (v0.35.0 S5): that directory may be one."""
    return (f'Direct {program} is blocked here: it runs in a directory the guard cannot tell from the command (after '
            '`cd "$DIR"`, `popd`, `builtin cd`, `eval`, `source`, a cd that CDPATH may redirect, or in a substitution '
            'on a line that changes directory), which may be an Odoo project, where it bypasses the database prefix '
            'guards. Use the oasis tools or `oasis --project <root> <command>` (test-module, update-module, '
            'install-module, odoo-shell, create-database, drop-database), or name the directory literally. If the '
            'user explicitly needs raw access, ask them to run it.')


def block_reason(program: str, root: str) -> str:
    """Why a denied program is denied. The core names no harness: where the adapter's message names its panel and its
    tools, this one says `the oasis panel` and `the oasis tools` (tests/test_guard_differential.py HARNESS_WORDS)."""
    if program == MENU:
        return ("menu is the user's interactive action menu; ask the user to run `oasis --project <root> menu` in a "
                'terminal or to open the oasis panel.')
    if program not in PROGRAMS:
        entry = find_entry(program)
        if entry is None:
            return f'{program} is not in the oasis policy table (oasis policy --json); only the user runs it.'
        return f"{program} is Tier C in the oasis policy (only the user does it): {entry['reason']}."
    return (f'Direct {program} is blocked in this Odoo project: it bypasses the database prefix guards. '
            'Use the oasis tools or '
            f'`oasis --project {root} <command>` (test-module, update-module, install-module, odoo-shell, '
            'create-database, drop-database). If the user explicitly needs raw access, ask them to run it.')
