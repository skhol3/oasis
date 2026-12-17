"""`oasis setup` in a checkout of a series its workspace_version 3 file has no section for (v0.15.0 S5; v0.22.0 T8).

The plan appends a `[series."x.y"]` section with every path answered (tests/test_setup_version3.py) to the existing
file, every other section unchanged, and creates only the files that are missing: a path answered to an existing
file keeps it. `--exception <module>` writes series_exceptions. A version 1 or 2 file is converted first
(tests/test_setup_convert.py): setup no longer adds a section to one, nor adopts a series folder (--config-dir).

Every directory lives in a fresh system temp directory: git runs with an empty configuration and a ceiling at the
scratch directory, XDG_CONFIG_HOME and HOME are scratch and uv is a fake (tests/test_setup.py), so nothing reads or
writes a real project, the real ~/.config or an index.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

from test_setup import ADD_DEVELOPMENT, GIT, UV, answers, environment_step, fake_docker, generated_account, layout, \
    missing_environment

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
READER = ROOT / 'tools' / 'config.py'
MARKER = 'setup-must-not-print-this'
DRY_RUN = 'dry run: nothing changed; run with --apply to set up\n'
# corpus-cafe: a version 3 file with its 19.0 section ({source} the 19.0 source).
V3 = '''# Mine: corpus-cafe.
workspace_version = 3

[series."19.0"]
community = '{source}'
environment = 'environments/cc'
config = 'config/odoo.conf'
env_file = 'config/.env'
compose = 'config/compose.yml'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'cc_dev_'
test_prefix = 'cc_test_'
logs = 'logs'
data_dir = 'data'
'''
SECTION_COMMENT = ('# Added by oasis setup: the Odoo 15.0 checkouts, every path written in their section '
                   '(docs/setup.md#writing-workspace_version-3).')
# The section of the 15.0 checkout, the layout answered ({source} the 15.0 source).
SECTION = SECTION_COMMENT + '''
[series."15.0"]
community = '{source}'
environment = 'venv/15.0'
config = 'config/15.0/odoo.conf'
env_file = 'config/15.0/.env'
compose = 'config/15.0/compose.yml'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'cc15_dev_'
test_prefix = 'cc15_test_'
logs = 'logs/15.0'
data_dir = 'data/15.0'
series_exceptions = ['report_xlsx']
'''


def table():
    spec = importlib.util.spec_from_file_location('oasis_series_setup_table', ROOT / 'tools' / 'odoo_versions.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PYTHON_15 = table().capability('15.0', 'python_default')
POSTGRES_15 = table().capability('15.0', 'postgres_default')

# The recommended answers of the new 15.0 section (v0.22.0 S2, S5), as an agent relays them: its paths (PATHS) and
# the environment too (CREATE).
PATHS = answers(layout('', '15.0'))
CREATE = ('--environment', 'venv/15.0', *PATHS)


def first_free_port():
    for port in range(5432, 5532):
        with socket.socket() as probe:
            try:
                probe.bind(('127.0.0.1', port))
            except OSError:
                continue
            return port
    raise AssertionError('no free port to run the test with')


@unittest.skipUnless(shutil.which('git'), 'git is required')
class SeriesSetupTests(unittest.TestCase):
    def setUp(self):
        previous = os.umask(0o022)
        self.addCleanup(os.umask, previous)
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-setup-series-')).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        bindir = self.scratch / 'bin'
        bindir.mkdir()
        (bindir / 'uv').write_text(UV)
        (bindir / 'uv').chmod(0o755)
        fake_docker(bindir)
        self.log = self.scratch / 'uv.log'
        (self.scratch / 'home').mkdir()
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(('GIT_', 'OASIS_')) and key != 'DOCKER_HOST'}
        self.env.update({'GIT_CEILING_DIRECTORIES': str(self.scratch), 'GIT_CONFIG_GLOBAL': os.devnull,
                         'GIT_CONFIG_NOSYSTEM': '1', 'PYTHONDONTWRITEBYTECODE': '1',
                         'XDG_CONFIG_HOME': str(self.scratch / 'xdg'), 'HOME': str(self.scratch / 'home'),
                         'FAKE_LOG': str(self.log), 'PATH': f'{bindir}:{os.environ["PATH"]}'})
        self.source19 = self.odoo_source(self.scratch / 'sources' / '19.0', (19, 0))
        self.source15 = self.odoo_source(self.scratch / 'sources' / '15.0', (15, 0))
        self.project = self.scratch / 'corpus-cafe'
        self.workspace = self.project / 'oasis-workspace.toml'
        self.original = V3.format(source=self.source19)
        self.section = SECTION.format(source=self.source15)
        # The 19.0 series' files, on the first free port: the 15.0 series must get another one.
        self.port19 = first_free_port()
        self.series_files(self.project / 'config', self.port19, 'oasis-cc-19')
        # A 19.0 checkout (outside git) and the 15.0 branch whose report_xlsx declares 16.0.
        self.checkout19 = self.make_module(self.project / 'codigo' / 'corpus-cafe', 'cafe_sale', '19.0.1.0.0')
        self.checkout = self.make_module(self.project / 'codigo' / 'facturacion', 'cafe_sale', '15.0.1.0.0')
        self.make_module(self.checkout, 'report_xlsx', '16.0.2.0.2')
        self.git(self.checkout, 'init', '-q')
        self.git(self.checkout, 'add', '.')
        self.git(self.checkout, 'commit', '-q', '-m', 'init')
        self.workspace.write_text(self.original)
        self.workspace.chmod(0o600)

    # -- fixture --------------------------------------------------------------------------------

    def git(self, cwd, *args):
        return subprocess.run([*GIT, '-C', str(cwd), *args], check=True, capture_output=True,
                              text=True, env=self.env).stdout.strip()

    def odoo_source(self, path, series):
        (path / 'odoo').mkdir(parents=True)
        (path / 'odoo' / 'release.py').write_text(f"version_info = {series + (0, 'final', 0, '')}\n")
        (path / 'requirements.txt').write_text('psycopg2\n')
        return path

    def make_module(self, root, name, version):
        (root / name).mkdir(parents=True)
        (root / name / '__manifest__.py').write_text(f"{{'name': '{name}', 'version': '{version}'}}\n")
        return root

    def series_files(self, directory, port, name):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / 'odoo.conf').write_text(f'[options]\ndb_port = {port}\ndbfilter = ^cc15_\n'
                                             f'admin_passwd = {MARKER}\n')
        (directory / 'compose.yml').write_text(
            f"name: {name}\nservices:\n  db:\n    image: postgres:14-alpine\n    ports:\n"
            f"      - '127.0.0.1:{port}:5432'\n")
        (directory / '.env').write_text(f'ODOO_DB_PASSWORD={MARKER}\n')

    def setup_cmd(self, *args, root=None):
        return subprocess.run([sys.executable, '-B', str(CLI), '--project', str(root or self.checkout), 'setup',
                               *args], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL,
                              cwd=self.scratch)

    def sources(self, *args):
        return self.setup_cmd('--community', str(self.source15), '--no-enterprise', '--exception', 'report_xlsx', *args)

    def reader(self, root):
        return subprocess.run([sys.executable, '-B', str(READER), str(root)], capture_output=True, text=True,
                              env=self.env)

    def tree(self):
        """Every path below the scratch directory but the fake uv's log and git's lock files in .git/objects, with its
        mode and content. A background `git maintenance run --auto` creates and removes .git/objects/maintenance.lock
        at any time. Only that directory is skipped: a lock left anywhere else under .git, next to .git/info/exclude
        (setup's one write there) included, is still compared."""
        found = {}
        for path in sorted(self.scratch.rglob('*')):
            if path == self.log or (path.name.endswith('.lock') and path.parent.name == 'objects'
                                    and path.parent.parent.name == '.git'):
                continue
            info = path.lstat()
            found[str(path.relative_to(self.scratch))] = (
                info.st_mode, path.read_bytes() if path.is_file() and not path.is_symlink() else None)
        return found

    def compose_name(self, name):
        return f'oasis-{name}-' + hashlib.sha256(str(self.project).encode()).hexdigest()[:6]

    def port_of(self, stdout):
        match = re.search(r'db_port (\d+);', stdout)
        self.assertIsNotNone(match, stdout)
        return int(match.group(1))

    def assert_refused(self, result, message, before):
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {message}\n'))
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def indented(self, text):
        return [f'  {line}' if line else '' for line in text.splitlines()]

    def new_plan(self, port, section=None, environment=None):
        """The plan for the 15.0 checkout, the layout answered and nothing of 15.0 on disk."""
        project, series = self.project, self.project / 'config/15.0'
        environment = environment or project / 'venv/15.0'
        return '\n'.join([
            f'checkout: {self.checkout} (main)', f'workspace: {self.workspace} (existing, workspace_version 3)',
            f'series: 15.0 (from the module manifests; {self.workspace} has no [series."15.0"] section)',
            f'community: {self.source15} (from --community)', 'enterprise: none (from --no-enterprise)',
            f'add [series."15.0"] to {self.workspace}:', *self.indented(section or self.section),
            f'create {series / "odoo.conf"} (mode 0600): path-free; db_port {port}; db_user and db_password empty',
            f'create {series / "compose.yml"}: PostgreSQL {POSTGRES_15} (postgres:{POSTGRES_15}) as service db on '
            f'127.0.0.1:{port}, compose project {self.compose_name("cc15")}',
            generated_account(series / '.env', 'oasis_cc15'),
            f'create {project / "logs/15.0"}/', f'create {project / "data/15.0"}/',
            missing_environment(environment, self.checkout)
            if not (Path(environment) / 'pyvenv.cfg').is_file() else f'kept the environment {environment}']) + '\n'

    # -- the plan and its apply -----------------------------------------------------------------

    def test_the_plan_adds_the_section_and_changes_nothing(self):
        before = self.tree()
        result = self.sources(*CREATE)
        port = self.port_of(result.stdout)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, self.new_plan(port) + DRY_RUN, ''))
        # A free port, and not the one the 19.0 series' files use (nothing listens there in this test).
        self.assertNotEqual(port, self.port19)
        self.assertTrue(5432 <= port < 5532)
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_series_naming_the_series_of_the_checkout_plans_its_section(self):
        # v0.22.2 S2 (field: --series in a checkout of a series with no section said it was already configured): the
        # checkout's own series given with --series plans the section, as the plain plan does, and changes nothing.
        before = self.tree()
        result = self.sources('--series', '15.0', *CREATE)
        port = self.port_of(result.stdout)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, self.new_plan(port) + DRY_RUN, ''))
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_the_json_plan_of_a_new_section_says_where_each_value_came_from(self):
        # v0.16.0 S3: the same plan as one JSON object, the series section's values with their origin.
        before = self.tree()
        arguments = ('--plan', '--json', '--community', str(self.source15), '--no-enterprise', '--exception',
                     'report_xlsx', *PATHS)
        result = self.setup_cmd(*arguments)
        self.assertEqual((result.returncode, result.stderr, result.stdout.count('\n')), (0, '', 1), result.stdout)
        plan = json.loads(result.stdout)
        port = plan['inferred']['db_port']['value']
        environment = self.project / 'venv/15.0'
        self.assertEqual(plan['inferred'], {
            'checkout': {'value': str(self.checkout), 'origin': 'main'},
            'workspace': {'value': str(self.project), 'origin': 'existing'},
            'series': {'value': '15.0', 'origin': 'from the module manifests'},
            'community': {'value': str(self.source15), 'origin': 'from --community'},
            'enterprise': {'value': None, 'origin': 'from --no-enterprise'},
            'db_port': {'value': port, 'origin': 'a free port'},
            'environment': {'value': str(environment), 'origin': 'recommended (no terminal)'}})
        # v0.22.0 S5: no Python is asked; v0.25.0 S15: without a terminal the environment takes its recommended answer.
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']), (True, True, []))
        self.assertEqual(plan['lines'], self.new_plan(port).splitlines())
        self.assertEqual([(question['id'], question['recommended'], question['answer'], question['origin'])
                          for question in plan['questions'] if question['id'] == 'environment'],
                         [('environment', 'venv/15.0', 'venv/15.0', 'recommended (no terminal)')])
        answered = json.loads(self.setup_cmd(*arguments, '--answer', 'environment=venv/15.0').stdout)
        self.assertEqual((answered['ready_to_apply'], answered['open']), (True, []))
        self.assertEqual(answered['inferred']['environment'],
                         {'value': str(environment), 'origin': 'from --answer environment'})
        self.assertEqual(plan['changes'][0], {'kind': 'extend', 'path': str(self.workspace),
                                              'summary': f'add [series."15.0"] to {self.workspace}'})
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_apply_writes_the_section_keeps_the_other_series_and_a_second_run_keeps_everything(self):
        before19 = self.reader(self.checkout19)
        self.assertEqual((before19.returncode, before19.stderr), (0, ''))
        result = self.sources('--apply', *CREATE)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        port = self.port_of(result.stdout)
        series = self.project / 'config/15.0'
        environment = self.project / 'venv/15.0'
        self.assertTrue(result.stdout.startswith(self.new_plan(port)), result.stdout)
        self.assertEqual(result.stdout[len(self.new_plan(port)):], '\n'.join([
            f'verified: {self.checkout} loads its configuration from {self.workspace}',
            'next steps:',
            f'  1. {environment_step(environment)}',
            f'  2. oasis --project {self.checkout} start-postgres',
            f'  3. oasis --project {self.checkout} doctor',
            f'  4. {ADD_DEVELOPMENT.format(workspace=self.workspace)}',
            f'  5. oasis --project {self.checkout} create-database --plan']) + '\n')
        # The section is appended, every other byte and the mode kept; no machine file.
        self.assertEqual(self.workspace.read_text(), self.original + '\n' + self.section)
        self.assertEqual(self.workspace.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.scratch / 'xdg/oasis/config.toml').exists())
        compose = (series / 'compose.yml').read_text()
        self.assertIn(f'    image: postgres:{POSTGRES_15}\n', compose)
        self.assertIn(f"      - '127.0.0.1:{port}:5432'\n", compose)
        self.assertIn(f'name: {self.compose_name("cc15")}\n', compose)
        self.assertIn(f'db_port = {port}\n', (series / 'odoo.conf').read_text())
        self.assertEqual((series / '.env').stat().st_mode & 0o777, 0o600)
        # v0.16.0 S2: the series' own generated account.
        account = (series / '.env').read_text().splitlines()[2:]
        self.assertEqual(account[0], 'ODOO_DB_USER=oasis_cc15')
        self.assertRegex(account[1], r'\AODOO_DB_PASSWORD=[A-Za-z0-9_-]{32}\Z')
        self.assertNotIn(account[1].split('=', 1)[1], result.stdout)
        # v0.22.0 S5: no environment created, uv never run; no requirements key (T8).
        self.assertFalse(self.log.exists() or environment.exists())
        self.assertNotIn(MARKER, result.stdout)
        # The 15.0 checkout loads with its section; the 19.0 checkout is unchanged.
        values = self.reader(self.checkout)
        self.assertEqual((values.returncode, values.stderr), (0, ''))
        for line in ('ODOO_VERSION=15.0', f'ODOO_SOURCE={self.source15}', 'DEV_PREFIX=cc15_dev_',
                     f'PYTHON_VERSION={PYTHON_15}', 'SERIES_EXCEPTIONS=report_xlsx', "REQUIREMENTS_DIR=''",
                     f'LOGS_DIR={self.project / "logs/15.0"}', f'PROJECT_ENVIRONMENT={environment}'):
            self.assertIn(line + '\n', values.stdout)
        after19 = self.reader(self.checkout19)
        self.assertEqual((after19.returncode, after19.stdout, after19.stderr), (0, before19.stdout, ''))
        # A second run finds the section and every file it wrote.
        before = self.tree()
        again = self.setup_cmd('--apply')
        self.assertEqual((again.returncode, again.stderr), (0, ''))
        self.assertTrue(again.stdout.endswith(missing_environment(environment, self.checkout) + '\n'
                                              f'nothing to set up: run oasis --project {self.checkout} doctor\n'),
                        again.stdout)
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_the_answer_that_asked_for_it_before_changes_nothing(self):
        # v0.22.0 T8: --answer workspace_version=3 is still taken, a no-op.
        plain, answered = self.sources(*CREATE), self.sources('--answer', 'workspace_version=3', *CREATE)
        self.assertEqual((plain.returncode, plain.stderr, answered.returncode, answered.stderr), (0, '', 0, ''))
        self.assertEqual(plain.stdout, answered.stdout)

    def test_existing_files_at_the_answered_paths_are_kept(self):
        # The files of an earlier setup stay where they are: the section names them and setup keeps them.
        folder = self.project / 'config/odoo-15'
        self.series_files(folder, 5415, 'corpus-cafe-15')
        held = {path: data for path, data in self.tree().items() if path.startswith('corpus-cafe/config/odoo-15')}
        paths = {**layout('', '15.0'), 'config': 'config/odoo-15/odoo.conf', 'env_file': 'config/odoo-15/.env',
                 'compose': 'config/odoo-15/compose.yml'}
        result = self.sources('--apply', '--environment', 'venv/15.0', *answers(paths))
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        for path in ('odoo.conf', 'compose.yml', '.env'):
            self.assertIn(f'kept {folder / path}\n', result.stdout)
        self.assertNotIn(MARKER, result.stdout)
        self.assertEqual({path: data for path, data in self.tree().items()
                          if path.startswith('corpus-cafe/config/odoo-15')}, held)
        values = self.reader(self.checkout)
        self.assertIn(f'ODOO_CONFIG={folder / "odoo.conf"}\n', values.stdout)
        self.assertIn(f'COMPOSE_FILE={folder / "compose.yml"}\n', values.stdout)

    def test_the_documented_corpus_cafe_example_plans_the_documented_section(self):
        docs = (ROOT / 'docs/setup.md').read_text()
        start = docs.index('# corpus-cafe/oasis-workspace.toml before, example only.\n')
        self.workspace.write_text(docs[start:docs.index('```', start)].replace('<19.0 source>', str(self.source19)))
        start = docs.index('add [series."15.0"] to <corpus-cafe>/oasis-workspace.toml:\n')
        documented = docs[start:docs.index('\n...\n', start)].replace('<corpus-cafe>', str(self.project)).replace(
            '<15.0 source>', str(self.source15))
        command = docs.index('~/.agents/skills/oasis/oasis setup --community <15.0 source> --no-enterprise')
        line = docs[command:docs.index('\n', command)].split(' setup ', 1)[1]
        result = self.setup_cmd(*line.replace('<15.0 source>', str(self.source15)).split())
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(documented + '\n', result.stdout)

    # -- the checkout's series and its exceptions -----------------------------------------------

    def test_a_module_of_another_series_gets_the_series_exceptions_question(self):
        before = self.tree()
        manifest = self.checkout / 'report_xlsx/__manifest__.py'
        question = (f'The modules report_xlsx (Odoo 16.0) of {self.checkout} declare another Odoo series than 15.0: '
                    f'list them in series_exceptions under [series."15.0"] in {self.workspace}? Answer with --answer '
                    'series_exceptions=<add|no> (recommended: add).')
        flags = ('--community', str(self.source15), '--no-enterprise', *CREATE)
        result = self.setup_cmd(*flags)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.endswith(f'open question series_exceptions: {question}\nnothing changed: answer '
                                               'the open questions above (docs/setup.md#questions-and-answers), then '
                                               'run with --apply to set up\n'), result.stdout)
        self.assertEqual(self.tree(), before)
        self.assert_refused(self.setup_cmd(*flags, '--answer', 'series_exceptions=no'), (
            f'The module report_xlsx declares Odoo 16.0 (version 16.0.2.0.2 in {manifest}), but {self.checkout} is '
            'an Odoo 15.0 checkout: pass --exception report_xlsx to list it in series_exceptions under '
            '[series."15.0"], or set its version to 15.0.x.y.z if it is an Odoo 15.0 module.'), before)
        # Answered: the section lists it, as --exception does.
        result = self.setup_cmd(*flags, '--answer', 'series_exceptions=add')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn("  series_exceptions = ['report_xlsx']\n", result.stdout)
        self.assertEqual(self.tree(), before)
        self.assert_refused(self.setup_cmd('--exception', 'report xlsx'),
                            'Invalid --exception report xlsx: use a module name.', before)

    def test_the_checkout_file_series_wins_and_existing_exceptions_count(self):
        # The 19.0 section already lists report_xlsx: the manifests say 15.0 without a flag.
        self.workspace.write_text(self.original + "series_exceptions = ['report_xlsx']\n")
        result = self.setup_cmd('--community', str(self.source15), '--no-enterprise', *CREATE, '--answer',
                                'series_exceptions=no')
        self.assertEqual(result.returncode, 2)
        self.assertIn('pass --exception report_xlsx', result.stderr)
        (self.checkout / 'report_xlsx/__manifest__.py').write_text("{'name': 'x', 'version': '1.0'}\n")
        (self.checkout / 'cafe_sale/__manifest__.py').write_text("{'name': 'x', 'version': '1.0'}\n")
        (self.checkout / 'oasis-checkout.toml').write_text("odoo_version = '15.0'\n")
        result = self.setup_cmd('--community', str(self.source15), '--no-enterprise', *CREATE)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn(f'series: 15.0 (from {self.checkout / "oasis-checkout.toml"}; {self.workspace} has no '
                      '[series."15.0"] section)\n', result.stdout)
        self.assertNotIn('series_exceptions', result.stdout.split('add [series."15.0"] to ' + str(self.workspace))[1])

    def test_options_that_do_not_apply_are_refused(self):
        before = self.tree()
        # v0.22.2 S2: a --series other than the checkout's (15.0, from its module manifests) keeps its refusal.
        for flag in (('--name', 'other'), ('--series', '19.0'), ('--workspace', str(self.project))):
            with self.subTest(flag=flag[0]):
                self.assert_refused(self.setup_cmd(*flag, '--exception', 'report_xlsx'),
                                    f'{flag[0]}: {self.checkout} is already configured by {self.workspace}; setup '
                                    'only fills what is missing.', before)
        # In a checkout of a series the file configures there is no section to add (its own --series included).
        for flag in (('--exception', 'report_xlsx'), ('--environment', str(self.project)), ('--series', '19.0')):
            with self.subTest(flag=flag[0]):
                self.assert_refused(self.setup_cmd(*flag, root=self.checkout19),
                                    f'{flag[0]}: {self.checkout19} is already configured by {self.workspace}; setup '
                                    'only fills what is missing.', before)

    # -- ports another series uses --------------------------------------------------------------

    def test_a_kept_port_that_another_series_uses_is_refused(self):
        # The answered odoo.conf, compose file or both use the 19.0 series' port: setup never plans a compose file
        # publishing it, nor a section whose series would share it.
        folder = self.project / 'config/odoo-15'
        conf, compose, used = folder / 'odoo.conf', folder / 'compose.yml', self.project / 'config/odoo.conf'
        paths = answers({**layout('', '15.0'), 'config': 'config/odoo-15/odoo.conf',
                         'compose': 'config/odoo-15/compose.yml'})
        fixes = {
            'conf': (conf, 'connects to', f'set db_port in {conf} to a port no other series uses'),
            'compose': (compose, 'publishes', f'publish a port no other series uses to 5432 in {compose}'),
            'both': (conf, 'connects to', f'set db_port in {conf} to a port no other series uses and publish the '
                                         f'same port to 5432 in {compose}')}
        for kept, (path, verb, fix) in fixes.items():
            with self.subTest(kept=kept):
                shutil.rmtree(folder, ignore_errors=True)
                self.series_files(folder, self.port19, 'corpus-cafe-15')
                if kept == 'conf':
                    compose.unlink()
                elif kept == 'compose':
                    conf.unlink()
                before = self.tree()
                self.assert_refused(
                    self.sources(*(('--apply',) if kept == 'both' else ()), '--environment', 'venv/15.0', *paths),
                    f'Port {self.port19} of Odoo 15.0 ({path} {verb} it) is already used by Odoo 19.0 ({used}); two '
                    f'series of a workspace cannot share a PostgreSQL port: {fix}, then run oasis setup again.',
                    before)

    # -- a failure after the workspace edit -----------------------------------------------------

    def test_a_failed_verification_after_the_workspace_edit_undoes_every_change(self):
        # The 15.0 logs answered inside the 15.0 environment's path: creating them creates that directory, which
        # the plan cannot see and the verification refuses.
        self.workspace.chmod(0o640)
        environment = self.project / 'venv/15.0'
        before = self.tree()
        result = self.sources('--apply', '--environment', 'venv/15.0',
                              *answers({**layout('', '15.0'), 'logs': 'venv/15.0/logs'}))
        self.assertEqual((result.returncode, result.stderr), (1, (
            f'ERROR: Verification failed (Unsafe tooling environment target: {environment} exists and is not a '
            'Python environment (no pyvenv.cfg).); every change was undone.\n')), result.stdout)
        self.assertIn(f'add [series."15.0"] to {self.workspace}:\n', result.stdout)
        self.assertNotIn('verified:', result.stdout)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.workspace.stat().st_mode & 0o777, 0o640)
        self.assertFalse(self.log.exists())

    # -- an existing environment ----------------------------------------------------------------

    def existing_environment(self, path, cfg):
        """An environment that setup may use: its pyvenv.cfg, and a bin/python that leaves a mark when run."""
        (path / 'bin').mkdir(parents=True)
        (path / 'pyvenv.cfg').write_text(cfg)
        (path / 'bin/python').write_text(f'#!/bin/sh\ntouch {self.scratch / "python-ran"}\n')
        (path / 'bin/python').chmod(0o755)
        return path

    def test_an_existing_environment_outside_the_workspace_is_used_as_it_is(self):
        environment = self.existing_environment(self.scratch / 'environments/billing-o15',
                                                'home = /usr/bin\nimplementation = CPython\nversion = 3.8.20\n')
        section = self.section.replace("environment = 'venv/15.0'", f"environment = '{environment}'")
        before = self.tree()
        result = self.sources('--environment', str(environment), *PATHS)
        port = self.port_of(result.stdout)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, self.new_plan(port, section, environment) + DRY_RUN, ''))
        self.assertEqual(self.tree(), before)
        applied = self.sources('--apply', '--environment', str(environment), *PATHS)
        self.assertEqual((applied.returncode, applied.stderr), (0, ''), applied.stdout)
        self.assertEqual(self.workspace.read_text(), self.original + '\n' + section)
        self.assertFalse(self.log.exists() or (self.scratch / 'python-ran').exists())
        self.assertIn(f'PROJECT_ENVIRONMENT={environment}\n', self.reader(self.checkout).stdout)
        # A second run keeps everything; --environment is then an option that does not apply.
        before = self.tree()
        again = self.setup_cmd('--apply')
        self.assertEqual((again.returncode, again.stderr), (0, ''))
        self.assertTrue(again.stdout.endswith(f'kept the environment {environment}\n'
                                              f'nothing to set up: run oasis --project {self.checkout} doctor\n'),
                        again.stdout)
        self.assert_refused(self.setup_cmd('--environment', str(environment)),
                            f'--environment: {self.checkout} is already configured by {self.workspace}; setup only '
                            'fills what is missing.', before)

    def test_an_environment_under_the_workspace_is_written_relative(self):
        environment = self.existing_environment(self.project / 'environments/cc15-own',
                                                f'home = /usr/bin\nversion_info = {PYTHON_15}.12\n')
        before = self.tree()
        result = self.sources('--environment', str(environment), *PATHS)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn(f"  community = '{self.source15}'\n  environment = 'environments/cc15-own'\n"
                      "  config = 'config/15.0/odoo.conf'\n", result.stdout)
        self.assertTrue(result.stdout.endswith(f'kept the environment {environment}\n' + DRY_RUN), result.stdout)
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_an_existing_path_that_is_not_an_environment_is_refused_and_any_python_is_used(self):
        plain = self.scratch / 'plain'
        plain.mkdir()
        before = self.tree()
        self.assert_refused(self.sources('--environment', str(plain), *PATHS),
                            f'The environment {plain} is not a Python environment (no pyvenv.cfg): answer an existing '
                            'environment, or a path where none exists yet.', before)
        # setup reads no Python from the environment (v0.22.0 S5): any one is the user's choice, never run.
        for name, cfg in (('unknown', 'home = /usr/bin\n'), ('old', 'version = 3.6.15\n'),
                          ('new', 'version_info = 3.13.1\n')):
            with self.subTest(name=name):
                environment = self.existing_environment(self.scratch / name, cfg)
                result = self.sources('--environment', str(environment), *PATHS)
                self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
                self.assertIn(f"  environment = '{environment}'\n", result.stdout)
        self.assertFalse((self.scratch / 'python-ran').exists())

    # -- files setup cannot extend safely -------------------------------------------------------

    def test_a_workspace_file_that_cannot_be_extended_safely_is_refused(self):
        # An inline series table: the section cannot be appended to it.
        section = self.original.split('[series."19.0"]\n', 1)[1].strip().replace('\n', ', ')
        self.workspace.write_text(f'workspace_version = 3\nseries = {{ "19.0" = {{ {section} }} }}\n')
        before = self.tree()
        self.assert_refused(self.sources(*CREATE),
                            f'Cannot add [series."15.0"] to {self.workspace}: the result is not the same file with '
                            'that section added; edit the file yourself.', before)


if __name__ == '__main__':
    unittest.main()
