"""The checks and the manifest edit of `oasis scaffold` (v0.24.0 S4); tools/scaffold runs Odoo's own template.

  scaffold.py target <checkout root> <name> <path given: true|false> <path> <addons path>...
      prints the addons path the module goes to, or refuses (exit 2) before anything is written: an invalid
      module name, a --path that is not one of the addons paths (a relative one resolves from the checkout
      root), no --path with several addons paths, an addons path that is not a directory, and a module path
      that already exists.
  scaffold.py version <__manifest__.py> <version>
      sets the one `version` entry of a freshly generated manifest to <version>, changing no other byte
      (exit 1 when the manifest has no single plain `version` string).
"""
import os
from pathlib import Path
import re
import sys

NAME = re.compile(r'[a-z][a-z0-9_]*')
# The `version` key anywhere, and as one plain string literal followed by the end of its entry (config.py reads a
# manifest's version with the same two patterns).
VERSION_KEY = re.compile(r'''["']version["']\s*:''')
VERSION_ENTRY = re.compile(r'''(["']version["']\s*:\s*)(["'])([^"'\\\n]*)\2(\s*[,}])''')


def fail(message: str, code: int = 2) -> int:
    print(message, file=sys.stderr)
    return code


def target(root: Path, name: str, given: bool, path: str, roots: list[str]) -> int:
    if not NAME.fullmatch(name):
        return fail(f'Invalid module name: {name}; use a lowercase letter, then lowercase letters, digits or '
                    'underscores (^[a-z][a-z0-9_]*$).')
    addons = list(dict.fromkeys(roots))
    listed = ', '.join(addons)
    if given:
        chosen = str((root / path).resolve())
        if chosen not in addons:
            return fail(f'--path {path} is not an addons path of this checkout; use one of: {listed}')
    elif len(addons) > 1:
        return fail(f'This checkout has several addons paths; pass --path with one of: {listed}')
    else:
        chosen = addons[0]
    if not os.path.isdir(chosen):
        return fail(f'Addons path is not a directory: {chosen}')
    module = os.path.join(chosen, name)
    if os.path.lexists(module):
        return fail(f'Module path already exists: {module}')
    print(chosen)
    return 0


def version(manifest: Path, value: str) -> int:
    try:
        text = manifest.read_bytes().decode('utf-8')
    except (OSError, UnicodeError):
        text = ''
    entries = list(VERSION_ENTRY.finditer(text))
    if len(VERSION_KEY.findall(text)) != 1 or len(entries) != 1:
        return 1
    [entry] = entries
    manifest.write_bytes((text[:entry.start(3)] + value + text[entry.end(3):]).encode('utf-8'))
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 6 and argv[0] == 'target' and argv[3] in ('true', 'false'):
        return target(Path(argv[1]), argv[2], argv[3] == 'true', argv[4], argv[5:])
    if len(argv) == 3 and argv[0] == 'version':
        return version(Path(argv[1]), argv[2])
    return fail('Usage: scaffold.py target <root> <name> <true|false> <path> <addons path>... | '
                'version <manifest> <version>')


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
