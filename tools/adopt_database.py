#!/usr/bin/env python3
"""The new name of a database adopt-database brings into this checkout's namespace (internal CLI behind
tools/adopt-database, v0.23.0 S4).

Usage:
  adopt_database.py name <project_root> <dev_prefix> <test_prefix> <slug> <kind> <main_root> <old> [<new>]
      prints the new name of old, or refuses (exit 2, the reason on stderr); reads no database
  adopt_database.py filestore <old> <new>
      prints the filestore directory that moves with old (or `none`), as trash.py filestore; when the new path is
      taken while old has no filestore, the refusal (exit 2) also says how to move a leftover back

<kind> and <main_root> are CHECKOUT_KIND and CHECKOUT_MAIN_ROOT (tools/config.py). The old name is refused when it is
a PostgreSQL system name (postgres, template0, template1), a trash name, under the database prefix of another series
of the workspace, or in the namespace of a checkout oasis knows: this one, or another checkout of its repository
(`git worktree list`, as gc and the trash decide; tools/gc.py checkout_slugs), the main checkout without a slug
included. The longest namespace that holds the name owns it. Checkouts of other repositories are not known.
The same rule refuses a new name another checkout owns (a main checkout without a slug: a name in a worktree's
namespace).

The new name: <new> when it starts with this checkout's dev or test namespace (<prefix>[<slug>_]); else <new> is the
suffix after the namespace of the old name's kind; without <new>, the suffix is the old name's tail after its first
`_dev_` or `_test_` part (or a leading `dev_` or `test_`), which also gives the kind; a suffix for an old name with
neither part goes under the dev prefix. tools/adopt-database then checks it with common.sh's guards.
"""
from pathlib import Path
import os
import re
import shlex
import sys

import trash

config = trash.config
gc = trash.gc

SYSTEM = ('postgres', 'template0', 'template1')
KIND = re.compile(r'(?:^|_)(dev|test)_')
USAGE = ('Usage: adopt_database.py name <root> <dev> <test> <slug> <kind> <main root> <old> [<new>] | '
         'filestore <old> <new>')
NOBODY = object()


def refused(old, reason):
    return trash.Refused(f'Refusing to adopt {old}: {reason}')


def workspace_prefixes(root):
    """{prefix: series} of every series of the workspace file root reads (dev and test prefixes)."""
    workspace = config.workspace_file(root)
    if workspace is None:
        raise config.InvalidConfig(config.missing_configuration(root))
    document = config.checked_workspace(workspace)
    prefixes = {}
    for series in config.declared_series(document, workspace):
        tooling = config.series_tooling(document, workspace, series)
        for key in ('dev_prefix', 'test_prefix'):
            if isinstance(tooling.get(key), str):
                prefixes.setdefault(tooling[key], series)
    return prefixes


def known_checkouts(root, slug, kind, main_root):
    """The slugs of the checkouts oasis knows ('' for a main checkout without one), with this checkout's; None
    stands for a main checkout git does not name (a linked worktree whose git failed)."""
    slugs = set(gc.checkout_slugs(root)) | {slug}
    if kind == 'linked':
        main = Path(main_root) if main_root else None
        if main is None:
            slugs.add(None)
        elif gc.profile_slug(main) is None:
            slugs.add('')
    return slugs


def owner(name, prefix, checkouts):
    """The checkout whose namespace under prefix holds name (the longest one), or NOBODY."""
    owners = []
    for other in checkouts:
        space = prefix + (f'{other}_' if other else '')
        if name.startswith(space) and len(name) > len(space):
            owners.append((len(space), other is not None, other))
    return max(owners)[2] if owners else NOBODY


def checkout_of(other, prefix):
    if other == '':
        return f'the main checkout ({prefix}<name>)'
    return f'checkout {other} ({prefix}{other}_<name>)'


