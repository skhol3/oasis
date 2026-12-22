"""copy-database (v0.24.0 S3): copies a database of this checkout and its filestore into a new database of this
checkout's namespace (CREATE DATABASE <target> TEMPLATE <source>). Tier B: without --confirm <target> it prints the
plan and refuses naming the exact command; nothing changes. Fixtures: tests/test_trash.py (the stateful fake docker),
extended with the copy statement copy-database sends.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import hashlib
import json
import os
import re
import shlex
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import time
import unittest

import test_lifecycle as lifecycle
import test_shared_conf as shared
import test_trash as trash

ANCHOR = "if sql.startswith('ALTER DATABASE'):"
# CREATE DATABASE "<target>" TEMPLATE "<source>": PostgreSQL refuses it while the source has another session or when
# the target exists; FAKE_COPY_FAILS makes it fail anyway. The copy has no comment (a database comment is not copied).
# FAKE_COPY_SIGNALS=<INT|TERM|HUP> sends that signal to the copy-database process right after the copy, before the
# filestore copy starts (with FAKE_COPY_SIGNALS_BEFORE: instead of the copy, which then fails); FAKE_COPY_MAKES
# names a directory created before that signal (a partial target filestore). FAKE_COPY_RUNS: the docker client
# stops while PostgreSQL still copies, as a real one does: with FAKE_COPY_SIGNALS the signal goes to the whole
# process group (Ctrl-C), the client catches it even when its caller ignores it (Go's signal.Notify) and exits 1,
# possibly before copy-database sees the signal; without it the client just fails (exit 1). The statement keeps
# running: the copy commits later (finish_running) unless pg_cancel_backend cancels it first;
# FAKE_COPY_UNCANCELLABLE: cancelling does not stop it. FAKE_COPY_FAILS_AFTER: the copy commits, then the client
# fails (exit 1). FAKE_EXISTS_FAILS_AFTER_COPY: once the copy is made, the existence query of any database fails.
# pg_cancel_backend: pg_stat_activity holds, for each active statement, the exact text psql sent (query) and the
# application_name of its session (PGAPPNAME of the exec, `psql` without it); the WHERE clause (its `query ~*` pattern,
# `position(... in query)` needle and `application_name = '...'`) is applied to each of them, as PostgreSQL would. The
# statements: this run's (FAKE_COPY_RUNS) and the ones in state['others'] (another run's, seeded by a test).
# FAKE_COPY_WAITS=<directory>: the copy writes <directory>/started, then waits for <directory>/release.
# FAKE_TARGET_APPEARS: something else creates the target (and its filestore) right before the copy, which then fails
# as PostgreSQL does (SQLSTATE 42P04, shown with psql's VERBOSITY=verbose).
COPY_BRANCH = r'''def interrupt(name):
    # The run itself: the outermost copy-database process above this one (a subshell of it runs the client).
    import signal, subprocess
    pid, found = os.getppid(), None
    while pid > 1:
        ppid, args = subprocess.run(['ps', '-o', 'ppid=,args=', '-p', str(pid)], capture_output=True,
                                    text=True).stdout.strip().split(None, 1)
        if 'tools/copy-database' in args:
            found = pid
        elif found:
            break
        pid = int(ppid)
    if found is None:
        raise SystemExit('no copy-database process')
    os.kill(found, getattr(signal, 'SIG' + name))
def stop_client(name):
    import signal, subprocess, time
    leader = subprocess.run(['ps', '-o', 'args=', '-p', str(os.getpgid(0))], capture_output=True, text=True).stdout
    if 'tools/copy-database' not in leader:
        raise SystemExit('copy-database does not lead its process group')
    number = getattr(signal, 'SIG' + name)
    def stopped(*_):
        raise SystemExit(1)
    signal.signal(number, stopped)
    os.killpg(os.getpgid(0), number)
    time.sleep(10)
    raise SystemExit('the client was not stopped')
def activity():
    rows = list(state.get('others', []))
    if state.get('running'):
        target, source, application = state['running']
        rows.insert(0, {'query': f'CREATE DATABASE "{target}" TEMPLATE "{source}"', 'application': application,
                        'own': True})
    return rows
if sql.startswith('CREATE DATABASE'):
    found = re.fullmatch(r'CREATE DATABASE "(\w+)" TEMPLATE "(\w+)"', sql)
    application = next((arg.split('=', 1)[1] for arg in argv[:argv.index('sh')] if arg.startswith('PGAPPNAME=')),
                       'psql')
    signal_name = os.environ.get('FAKE_COPY_SIGNALS')
    if os.environ.get('FAKE_COPY_WAITS'):
        import time
        waits = os.environ['FAKE_COPY_WAITS']
        open(os.path.join(waits, 'started'), 'w').close()
        for _ in range(400):
            if os.path.exists(os.path.join(waits, 'release')):
                break
            time.sleep(0.05)
        with open(state_path) as stream:
            state = json.load(stream)
        databases = state['databases']
    if found and os.environ.get('FAKE_TARGET_APPEARS'):
        databases[found.group(1)] = {'size': 1, 'comment': 'someone else', 'sessions': 1}
        save()
        os.makedirs(os.path.join(os.environ['FAKE_TARGET_APPEARS'], found.group(1), 'zz'))
    if signal_name and os.environ.get('FAKE_COPY_SIGNALS_BEFORE'):
        interrupt(signal_name)
        raise SystemExit(1)
    if not found or os.environ.get('FAKE_COPY_FAILS'):
        print('ERROR:  copy failed', file=sys.stderr)
        raise SystemExit(1)
    target, source = found.groups()
    if target in databases:
        code = '42P04: ' if 'VERBOSITY=verbose' in rest else ''
        print(f'ERROR:  {code}database "{target}" already exists', file=sys.stderr)
        raise SystemExit(1)
    if source not in databases or databases[source]['sessions']:
        print('ERROR:  cannot copy', file=sys.stderr)
        raise SystemExit(1)
    if os.environ.get('FAKE_COPY_RUNS'):
        state['running'] = [target, source, application]
        save()
        if signal_name:
            stop_client(signal_name)
        raise SystemExit(1)
    databases[target] = {**databases[source], 'comment': None, 'sessions': 0}
    if os.environ.get('FAKE_COPY_FAILS_AFTER'):
        save()
        print('ERROR:  connection lost', file=sys.stderr)
        raise SystemExit(1)
    if os.environ.get('FAKE_EXISTS_FAILS_AFTER_COPY'):
        state['exists_fails'] = True
    save()
    if os.environ.get('FAKE_COPY_MAKES'):
        os.makedirs(os.environ['FAKE_COPY_MAKES'])
        open(os.path.join(os.environ['FAKE_COPY_MAKES'], 'partial'), 'w').close()
    if signal_name:
        interrupt(signal_name)
elif 'pg_cancel_backend' in sql:
    pattern = re.search(r"query ~\* '((?:[^']|'')*)'", sql)
    needle = re.search(r"position\('((?:[^']|'')*)' in query\)", sql)
    named = re.search(r"application_name = '((?:[^']|'')*)'", sql)
    def matches(row):
        checks = []
        if pattern:
            checks.append(bool(re.search(pattern.group(1).replace("''", "'"), row['query'], re.I)))
        if needle:
            checks.append(needle.group(1).replace("''", "'") in row['query'])
        if named:
            checks.append(named.group(1).replace("''", "'") == row['application'])
        return bool(checks) and all(checks)
    valid = "state = 'active'" in sql and 'pid <> pg_backend_pid()' in sql
    cancelled = [row for row in activity() if valid and matches(row)]
    if cancelled and not os.environ.get('FAKE_COPY_UNCANCELLABLE'):
        if any(row.get('own') for row in cancelled):
            del state['running']
        if 'others' in state:
            state['others'] = [row for row in state['others'] if row not in cancelled]
        save()
    print(len(cancelled))
elif 'SELECT 1 FROM pg_database' in sql and state.get('exists_fails'):
    print('psql: error: connection refused', file=sys.stderr)
    raise SystemExit(2)
el'''
assert trash.FAKE_DOCKER.count(ANCHOR) == 1
FAKE_DOCKER = trash.FAKE_DOCKER.replace(ANCHOR, COPY_BRANCH + ANCHOR)
USAGE = 'Usage: {} copy-database <source> <target> [--terminate] [--confirm <target>]\n'
STATEMENT = 'CREATE DATABASE "cc_dev_tea" TEMPLATE "cc_dev_coffee"'
ENTRY = {'size': 8_000_000, 'comment': None, 'sessions': 0}
SIGNALS = (('INT', 130), ('TERM', 143), ('HUP', 129))
NAME = 'Database name must use only letters, numbers, and underscores.\n'
# The application_name a run gives its CREATE DATABASE (PGAPPNAME): its pid and 8 random hex digits.
APPLICATION = re.compile(r'oasis-copy-[0-9]+-[0-9a-f]{8}')
# How cancel_database_copy finds this run's CREATE DATABASE in pg_stat_activity: its application_name only.
CANCEL = ("SELECT count(pg_cancel_backend(pid)) FROM pg_stat_activity WHERE application_name = '{}' AND state = "
          "'active' AND pid <> pg_backend_pid()")
OTHER = {'query': 'CREATE DATABASE "cc_dev_tea" TEMPLATE "cc_dev_milk"', 'application': 'oasis-copy-1-0badc0de'}


# v0.32.0 S7: each refusal says which value --confirm repeats.
COPY_RULE = '--confirm repeats what is deleted or created: cc_dev_tea (the new database it creates).\n'

class CopyFixture(trash.TrashFixture):
    def setUp(self):
        super().setUp()
        (self.bindir / 'docker').write_text(FAKE_DOCKER)

    def mutations(self):
        """Every docker call that changes a database: the copy, a rename, a comment, cancel, terminate or drop."""
        return [text for text in (' '.join(argv) for argv in self.calls())
                if any(word in text for word in ('CREATE DATABASE', 'ALTER DATABASE', 'COMMENT ON',
                                                 'pg_cancel_backend', 'pg_terminate_backend', 'dropdb'))]

    def cli(self, *args, root=None, ignore_int=False):
        """In its own process group (a fake client may signal the whole group, as Ctrl-C does); ignore_int: SIGINT
        ignored on entry, as for a background job of a script, so the shell cannot trap it."""
        def entry():
            if ignore_int:
                signal.signal(signal.SIGINT, signal.SIG_IGN)
        return subprocess.run([sys.executable, '-B', str(trash.CLI), '--project', str(root or self.root), *args],
                              cwd=root or self.root, env=self.env, capture_output=True, text=True, input='',
                              start_new_session=True, preexec_fn=entry)

    def application(self):
        """The application_name (PGAPPNAME of the exec) of the copy statement of the last run."""
        [create] = [argv for argv in self.calls() if ' '.join(argv).endswith(STATEMENT)][-1:]
        names = [arg.split('=', 1)[1] for arg in create[:create.index('sh')] if arg.startswith('PGAPPNAME=')]
        self.assertEqual(len(names), 1, create)
        self.assertRegex(names[0], APPLICATION.pattern + '$')
        return names[0]

    def assert_cancel(self, text):
        """text is the cancel query of this run's own statement, matched on its application_name only."""
        self.assertTrue(text.endswith(CANCEL.format(self.application())), text)

    def checks_after(self, statement):
        """The calls after the copy statement: the cancel and existence queries that decide what is left."""
        texts = [' '.join(argv) for argv in self.calls()]
        index = next(number for number, text in enumerate(texts) if text.endswith(statement))
        return [text for text in texts[index + 1:] if 'pg_cancel_backend' in text or 'FROM pg_database' in text]

    def command(self, *args, root=None):
        return shlex.join(['oasis', '--project', str(root or self.root), 'copy-database', *args])

    def assert_refused(self, args, stderr, stdout='', code=2, root=None):
        before = self.snapshot()
        result = self.cli('copy-database', *args, root=root)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (code, stdout, stderr))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.mutations(), [])
        return result

    @staticmethod
    def plan(source, target, filestore='none', size='7.6MB', sessions=0):
        return f'source={source}\nsize={size}\nsessions={sessions}\nfilestore={filestore}\ntarget={target}\n'

    def finish_running(self):
        """PostgreSQL ends the CREATE DATABASE nobody cancelled (FAKE_COPY_RUNS): the copy commits."""
        state = json.loads(self.state.read_text())
        if 'running' in state:
            target, source = state.pop('running')[:2]
            state['databases'][target] = {**state['databases'][source], 'comment': None, 'sessions': 0}
            self.state.write_text(json.dumps(state, indent=1, sort_keys=True))

    def drop_command(self, name):
        return shlex.join(['oasis', '--project', str(self.root), 'drop-database', name, '--confirm', name])

    def tree(self, name):
        root = self.data / 'filestore' / name
        return sorted((str(path.relative_to(root)), path.read_text() if path.is_file() else None)
                      for path in root.rglob('*'))


