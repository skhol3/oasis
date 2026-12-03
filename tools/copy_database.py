#!/usr/bin/env python3
"""The checks and the filestore copy of copy-database (internal CLI behind tools/copy-database, v0.24.0 S3).

Usage:
  copy_database.py check <project_root> <dev_prefix> <test_prefix> <slug> <kind> <main_root> <source> <target>
      refuses (exit 2, the reason on stderr) a source or target that another checkout oasis knows owns; reads no
      database
  copy_database.py filestore <source> <target>
      prints the filestore directory that is copied with source (or `none`); exit 2 when it cannot be copied: it is
      not a directory, or the target's filestore path exists
  copy_database.py copy-filestore <source> <target>
      the same checks, then copies <data_dir>/filestore/<source> to <data_dir>/filestore/<target>; when the copy
      fails it removes what it copied, so no target filestore is left (exit 1), or exits 3 when it cannot remove
      that partial copy (it is left at the target path)
  copy_database.py remove-filestore <target>
      removes <data_dir>/filestore/<target> (tools/test_temp.py remove_filestore): the rollback of an interrupted
      copy; exit 1 when it is left
  copy_database.py lock-file <project_root> <target>
      prints the lock file of copies into <target>: copy-<target>.lock (0600, created when missing) in the checkout's
      runtime state directory (tools/runtime_state.py state_dir, the one of server.json and menu.json)
  copy_database.py lock <descriptor>
      takes an exclusive lock (flock, non-blocking) of the lock file open at <descriptor>, which the caller holds
      for its whole run: the lock belongs to the open file, so it outlives this process and ends when the caller's
      descriptor (and every copy its children inherited) is closed; exit 3 when another run holds it

common.sh's guards already limited both names to this checkout's namespace (prefix and slug). In a main checkout
without a slug that namespace also holds its linked worktrees' namespaces: the ownership rule of adopt-database
(tools/adopt_database.py, the checkouts `git worktree list` names, the longest namespace that holds a name owns it)
refuses those names. Filestores are <DATA_DIR>/filestore/<database> (tools/test_temp.py filestore_path); the source
filestore is only read, and a symbolic link inside it is copied as a link.
"""
from pathlib import Path
import fcntl
import os
import re
import shutil
import stat
import sys

import adopt_database
import runtime_state
import trash

config = trash.config
test_temp = trash.test_temp
USAGE = ('Usage: copy_database.py check <root> <dev> <test> <slug> <kind> <main root> <source> <target> | '
         'filestore <source> <target> | copy-filestore <source> <target> | remove-filestore <target> | '
         'lock-file <root> <target> | lock <descriptor>')
# The guarded database names (common.sh): ASCII letters, digits and `_` only.
NAME = re.compile(r'[A-Za-z0-9_]+')
HELD = 3


def check(root, dev, test, slug, kind, main_root, source, target):
    """Refused when a checkout other than this one owns source or target (see the module docstring)."""
    checkouts = adopt_database.known_checkouts(root, slug, kind, main_root)
    for name, refusal in ((source, f'Refusing to copy {source}'), (target, f'Refusing to copy to {target}')):
        prefixes = [prefix for prefix in (dev, test) if name.startswith(prefix)]
        if not prefixes:
            continue
        prefix = max(prefixes, key=len)
        found = adopt_database.owner(name, prefix, checkouts)
        if found is adopt_database.NOBODY or found == slug:
            continue
        if found is None:
            raise trash.Refused(f'{refusal}: it may belong to the main checkout of this worktree, which git does not '
                                f'name ({prefix}<name>).')
        raise trash.Refused(f'{refusal}: it belongs to {adopt_database.checkout_of(found, prefix)}.')


def filestores(source, target):
    """(source filestore directory or None, target path); Refused when it cannot be copied."""
    origin, destination = test_temp.filestore_path(source), test_temp.filestore_path(target)
    if origin is None:
        return None, None
    if os.path.lexists(destination):
        raise trash.Refused(f'Filestore path already exists: {destination}')
    try:
        mode = os.lstat(origin).st_mode
    except FileNotFoundError:
        return None, destination
    except OSError as exc:
        raise trash.Refused(f'Cannot read the filestore of {source}: {origin}') from exc
    if not stat.S_ISDIR(mode):
        raise trash.Refused(f'Filestore of {source} is not a directory; not copied: {origin}')
    return origin, destination


def copy_filestore(source, target):
    """0 when the filestore is copied (or there is none), 1 when the copy failed and what it copied is removed, 3
    when the copy failed and its partial copy is left at the target path."""
    origin, destination = filestores(source, target)
    if origin is None:
        return 0
    try:
        # The directory first: when it exists already, nothing here created it and nothing is removed.
        os.mkdir(destination)
    except OSError:
        print(f'Cannot copy the filestore of {source}: {origin} -> {destination}', file=sys.stderr)
        return 1
    try:
        shutil.copytree(origin, destination, symlinks=True, dirs_exist_ok=True)
    except (OSError, shutil.Error, KeyboardInterrupt):
        print(f'Cannot copy the filestore of {source}: {origin} -> {destination}', file=sys.stderr)
        shutil.rmtree(destination, ignore_errors=True)
        if os.path.lexists(destination):
            print(f'Cannot remove the partial filestore copy: {destination}', file=sys.stderr)
            return 3
        return 1
    return 0


def check_lock(descriptor, path):
    """The lock file open at descriptor is a regular file of the current user, 0600."""
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        raise runtime_state.StateError(f'Copy lock is not a regular file of the current user: {path}')
    if stat.S_IMODE(info.st_mode) != 0o600:
        os.fchmod(descriptor, 0o600)


def lock_file(root, target):
    """The path of the lock of copies into target (see the module usage), created 0600 when missing."""
    if not NAME.fullmatch(target):
        raise trash.Refused('Database name must use only letters, numbers, and underscores.')
    path = runtime_state.state_dir(root, create=True) / f'copy-{target}.lock'
    try:
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError as exc:
        raise runtime_state.StateError(f'Cannot open the copy lock: {path}') from exc
    try:
        check_lock(descriptor, path)
    finally:
        os.close(descriptor)
    return path


def lock(descriptor):
    """0 when the lock of the file open at descriptor is taken, HELD when another open file holds it."""
    try:
        check_lock(descriptor, f'descriptor {descriptor}')
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return HELD
    except OSError as exc:
        raise runtime_state.StateError(f'Cannot lock the copy lock (descriptor {descriptor}): {exc}') from exc
    return 0


def main(argv):
    command, args = (argv[0], argv[1:]) if argv else ('', [])
    try:
        if command == 'check' and len(args) == 8:
            check(Path(args[0]), *args[1:])
            return 0
        if command == 'filestore' and len(args) == 2:
            origin, _destination = filestores(*args)
            print(origin or 'none')
            return 0
        if command == 'copy-filestore' and len(args) == 2:
            return copy_filestore(*args)
        if command == 'remove-filestore' and len(args) == 1:
            return 0 if test_temp.remove_filestore(args[0]) else 1
        if command == 'lock-file' and len(args) == 2:
            print(lock_file(Path(args[0]), args[1]))
            return 0
        if command == 'lock' and len(args) == 1 and args[0].isdigit():
            return lock(int(args[0]))
    except trash.Refused as exc:
        print(exc, file=sys.stderr)
        return 2
    except runtime_state.StateError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2
    except config.InvalidConfig as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2
    print(f'ERROR: {USAGE}', file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
