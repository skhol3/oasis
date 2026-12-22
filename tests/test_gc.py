"""trash empty --confirm is Tier B (v0.16.0 S1 for gc --apply --trash, v0.25.0 S8 under trash): it drops the
expired trash entries only with --confirm <project root>; a missing or wrong value refuses before any query naming the
exact command. trash empty without --confirm lists them; prune-test-databases (gc until v0.24.0) takes no --trash.
Fixtures: tests/test_trash.py."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
from datetime import datetime, timedelta, timezone
import shlex
import unittest

import test_trash as trash

USAGE = trash.TRASH_USAGE


class TrashEmptyConfirmTests(trash.TrashFixture):
    def setUp(self):
        super().setUp()
        self.old, old = self.trashed('cc_dev_coffee', datetime.now(timezone.utc) - timedelta(days=10))
        self.orphan = 'cc_test_coffee_r1a2b3c'
        self.seed({self.old: old, self.orphan: {}})
        self.filestore(self.old)
        self.filestore(self.orphan)

    def command(self, *args):
        return shlex.join(['oasis', '--project', str(self.root), 'trash', 'empty', *args])

    def assert_refused(self, args, stderr):
        before = self.snapshot()
        calls = len(self.calls())
        result = self.cli('trash', 'empty', *args)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', stderr))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.calls()[calls:], [])  # refused before any query

    def test_a_missing_or_wrong_confirm_names_the_listing_and_the_exact_command(self):
        root = str(self.root)
        for args, listing, command in (
                (('--confirm',), self.command(), self.command('--confirm', root)),
                (('--confirm=',), self.command(), self.command('--confirm', root)),
                (('--confirm', '--older-than', '3'), self.command('--older-than', '3'),
                 self.command('--older-than', '3', '--confirm', root)),
                (('--older-than', '3', '--confirm'), self.command('--older-than', '3'),
                 self.command('--older-than', '3', '--confirm', root))):
            with self.subTest(args=args):
                self.assert_refused(args, 'ERROR: trash empty --confirm drops the expired trash entries for good '
                                          f'(Tier B: it needs explicit confirmation); nothing changed. List them '
                                          f'with {listing}, then run: {command}\n' + f'--confirm repeats what is deleted or created: {root} (the project whose expired trash entries empty drops).\n')
        for args, command in ((('--confirm', '/elsewhere'), self.command('--confirm', root)),
                              (('--older-than', '3', '--confirm=/elsewhere'),
                               self.command('--older-than', '3', '--confirm', root))):
            with self.subTest(args=args):
                self.assert_refused(args, f'ERROR: --confirm {args[-1].removeprefix("--confirm=")} does not name the '
                                          f'project root {root}; nothing changed. Run: {command}\n' + f'--confirm repeats what is deleted or created: {root} (the project whose expired trash entries empty drops).\n')
        # The entry is still in the trash; the right value drops it.
        result = self.cli('trash', 'empty')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, f'expired {self.old}\nexpired=1\n', ''))
        result = self.cli('trash', 'empty', f'--confirm={root}')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'dropped {self.old}\ndropped=1\nfailed=0\n', ''))
        result = self.cli('trash', 'empty', '--confirm', f'{root}/')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'dropped=0\nfailed=0\n', ''))

    def test_a_second_confirm_or_a_confirm_of_another_form_is_a_usage_error(self):
        root = str(self.root)
        for args in (('--confirm', 'a', '--confirm', 'a'), ('--confirm', root, f'--confirm={root}'),
                     ('--confirm=-x',), ('--confirm', '', root)):
            with self.subTest(args=args):
                self.assert_refused(args, USAGE)
        # --confirm belongs to empty only.
        for args in (('--confirm', root), ('restore', self.old, '--confirm', root)):
            with self.subTest(args=args):
                before = self.snapshot()
                result = self.cli('trash', *args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', USAGE))
                self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
