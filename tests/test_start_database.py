"""`oasis start-postgres` (v0.16.0 S1, S6; named start-database before v0.20.0 S13, whose alias v0.21.0 S7 removed;
named setup-postgres before v0.25.0 S9, refused since with no alias):
starts this checkout's database service, Tier A, naming no env file.

An agent harness may refuse any command that names an env file, so setup's next steps, `status --json` and
doctor name this command instead of the raw `docker compose --env-file ... up -d --wait`. The fake docker of
test_lifecycle records every call; FAKE_UP_FAIL makes `compose up` fail with a message that names the env file.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import shlex
import subprocess
import sys
import unittest

import test_lifecycle as lifecycle

ROOT = lifecycle.STAGE
PROGRAMS = ('oasis',)


class StartDatabaseTests(unittest.TestCase):
    setUp_fixture = lifecycle.LifecycleTests.setUp

    def setUp(self):
        self.setUp_fixture()
        self.env_file = self.root / 'dev/.env'
        self.compose_file = self.root / 'dev/compose.yml'
        docker = self.bindir / 'docker'
        head, tail = docker.read_text().rsplit('exit 0\n', 1)
        docker.write_text(head + 'case "$*" in\n'
                          '  *" up -d "*) if [ -n "${FAKE_UP_FAIL:-}" ]; then\n'
                          '      echo "Container db Creating" >&2\n'
                          '      echo "env file $3 is not valid" >&2; exit 3; fi\n'
                          '      echo "Container db Running" >&2 ;;\n'
                          'esac\nexit 0\n' + tail)

    def cli(self, *args, program='oasis', command='start-postgres'):
        result = subprocess.run([sys.executable, '-B', str(ROOT / program), '--project', str(self.root),
                                 command, *args], text=True, capture_output=True, cwd=self.root,
                                env=self.env)
        # No output names the env file: a harness may refuse a command an agent copies from it.
        self.assertNotIn(str(self.env_file), result.stdout + result.stderr)
        return result

    def calls(self):
        return self.commands.read_text().splitlines() if self.commands.exists() else []

    def up(self):
        return (f'docker compose --env-file {self.env_file} -f {self.compose_file} '
                'up -d --wait --wait-timeout 60 db')

    def test_it_starts_the_service_as_the_database_commands_do_and_prints_one_line(self):
        for program in PROGRAMS:
            with self.subTest(program=program):
                self.commands.unlink(missing_ok=True)
                result = self.cli(program=program)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, f'database service db is running ({self.compose_file})\n', ''))
                # common.sh wait_for_database: compose up of the service, nothing else.
                self.assertEqual(self.calls(), [self.up()])

    def test_a_failure_prints_what_compose_said_without_the_env_file_and_names_doctor(self):
        self.env['FAKE_UP_FAIL'] = '1'
        result = self.cli()
        doctor = shlex.join(['oasis', '--project', str(self.root), 'doctor'])
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            'Container db Creating\nenv file series."19.0".env_file is not valid\n'
            f'ERROR: the database service db did not start (exit 3); {doctor} checks its '
            'configuration.\n')))
        self.assertEqual(self.calls(), [self.up()])

    def test_a_missing_compose_or_env_file_names_setup_and_starts_nothing(self):
        setup = shlex.join(['oasis', '--project', str(self.root), 'setup', '--apply'])
        self.env_file.unlink()
        result = self.cli()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            f'ERROR: the env file of this checkout (series."19.0".env_file) is missing: {setup} creates it.\n')))
        self.env_file.touch()
        self.compose_file.unlink()
        result = self.cli()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            f'ERROR: the compose file {self.compose_file} is missing: {setup} creates it.\n')))
        self.assertEqual(self.calls(), [])

    def test_start_postgres_starts_the_service_and_setup_postgres_is_refused_v0_25_0(self):
        # v0.25.0 S9: setup-postgres is start-postgres, with no transition: the old name exits 2 like any unknown
        # command and starts nothing.
        result = self.cli(command='setup-postgres')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'ERROR: Unsupported oasis command: setup-postgres\n'))
        self.assertEqual(self.calls(), [])
        result = self.cli(command='start-postgres')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'database service db is running ({self.compose_file})\n', ''))
        self.assertEqual(self.calls(), [self.up()])

    def test_usage_and_help(self):
        usage = f'Usage: {(ROOT / "oasis").resolve()} start-postgres\n'
        for args in (('extra',), ('--help', 'extra'), ('--wait',)):
            with self.subTest(args=args):
                result = self.cli(*args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', usage))
        result = self.cli('--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(usage), result.stdout)
        self.assertIn('stop --postgres stops it', result.stdout)
        self.assertEqual(self.calls(), [])


if __name__ == '__main__':
    unittest.main()
