"""What the environment is missing, by name (v0.22.0 S6): `doctor --environment` runs this file with the
environment's Python (`<env>/bin/python -I -B dependencies.py ...`, tools/environment_checks.sh), which knows what
is installed there. It reads, never imports, and installs nothing:

- Odoo's requirements (--odoo-requirements, the requirements.txt of the configured source) and the project's
  requirement files (runtime.in and dev.in of --project-requirements, the series' requirements directory), with
  the files they include with -r (relative to the including file; each file read once, so the include of Odoo's
  requirements is not read again). A requirement whose environment marker does not match this Python is left out,
  as pip leaves it out; other options (-c, -e, --index-url...) and lines that are not a name are ignored.
- The external_dependencies of each module of the --addons roots (a directory holding one of the --manifest-name
  files, read with ast.literal_eval), checked the way the series' Odoo checks them when it installs the module
  (tools/odoo_versions.py manifest_names, manifest_python_markers): a python entry is skipped on a marker that
  does not match only with --manifest-markers, and passes when the whole entry is an importable module (located,
  never imported); a bin entry is looked for on PATH (shutil.which, as Odoo's find_in_path).

Names are compared, PEP 503-normalized, with the distributions installed for this Python (importlib.metadata when
it exists, and the names of the .dist-info and .egg-info directories on sys.path, which is all Python 3.7 has);
versions are not compared (S5). It prints `PASS dependencies` (exit 0), or `FAIL missing_dependencies=<n>`, one
line per missing name with where it is required, and the fix lines (exit 1). The environment's Python may be 3.7:
only the standard library, and the 3.7 grammar.
"""
from __future__ import annotations

import argparse
import ast
import importlib.machinery
import importlib.util
import os
import platform
import re
import shlex
import shutil
import sys

PROJECT_FILES = ('runtime.in', 'dev.in')
ODOO_LABEL = 'requirements.txt'
COMMENT = re.compile(r'(^|\s+)#.*$')
INCLUDE = re.compile(r'(?:--requirement|-r)(?:\s*=\s*|\s*)(\S+)')
REQUIREMENT = re.compile(r'\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)(.*)$', re.DOTALL)
AFTER_NAME = re.compile(r'\s*(?:$|[\[(<>=!~;@])|\s+--')
MODULE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*')
TOKEN = re.compile(r'''\s*(?:(?P<string>'[^']*'|"[^"]*")|(?P<op>===|==|!=|<=|>=|~=|<|>|not\s+in(?![\w.])|in(?![\w.]))'''
                   r'''|(?P<paren>[()])|(?P<word>[A-Za-z_][A-Za-z0-9_.]*))''')
RELEASE = re.compile(r'[0-9]+(?:\.[0-9]+)*')