class CopyDatabaseTests(CopyFixture):
    def test_without_confirm_it_prints_the_plan_names_the_exact_command_and_changes_nothing(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        command = self.command('cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        plan = self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store)
        self.assert_refused(('cc_dev_coffee', 'cc_dev_tea'),
                            'ERROR: copy-database copies cc_dev_coffee and its filestore into the new database '
                            'cc_dev_tea (Tier B: it needs explicit confirmation); nothing changed. '
                            f'Run: {command}\n' + COPY_RULE, stdout=plan)
        for wrong in ('cc_dev_coffee', 'cc_dev_other'):
            with self.subTest(confirm=wrong):
                self.assert_refused(('cc_dev_coffee', 'cc_dev_tea', '--confirm', wrong),
                                    f'ERROR: --confirm {wrong} does not name the new database cc_dev_tea; nothing '
                                    f'changed. Run: {command}\n' + COPY_RULE, stdout=plan)

    def test_confirmed_it_copies_the_database_and_its_filestore_and_leaves_the_source_as_it_was(self):
        for confirm in (('--confirm', 'cc_dev_tea'), ('--confirm=cc_dev_tea',)):
            with self.subTest(confirm=confirm):
                if self.commands.exists():
                    self.commands.unlink()
                shutil.rmtree(self.data, ignore_errors=True)
                self.seed({'cc_dev_coffee': {'comment': 'kept'}, 'cc_dev_other': {}})
                store = self.filestore('cc_dev_coffee')
                (store / 'cd').mkdir()
                (store / 'cd/other').write_text('second\n')
                source = self.tree('cc_dev_coffee')
                result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', *confirm)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertEqual(result.stdout, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store)
                                 + 'Database copied: cc_dev_coffee -> cc_dev_tea\n')
                self.assertEqual(self.databases(), {
                    'cc_dev_coffee': {**ENTRY, 'comment': 'kept'}, 'cc_dev_other': ENTRY, 'cc_dev_tea': ENTRY})
                self.assertEqual(self.filestores(), ['cc_dev_coffee', 'cc_dev_tea'])
                self.assertEqual(self.tree('cc_dev_coffee'), source)
                self.assertEqual(self.tree('cc_dev_tea'), source)
                [statement] = self.mutations()
                self.assertTrue(statement.endswith(STATEMENT), statement)

    def test_a_source_without_a_filestore_copies_the_database_only(self):
        self.seed({'cc_test_coffee': {'size': 512}})
        result = self.cli('copy-database', 'cc_test_coffee', 'cc_test_tea', '--confirm', 'cc_test_tea')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, self.plan('cc_test_coffee', 'cc_test_tea', size='512B')
                         + 'Database copied: cc_test_coffee -> cc_test_tea\n')
        self.assertEqual(sorted(self.databases()), ['cc_test_coffee', 'cc_test_tea'])
        self.assertEqual(self.filestores(), [])

    def test_names_the_guards_refuse_are_refused_before_any_query(self):
        long = 'cc_dev_' + 'x' * 57
        long_test = 'cc_test_' + 'x' * 49
        self.assertEqual((len(long), len(long_test)), (64, 57))
        self.filestore('cc_dev_coffee')
        for args, stderr in (
                (('other_db', 'cc_dev_tea'), 'Managed databases must use cc_dev_<name> or cc_test_<name>: other_db\n'),
                (('cc_dev_coffee', 'other_db'), 'Managed databases must use cc_dev_<name> or cc_test_<name>: '
                                                'other_db\n'),
                (('cc_dev_coffee', 'cc_dev_'), 'Managed databases must use cc_dev_<name> or cc_test_<name>: '
                                               'cc_dev_\n'),
                (('cc_dev_coffee', 'cc_dev_bad-name'), 'Database name must use only letters, numbers, and '
                                                       'underscores.\n'),
                (('cc_dev_coffee_trash_20260101_120000', 'cc_dev_tea'),
                 trash.RESERVED.format('cc_dev_coffee_trash_20260101_120000')),
                (('cc_dev_coffee', 'cc_dev_tea_trash_20260101_120000'),
                 trash.RESERVED.format('cc_dev_tea_trash_20260101_120000')),
                (('cc_dev_coffee', 'cc_dev_tea_r1a2b3c'),
                 'Database names ending in _r<6 hex> are reserved for disposable runs: cc_dev_tea_r1a2b3c\n'),
                (('cc_dev_coffee', 'cc_test_tea_r1a2b3c_update'),
                 'Database names ending in _r<6 hex> are reserved for disposable runs: cc_test_tea_r1a2b3c_update\n'),
                (('cc_dev_coffee', long), f'Database names must be at most 63 bytes: {long}\n'),
                (('cc_dev_coffee', long_test),
                 f'Test databases with an _update sibling must be at most 56 bytes: {long_test}\n')):
            with self.subTest(args=args):
                self.seed({'cc_dev_coffee': {}, args[0]: {}})
                self.assert_refused((*args, '--confirm', args[1]), stderr)
                self.assertEqual(self.calls(), [])

    def test_hostile_and_non_ascii_names_are_refused_before_any_query(self):
        self.seed({'cc_dev_coffee': {}})
        self.filestore('cc_dev_coffee')
        for source, target in (*(('cc_dev_coffee', name) for name in (
                'cc_dev_t\n', 'cc_dev_t"; DROP DATABASE x;--', "cc_dev_t'x", 'cc_dev_té', 'cc_dev_ｔea',
                'cc_dev_t ea', 'cc_dev_a$b', '../cc_dev_x', 'cc_dev_..')), ('cc_dev_coffee\n', 'cc_dev_tea')):
            with self.subTest(source=source, target=target):
                self.assert_refused((source, target, '--confirm', target), NAME)
                self.assertEqual(self.calls(), [])

    def test_a_missing_source_or_an_existing_target_is_refused(self):
        self.seed({'cc_dev_coffee': {}, 'cc_dev_tea': {}})
        self.filestore('cc_dev_coffee')
        for args, stderr in (
                (('cc_dev_gone', 'cc_dev_new'), 'Database does not exist: cc_dev_gone\n'),
                (('cc_dev_coffee', 'cc_dev_tea'), 'Database already exists: cc_dev_tea\n'),
                (('cc_dev_coffee', 'cc_dev_coffee'), 'Database already exists: cc_dev_coffee\n')):
            with self.subTest(args=args):
                self.assert_refused((*args, '--confirm', args[1]), stderr)

    def test_a_taken_target_filestore_path_or_a_source_filestore_that_is_not_a_directory_is_refused(self):
        self.seed({'cc_dev_coffee': {}, 'cc_dev_milk': {}})
        self.filestore('cc_dev_coffee')
        taken = self.filestore('cc_dev_tea')
        (self.data / 'filestore/cc_dev_milk').symlink_to(self.root)
        for args, stderr in (
                (('cc_dev_coffee', 'cc_dev_tea'), f'Filestore path already exists: {taken}\n'),
                (('cc_dev_milk', 'cc_dev_new'), 'Filestore of cc_dev_milk is not a directory; not copied: '
                                                f'{self.data}/filestore/cc_dev_milk\n')):
            with self.subTest(args=args):
                self.assert_refused((*args, '--confirm', args[1]), stderr)

    def test_open_sessions_refuse_without_terminate(self):
        self.seed({'cc_dev_coffee': {'sessions': 2}})
        store = self.filestore('cc_dev_coffee')
        plan = self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store, sessions=2)
        self.assert_refused(('cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea'),
                            'Refusing to copy database with 2 active session(s): cc_dev_coffee\n'
                            'Retry with --terminate only after confirming those sessions may be closed.\n',
                            stdout=plan, code=3)
        # --terminate without the confirmation closes nothing and names the command with it.
        command = self.command('cc_dev_coffee', 'cc_dev_tea', '--terminate', '--confirm', 'cc_dev_tea')
        self.assert_refused(('cc_dev_coffee', 'cc_dev_tea', '--terminate'),
                            'ERROR: copy-database copies cc_dev_coffee and its filestore into the new database '
                            'cc_dev_tea (Tier B: it needs explicit confirmation); nothing changed. '
                            f'Run: {command}\n' + COPY_RULE, stdout=plan)
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--terminate', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, plan + 'Database copied: cc_dev_coffee -> cc_dev_tea\n')
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_tea'])
        terminate, statement = self.mutations()
        self.assertIn("pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'cc_dev_coffee'", terminate)
        self.assertTrue(statement.endswith(STATEMENT), statement)

    def test_a_failed_database_copy_checks_nothing_still_runs_and_leaves_no_target_filestore(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env['FAKE_COPY_FAILS'] = '1'
        before = self.snapshot()
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            1, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'ERROR:  copy failed\nCannot copy cc_dev_coffee to cc_dev_tea; nothing changed.\n'))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.filestores(), ['cc_dev_coffee'])
        cancel, exists = self.checks_after(STATEMENT)
        self.assert_cancel(cancel)
        self.assertIn("FROM pg_database WHERE datname = 'cc_dev_tea'", exists)
        self.assertEqual([text for text in self.mutations() if 'dropdb' in text], [])

    def test_a_database_copy_whose_client_stops_while_it_runs_cancels_it_and_changes_nothing(self):
        # Field finding F6: a signal the shell ignores on entry (a background job of a script) still stops the docker
        # client (exit 1); copy-database cannot see it, but the copy still running is cancelled before it decides.
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env.update({'FAKE_COPY_SIGNALS': 'INT', 'FAKE_COPY_RUNS': '1'})
        before = self.snapshot()
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea', ignore_int=True)
        self.finish_running()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            1, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'Cannot copy cc_dev_coffee to cc_dev_tea; nothing changed.\n'))
        self.assertEqual(self.snapshot(), before)
        cancel, *rest = self.checks_after(STATEMENT)
        self.assert_cancel(cancel)
        self.assertIn("FROM pg_database WHERE datname = 'cc_dev_tea'", rest[-1])

    def test_a_failed_database_copy_that_was_created_anyway_drops_it(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env['FAKE_COPY_FAILS_AFTER'] = '1'
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            1, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'ERROR:  connection lost\nCannot copy cc_dev_coffee to cc_dev_tea; the new database cc_dev_tea was '
            'dropped and nothing changed.\n'))
        self.assertEqual(self.databases(), {'cc_dev_coffee': ENTRY})
        self.assertEqual(self.filestores(), ['cc_dev_coffee'])
        statement, cancel, terminate, drop = self.mutations()
        self.assertTrue(statement.endswith(STATEMENT), statement)
        self.assert_cancel(cancel)
        self.assertIn("datname = 'cc_dev_tea'", terminate)
        self.assertTrue(drop.endswith(' cc_dev_tea'), drop)

    def test_a_failed_database_copy_that_keeps_running_cannot_tell_and_names_drop_database(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env.update({'FAKE_COPY_RUNS': '1', 'FAKE_COPY_UNCANCELLABLE': '1', 'OASIS_COPY_CANCEL_TIMEOUT': '0'})
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            1, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'Cannot copy cc_dev_coffee to cc_dev_tea: cannot tell whether cc_dev_tea was created (list-databases '
            f'shows it); if it was, move it to the trash with: {self.drop_command("cc_dev_tea")}\n'))
        self.assertEqual([text for text in self.mutations() if 'dropdb' in text], [])
        self.finish_running()
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_tea'])

    def unreadable_source(self):
        store = self.filestore('cc_dev_coffee')
        (store / 'cd').mkdir()
        (store / 'cd/secret').write_text('locked\n')
        (store / 'cd/secret').chmod(0)
        self.addCleanup((store / 'cd/secret').chmod, 0o644)
        return store

    @unittest.skipIf(os.geteuid() == 0, 'root reads any file')
    def test_a_failed_filestore_copy_drops_the_new_database(self):
        self.seed({'cc_dev_coffee': {'comment': 'kept'}})
        store = self.unreadable_source()
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout), (1, self.plan('cc_dev_coffee', 'cc_dev_tea',
                                                                           filestore=store)))
        self.assertEqual(result.stderr, f'Cannot copy the filestore of cc_dev_coffee: {store} -> '
                                        f'{self.data}/filestore/cc_dev_tea\n'
                                        'Cannot copy cc_dev_coffee to cc_dev_tea; the new database cc_dev_tea was '
                                        'dropped and nothing changed.\n')
        self.assertEqual(self.databases(), {'cc_dev_coffee': {**ENTRY, 'comment': 'kept'}})
        self.assertEqual(self.filestores(), ['cc_dev_coffee'])
        (store / 'cd/secret').chmod(0o644)
        self.assertEqual(self.tree('cc_dev_coffee'),
                         [('ab', None), ('ab/file', 'attachment\n'), ('cd', None), ('cd/secret', 'locked\n')])
        statement, terminate, drop = self.mutations()
        self.assertTrue(statement.endswith(STATEMENT), statement)
        self.assertIn("datname = 'cc_dev_tea'", terminate)
        self.assertTrue(drop.endswith(' cc_dev_tea'), drop)

    @unittest.skipIf(os.geteuid() == 0, 'root reads any file')
    def test_a_failed_filestore_copy_removes_only_the_target_filestore_and_keeps_the_source(self):
        self.seed({'cc_dev_coffee': {'comment': 'kept'}, 'cc_dev_keep': {}})
        store = self.unreadable_source()
        self.filestore('cc_dev_keep', content='sibling\n')
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertTrue(result.stderr.endswith('the new database cc_dev_tea was dropped and nothing changed.\n'),
                        result.stderr)
        self.assertEqual(self.databases(), {'cc_dev_coffee': {**ENTRY, 'comment': 'kept'}, 'cc_dev_keep': ENTRY})
        self.assertEqual(self.filestores(), ['cc_dev_coffee', 'cc_dev_keep'])
        self.assertEqual(self.tree('cc_dev_keep'), [('ab', None), ('ab/file', 'sibling\n')])
        (store / 'cd/secret').chmod(0o644)
        self.assertEqual(self.tree('cc_dev_coffee'),
                         [('ab', None), ('ab/file', 'attachment\n'), ('cd', None), ('cd/secret', 'locked\n')])

    def test_an_interruption_after_the_database_copy_drops_it_and_removes_the_target_filestore(self):
        for name, code in SIGNALS:
            with self.subTest(signal=name):
                if self.commands.exists():
                    self.commands.unlink()
                shutil.rmtree(self.data, ignore_errors=True)
                self.seed({'cc_dev_coffee': {'comment': 'kept'}})
                store = self.filestore('cc_dev_coffee')
                self.filestore('cc_dev_keep', content='sibling\n')
                source = self.tree('cc_dev_coffee')
                self.env.update({'FAKE_COPY_SIGNALS': name,
                                 'FAKE_COPY_MAKES': str(self.data / 'filestore/cc_dev_tea/ab')})
                result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (
                    code, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
                    'Interrupted: cc_dev_coffee was not copied to cc_dev_tea; the new database cc_dev_tea was '
                    'dropped and nothing changed.\n'))
                self.assertEqual(self.databases(), {'cc_dev_coffee': {**ENTRY, 'comment': 'kept'}})
                self.assertEqual(self.filestores(), ['cc_dev_coffee', 'cc_dev_keep'])
                self.assertEqual(self.tree('cc_dev_coffee'), source)
                statement, cancel, terminate, drop = self.mutations()
                self.assertTrue(statement.endswith(STATEMENT), statement)
                self.assert_cancel(cancel)
                self.assertIn("datname = 'cc_dev_tea'", terminate)
                self.assertTrue(drop.endswith(' cc_dev_tea'), drop)

    @unittest.skipIf(os.geteuid() == 0, 'root removes any file')
    def test_a_failed_filestore_copy_that_cannot_remove_its_partial_copy_says_the_filestore_is_left(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.unreadable_source()
        (store / 'ro').mkdir()
        (store / 'ro/file').write_text('kept\n')
        (store / 'ro').chmod(0o555)
        partial = self.data / 'filestore/cc_dev_tea'
        for directory in (store / 'ro', partial / 'ro'):
            self.addCleanup(lambda path=directory: path.is_dir() and path.chmod(0o755))
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            1, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            f'Cannot copy the filestore of cc_dev_coffee: {store} -> {partial}\n'
            f'Cannot remove the partial filestore copy: {partial}\n'
            'Cannot copy cc_dev_coffee to cc_dev_tea; the new database cc_dev_tea was dropped, but its filestore is '
            'left: remove it by hand.\n'))
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee'])
        self.assertEqual(self.filestores(), ['cc_dev_coffee', 'cc_dev_tea'])
        self.assertEqual(self.tree('cc_dev_tea'), [('ro', None), ('ro/file', 'kept\n')])

    @unittest.skipIf(os.geteuid() == 0, 'root removes any file')
    def test_a_partial_filestore_copy_left_with_a_database_that_cannot_be_dropped_names_drop_database(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.unreadable_source()
        (store / 'ro').mkdir()
        (store / 'ro/file').write_text('kept\n')
        (store / 'ro').chmod(0o555)
        partial = self.data / 'filestore/cc_dev_tea'
        for directory in (store / 'ro', partial / 'ro'):
            self.addCleanup(lambda path=directory: path.is_dir() and path.chmod(0o755))
        self.env['FAKE_DROP_FAILS_FOR'] = 'cc_dev_tea'
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stderr), (1, (
            f'Cannot copy the filestore of cc_dev_coffee: {store} -> {partial}\n'
            f'Cannot remove the partial filestore copy: {partial}\n'
            'drop failed\n'
            'Cannot copy cc_dev_coffee to cc_dev_tea; the new database cc_dev_tea is left with part of its filestore: '
            f'move both to the trash with: {self.drop_command("cc_dev_tea")}\n')))
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_tea'])
        self.assertEqual(self.filestores(), ['cc_dev_coffee', 'cc_dev_tea'])

    def test_an_interruption_whose_existence_query_fails_cannot_tell_and_names_drop_database(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env.update({'FAKE_COPY_SIGNALS': 'HUP', 'FAKE_EXISTS_FAILS_AFTER_COPY': '1'})
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            129, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'psql: error: connection refused\n'
            'Cannot check whether database cc_dev_tea exists.\n'
            'Interrupted: cannot tell whether cc_dev_tea was created (list-databases shows it); if it was, move it to '
            f'the trash with: {self.drop_command("cc_dev_tea")}\n'))
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_tea'])
        self.assertEqual([text for text in self.mutations() if 'dropdb' in text], [])

    def test_an_interruption_during_the_database_copy_cancels_the_statement_still_running(self):
        # The signal reaches the whole process group: the docker client stops first (exit 1), then copy-database
        # sees the signal; the statement still runs in PostgreSQL until it is cancelled.
        applications = set()
        for name, code in SIGNALS:
            with self.subTest(signal=name):
                if self.commands.exists():
                    self.commands.unlink()
                shutil.rmtree(self.data, ignore_errors=True)
                self.seed({'cc_dev_coffee': {}})
                store = self.filestore('cc_dev_coffee')
                self.env.update({'FAKE_COPY_SIGNALS': name, 'FAKE_COPY_RUNS': '1'})
                before = self.snapshot()
                result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
                self.finish_running()
                self.assertEqual((result.returncode, result.stdout, result.stderr), (
                    code, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
                    'Interrupted: cc_dev_coffee was not copied to cc_dev_tea; nothing changed.\n'))
                self.assertEqual(self.snapshot(), before)
                statement, *cancels = self.mutations()
                self.assertTrue(statement.endswith(STATEMENT), statement)
                self.assertEqual(len(cancels), 2, cancels)
                for cancel in cancels:
                    self.assert_cancel(cancel)
                applications.add(self.application())
        # Each run tags its statement with its own application_name.
        self.assertEqual(len(applications), len(SIGNALS), applications)

    def test_a_second_run_for_the_same_target_is_refused_while_the_first_copies(self):
        # Review R1-001/R4-001: one copy per target at a time. The second run, with or without --confirm, is refused
        # before any query and changes nothing; a copy to another target is not held by it.
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        waits = self.root.parent / 'waits'
        waits.mkdir()
        first = subprocess.Popen(
            [sys.executable, '-B', str(trash.CLI), '--project', str(self.root), 'copy-database', 'cc_dev_coffee',
             'cc_dev_tea', '--confirm', 'cc_dev_tea'], cwd=self.root, env={**self.env, 'FAKE_COPY_WAITS': str(waits)},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            start_new_session=True)
        self.addCleanup(lambda: first.poll() is None and (first.kill(), first.communicate()))
        self.addCleanup(lambda: (waits / 'release').touch())
        for _ in range(400):
            if (waits / 'started').exists() or first.poll() is not None:
                break
            time.sleep(0.05)
        self.assertTrue((waits / 'started').exists(), 'the first copy did not start')
        calls, before = self.calls(), self.snapshot()
        for args in (('--confirm', 'cc_dev_tea'), ()):
            with self.subTest(args=args):
                result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', *args)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', 'Another copy to cc_dev_tea is running; nothing changed.\n'))
        self.assertEqual(self.calls(), calls)
        self.assertEqual(self.snapshot(), before)
        # The lock is a 0600 file of the checkout's runtime state directory (the one of server.json and menu.json).
        [lock] = (Path(self.runtime.name) / f'oasis-{os.getuid()}').glob('*/copy-cc_dev_tea.lock')
        self.assertEqual(lock.parent.name, hashlib.sha256(os.path.realpath(self.root).encode()).hexdigest()[:16])
        self.assertEqual(stat.S_IMODE(lock.stat().st_mode), 0o600)
        other = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_milk', '--confirm', 'cc_dev_milk')
        self.assertEqual((other.returncode, other.stderr), (0, ''))
        (waits / 'release').touch()
        stdout, stderr = first.communicate(timeout=60)
        self.assertEqual((first.returncode, stdout, stderr), (
            0, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store)
            + 'Database copied: cc_dev_coffee -> cc_dev_tea\n', ''))
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_milk', 'cc_dev_tea'])
        # Once it ended, the target is no longer held: the next run is refused only because it exists.
        self.commands.unlink()
        self.assert_refused(('cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea'),
                            'Database already exists: cc_dev_tea\n')

    def test_a_failed_database_copy_cancels_only_its_own_statement(self):
        # Review R1-001/R4-001: a CREATE DATABASE of the same target that another session runs (another
        # application_name) is not cancelled; this run's is.
        self.seed({'cc_dev_coffee': {}, 'cc_dev_milk': {}})
        state = json.loads(self.state.read_text())
        state['others'] = [OTHER]
        self.state.write_text(json.dumps(state))
        store = self.filestore('cc_dev_coffee')
        self.env['FAKE_COPY_RUNS'] = '1'
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            1, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'Cannot copy cc_dev_coffee to cc_dev_tea; nothing changed.\n'))
        state = json.loads(self.state.read_text())
        self.assertNotIn('running', state)
        self.assertEqual(state['others'], [OTHER])
        self.assertEqual(sorted(state['databases']), ['cc_dev_coffee', 'cc_dev_milk'])
        *cancels, exists = self.checks_after(STATEMENT)
        self.assertEqual(len(cancels), 2, cancels)
        for cancel in cancels:
            self.assert_cancel(cancel)
        self.assertIn("FROM pg_database WHERE datname = 'cc_dev_tea'", exists)
        self.assertEqual([text for text in self.mutations() if 'dropdb' in text], [])

    def test_a_target_created_by_something_else_during_the_copy_is_left_as_it_is(self):
        # Review R1-001/R4-001: PostgreSQL refuses the copy because the target exists (SQLSTATE 42P04): it is not this
        # run's, so nothing is cancelled, dropped or removed.
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env['FAKE_TARGET_APPEARS'] = str(self.data / 'filestore')
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            1, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'ERROR:  42P04: database "cc_dev_tea" already exists\n'
            'Cannot copy cc_dev_coffee to cc_dev_tea: cc_dev_tea was created by something else; this run changed '
            'nothing.\n'))
        self.assertEqual(self.databases(), {
            'cc_dev_coffee': ENTRY, 'cc_dev_tea': {'size': 1, 'comment': 'someone else', 'sessions': 1}})
        self.assertEqual(self.filestores(), ['cc_dev_coffee', 'cc_dev_tea'])
        self.assertEqual(self.tree('cc_dev_tea'), [('zz', None)])
        [statement] = self.mutations()
        self.assertTrue(statement.endswith(STATEMENT), statement)

    def test_an_interruption_whose_database_copy_keeps_running_cannot_tell_and_names_drop_database(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env.update({'FAKE_COPY_SIGNALS': 'TERM', 'FAKE_COPY_RUNS': '1', 'FAKE_COPY_UNCANCELLABLE': '1',
                         'OASIS_COPY_CANCEL_TIMEOUT': '0'})
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            143, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'Interrupted: cannot tell whether cc_dev_tea was created (list-databases shows it); if it was, move it to '
            f'the trash with: {self.drop_command("cc_dev_tea")}\n'))
        self.assertEqual([text for text in self.mutations() if 'dropdb' in text], [])
        self.finish_running()
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_tea'])

    def test_an_interruption_before_the_database_exists_changes_nothing(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.filestore('cc_dev_coffee')
        self.env.update({'FAKE_COPY_SIGNALS': 'TERM', 'FAKE_COPY_SIGNALS_BEFORE': '1'})
        before = self.snapshot()
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (
            143, self.plan('cc_dev_coffee', 'cc_dev_tea', filestore=store),
            'Interrupted: cc_dev_coffee was not copied to cc_dev_tea; nothing changed.\n'))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([text for text in self.mutations() if 'dropdb' in text], [])

    def test_an_interruption_whose_drop_fails_names_the_command_that_moves_the_copy_to_the_trash(self):
        self.seed({'cc_dev_coffee': {}})
        self.filestore('cc_dev_coffee')
        self.env.update({'FAKE_COPY_SIGNALS': 'HUP', 'FAKE_DROP_FAILS_FOR': 'cc_dev_tea'})
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        drop = shlex.join(['oasis', '--project', str(self.root), 'drop-database', 'cc_dev_tea', '--confirm',
                           'cc_dev_tea'])
        self.assertEqual((result.returncode, result.stderr), (129, (
            'drop failed\n'
            'Interrupted: cc_dev_coffee was not copied to cc_dev_tea; the new database cc_dev_tea is left without its '
            f'filestore: move it to the trash with: {drop}\n')))
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_tea'])
        self.assertEqual(self.filestores(), ['cc_dev_coffee'])

    @unittest.skipIf(os.geteuid() == 0, 'root reads any file')
    def test_a_new_database_that_cannot_be_dropped_names_the_command_that_moves_it_to_the_trash(self):
        self.seed({'cc_dev_coffee': {}})
        store = self.unreadable_source()
        self.env['FAKE_DROP_FAILS_FOR'] = 'cc_dev_tea'
        result = self.cli('copy-database', 'cc_dev_coffee', 'cc_dev_tea', '--confirm', 'cc_dev_tea')
        drop = shlex.join(['oasis', '--project', str(self.root), 'drop-database', 'cc_dev_tea', '--confirm',
                           'cc_dev_tea'])
        self.assertEqual((result.returncode, result.stderr), (1, (
            f'Cannot copy the filestore of cc_dev_coffee: {store} -> {self.data}/filestore/cc_dev_tea\n'
            'drop failed\n'
            'Cannot copy cc_dev_coffee to cc_dev_tea; the new database cc_dev_tea is left without its filestore: '
            f'move it to the trash with: {drop}\n')))
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_tea'])
        self.assertEqual(self.filestores(), ['cc_dev_coffee'])

    def test_usage_and_help(self):
        usage = USAGE.format(trash.ENTRY)
        for args in ((), ('cc_dev_a',), ('cc_dev_a', 'cc_dev_b', 'cc_dev_c'), ('cc_dev_a', 'cc_dev_b', '--confirm'),
                     ('cc_dev_a', 'cc_dev_b', '--confirm='), ('cc_dev_a', 'cc_dev_b', '--confirm', '--terminate'),
                     ('cc_dev_a', 'cc_dev_b', '--confirm', 'cc_dev_b', '--confirm', 'cc_dev_b'),
                     ('cc_dev_a', 'cc_dev_b', '--terminate', '--terminate'), ('cc_dev_a', 'cc_dev_b', '--term'),
                     ('cc_dev_a', 'cc_dev_b', '--terminate=1'), ('cc_dev_a', 'cc_dev_b', '--conf', 'cc_dev_b'),
                     ('cc_dev_a', 'cc_dev_b', '--help')):
            with self.subTest(args=args):
                self.assert_refused(args, usage)
                self.assertEqual(self.calls(), [])
        result = self.cli('copy-database', '--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(usage), result.stdout)
        for text in ('--confirm <target>', '--terminate', 'TEMPLATE', 'filestore', 'exit 3',
                     'One copy into a target runs at a time', 'created by something else'):
            self.assertIn(text, result.stdout)
        self.assertEqual(self.calls(), [])


class OtherCheckoutTests(CopyFixture):
    """A main checkout without a slug and its linked worktree `wt` (git): neither copies from or into the other's
    namespace."""

    def setUp(self):
        super().setUp()
        shared.shared_layout(self, lifecycle.merged(shared.SHARED_PROFILE + f"data_dir = '{self.data}'\n"))
        self.conf.write_text(self.conf.read_text() + f'data_dir = {self.data}\n')
        self.seed({'cc_dev_coffee': {}, 'cc_dev_wt_coffee': {}})

    def test_another_checkouts_names_are_refused_before_any_query(self):
        for root, source, target, stderr in (
                (self.main, 'cc_dev_wt_coffee', 'cc_dev_tea',
                 'Refusing to copy cc_dev_wt_coffee: it belongs to checkout wt (cc_dev_wt_<name>).\n'),
                (self.main, 'cc_dev_coffee', 'cc_dev_wt_tea',
                 'Refusing to copy to cc_dev_wt_tea: it belongs to checkout wt (cc_dev_wt_<name>).\n'),
                (self.main, 'cc_dev_coffee', 'cc_test_wt_tea',
                 'Refusing to copy to cc_test_wt_tea: it belongs to checkout wt (cc_test_wt_<name>).\n'),
                (self.linked, 'cc_dev_coffee', 'cc_dev_wt_tea',
                 'Databases of checkout wt must use cc_dev_wt_<name> or cc_test_wt_<name>: cc_dev_coffee\n'),
                (self.linked, 'cc_dev_wt_coffee', 'cc_dev_tea',
                 'Databases of checkout wt must use cc_dev_wt_<name> or cc_test_wt_<name>: cc_dev_tea\n')):
            with self.subTest(root=root.name, source=source, target=target):
                self.assert_refused((source, target, '--confirm', target), stderr, root=root)
                self.assertEqual(self.calls(), [])

    def test_each_checkout_copies_within_its_own_namespace(self):
        for root, source, target in ((self.linked, 'cc_dev_wt_coffee', 'cc_dev_wt_tea'),
                                     (self.main, 'cc_dev_coffee', 'cc_dev_wtx')):
            with self.subTest(root=root.name):
                result = self.cli('copy-database', source, target, '--confirm', target, root=root)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertEqual(result.stdout, self.plan(source, target) + f'Database copied: {source} -> {target}\n')
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_wt_coffee', 'cc_dev_wt_tea', 'cc_dev_wtx'])


if __name__ == '__main__':
    unittest.main()
