#!/usr/bin/env python3
"""Find modules of the checkout's addons paths from words of their name, without starting Odoo (v0.25.0 S11).

The answer of the Gentle Shell tool oasis_find_module, for any agent: the rules are pi/lib/modules.ts's (loadModules,
findModules, formatModules), which the tool ran itself before v0.25.0 and which pi/tests/modules.test.ts compares with
this command byte for byte; the tool now runs this command. Manifests are read as text with the same patterns (the
whitespace, `.` and ordering of JavaScript), never evaluated; no environment, service or database is used.
"""
import importlib.util
import os
from pathlib import Path
import re
import sys

USAGE = 'find-module [--limit <n>] [--] <word>...'
DEFAULT_LIMIT = 10
MAX_LIMIT = 30
LIMIT_ERROR = f'--limit takes a whole number from 1 to {MAX_LIMIT}.'
HELP = f'''

Find modules of this checkout's addons paths (the series section's addons_paths, in their order)
from words of a functional or technical name, without starting Odoo. A module is a directory with
a __manifest__.py directly under an addons path; a name found in two paths is the first path's.
Each word (lowercase letters and digits; any other character separates words) is looked for among
the words of the technical name (split on _) and of the manifest's name, summary and category
strings; a word of 3 or more characters also matches the start of a word (prod: production).
Modules are ranked by the number of distinct words they match, then by technical name; a module
that matches none is left out.
Prints matches: <shown>/<total>, then one `<technical> — <manifest name>` line per module shown
(the technical name alone without a name). --limit <n> shows at most <n> modules (1 to {MAX_LIMIT},
default {DEFAULT_LIMIT}). No match prints matches: 0/0 and exits 0; a usage error exits 2. After --
every argument is a word, also one that starts with -.
The manifest is read as text, never evaluated: the first string value of each of those keys.
The Gentle Shell tool oasis_find_module runs this command.
'''
KEYS = ('name', 'summary', 'category')
# Short words must match a word exactly; longer ones may match the start of a word ("prod" -> "production").
PREFIX_MIN = 3
# JavaScript's \s and String.prototype.trim (WhiteSpace and LineTerminator), as pi/lib/modules.ts reads a manifest.
SPACE = ('\t\n\v\f\r \u00a0\u1680' + ''.join(map(chr, range(0x2000, 0x200b)))
         + '\u2028\u2029\u202f\u205f\u3000\ufeff')
SPACES = f'[{SPACE}]'
# JavaScript's `.` without the s flag: any character but a line terminator.
DOT = '[^\n\r\u2028\u2029]'
STRING = (r"(?:'''([\s\S]*?)'''|" r'"""([\s\S]*?)"""|' r"'((?:[^'\\\n]|\\" + DOT + r")*)'|"
          r'"((?:[^"\\\n]|\\' + DOT + r')*)")')
PATTERNS = {key: re.compile(f"['\"]{key}['\"]{SPACES}*:{SPACES}*{STRING}") for key in KEYS}
ESCAPES = {'n': '\n', 't': '\t'}


def fail(message):
    print('ERROR: ' + message, file=sys.stderr)
    return 2


_spec = importlib.util.spec_from_file_location('oasis_siblings', Path(__file__).with_name('siblings.py'))
_spec.loader.exec_module(siblings := importlib.util.module_from_spec(_spec))
sibling = siblings.loader('oasis_find_module_')


def usage(line=None):
    """The usage line (v0.26.0 S5): the entry point that ran the tool (tools/config.py usage_name), then the command
    and its arguments."""
    return f'Usage: {siblings.load("config", "oasis_config").usage_name()} {line or USAGE}'


def utf16(text):
    """The sort key of a JavaScript string comparison: UTF-16 code units, not code points."""
    return text.encode('utf-16-be', 'surrogatepass')


def parse_manifest(text):
    """The string values of name, summary and category in a __manifest__.py dict literal (first occurrence)."""
    info = {}
    for key, pattern in PATTERNS.items():
        match = pattern.search(text)
        if not match:
            continue
        body = next((group for group in match.groups() if group is not None), '')
        body = re.sub(r'\\(.)', lambda escape: ESCAPES.get(escape.group(1), escape.group(1)), body, flags=re.S)
        info[key] = re.sub(SPACES + '+', ' ', body).strip(SPACE)
    return info


def list_modules(root):
    """The directories with a __manifest__.py directly under an addons path (a symlink is not one), sorted."""
    try:
        with os.scandir(root) as entries:
            names = [entry.name for entry in entries if entry.is_dir(follow_symlinks=False)
                     and os.path.exists(os.path.join(root, entry.name, '__manifest__.py'))]
    except OSError:
        return []
    return sorted(names, key=utf16)


def load_modules(roots):
    """(technical name, manifest info) of each module under the roots; the first root wins on duplicates."""
    seen, modules = set(), []
    for root in roots:
        for technical in list_modules(root):
            if technical in seen:
                continue
            seen.add(technical)
            try:
                manifest = parse_manifest(Path(root, technical, '__manifest__.py').read_bytes()
                                          .decode('utf-8', 'replace'))
            except OSError:
                manifest = {}  # unreadable: the technical name only
            modules.append((technical, manifest))
    return modules


def tokens(text):
    return re.findall('[a-z0-9]+', text.lower())


def find_modules(modules, query, limit):
    """(the matches shown, how many match): ranked by distinct query words found, then by technical name."""
    wanted = list(dict.fromkeys(tokens(query)))
    if not wanted:
        return [], 0
    scored = []
    for technical, manifest in modules:
        words = {word for text in (technical, *(manifest.get(key) or '' for key in KEYS)) for word in tokens(text)}
        score = sum(1 for token in wanted if token in words
                    or (len(token) >= PREFIX_MIN and any(word.startswith(token) for word in words)))
        if score > 0:
            scored.append((score, technical, manifest))
    scored.sort(key=lambda item: (-item[0], utf16(item[1])))
    return [(technical, manifest) for _score, technical, manifest in scored[:limit]], len(scored)


def format_modules(matches, total):
    return '\n'.join([f'matches: {len(matches)}/{total}', *(
        f'{technical} — {manifest["name"]}' if manifest.get('name') else technical for technical, manifest in matches)])


def parse_arguments(arguments):
    """(words, limit), a message for a bad --limit, or None for a usage error."""
    words, limit, index = [], None, 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == '--':
            words += arguments[index + 1:]
            break
        if argument == '--limit':
            if limit is not None or index + 1 >= len(arguments):
                return None
            value = arguments[index + 1]
            if not re.fullmatch('[0-9]+', value) or not 1 <= int(value) <= MAX_LIMIT:
                return LIMIT_ERROR
            limit, index = int(value), index + 2
            continue
        if argument.startswith('-'):
            return None
        words.append(argument)
        index += 1
    return (words, limit or DEFAULT_LIMIT) if words else None


def main(arguments):
    if arguments in (['--help'], ['-h']):
        print(usage() + HELP, end='')
        return 0
    parsed = parse_arguments(arguments)
    if parsed is None:
        return fail(usage())
    if isinstance(parsed, str):
        return fail(parsed)
    words, limit = parsed
    values, error = sibling('xml_info').load_values()
    if error:
        return fail(error)
    roots = [root for root in values['ADDON_ROOTS'].split('\n') if root]
    print(format_modules(*find_modules(load_modules(roots), ' '.join(words), limit)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