def normalize(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


def marker_environment() -> dict:
    """The PEP 508 marker variables of this Python."""
    info = sys.implementation.version
    implementation = '{}.{}.{}'.format(info.major, info.minor, info.micro)
    if info.releaselevel != 'final':
        implementation += info.releaselevel[0] + str(info.serial)
    return {
        'implementation_name': sys.implementation.name, 'implementation_version': implementation,
        'os_name': os.name, 'platform_machine': platform.machine(), 'platform_release': platform.release(),
        'platform_system': platform.system(), 'platform_version': platform.version(),
        'python_full_version': platform.python_version(),
        'platform_python_implementation': platform.python_implementation(),
        'python_version': '.'.join(platform.python_version_tuple()[:2]), 'sys_platform': sys.platform, 'extra': '',
    }


def release(text: str):
    match = RELEASE.match(text)
    return tuple(int(part) for part in match.group(0).split('.')) if match else None


def padded(left: tuple, right: tuple):
    width = max(len(left), len(right))
    return left + (0,) * (width - len(left)), right + (0,) * (width - len(right))


def compare(left: str, op: str, right: str) -> bool:
    """`left op right` as packaging evaluates a marker: a version comparison when right is a version, else (==, !=,
    in, not in) a string one. ValueError when neither applies."""
    if op == 'in':
        return left in right
    if op == 'not in':
        return left not in right
    if op == '===':
        return left == right
    if op in ('==', '!=') and right.endswith('.*') and RELEASE.fullmatch(right[:-2]):
        prefix, value = release(right[:-2]), release(left)
        matched = value is not None and padded(value, prefix)[0][:len(prefix)] == prefix
        return matched if op == '==' else not matched
    value, bound = release(left), (release(right) if RELEASE.fullmatch(right) else None)
    if value is None or bound is None:
        if op in ('==', '!='):
            return (left == right) == (op == '==')
        raise ValueError(op)
    if op == '~=':
        if len(bound) < 2:
            raise ValueError(op)
        low, high = padded(value, bound)
        return low >= high and value[:len(bound) - 1] == bound[:-1]
    value, bound = padded(value, bound)
    return {'==': value == bound, '!=': value != bound, '<': value < bound, '<=': value <= bound,
            '>': value > bound, '>=': value >= bound}[op]


def evaluate(marker: str, values: dict) -> bool:
    """A PEP 508 marker: or, and, parentheses and comparisons; ValueError for one it cannot read."""
    text = marker.strip()
    items, position = [], 0
    while position < len(text):
        match = TOKEN.match(text, position)
        if not match or match.end() == position:
            raise ValueError(marker)
        items.append((match.lastgroup, match.group(match.lastgroup)))
        position = match.end()
        while position < len(text) and text[position].isspace():
            position += 1
    index = [0]

    def take():
        if index[0] >= len(items):
            raise ValueError(marker)
        index[0] += 1
        return items[index[0] - 1]

    def peek(value):
        return index[0] < len(items) and items[index[0]][1] == value

    def operand():
        kind, value = take()
        if kind == 'string':
            return value[1:-1]
        if kind == 'word' and value in values:
            return values[value]
        raise ValueError(marker)

    def atom():
        if peek('('):
            take()
            result = disjunction()
            if take()[1] != ')':
                raise ValueError(marker)
            return result
        left = operand()
        kind, op = take()
        if kind != 'op':
            raise ValueError(marker)
        return compare(left, ' '.join(op.split()), operand())

    def conjunction():
        result = atom()
        while peek('and'):
            take()
            result = atom() and result
        return result

    def disjunction():
        result = conjunction()
        while peek('or'):
            take()
            result = conjunction() or result
        return result

    result = disjunction()
    if index[0] != len(items):
        raise ValueError(marker)
    return result


def applies(marker, values: dict) -> bool:
    """Whether a requirement with this marker (None: none) applies; one that cannot be read applies (it is checked
    rather than dropped)."""
    if marker is None:
        return True
    try:
        return evaluate(marker, values)
    except (ValueError, KeyError, IndexError):
        return True


def parse(text: str):
    """(name, marker or None) of a requirement, or None when it does not start with a distribution name."""
    head, _separator, marker = text.partition(';')
    match = REQUIREMENT.match(head)
    if not match or not AFTER_NAME.match(match.group(2)):
        return None
    return match.group(1), marker.strip() or None


def logical_lines(text: str):
    """The lines of a requirement file, continuations joined and comments removed."""
    joined = re.sub(r'\\\r?\n', '', text)
    for line in joined.splitlines():
        line = COMMENT.sub('', line).strip()
        if line:
            yield line


def read_requirements(path: str, label, seen: set, values: dict, found: list) -> None:
    """Append (name, where) for each requirement of path (and of the files it includes) that applies here."""
    path = os.path.normpath(path)
    real = os.path.realpath(path)
    if real in seen:
        return
    seen.add(real)
    try:
        with open(path, encoding='utf-8') as handle:
            text = handle.read()
    except (OSError, UnicodeError):
        return
    for line in logical_lines(text):
        include = INCLUDE.fullmatch(line)
        if include:
            read_requirements(os.path.join(os.path.dirname(path), include.group(1)), None, seen, values, found)
            continue
        if line.startswith('-'):
            continue
        requirement = parse(line)
        if requirement and applies(requirement[1], values):
            found.append((requirement[0], label or path))


def manifests(roots: list, names: list):
    """(module, manifest) for each module of the addon roots, in their order; a module name is taken once."""
    taken = set()
    for root in roots:
        try:
            entries = sorted(os.listdir(root))
        except OSError:
            continue
        for entry in entries:
            if entry in taken:
                continue
            for name in names:
                path = os.path.join(root, entry, name)
                if os.path.isfile(path):
                    taken.add(entry)
                    yield entry, path
                    break


def external_dependencies(path: str) -> dict:
    try:
        with open(path, encoding='utf-8') as handle:
            manifest = ast.literal_eval(handle.read())
    except (OSError, UnicodeError, SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
        return {}
    depends = manifest.get('external_dependencies') if isinstance(manifest, dict) else None
    return depends if isinstance(depends, dict) else {}


def entries(depends: dict, key: str) -> list:
    value = depends.get(key, [])
    return [item for item in value if isinstance(item, str) and item.strip()] if isinstance(value, (list, tuple)) else []


def installed() -> set:
    """The normalized names of the distributions installed for this Python."""
    names = set()
    try:
        from importlib import metadata
    except ImportError:
        metadata = None
    if metadata is not None:
        for distribution in metadata.distributions():
            try:
                fields = distribution.metadata
                name = fields.get('Name') if fields is not None else None
            except Exception:  # a broken distribution: its directory name below still counts
                name = None
            if isinstance(name, str) and name:
                names.add(normalize(name))
    for entry in sys.path:
        try:
            items = os.listdir(entry)
        except OSError:
            continue
        for item in items:
            for suffix in ('.dist-info', '.egg-info'):
                if item.endswith(suffix):
                    names.add(normalize(item[:-len(suffix)].split('-')[0]))
    return names


def importable(name: str) -> bool:
    """Whether name is an importable module, located without importing it (nor its packages)."""
    if not MODULE.fullmatch(name):
        return False
    parts = name.split('.')
    try:
        spec = importlib.util.find_spec(parts[0])
        for index in range(1, len(parts)):
            locations = spec.submodule_search_locations if spec is not None else None
            if not locations:
                return False
            spec = importlib.machinery.PathFinder.find_spec('.'.join(parts[:index + 1]), list(locations))
    except (ImportError, ValueError):
        return False
    return spec is not None


def add(table: dict, key: str, name: str, where: str) -> None:
    places = table.setdefault(key, (name, []))[1]
    if where not in places:
        places.append(where)


def missing(arguments, values: dict):
    """(python, bin): the missing names, each with its shown name and the places that require it, in order."""
    have = installed()
    python, programs = {}, {}
    found, seen = [], set()
    if arguments.odoo_requirements:
        read_requirements(arguments.odoo_requirements, ODOO_LABEL, seen, values, found)
    if arguments.project_requirements:
        for name in PROJECT_FILES:
            read_requirements(os.path.join(arguments.project_requirements, name), None, seen, values, found)
    for name, where in found:
        if normalize(name) not in have:
            add(python, normalize(name), name, where)
    for module, path in manifests(arguments.addons, arguments.manifest_name):
        depends, where = external_dependencies(path), module + ' manifest'
        for entry in entries(depends, 'python'):
            requirement = parse(entry)
            if requirement is None:
                if not importable(entry.strip()):
                    add(python, entry.strip(), entry.strip(), where)
                continue
            name, marker = requirement
            if arguments.manifest_markers and not applies(marker, values):
                continue
            if normalize(name) not in have and not importable(entry.strip()):
                add(python, normalize(name), name, where)
        for program in entries(depends, 'bin'):
            if shutil.which(program) is None:
                add(programs, program, program, where)
    return python, programs


def report(arguments, python: dict, programs: dict) -> list:
    if not python and not programs:
        return ['PASS dependencies']
    lines = ['FAIL missing_dependencies={}'.format(len(python) + len(programs))]
    lines += ['  missing: {} ({})'.format(name, ', '.join(places)) for name, places in python.values()]
    if python:
        environment = arguments.environment
        executable = shlex.quote(os.path.join(environment, 'bin', 'python'))
        names = ' '.join(shlex.quote(name) for name, _places in python.values())
        lines.append('  fix: install the Python distributions above into {} with your own tool, for example uv pip '
                     'install --python {} {} or {} -m pip install {}; then run {}'.format(
                         environment, executable, names, executable, names, arguments.again))
    lines += ['  missing_bin: {} ({})'.format(name, ', '.join(places)) for name, places in programs.values()]
    if programs:
        names = ' '.join(shlex.quote(name) for name, _places in programs.values())
        lines.append('  fix: install {} with the system package manager, then run {}'.format(names, arguments.again))
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='dependencies.py')
    parser.add_argument('--environment', required=True)
    parser.add_argument('--again', required=True)
    parser.add_argument('--odoo-requirements')
    parser.add_argument('--project-requirements')
    parser.add_argument('--addons', action='append', default=[])
    parser.add_argument('--manifest-name', action='append', default=[])
    parser.add_argument('--manifest-markers', action='store_true')
    arguments = parser.parse_args(argv)
    python, programs = missing(arguments, marker_environment())
    print('\n'.join(report(arguments, python, programs)))
    return 1 if python or programs else 0


if __name__ == '__main__':
    sys.exit(main())
