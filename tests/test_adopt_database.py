"""adopt-database (v0.23.0 S4): renames a database created before oasis, outside every known checkout's namespace,
into this checkout's namespace with its filestore. Tier B: without --confirm <old name> it prints the plan and
refuses naming the exact command; nothing changes. Fixtures: tests/test_trash.py (the stateful fake docker), extended
with the plain rename and the template query adopt-database sends.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import shlex
import unittest

import test_lifecycle as lifecycle
import test_shared_conf as shared
import test_trash as trash

ANCHOR = "if sql.startswith('ALTER DATABASE'):"
# A rename without a comment (adopt-database keeps the database's own comment) and the template query.
ADOPT_BRANCHES = r'''if sql.startswith('ALTER DATABASE') and 'COMMENT ON' not in sql:
    found = re.fullmatch(r'ALTER DATABASE "(\w+)" RENAME TO "(\w+)"', sql)
    if not found or os.environ.get('FAKE_RENAME_FAILS'):
        if os.environ.get('FAKE_RENAME_BLOCKS'):
            os.makedirs(os.environ['FAKE_RENAME_BLOCKS'], exist_ok=True)
        print('ERROR:  rename failed', file=sys.stderr)
        raise SystemExit(1)
    old, new = found.groups()
    if old not in databases or new in databases or databases[old]['sessions']:
        print('ERROR:  cannot rename', file=sys.stderr)
        raise SystemExit(1)
    databases[new] = databases.pop(old)
    save()
elif 'datistemplate' in sql:
    if quoted(sql) in databases:
        print('t' if databases[quoted(sql)].get('template') else 'f')
el'''
assert trash.FAKE_DOCKER.count(ANCHOR) == 1
FAKE_DOCKER = trash.FAKE_DOCKER.replace(ANCHOR, ADOPT_BRANCHES + ANCHOR)
HEADER, SECTION = lifecycle.WORKSPACE.split('[series."19.0"]\n', 1)
USAGE = 'Usage: {} adopt-database <old database> [<new name or suffix>] [--terminate] [--confirm <old database>]\n'


class AdoptFixture(trash.TrashFixture):
    def setUp(self):
        super().setUp()
        (self.bindir / 'docker').write_text(FAKE_DOCKER)

    def command(self, *args, root=None):
        return shlex.join(['oasis', '--project', str(root or self.root), 'adopt-database', *args])

    def assert_refused(self, args, stderr, stdout='', code=2, root=None):
        before = self.snapshot()
        result = self.cli('adopt-database', *args, root=root)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (code, stdout, stderr))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.mutations(), [])
        return result

    @staticmethod
    def plan(old, new, filestore='none', size='7.6MB', sessions=0):
        return f'database={old}\nsize={size}\nsessions={sessions}\nfilestore={filestore}\nnew={new}\n'


class FieldCaseTests(AdoptFixture):
    """The field case: a 15.0 checkout with the slug `fact` (prefix cc15_dev_) and a database made before its slug,
    cc15_dev_facturacion. The workspace also configures 19.0 (prefix cc_dev_)."""

    def write_profile(self, extra=''):
        section = SECTION.replace("data_dir = 'data'", f"data_dir = '{self.data}'")
        (self.root / 'oasis-workspace.toml').write_text(
            HEADER + '[series."19.0"]\n' + section + '\n[series."15.0"]\n'
            + section.replace("'cc_dev_'", "'cc15_dev_'").replace("'cc_test_'", "'cc15_test_'"))
        (self.root / 'oasis-checkout.toml').write_text("odoo_version = '15.0'\n\n[tooling]\ncheckout_slug = 'fact'\n")

    def setUp(self):
        super().setUp()
        lifecycle.use_odoo_15(self)
        self.write_profile()

    def test_the_dry_run_prints_the_plan_names_the_command_and_changes_nothing(self):
        self.seed({'cc15_dev_facturacion': {}})
        store = self.filestore('cc15_dev_facturacion')
        new = 'cc15_dev_fact_facturacion'
        command = self.command('cc15_dev_facturacion', new, '--confirm', 'cc15_dev_facturacion')
        self.assert_refused(('cc15_dev_facturacion',),
                            'ERROR: adopt-database renames cc15_dev_facturacion and its filestore to '
                            f'{new} (Tier B: it needs explicit confirmation); nothing changed. Run: {command}\n',
                            stdout=self.plan('cc15_dev_facturacion', new, filestore=store))
        self.assert_refused(('cc15_dev_facturacion', '--confirm', new),
                            f'ERROR: --confirm {new} does not name the database cc15_dev_facturacion; nothing '
                            f'changed. Run: {command}\n',
                            stdout=self.plan('cc15_dev_facturacion', new, filestore=store))

    def test_confirmed_it_renames_the_database_and_moves_its_filestore(self):
        self.seed({'cc15_dev_facturacion': {'comment': 'kept'}, 'cc15_dev_fact_other': {}})
        store = self.filestore('cc15_dev_facturacion')
        new = 'cc15_dev_fact_facturacion'
        result = self.cli('adopt-database', 'cc15_dev_facturacion', '--confirm', 'cc15_dev_facturacion')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, self.plan('cc15_dev_facturacion', new, filestore=store)
                         + f'Database adopted: cc15_dev_facturacion -> {new}\n')
        self.assertEqual(self.databases(), {
            'cc15_dev_fact_other': {'size': 8_000_000, 'comment': None, 'sessions': 0},
            new: {'size': 8_000_000, 'comment': 'kept', 'sessions': 0}})
        self.assertFalse(store.exists())
        self.assertEqual((self.data / 'filestore' / new / 'ab/file').read_text(), 'attachment\n')
        self.assertEqual(self.filestores(), [new])

    def test_the_new_name_comes_from_the_old_tail_a_suffix_or_a_whole_name(self):
        for old, args, new in (
                ('cc15_test_facturacion', (), 'cc15_test_fact_facturacion'),
                ('legacy_dev_shop_v2', (), 'cc15_dev_fact_shop_v2'),
                ('dev_shop', (), 'cc15_dev_fact_shop'),
                ('cc15_dev_facturacion', ('legacy',), 'cc15_dev_fact_legacy'),
                ('legacy_test_shop', ('shop',), 'cc15_test_fact_shop'),
                ('shop15', ('shop',), 'cc15_dev_fact_shop'),
                ('cc15_dev_facturacion', ('cc15_test_fact_kept',), 'cc15_test_fact_kept')):
            with self.subTest(old=old, args=args):
                self.seed({old: {}})
                result = self.cli('adopt-database', old, *args, '--confirm', old)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertEqual(result.stdout, self.plan(old, new) + f'Database adopted: {old} -> {new}\n')
                self.assertEqual(list(self.databases()), [new])
                self.commands.unlink()

    def test_names_that_are_not_adoptable_are_refused_before_any_query(self):
        for old, args, reason in (
                ('cc15_dev_fact_coffee', (), 'it is already a database of this checkout.'),
                ('cc15_test_fact_coffee', ('x',), 'it is already a database of this checkout.'),
                ('cc_dev_facturacion', (), 'cc_dev_<name> is the database prefix of series 19.0.'),
                ('cc_test_x', ('x',), 'cc_test_<name> is the database prefix of series 19.0.'),
                ('cc15_dev_facturacion_trash_20260101_120000', (),
                 'names ending in _trash_<YYYYMMDD>_<HHMMSS> belong to the trash.'),
                ('postgres', ('x',), 'it is a PostgreSQL system or template database.'),
                ('template0', ('x',), 'it is a PostgreSQL system or template database.'),
                ('template1', ('x',), 'it is a PostgreSQL system or template database.')):
            with self.subTest(old=old):
                self.seed({old: {}})
                self.assert_refused((old, *args, '--confirm', old), f'Refusing to adopt {old}: {reason}\n')
                self.assertFalse(self.commands.exists())

    def test_an_old_name_without_a_dev_or_test_part_needs_the_new_name(self):
        self.seed({'shop15': {}})
        for old in ('shop15', 'legacy_dev_'):
            with self.subTest(old=old):
                self.assert_refused((old,), f'Cannot derive the new name of {old}: it has no _dev_ or _test_ part '
                                            'followed by a name; give the new name or its suffix after it.\n')

    def test_the_new_name_passes_the_namespace_guards(self):
        self.seed({'legacy_dev_shop': {}})
        long = 'x' * 50
        for args, stderr in (
                (('shop_r1a2b3c',), 'Database names ending in _r<6 hex> are reserved for disposable runs: '
                                    'cc15_dev_fact_shop_r1a2b3c\n'),
                (('shop_trash_20260101_120000',), trash.RESERVED.format('cc15_dev_fact_shop_trash_20260101_120000')),
                ((long,), f'Database names must be at most 63 bytes: cc15_dev_fact_{long}\n'),
                (('bad-name',), 'Database name must use only letters, numbers, and underscores.\n')):
            with self.subTest(args=args):
                self.assert_refused(('legacy_dev_shop', *args, '--confirm', 'legacy_dev_shop'), stderr)

    def test_a_missing_old_database_an_existing_target_or_a_template_is_refused(self):
        self.seed({'cc15_dev_facturacion': {}, 'cc15_dev_fact_facturacion': {}, 'legacy_dev_tpl': {'template': True}})
        self.filestore('cc15_dev_facturacion')
        for args, stderr in (
                (('legacy_dev_gone',), 'Database does not exist: legacy_dev_gone\n'),
                (('cc15_dev_facturacion',), 'Database already exists: cc15_dev_fact_facturacion\n'),
                (('legacy_dev_tpl',), 'Refusing to adopt legacy_dev_tpl: it is a PostgreSQL system or template '
                                      'database.\n')):
            with self.subTest(args=args):
                self.assert_refused((*args, '--confirm', args[0]), stderr)

    def test_a_taken_filestore_path_is_refused(self):
        self.seed({'cc15_dev_facturacion': {}})
        self.filestore('cc15_dev_facturacion')
        taken = self.filestore('cc15_dev_fact_facturacion')
        self.assert_refused(('cc15_dev_facturacion', '--confirm', 'cc15_dev_facturacion'),
                            f'Filestore path already exists: {taken}\n')

    def test_open_sessions_refuse_without_terminate(self):
        self.seed({'cc15_dev_facturacion': {'sessions': 2}})
        new = 'cc15_dev_fact_facturacion'
        self.assert_refused(('cc15_dev_facturacion', '--confirm', 'cc15_dev_facturacion'),
                            'Refusing to adopt database with 2 active session(s): cc15_dev_facturacion\n'
                            'Retry with --terminate only after confirming those sessions may be closed.\n',
                            stdout=self.plan('cc15_dev_facturacion', new, sessions=2), code=3)
        # --terminate without the confirmation still closes nothing and names the command.
        command = self.command('cc15_dev_facturacion', new, '--terminate', '--confirm', 'cc15_dev_facturacion')
        self.assert_refused(('cc15_dev_facturacion', '--terminate'),
                            'ERROR: adopt-database renames cc15_dev_facturacion and its filestore to '
                            f'{new} (Tier B: it needs explicit confirmation); nothing changed. Run: {command}\n',
                            stdout=self.plan('cc15_dev_facturacion', new, sessions=2))
        result = self.cli('adopt-database', 'cc15_dev_facturacion', '--terminate', '--confirm', 'cc15_dev_facturacion')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(list(self.databases()), [new])
        self.assertIn('pg_terminate_backend', self.mutations()[0])

    def test_a_failed_rename_moves_the_filestore_back(self):
        self.seed({'cc15_dev_facturacion': {}})
        store = self.filestore('cc15_dev_facturacion')
        self.env['FAKE_RENAME_FAILS'] = '1'
        before = self.snapshot()
        result = self.cli('adopt-database', 'cc15_dev_facturacion', '--confirm', 'cc15_dev_facturacion')
        self.assertEqual((result.returncode, result.stderr),
                         (1, 'ERROR:  rename failed\nCannot adopt cc15_dev_facturacion; nothing changed.\n'))
        self.assertTrue((store / 'ab/file').is_file())
        self.assertEqual(self.snapshot(), before)

    def test_a_failed_rename_whose_filestore_cannot_move_back_says_where_it_is(self):
        self.seed({'cc15_dev_facturacion': {}})
        self.filestore('cc15_dev_facturacion')
        self.env['FAKE_RENAME_FAILS'] = '1'
        self.env['FAKE_RENAME_BLOCKS'] = str(self.data / 'filestore/cc15_dev_facturacion')
        result = self.cli('adopt-database', 'cc15_dev_facturacion', '--confirm', 'cc15_dev_facturacion')
        self.assertEqual((result.returncode, result.stderr), (1, (
            'ERROR:  rename failed\n'
            f'Filestore path already exists: {self.data}/filestore/cc15_dev_facturacion\n'
            'Cannot adopt cc15_dev_facturacion; its filestore stays at the path of cc15_dev_fact_facturacion.\n')))
        self.assertEqual(list(self.databases()), ['cc15_dev_facturacion'])
        self.assertEqual((self.data / 'filestore/cc15_dev_fact_facturacion/ab/file').read_text(), 'attachment\n')

    def test_usage_and_help(self):
        usage = USAGE.format(trash.ENTRY)
        for args in ((), ('--terminate',), ('a', 'b', 'c'), ('a', '--confirm'), ('a', '--confirm='),
                     ('a', '--confirm', 'a', '--confirm', 'a'), ('a', '--terminate', '--terminate'), ('a', '--x')):
            with self.subTest(args=args):
                self.assert_refused(args, usage)
        result = self.cli('adopt-database', '--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(usage), result.stdout)
        self.assertIn('--confirm', result.stdout)
        self.assertEqual(self.mutations(), [])


class OtherCheckoutTests(AdoptFixture):
    """A main checkout without a slug and its linked worktree `wt` (git): neither adopts the other's names."""

    def setUp(self):
        super().setUp()
        shared.shared_layout(self, lifecycle.merged(shared.SHARED_PROFILE + f"data_dir = '{self.data}'\n"))
        self.conf.write_text(self.conf.read_text() + f'data_dir = {self.data}\n')
        self.seed({'cc_dev_coffee': {}, 'cc_dev_wt_coffee': {}, 'legacy_dev_shop': {}})

    def test_another_checkouts_names_are_refused(self):
        for root, old, reason in (
                (self.linked, 'cc_dev_coffee', 'it belongs to the main checkout (cc_dev_<name>).'),
                (self.linked, 'cc_test_coffee', 'it belongs to the main checkout (cc_test_<name>).'),
                (self.main, 'cc_dev_wt_coffee', 'it belongs to checkout wt (cc_dev_wt_<name>).'),
                (self.main, 'cc_dev_coffee', 'it is already a database of this checkout.'),
                (self.linked, 'cc_dev_wt_coffee', 'it is already a database of this checkout.')):
            with self.subTest(root=root.name, old=old):
                self.assert_refused((old, 'x', '--confirm', old), f'Refusing to adopt {old}: {reason}\n', root=root)

    def test_a_name_outside_every_namespace_is_adopted_into_the_worktrees(self):
        result = self.cli('adopt-database', 'legacy_dev_shop', '--confirm', 'legacy_dev_shop', root=self.linked)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, self.plan('legacy_dev_shop', 'cc_dev_wt_shop')
                         + 'Database adopted: legacy_dev_shop -> cc_dev_wt_shop\n')
        self.assertEqual(sorted(self.databases()), ['cc_dev_coffee', 'cc_dev_wt_coffee', 'cc_dev_wt_shop'])


if __name__ == '__main__':
    unittest.main()