def check_old(old, prefix, slug, checkouts):
    """Refused when a known checkout's namespace under prefix holds old (the longest one owns it)."""
    found = owner(old, prefix, checkouts)
    if found is NOBODY:
        return
    if found == slug:
        raise refused(old, 'it is already a database of this checkout.')
    if found is None:
        raise refused(old, f'git does not name the main checkout of this worktree, which may own {prefix}<name>.')
    raise refused(old, f'it belongs to {checkout_of(found, prefix)}.')


def check_new(old, new, prefix, slug, checkouts):
    """Refused when the longest known namespace under prefix that holds new is another checkout's."""
    found = owner(new, prefix, checkouts)
    if found is NOBODY or found == slug:
        return
    if found is None:
        raise refused(old, f'the new name {new} may belong to the main checkout of this worktree, which git does '
                           f'not name ({prefix}<name>).')
    raise refused(old, f'the new name {new} belongs to {checkout_of(found, prefix)}.')


def new_name(root, dev, test, slug, kind, main_root, old, given=None):
    if old in SYSTEM:
        raise refused(old, 'it is a PostgreSQL system or template database.')
    if trash.TRASH.fullmatch(old):
        raise refused(old, 'names ending in _trash_<YYYYMMDD>_<HHMMSS> belong to the trash.')
    prefixes = workspace_prefixes(root)
    prefixes.setdefault(dev, '')
    prefixes.setdefault(test, '')
    checkouts = known_checkouts(root, slug, kind, main_root)
    matching = sorted((prefix for prefix in prefixes if old.startswith(prefix)), key=len)
    if matching:
        prefix = matching[-1]
        if prefix not in (dev, test):
            raise refused(old, f'{prefix}<name> is the database prefix of series {prefixes[prefix]}.')
        check_old(old, prefix, slug, checkouts)
    new = derived_name(dev, test, slug, old, given)
    prefix = max((prefix for prefix in (dev, test) if new.startswith(prefix)), key=len)
    check_new(old, new, prefix, slug, checkouts)
    return new


def derived_name(dev, test, slug, old, given):
    spaces = {'dev': dev + (f'{slug}_' if slug else ''), 'test': test + (f'{slug}_' if slug else '')}
    if given is not None and any(given.startswith(space) for space in spaces.values()):
        return given
    part = KIND.search(old)
    if given is not None:
        return spaces[part.group(1) if part else 'dev'] + given
    if part is None or not old[part.end():]:
        raise trash.Refused(f'Cannot derive the new name of {old}: it has no _dev_ or _test_ part followed by a '
                            'name; give the new name or its suffix after it.')
    return spaces[part.group(1)] + old[part.end():]


def filestore(old, new):
    """The filestore directory that moves with old (None without one); Refused when it cannot move. A taken new path
    while old has no filestore may be a filestore an interrupted adopt-database left there: the refusal says how to
    move it back."""
    try:
        origin, _destination = trash.filestores(old, new)
    except trash.Refused as exc:
        origin, destination = trash.test_temp.filestore_path(old), trash.test_temp.filestore_path(new)
        if origin is None or os.path.lexists(origin) or not os.path.isdir(destination):
            raise
        raise trash.Refused(f'{exc}\n{old} has no filestore at {origin}: when {destination} is its filestore, left '
                            f'there by an interrupted adopt-database, move it back (mv {shlex.quote(str(destination))} '
                            f'{shlex.quote(str(origin))}), then run adopt-database again.') from exc
    return origin


def main(argv):
    if not (argv[:1] == ['name'] and len(argv) in (8, 9) or argv[:1] == ['filestore'] and len(argv) == 3):
        print(f'ERROR: {USAGE}', file=sys.stderr)
        return 2
    try:
        if argv[0] == 'filestore':
            print(filestore(*argv[1:]) or 'none')
            return 0
        root, dev, test, slug, kind, main_root, old, *given = argv[1:]
        print(new_name(Path(root), dev, test, slug, kind, main_root, old, *given))
    except trash.Refused as exc:
        print(exc, file=sys.stderr)
        return 2
    except config.InvalidConfig as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
