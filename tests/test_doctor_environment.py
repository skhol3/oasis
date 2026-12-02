"""`doctor --environment [--quick|--full]` runs the environment checks (v0.16.0 S5; v0.21.0 S7 removed their
deprecated alias check-environment): its lines, exit codes and the commands it runs.

v0.22.0 S5: oasis never manages the Python environment, so the checks read no locks, run no uv and accept an
environment of any Python: the environment is there (pyvenv.cfg and its Python), the Odoo runtime answers, the
compose file is valid and, with --full, the database service runs and Odoo's account logs in to it.

The fake harness of test_lifecycle (fake docker and environment Python) decides every check; the command log
(FAKE_LOG) records what each run executed, compared too.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

import test_lifecycle as lifecycle
from test_setup_ports import container
from test_start_debug import DEBUGPY_VERSION, fake_debugpy_site, install_fake_debugpy

ROOT = lifecycle.STAGE
FAKE_DEPENDENCIES = 'echo "PASS dependencies"; exit 0'
PROGRAMS = ('oasis',)
MODES = ((), ('--quick',), ('--full',))


class DoctorEnvironmentTests(unittest.TestCase):
    setUp = lifecycle.LifecycleTests.setUp

    def prepare(self):
        """The fake environment Python also answers the connection probe of --full (tools/db_account.py, v0.16.0
        S2) with FAKE_CONNECTION, ready by default; debugpy is installed there (v0.23.0 S1, a fake package)."""
        install_fake_debugpy(self)
        self.python.write_text(self.python.read_text().replace(
            'if [ "$2" = "--version" ]; then',
            'case "$3" in */db_account.py) echo "${FAKE_CONNECTION:-ready}"; exit 0 ;;\n'
            # The missing dependencies (tools/dependencies.py, v0.22.0 S6): none, unless a test answers otherwise.
            f'  */dependencies.py) {FAKE_DEPENDENCIES} ;; esac\n'
            'if [ "$2" = "--version" ]; then'))

    def test_missing_runtime_files_are_counted_failures(self):
        # v0.22.0 S5 (T6 verifier B1): without odoo.conf, the env file, compose or odoo-bin the environment checks
        # never end with environment_failures=0; each missing file is one FAIL naming it.
        self.prepare()
        names = {'config': self.root / 'dev/odoo.conf', 'env': self.root / 'dev' / ('.' + 'env'),
                 'compose': self.root / 'dev/compose.yml', 'odoo-bin': self.source / 'odoo-bin'}
        for label, path in names.items():
            text = path.read_text()
            path.unlink()
            try:
                for mode in MODES:
                    with self.subTest(file=label, mode=mode):
                        code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--environment', *mode)
                        self.assertEqual(code, 1, stdout)
                        self.assertNotIn('environment_failures=0\n', stdout)
                        self.assertIn(f'FAIL missing_file={path}\n', stderr)
            finally:
                path.write_text(text)

    def test_an_odoo_bin_that_cannot_report_its_version_says_why(self):
        # v0.22.0 field run (L29 F1): odoo_version=unavailable names the last line odoo-bin printed and what to do.
        self.prepare()
        self.python.write_text(self.python.read_text().replace(
            'if [ "$2" = "--version" ]; then echo "Odoo Server 19.0"; exit 0; fi',
            'if [ "$2" = "--version" ]; then echo "Traceback (most recent call last):" >&2; '
            'echo "ModuleNotFoundError: No module named \'pkg_resources\'" >&2; exit 1; fi'))
        code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--environment')
        self.assertEqual(code, 1, stdout)
        self.assertIn('FAIL odoo_version=unavailable expected=19.0\n', stderr)
        self.assertIn(f"  fix: {self.python} {self.source / 'odoo-bin'} --version failed: ModuleNotFoundError: No module "
                      "named 'pkg_resources'; install what it names in the environment with your own tool (uv or pip), "
                      f"then run " + shlex.join(['oasis', '--project', str(self.root), 'doctor', '--environment']) + "\n", stderr)

    def running_database(self):
        docker = self.bindir / 'docker'
        docker.write_text(docker.read_text().replace('exit 0\n',
            'case "$*" in *"ps --status running --services"*) echo db ;; '
            '*"exec psql"*"SELECT 1"*) echo 1 ;; esac\nexit 0\n'))

    def expected_quick_output(self, python='3.12'):
        return (f'PASS environment={self.python.parent.parent}\nPASS python_version={python}\n'
                f'PASS odoo_version=19.0\nPASS dependencies\nPASS debugpy={DEBUGPY_VERSION}\nPASS compose_config=valid\n'
                'SKIP postgres_connection=use_--full\nenvironment_mode=quick\nenvironment_failures=0\n')

    def cli(self, program, *args, project=None):
        """The entry point with --project; the observed exit code, stdout, stderr and command log."""
        self.commands.unlink(missing_ok=True)
        result = subprocess.run([sys.executable, '-B', str(ROOT / program), '--project', str(project or self.root),
                                 *args], text=True, capture_output=True, cwd=self.root, env=self.env)
        log = self.commands.read_text() if self.commands.exists() else ''
        return result.returncode, result.stdout, result.stderr, log

    def observe(self, *modes):
        """What doctor --environment <mode> observes for each entry point and mode."""
        return {(program, mode): self.cli(program, 'doctor', '--environment', *mode)
                for program in PROGRAMS for mode in modes}

    def test_quick_checks_are_the_default(self):
        self.prepare()
        observed = self.observe((), ('--quick',))
        self.assertEqual(observed['oasis', ()][:3], (0, self.expected_quick_output(), ''))
        self.assertEqual(observed['oasis', ('--quick',)][:3], (0, self.expected_quick_output(), ''))
        # No lock, uv or package check runs (v0.22.0 S5): compose config is the one docker call.
        self.assertEqual(observed['oasis', ()][3].splitlines(), [
            f'docker compose --env-file {self.root / "dev/.env"} -f {self.root / "dev/compose.yml"} config -q'])

    def test_an_environment_of_another_python_passes(self):
        # v0.22.0 S5: oasis does not choose the Python: any one passes, also with a named environment (a path only).
        self.prepare()
        for found in ('3.11', '3.8', '3.14'):
            with self.subTest(python=found):
                self.python.write_text(self.python.read_text().replace('echo 3.12', f'echo {found}'))
                self.assertEqual(self.observe(())['oasis', ()][:3], (0, self.expected_quick_output(found), ''))
                self.python.write_text(self.python.read_text().replace(f'echo {found}', 'echo 3.12'))
        workspace = self.root / 'oasis-workspace.toml'
        workspace.write_text(workspace.read_text().replace("environment = '../../environments/example'\n", '')
                             + "\n[environments.default]\npath = '../../environments/example'\n")
        self.assertEqual(self.observe(())['oasis', ()][:3], (0, self.expected_quick_output(), ''))

    def test_a_missing_debugpy_is_a_warning_that_never_fails(self):
        # v0.23.0 S1: debugpy is optional (only start --debug needs it) and the environment is the user's: one WARN
        # line with how to install it, never counted, in both modes.
        self.prepare()
        shutil.rmtree(fake_debugpy_site(self) / 'debugpy')
        environment = self.python.parent.parent
        python = shlex.quote(str(self.python))
        warning = (f'WARN debugpy=missing\n  fix: optional, only oasis start --debug needs it: install debugpy into '
                   f'{environment} with your own tool, for example uv pip install --python {python} debugpy or '
                   f'{python} -m pip install debugpy\n')
        code, stdout, stderr, log = self.cli('oasis', 'doctor', '--environment')
        self.assertEqual((code, stdout, stderr), (0, self.expected_quick_output().replace(
            f'PASS debugpy={DEBUGPY_VERSION}\n', warning), ''))
        # Nothing is installed: no package tool runs.
        self.assertNotIn('pip', log)
        self.running_database()
        code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--environment', '--full')
        self.assertEqual((code, stderr), (0, ''))
        self.assertIn(f'PASS dependencies\n{warning}PASS compose_config=valid\n', stdout)
        self.assertTrue(stdout.endswith('environment_failures=0\n'), stdout)

    def test_a_missing_environment_fails_and_says_the_user_creates_it(self):
        # v0.22.0 S5: oasis never creates it; the checks that run its Python are left out.
        self.prepare()
        environment = self.python.parent.parent
        shutil.rmtree(environment)
        fix = (f'FAIL environment=missing\n  fix: create the environment {environment} with your own tool (uv or '
               f'pip), then run {shlex.join(["oasis", "--project", str(self.root), "doctor", "--environment"])}\n')
        observed = self.observe(*MODES)
        self.assertEqual(observed['oasis', ()][:3], (
            1, 'SKIP dependencies=no_environment\nPASS compose_config=valid\nSKIP postgres_connection=use_--full\n'
               'environment_mode=quick\nenvironment_failures=1\n', fix))
        self.running_database()
        code, stdout, stderr, log = self.cli('oasis', 'doctor', '--environment', '--full')
        self.assertEqual((code, stdout, stderr), (
            1, 'SKIP dependencies=no_environment\nPASS compose_config=valid\nPASS postgres_service=running\n'
               'environment_mode=full\nenvironment_failures=1\n', fix))
        self.assertNotIn('odoo ', log)
        # An environment without its Python is incomplete (one without pyvenv.cfg is refused by the configuration).
        environment.mkdir()
        (environment / 'pyvenv.cfg').write_text('home = /usr/bin\n')
        incomplete = (f'FAIL environment=incomplete\n  fix: repair the environment {environment} with your own '
                      'tool (uv or pip): it has no executable bin/python; then run '
                      f'{shlex.join(["oasis", "--project", str(self.root), "doctor", "--environment"])}\n')
        self.assertEqual(self.cli('oasis', 'doctor', '--environment')[:3], (
            1, 'SKIP dependencies=no_environment\nPASS compose_config=valid\nSKIP postgres_connection=use_--full\n'
               'environment_mode=quick\nenvironment_failures=1\n', incomplete))

    def test_failures_are_counted_and_exit_1(self):
        # An Odoo runtime of another series is one counted failure (before: a refusal with exit 2).
        self.prepare()
        self.python.write_text(self.python.read_text().replace('Odoo Server 19.0', 'Odoo Server 18.0'))
        for mode in MODES:
            with self.subTest(mode=mode):
                code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--environment', *mode)
                self.assertEqual(code, 1)
                self.assertIn('FAIL odoo_version=Odoo Server 18.0 expected=19.0\n', stderr)
                self.assertIn('environment_failures=', stdout)
                self.assertNotIn('environment_failures=0\n', stdout)

    def test_full_checks_add_the_database_service_and_the_connection(self):
        self.prepare()
        self.running_database()
        (self.root / 'dev/compose.yml').write_text("name: cc-shop\nservices:\n  db:\n    image: postgres:17\n"
                                                   "    ports:\n      - '127.0.0.1:6001:5432'\n")
        (self.root / 'dev/odoo.conf').write_text(lifecycle.conf_text('db_host = 127.0.0.1\ndb_port = 6001\n'))
        observed = self.observe(('--full',))
        code, stdout, stderr, log = observed['oasis', ('--full',)]
        self.assertEqual((code, stdout, stderr), (0, (
            f'PASS environment={self.python.parent.parent}\nPASS python_version=3.12\nPASS odoo_version=19.0\n'
            f'PASS dependencies\nPASS debugpy={DEBUGPY_VERSION}\nPASS compose_config=valid\nPASS postgres_service=running\n'
            'PASS postgres_connection=ready\n'
            'environment_mode=full\nenvironment_failures=0\n'), ''))
        self.assertNotIn('uv ', log)
        self.env['FAKE_CONNECTION'] = 'authentication_failed'
        # The compose project's own container publishes that port (v0.22.0 S7).
        self.env['FAKE_CONTAINERS'] = container('cc-shop-db-1', 6001, running=True, project='cc-shop')
        observed = self.observe(('--full',))
        code, _stdout, stderr, _log = observed['oasis', ('--full',)]
        self.assertEqual(code, 1)
        command = shlex.join(['oasis', '--project', str(self.root), 'recreate-postgres-volume', '--confirm', 'cc-shop'])
        self.assertIn(command, stderr)

    def test_a_stopped_database_service_names_setup_postgres(self):
        # v0.16.0 S6: the fix is the oasis command, which names no env file (a harness may refuse one that does).
        self.prepare()
        observed = self.observe(('--full',))
        for program in PROGRAMS:
            code, _stdout, stderr, _log = observed[program, ('--full',)]
            start = shlex.join([program, '--project', str(self.root), 'setup-postgres'])
            self.assertEqual(code, 1)
            self.assertIn(f'FAIL postgres_service=not_running\n  fix: {start}\n', stderr)
            self.assertNotIn(str(self.root / 'dev/.env'), stderr)

    def test_usage_errors_name_doctor_and_run_nothing(self):
        self.prepare()
        for program in PROGRAMS:
            usage = f'Usage: {(ROOT / program).resolve()} doctor [--environment [--quick|--full]]\n'
            for args in (('--bogus',), ('--quick',), ('--full',), ('--environment', '--bogus'),
                         ('--environment', '--quick', '--full'), ('--environment', '--environment')):
                with self.subTest(program=program, args=args):
                    self.assertEqual(self.cli(program, 'doctor', *args), (2, '', usage, ''))

    def test_help_names_the_environment_checks(self):
        self.prepare()
        code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--help')
        self.assertEqual((code, stderr), (0, ''))
        self.assertTrue(stdout.startswith(f'Usage: {ROOT / "oasis"} doctor [--environment [--quick|--full]]\n'), stdout)
        text = ' '.join(stdout.split())
        self.assertIn('--environment runs the environment checks instead', text)
        # v0.22.0 S6: what the environment is missing, by name; nothing is installed.
        self.assertIn('the dependencies the environment is missing, by name', text)
        # v0.21.0 S7: the deprecated alias is gone from the help; v0.22.0 S5: so are the locks and bootstrap.
        for gone in ('check-environment', 'bootstrap', 'locks', 'lock.sha256', 'uv,', 'virtualenv', 'code_python'):
            self.assertNotIn(gone, text)

    def test_refused_without_a_workspace_file_where_doctor_runs(self):
        with tempfile.TemporaryDirectory(dir=self.scratch.name) as plain:
            for program in PROGRAMS:
                with self.subTest(program=program, where='no workspace file'):
                    self.assertEqual(self.cli(program, 'doctor', '--environment', project=plain), (
                        2, '', f'ERROR: Missing tooling configuration: no oasis-workspace.toml at or above {plain}.\n',
                        ''))
                    # doctor itself still runs there (one FAIL configuration).
                    self.assertTrue(self.cli(program, 'doctor', project=plain)[1].startswith('FAIL configuration='))


class DependencyCheckTests(unittest.TestCase):
    """The dependency check of doctor --environment (v0.22.0 S6) with the environment's Python: the fake one hands
    tools/dependencies.py to a real environment (`python3 -m venv --without-pip`, nothing installed)."""
    setUp = lifecycle.LifecycleTests.setUp
    prepare = DoctorEnvironmentTests.prepare
    running_database = DoctorEnvironmentTests.running_database
    cli = DoctorEnvironmentTests.cli

    def real_environment(self):
        venv = tempfile.TemporaryDirectory(prefix='oasis-dependencies-')
        self.addCleanup(venv.cleanup)
        subprocess.run([sys.executable, '-m', 'venv', '--without-pip', venv.name], check=True)
        self.prepare()
        self.python.write_text(self.python.read_text().replace(
            FAKE_DEPENDENCIES, f'exec {shlex.quote(venv.name)}/bin/python "$@"'))
        (self.source / 'requirements.txt').write_text(
            "lxml==5.2.1 ; python_version >= '3.0'\npypiwin32 ; sys_platform == 'win32'\n")
        (self.root / 'coffee/__manifest__.py').write_text(
            "{'external_dependencies': {'python': [\"pywin-oasis ; sys_platform == 'win32'\"], "
            "'bin': ['wkhtml-oasis-test']}}\n")
        (self.root / 'tea').mkdir()
        (self.root / 'tea/__openerp__.py').write_text("{'external_dependencies': {'python': ['tea-oasis']}}\n")

    def expected(self, *names):
        environment = self.python.parent.parent
        again = shlex.join(['oasis', '--project', str(self.root), 'doctor', '--environment'])
        python = shlex.quote(str(self.python))
        listed = ' '.join(name for name, _where in names)
        return (f'FAIL missing_dependencies={len(names) + 1}\n'
                + ''.join(f'  missing: {name} ({where})\n' for name, where in names)
                + f'  fix: install the Python distributions above into {environment} with your own tool, for example '
                  f'uv pip install --python {python} {listed} or {python} -m pip install {listed}; then run {again}\n'
                  '  missing_bin: wkhtml-oasis-test (coffee manifest)\n'
                  f'  fix: install wkhtml-oasis-test with the system package manager, then run {again}\n')

    def test_the_missing_names_are_a_counted_failure(self):
        self.real_environment()
        self.running_database()
        for mode in MODES:
            with self.subTest(mode=mode):
                code, stdout, stderr, log = self.cli('oasis', 'doctor', '--environment', *mode)
                self.assertEqual(code, 1)
                self.assertIn(f'PASS odoo_version=19.0\nPASS debugpy={DEBUGPY_VERSION}\nPASS compose_config=valid\n', stdout)
                self.assertTrue(stdout.endswith('environment_failures=1\n'), stdout)
                self.assertTrue(stderr.startswith(self.expected(('lxml', 'requirements.txt'))), stderr)
                # Nothing is installed: no package tool runs.
                self.assertNotIn('pip', log)
                self.assertNotIn('uv ', log)

    def test_the_series_decides_how_manifests_are_read(self):
        # 15.0 reads __openerp__.py too and requires a manifest entry whatever its marker (tools/odoo_versions.py).
        self.real_environment()
        lifecycle.use_odoo_15(self)
        code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--environment')
        self.assertEqual(code, 1)
        self.assertTrue(stdout.endswith('environment_failures=1\n'), stdout)
        self.assertTrue(stderr.startswith(self.expected(
            ('lxml', 'requirements.txt'), ('pywin-oasis', 'coffee manifest'), ('tea-oasis', 'tea manifest'))), stderr)

    def test_a_version3_section_reads_its_requirements_directory_only_when_set(self):
        # v0.22.0 T8 (L18): requirements is optional in a workspace_version 3 section; set, its runtime.in and dev.in
        # are read; without it only Odoo's requirements.txt and the manifests are.
        self.real_environment()
        section = ('workspace_version = 3\n\n[series."19.0"]\ncommunity = \'../../source/odoo\'\n'
                   "environment = '../../environments/example'\nconfig = 'dev/odoo.conf'\nenv_file = 'dev/.env'\n"
                   "compose = 'dev/compose.yml'\naddons_paths = ['.']\ndb_service = 'db'\ndev_prefix = 'cc_dev_'\n"
                   "test_prefix = 'cc_test_'\nlogs = 'logs'\ndata_dir = 'data'\n")
        runtime = self.root / 'dev/requirements/runtime.in'
        runtime.parent.mkdir()
        runtime.write_text('runtime-oasis\n')
        workspace = self.root / 'oasis-workspace.toml'
        for text, names in ((section, (('lxml', 'requirements.txt'),)),
                            (section + "requirements = 'dev/requirements'\n",
                             (('lxml', 'requirements.txt'), ('runtime-oasis', str(runtime))))):
            with self.subTest(requirements='requirements =' in text):
                workspace.write_text(text)
                code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--environment', '--quick')
                self.assertEqual(code, 1, stdout + stderr)
                self.assertTrue(stdout.endswith('environment_failures=1\n'), stdout)
                self.assertTrue(stderr.startswith(self.expected(*names)), stderr)

    def test_an_answer_the_check_does_not_read_is_unchecked(self):
        # The environment's Python failed (a traceback, an old Python): one counted FAIL, never a PASS.
        self.prepare()
        for answer in ('exit 0', 'echo "PASS dependencies"; exit 1', 'echo Traceback; exit 1',
                       'echo "FAIL missing_dependencies=x"; exit 1', 'echo "PASS dependencies now"; exit 0'):
            with self.subTest(answer=answer):
                text = self.python.read_text()
                self.python.write_text(text.replace(FAKE_DEPENDENCIES, answer))
                code, stdout, stderr, _log = self.cli('oasis', 'doctor', '--environment')
                self.python.write_text(text)
                self.assertEqual(code, 1)
                self.assertNotIn('PASS dependencies', stdout)
                self.assertTrue(stdout.endswith('environment_failures=1\n'), stdout)
                again = shlex.join(['oasis', '--project', str(self.root), 'doctor', '--environment'])
                self.assertEqual(stderr, (
                    f'FAIL dependencies=unchecked\n  fix: repair the environment {self.python.parent.parent} with your '
                    f'own tool (uv or pip) so that {self.python} runs tools/dependencies.py, then run {again}\n'))


if __name__ == '__main__':
    unittest.main()
