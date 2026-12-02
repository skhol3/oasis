"""v0.23.0 S1: `start --debug[=port]` runs Odoo under debugpy, `restart` keeps it like --dev.

The environment's Python runs `-m debugpy --listen 127.0.0.1:<port> --wait-for-client <odoo-bin> ...` with the same
Odoo options and environment as without --debug (the database account still reaches Odoo as PGUSER and PGPASSWORD).
The lifecycle fixture (fake docker and environment Python recording every argv, private XDG_RUNTIME_DIR) gets a fake
debugpy module in the fake environment (install_fake_debugpy): the environment's Python imports it from there; with
FAKE_SERVE the fake listens on the debug port and waits for an editor that never attaches, so Odoo never listens.

--debug also turns Odoo's time limits off (v0.23.0 S1, field run: a request held at a breakpoint past limit_time_real
made the threaded server reload, and the reloaded process lost the debugger): it adds LIMITS after the port options,
leaving out each option the user gives; a --workers other than 0 (prefork) gets none of them and a note on stderr.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import re
import shlex
import shutil
import socket
import subprocess
import sys
import unittest

import test_lifecycle as lifecycle
import test_menu as menu

ROOT = lifecycle.STAGE
DEBUGPY_VERSION = '1.8.20'
LIMITS = ['--workers=0', '--limit-time-real=0', '--limit-time-real-cron=0']
FAKE_DEBUGPY_MAIN = r'''import os, runpy, socket, sys, time
args = sys.argv[1:]
host, _, port = args[args.index('--listen') + 1].rpartition(':')
target = args.index('--wait-for-client') + 1
listener = socket.socket()
listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
listener.bind((host, int(port)))
listener.listen()
print('debugpy waits for the client', flush=True)
while not os.environ.get('FAKE_ATTACH'):
    time.sleep(0.1)
sys.argv = args[target:]
runpy.run_path(sys.argv[0], run_name='__main__')
'''


def fake_debugpy_site(case):
    """The directory of the fake environment that holds the fake debugpy package."""
    return case.python.parent.parent / 'fake-site'


def install_fake_debugpy(case):
    """A fake debugpy package in the fake environment, which its Python imports: `-c` code that names debugpy and
    `-m debugpy` run the real interpreter with that directory on PYTHONPATH; `-m debugpy` also logs the database
    account it got (`account <PGUSER> <set when PGPASSWORD is set>`). Removing the package uninstalls it."""
    package = fake_debugpy_site(case) / 'debugpy'
    package.mkdir(parents=True, exist_ok=True)
    (package / '__init__.py').write_text(f"__version__ = '{DEBUGPY_VERSION}'\n")
    (package / '__main__.py').write_text(FAKE_DEBUGPY_MAIN)
    site = shlex.quote(str(fake_debugpy_site(case)))
    case.python.write_text(case.python.read_text().replace('#!/bin/sh\n', (
        '#!/bin/sh\n'
        f'if [ "$1" = "-c" ]; then case "$2" in *debugpy*) PYTHONPATH={site} exec {shlex.quote(sys.executable)} "$@" ;; '
        'esac; fi\n'
        'if [ "$1" = "-m" ] && [ "$2" = "debugpy" ]; then\n'
        '  printf "account %s %s\\n" "${PGUSER:-}" "${PGPASSWORD:+set}" >> "$FAKE_LOG"\n'
        f'  export PYTHONPATH={site}\n'
        'fi\n'), 1))


class StartDebugTests(menu.MenuFixture):
    record = menu.DetachTests.record
    kill_recorded = menu.DetachTests.kill_recorded
    kill = menu.DetachTests.kill

    def setUp(self):
        super().setUp()
        install_fake_debugpy(self)
        self.python.write_text(self.python.read_text() + menu.SERVE)
        (self.source / 'odoo-bin').write_text(menu.SERVING)
        self.port = lifecycle.quiet_ports(3)
        self.debug_port = lifecycle.quiet_ports(1, excluded=range(self.port, self.port + 3))
        self.other_debug_port = lifecycle.quiet_ports(
            1, excluded=(*range(self.port, self.port + 3), self.debug_port))
        self.conf = self.root / 'dev/odoo.conf'
        self.conf.write_text(lifecycle.conf_text(f'http_port = {self.port}\n'))
        # The database account Odoo gets from the env file (common.sh export_database_account): PGUSER, PGPASSWORD.
        (self.root / 'dev/.env').write_text("ODOO_DB_USER=oasis_shop\nODOO_DB_PASSWORD='fixture-only'\n")
        self.env.update(OASIS_DETACH_WAIT='10', FAKE_EXISTS='1')
        self.server_log = self.root.resolve() / 'logs/main/server.log'
        self.addCleanup(self.kill_recorded)

    def oasis(self, *args):
        try:
            return subprocess.run(lifecycle.oasis_argv(self.root, *args), text=True, cwd=self.root, env=self.env,
                                  capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        except subprocess.TimeoutExpired as exc:
            self.kill_recorded()
            self.fail(f'{args} did not return: {exc}')

    def head(self, port):
        return [str(self.python), '-m', 'debugpy', '--listen', f'127.0.0.1:{port}', '--wait-for-client',
                str(self.source / 'odoo-bin'), '-c', str(self.conf), f'--data-dir={self.root / "data"}']

    def debug_line(self, port, *args):
        return shlex.join([*self.head(port), *args]) + '\n'

    def logged(self, port, *args):
        return ' '.join(['odoo', *self.head(port)[1:], *args])

    def without_debugpy(self):
        shutil.rmtree(fake_debugpy_site(self) / 'debugpy')

    # The command line

    def test_print_command_shows_the_debug_form(self):
        expected = self.debug_line(self.debug_port, f'--http-port={self.port}', *LIMITS, '-d', 'cc_dev_coffee')
        for leading in (('--debug=' + str(self.debug_port),), ('--detach', f'--debug={self.debug_port}'),
                        (f'--debug={self.debug_port}', '--detach')):
            with self.subTest(leading=leading):
                result = self.oasis('start', '--print-command', *leading, '-d', 'cc_dev_coffee')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected, ''))
                self.unchanged()
        # A batch run keeps its free ports; nothing after `--` is read.
        result = self.oasis('start', '--print-command', f'--debug={self.debug_port}', '--stop-after-init', '-u',
                            'coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertRegex(result.stdout, '^' + re.escape(shlex.join(self.head(self.debug_port))) +
                         r' --http-port=\d+ --gevent-port=\d+ ' + re.escape(' '.join(LIMITS)) +
                         r' --stop-after-init -u coffee\n$')
        # The default port is 5678 (only checked when it is free on this machine).
        if lifecycle.bindable(5678):
            result = self.oasis('start', '--print-command', '--debug', '-d', 'cc_dev_coffee')
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (0, self.debug_line(5678, f'--http-port={self.port}', *LIMITS, '-d', 'cc_dev_coffee'),
                              ''))
        self.unchanged()

    def test_start_runs_odoo_under_debugpy_with_the_database_account(self):
        result = self.oasis('start', f'--debug={self.debug_port}', '-d', 'cc_dev_coffee', '--dev', 'xml')
        self.assertEqual((result.returncode, result.stdout), (0, ''))
        self.assertRegex(result.stderr, (
            rf'^oasis start: http://localhost:{self.port} \(pid \d+\)\n'
            rf'oasis start: debugpy listens on 127\.0\.0\.1:{self.debug_port}; Odoo starts once your editor attaches '
            r'\(docs/debugging\.md\)\.\n$'))
        lines = self.log().splitlines()
        self.assertEqual(lines[-2:], [
            'account oasis_shop set',
            self.logged(self.debug_port, f'--http-port={self.port}', *LIMITS, '-d', 'cc_dev_coffee', '--dev', 'xml')])
        # The password never reaches the command line.
        self.assertNotIn('fixture-only', self.log())

    def test_without_debugpy_start_refuses_naming_the_environment(self):
        self.without_debugpy()
        environment = self.python.parent.parent
        python = shlex.quote(str(self.python))
        refusal = (f'debugpy is not installed in the environment {environment}; --debug runs Odoo under it and oasis '
                   f'installs nothing: install it with your own tool, for example uv pip install --python {python} '
                   f'debugpy or {python} -m pip install debugpy.\n')
        for args in ((f'--debug={self.debug_port}', '-d', 'cc_dev_coffee'),
                     ('--detach', f'--debug={self.debug_port}', '-d', 'cc_dev_coffee'),
                     (f'--debug={self.debug_port}', '--stop-after-init', '-d', 'cc_dev_coffee')):
            with self.subTest(args=args):
                result = self.oasis('start', *args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', refusal))
                self.unchanged()
                self.assertEqual(self.record(), '')
        # Without --debug nothing changes: start runs Odoo as before.
        result = self.oasis('start', '-d', 'cc_dev_coffee')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.odoo_lines(), [' '.join([
            'odoo', str(self.source / 'odoo-bin'), '-c', str(self.conf), f'--data-dir={self.root / "data"}',
            f'--http-port={self.port}', '-d', 'cc_dev_coffee'])])

    def test_invalid_misplaced_and_busy_debug_ports_are_refused(self):
        for value in ('0', '65536', 'x', '', '12a'):
            with self.subTest(value=value):
                result = self.oasis('start', f'--debug={value}', '-d', 'cc_dev_coffee')
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', f'Invalid debug port: {value}; pass --debug or --debug=<port> (1-65535).\n'))
                self.unchanged()
        for command, args in (('start', ('-d', 'cc_dev_coffee', '--debug')),
                              ('start', ('--detach', '-d', 'cc_dev_coffee', f'--debug={self.debug_port}')),
                              ('restart', ('-d', 'cc_dev_coffee', '--debug'))):
            with self.subTest(command=command, args=args):
                result = self.oasis(command, *args)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', '--debug must come before the Odoo options.\n'))
                self.unchanged()
        result = self.oasis('start', f'--debug={self.debug_port}', '--version')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', '--debug starts Odoo; it cannot be combined with --help or --version.\n'))
        self.unchanged()
        with socket.socket() as holder:
            holder.bind(('127.0.0.1', self.debug_port))
            holder.listen()
            for leading in ((), ('--print-command',)):
                with self.subTest(busy=leading):
                    result = self.oasis('start', *leading, f'--debug={self.debug_port}', '-d', 'cc_dev_coffee')
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
                        f'Debug port {self.debug_port} is in use on 127.0.0.1; pass another --debug=<port> or stop '
                        'what uses it.\n')))
                    self.unchanged()
        result = self.oasis('start', f'--debug={self.port}', '-d', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
            f'Debug port {self.port} is also a port of the Odoo server; pass another --debug=<port>.\n')))
        self.unchanged()

    # Odoo's time limits

    def test_debug_turns_the_time_limits_off_unless_the_user_gives_them(self):
        port = f'--http-port={self.port}'
        for given, added in (
                (('--limit-time-real=300',), ['--workers=0', '--limit-time-real-cron=0']),
                (('--limit-time-real', '300'), ['--workers=0', '--limit-time-real-cron=0']),
                (('--limit-time-real-cron', '60'), ['--workers=0', '--limit-time-real=0']),
                # optparse's unambiguous abbreviations count as given (shorter ones are ambiguous for Odoo).
                (('--limit-time-real-c=60',), ['--workers=0', '--limit-time-real=0']),
                (('--workers', '0'), ['--limit-time-real=0', '--limit-time-real-cron=0']),
                (('--workers=00',), ['--limit-time-real=0', '--limit-time-real-cron=0']),
                (('--workers=0', '--limit-time-real=0', '--limit-time-real-cron=5'), []),
                # Prefork: no option is added, its limits stay.
                (('--workers=2',), []),
                (('--workers', '3'), []),
                (('--wor=2',), []),
                (('--workers=0', '--workers=2'), []),
                (('--workers=2', '--workers=0'), ['--limit-time-real=0', '--limit-time-real-cron=0']),
                # Nothing after `--` is read.
                (('--', '--workers=2'), LIMITS)):
            with self.subTest(given=given):
                result = self.oasis('start', '--print-command', f'--debug={self.debug_port}', '-d', 'cc_dev_coffee',
                                    *given)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, self.debug_line(self.debug_port, port, *added, '-d', 'cc_dev_coffee', *given), ''))
                self.unchanged()

    def test_a_prefork_server_keeps_its_limits_and_says_so(self):
        result = self.oasis('start', f'--debug={self.debug_port}', '-d', 'cc_dev_coffee', '--workers=2')
        self.assertEqual((result.returncode, result.stdout), (0, ''))
        self.assertRegex(result.stderr, (
            r'^oasis start: --workers=2 runs Odoo in prefork mode: --debug adds no --workers=0, --limit-time-real=0 '
            r'or --limit-time-real-cron=0 and its time limits stay \(docs/debugging\.md\)\.\n'
            rf'oasis start: http://localhost:{self.port} \(pid \d+\)\n'))
        self.assertEqual(self.odoo_lines(), [
            self.logged(self.debug_port, f'--http-port={self.port}', '-d', 'cc_dev_coffee', '--workers=2')])

    def test_without_debug_no_limit_option_is_added(self):
        for given in ((), ('--workers=2',), ('--limit-time-real=30',)):
            with self.subTest(given=given):
                result = self.oasis('start', '--print-command', '-d', 'cc_dev_coffee', *given)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, shlex.join([
                    str(self.python), str(self.source / 'odoo-bin'), '-c', str(self.conf),
                    f'--data-dir={self.root / "data"}', f'--http-port={self.port}', '-d', 'cc_dev_coffee',
                    *given]) + '\n', ''))
        result = self.oasis('start', '-d', 'cc_dev_coffee', '--workers=2')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('prefork', result.stderr)
        self.assertEqual(self.odoo_lines(), [' '.join([
            'odoo', str(self.source / 'odoo-bin'), '-c', str(self.conf), f'--data-dir={self.root / "data"}',
            f'--http-port={self.port}', '-d', 'cc_dev_coffee', '--workers=2'])])

    # --detach and restart

    def test_detach_returns_once_debugpy_listens_and_restart_keeps_it(self):
        self.env['FAKE_SERVE'] = '1'
        detached = (rf'pid=(\d+) port={self.port} log={re.escape(str(self.server_log))} '
                    rf'debug=127\.0\.0\.1:{self.debug_port}\n')
        result = self.oasis('start', '--detach', f'--debug={self.debug_port}', '-d', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        match = re.fullmatch(detached, result.stdout)
        self.assertIsNotNone(match, result.stdout)
        first = int(match.group(1))
        self.addCleanup(self.kill, first)
        # Odoo itself waits for the editor: the HTTP port is free, the record names the server.
        self.assertTrue(lifecycle.bindable(self.port))
        self.assertEqual(self.record(), f'pid={first} port={self.port}\n')
        self.assertIn('debugpy waits for the client', self.server_log.read_text())
        # The stopped server's debug port counts as free for the command restart would run.
        result = self.oasis('restart', '--print-command')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, self.debug_line(self.debug_port, *LIMITS, f'--http-port={self.port}', '-d', 'cc_dev_coffee'),
                          ''))
        # A limit the user gives on restart wins: the others are still added.
        result = self.oasis('restart', '--print-command', '--limit-time-real=30')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, self.debug_line(self.debug_port, '--workers=0', '--limit-time-real-cron=0',
                                             f'--http-port={self.port}', '-d', 'cc_dev_coffee', '--limit-time-real=30'),
                          ''))
        result = self.oasis('restart', '--print-command', f'--debug={self.other_debug_port}')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn(f' 127.0.0.1:{self.other_debug_port} ', result.stdout)
        result = self.oasis('restart')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        match = re.fullmatch(rf'Stopped Odoo for this checkout: pid {first}, port {self.port}\.\n{detached}',
                             result.stdout)
        self.assertIsNotNone(match, result.stdout)
        second = int(match.group(1))
        self.addCleanup(self.kill, second)
        self.assertNotEqual(first, second)
        # restart keeps the port as an option of its own, after the limits start adds.
        self.assertEqual(self.odoo_lines(), [
            self.logged(self.debug_port, f'--http-port={self.port}', *LIMITS, '-d', 'cc_dev_coffee'),
            self.logged(self.debug_port, *LIMITS, f'--http-port={self.port}', '-d', 'cc_dev_coffee')])
        self.assertEqual(self.log().count('account oasis_shop set\n'), 2)

    def test_restart_refuses_before_it_stops_when_debugpy_is_gone(self):
        self.env['FAKE_SERVE'] = '1'
        result = self.oasis('start', '--detach', f'--debug={self.debug_port}', '-d', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        pid = int(re.match(r'pid=(\d+) ', result.stdout).group(1))
        self.addCleanup(self.kill, pid)
        self.without_debugpy()
        result = self.oasis('restart')
        self.assertEqual((result.returncode, result.stdout), (2, ''))
        self.assertTrue(result.stderr.startswith('debugpy is not installed in the environment '), result.stderr)
        self.assertEqual(self.record(), f'pid={pid} port={self.port}\n')

    def test_restart_refuses_a_port_of_the_new_server_as_debug_port_before_it_stops(self):
        # The new server's HTTP port, explicit or kept from the running server, is computed before that server is
        # stopped: a debug port equal to it is refused then, and the server keeps running (v0.23.0 L3).
        self.env['FAKE_SERVE'] = '1'
        result = self.oasis('start', '--detach', '-d', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        pid = int(re.match(r'pid=(\d+) ', result.stdout).group(1))
        self.addCleanup(self.kill, pid)
        other = self.port + 1
        for args, port in (((f'--debug={other}', f'--http-port={other}'), other),
                           ((f'--debug={other}', '-p', str(other)), other),
                           ((f'--debug={self.port}',), self.port)):
            with self.subTest(args=args):
                result = self.oasis('restart', *args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
                    f'Debug port {port} is also a port of the Odoo server; pass another --debug=<port>.\n')))
                self.assertEqual(self.record(), f'pid={pid} port={self.port}\n')
                self.assertFalse(lifecycle.bindable(self.port))
                self.assertEqual(len(self.odoo_lines()), 1)

    def test_a_server_without_debug_restarts_without_it(self):
        self.env['FAKE_SERVE'] = '1'
        result = self.oasis('start', '--detach', '-d', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertRegex(result.stdout, rf'^pid=\d+ port={self.port} log=[^\n]+server\.log\n$')
        self.addCleanup(self.kill, int(re.match(r'pid=(\d+) ', result.stdout).group(1)))
        result = self.oasis('restart', '--print-command')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertNotIn('debugpy', result.stdout)
        self.assertNotIn('--limit-time-real', result.stdout)
        self.assertNotIn('--workers', result.stdout)
        # An explicit --debug on restart runs the new server under debugpy.
        result = self.oasis('restart', '--print-command', f'--debug={self.debug_port}')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(shlex.join(self.head(self.debug_port)[:7]) + ' '), result.stdout)

    def test_help_names_the_debug_option(self):
        for command in ('start', 'restart'):
            with self.subTest(command=command):
                result = self.oasis(command, '--help')
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                text = ' '.join(result.stdout.split())
                # The usage line is unchanged (a contract other tests pin); the help names the option.
                self.assertIn('--debug=<port>', text)
                self.assertIn('debugpy', text)
                self.assertIn('127.0.0.1', text)
                self.assertIn('5678', text)


class DebugLaunchRecordTests(unittest.TestCase):
    """The server record stays live for a server started under debugpy (runtime_state.py is_odoo_launch)."""

    def test_a_debugpy_launch_is_an_odoo_launch(self):
        spec = importlib.util.spec_from_file_location('oasis_runtime_state', ROOT / 'tools/runtime_state.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        odoo_bin = '/srv/odoo/odoo-bin'
        debug = ['/env/bin/python', '-m', 'debugpy', '--listen', '127.0.0.1:5678', '--wait-for-client', odoo_bin]
        self.assertTrue(module.is_odoo_launch([*debug, '-c', 'odoo.conf'], odoo_bin))
        self.assertTrue(module.is_odoo_launch(['/env/bin/python', odoo_bin], odoo_bin))
        self.assertFalse(module.is_odoo_launch([*debug[:6], '/srv/other/odoo-bin'], odoo_bin))
        self.assertFalse(module.is_odoo_launch(['/env/bin/python', '-m', 'debugpy', odoo_bin], odoo_bin))


if __name__ == '__main__':
    unittest.main()
