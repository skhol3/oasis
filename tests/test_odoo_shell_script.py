"""odoo-shell --script <file.py> (v0.23.0 S2), with the lifecycle fakes and a fake of Odoo's shell."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import os
import sys
import textwrap
import unittest

import test_lifecycle as lifecycle

# What odoo/cli/shell.py of 15.0 (:104-118, :64-67) and 19.0 (:130-149, :79-82) do with a stdin that is not a
# terminal: exec() of all of it in the shell's globals (odoo, openerp, env, self, and __name__ = '__main__'),
# inside `with registry.cursor() as cr:`, then cr.rollback(). An exception, SystemExit included, leaves through
# odoo.cli.main() and ends the interpreter (traceback on stderr, exit 1; sys.exit(n): n).
SHELL = '''\
import os
import sys

arguments = sys.argv[1:]


class Cursor:
    dbname = arguments[arguments.index('-d') + 1]


class Environment:
    cr = Cursor()


env = Environment()
local_vars = {'openerp': 'odoo', 'odoo': 'odoo', 'env': env, 'self': 'res.users(1,)'}
if os.isatty(sys.stdin.fileno()):
    sys.exit('the fake shell is not interactive')
local_vars['__name__'] = '__main__'
exec(sys.stdin.read(), local_vars)
'''


class OdooShellScriptTests(unittest.TestCase):
    setUp_lifecycle = lifecycle.LifecycleTests.setUp
    invoke = lifecycle.LifecycleTests.invoke
    unchanged = lifecycle.LifecycleTests.unchanged

    def setUp(self):
        self.setUp_lifecycle()
        self.odoo = 'odoo ' + str(self.source / 'odoo-bin')
        self.conf = self.root / 'dev/odoo.conf'
        self.data = self.root / 'data'
        shell = self.root.parent / 'fake_odoo_shell.py'
        shell.write_text(SHELL)
        self.python.write_text(self.python.read_text().replace(
            'if [ "$2" = "shell" ]; then cat; fi\n',
            f'if [ "$2" = "shell" ]; then exec "{sys.executable}" -I -B "{shell}" "$@"; fi\n'))
        self.env['FAKE_EXISTS'] = '1'
        self.scripts = self.root / 'scripts'
        self.scripts.mkdir()

    def script(self, name, text):
        path = self.scripts / name
        path.write_text(textwrap.dedent(text))
        return path

    def odoo_lines(self):
        return [line for line in self.commands.read_text().splitlines() if line.startswith('odoo ')]

    def usage(self):
        return 'Usage: ' + str(lifecycle.STAGE / 'oasis') + ' odoo-shell <database> [--script <file.py>]\n'

    def test_help_documents_both_forms(self):
        result = self.invoke('odoo-shell', '--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(self.usage()), result.stdout)
        for text in ('< file.py', '--script <file.py>', 'env', '__file__', 'environment variables',
                     'sys.exit(n)', 'traceback', 'env.cr.commit()', 'exits 2'):
            with self.subTest(text=text):
                self.assertIn(text, result.stdout)
        self.unchanged()

    def test_the_script_runs_in_the_shell_with_env_and_the_environment(self):
        # A relative path is the caller's; __file__ is absolute; stdin is not read as commands.
        self.env['OASIS_SCRIPT_PROBE'] = 'kept'
        path = self.script('probe.py', '''\
            import os
            print(env.cr.dbname, __name__, __file__, sorted({'odoo', 'openerp', 'self'} - set(globals())))
            print(os.environ['OASIS_SCRIPT_PROBE'], 'OASIS_SHELL_SCRIPT' in os.environ)
            ''')
        result = self.invoke('odoo-shell', 'cc_dev_coffee', '--script', 'scripts/probe.py',
                             input='print("from stdin")\n')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'cc_dev_coffee __main__ {path} []\nkept False\n', ''))
        # The same command line as the stdin form: the script reaches the shell through its stdin.
        self.assertEqual(self.odoo_lines(), [f'{self.odoo} shell -c {self.conf} --data-dir={self.data} -d cc_dev_coffee'])

    def test_an_exception_exits_non_zero_with_its_traceback(self):
        path = self.script('fails.py', '''\
            print('before')
            raise ValueError('boom')
            ''')
        result = self.invoke('odoo-shell', 'cc_dev_coffee', '--script', str(path))
        self.assertEqual((result.returncode, result.stdout), (1, 'before\n'))
        self.assertTrue(result.stderr.startswith('Traceback (most recent call last):\n'), result.stderr)
        self.assertIn(f'  File "{path}", line 2, in <module>\n    raise ValueError(\'boom\')\n', result.stderr)
        self.assertTrue(result.stderr.endswith('ValueError: boom\n'), result.stderr)

    def test_the_exit_code_is_the_scripts(self):
        for code, text in ((0, 'pass\n'), (0, 'import sys\nsys.exit()\n'), (0, 'import sys\nsys.exit(0)\n'),
                           (3, 'import sys\nsys.exit(3)\n'), (1, 'import sys\nsys.exit("stopped")\n')):
            with self.subTest(text=text):
                path = self.script('exit.py', text)
                result = self.invoke('odoo-shell', 'cc_dev_coffee', '--script', str(path))
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (code, '', 'stopped\n' if code == 1 else ''))

    def test_a_script_in_a_15_checkout(self):
        lifecycle.use_odoo_15(self)
        path = self.script('probe.py', 'print(env.cr.dbname)\n')
        result = self.invoke('odoo-shell', 'cc_dev_coffee', '--script', str(path))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'cc_dev_coffee\n', ''))
        self.assertEqual(self.odoo_lines(), [f'{self.odoo} shell -c {self.conf} --data-dir={self.data} -d cc_dev_coffee'])

    def test_a_missing_or_unreadable_script_starts_nothing(self):
        unreadable = self.script('secret.py', 'print(1)\n')
        unreadable.chmod(0o000)
        self.addCleanup(unreadable.chmod, 0o600)
        cases = [('scripts/missing.py', 'Script scripts/missing.py does not exist.\n'),
                 ('scripts', 'Script scripts is a directory.\n')]
        if os.geteuid() != 0:  # root reads any file
            cases.append(('scripts/secret.py', 'Script scripts/secret.py is not readable.\n'))
        for name, message in cases:
            with self.subTest(script=name):
                result = self.invoke('odoo-shell', 'cc_dev_coffee', '--script', name, input='print(42)\n')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', message))
                self.unchanged()

    def test_wrong_arguments_print_the_usage(self):
        path = str(self.script('probe.py', 'print(1)\n'))
        for args in (('cc_dev_coffee', '--script'), ('cc_dev_coffee', '--script', ''),
                     ('cc_dev_coffee', '--script', path, 'extra'), ('--script', path),
                     ('--script', path, 'cc_dev_coffee'), ('cc_dev_coffee', '--script=' + path),
                     ('cc_dev_coffee', '--scr', path), ('--script', '--script', path),
                     ('cc_dev_coffee', 'extra'), ('--help', 'extra'), ()):
            with self.subTest(args=args):
                result = self.invoke('odoo-shell', *args, input='print(42)\n')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', self.usage()))
                self.unchanged()

    def test_the_database_guards_hold_for_a_script(self):
        path = str(self.script('probe.py', 'print(1)\n'))
        stdin = self.invoke('odoo-shell', 'other_db', input='print(1)\n')
        self.assertEqual(stdin.returncode, 2)
        script = self.invoke('odoo-shell', 'other_db', '--script', path)
        self.assertEqual((script.returncode, script.stdout, script.stderr), (2, '', stdin.stderr))
        self.unchanged()
        self.env['FAKE_EXISTS'] = '0'
        result = self.invoke('odoo-shell', 'cc_dev_never', '--script', path)
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.startswith('Database cc_dev_never does not exist; create it with: '),
                        result.stderr)
        self.assertEqual(self.odoo_lines(), [])

    def test_the_stdin_form_keeps_working(self):
        # PRESERVE: commands piped or redirected (< file.py) run in the shell as before.
        path = self.script('piped.py', 'import sys\nprint(env.cr.dbname)\nsys.exit(4)\n')
        with open(path) as stdin:
            result = lifecycle.subprocess.run(lifecycle.oasis_argv(self.root, 'odoo-shell', 'cc_dev_coffee'),
                                              stdin=stdin, text=True, cwd=self.root, env=self.env,
                                              capture_output=True)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (4, 'cc_dev_coffee\n', ''))
        self.assertEqual(self.odoo_lines(), [f'{self.odoo} shell -c {self.conf} --data-dir={self.data} -d cc_dev_coffee'])


if __name__ == '__main__':
    unittest.main()
