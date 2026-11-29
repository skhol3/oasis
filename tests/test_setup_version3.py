"""`oasis setup --answer workspace_version=3` writes workspace_version 3 (v0.22.0 S2, S3; T3).

A new workspace, or a new series of a version 3 file, gets one [series."x.y"] section with every path asked as an
open question whose recommended answer is the layout: config/<x.y>/{odoo.conf,.env,compose.yml,requirements},
logs/<x.y> and data/<x.y> (under .oasis/ when the workspace is the clone), the addons paths of the checkout, the
Odoo source found near the checkout. The machine file is neither read nor written, the environment is created only
with the series' default Python, and an existing env file keeps its values. Without the answer the v1 flow is
unchanged (tests/test_setup.py).

Every directory is scratch, through the fixtures of tests/test_setup.py (fake uv, scratch XDG_CONFIG_HOME and HOME,
git without configuration); the terminal ones run on a pseudo-terminal (tests/test_setup_prompt.py).
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import unittest

import test_setup
from test_setup_prompt import on_terminal

V3 = ('--answer', 'workspace_version=3')
SOURCES = ('--no-enterprise', '--answer', 'environment=create')
PATHS = ('config', 'env_file', 'compose', 'requirements', 'addons_paths', 'logs', 'data_dir')
HEADER = ('# Written by oasis setup: one section per series, every path written in it (workspace_version 3).\n'
          '# Paths are relative to this file, addons_paths to each checkout (docs/setup.md#writing-workspace_version-3).\n')
SECTION_COMMENT = ('# Added by oasis setup: the Odoo {series} checkouts, every path written in their section '
                   '(docs/setup.md#writing-workspace_version-3).\n')
TEXTS = {'config': 'The odoo.conf of Odoo {series}', 'env_file': 'The env file of Odoo {series} (its database account)',
         'compose': 'The compose file of Odoo {series} (its PostgreSQL service)',
         'requirements': 'The requirements directory of Odoo {series}', 'logs': 'The logs directory of Odoo {series}',
         'data_dir': "The data directory of Odoo {series} (Odoo's filestore and sessions)"}
DRY_RUN = 'dry run: nothing changed; run with --apply to set up\n'


def layout(base, series='19.0'):
    """The recommended answers of the path questions, base the .oasis/ prefix of a workspace in the clone."""
    return {'config': f'{base}config/{series}/odoo.conf', 'env_file': f'{base}config/{series}/.env',
            'compose': f'{base}config/{series}/compose.yml', 'requirements': f'{base}config/{series}/requirements',
            'addons_paths': '.', 'logs': f'{base}logs/{series}', 'data_dir': f'{base}data/{series}'}


def answers(values):
    return [argument for key, value in values.items() for argument in ('--answer', f'{key}={value}')]


def question_text(key, series, directory):
    if key == 'addons_paths':
        return f'The addons paths of Odoo {series}: paths relative to each checkout, separated by commas'
    return TEXTS[key].format(series=series) + f': a path relative to {directory}, or absolute'


def flag(key):
    return '--answer addons_paths=<path>[,<path>...]' if key == 'addons_paths' else f'--answer {key}=<path>'


def section(source, paths, environment, series='19.0', prefix='shop'):
    addons = ', '.join(f"'{path}'" for path in paths['addons_paths'].split(','))
    return (f'[series."{series}"]\ncommunity = \'{source}\'\nenvironment = \'{environment}\'\n'
            f"config = '{paths['config']}'\nenv_file = '{paths['env_file']}'\ncompose = '{paths['compose']}'\n"
            f"requirements = '{paths['requirements']}'\naddons_paths = [{addons}]\ndb_service = 'db'\n"
            f"dev_prefix = '{prefix}_dev_'\ntest_prefix = '{prefix}_test_'\nlogs = '{paths['logs']}'\n"
            f"data_dir = '{paths['data_dir']}'\n")


def workspace_text(source, paths, environment):
    return HEADER + 'workspace_version = 3\n' + test_setup.DEVELOPMENT + '\n' + section(source, paths, environment)


@unittest.skipUnless(shutil.which('git'), 'git is required')
class Version3SetupTests(unittest.TestCase):
    setUp = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    setup_cmd = test_setup.SetupTests.setup_cmd
    tree = test_setup.SetupTests.tree
    write_machine = test_setup.SetupTests.write_machine
    compose_name = test_setup.SetupTests.compose_name
    port_of = test_setup.SetupTests.port_of
    assert_refused = test_setup.SetupTests.assert_refused

    def reader(self, root):
        result = subprocess.run([sys.executable, '-B', str(test_setup.READER), str(root)], capture_output=True,
                                text=True, env=self.env)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        return dict(token.split('=', 1) for token in shlex.split(result.stdout))

    def plan_lines(self, port, directory, paths, environment):
        """The plan of a new version 3 workspace in directory with the paths answered."""
        workspace = directory / 'oasis-workspace.toml'
        conf, compose, env, requirements = (directory / paths[key] for key in ('config', 'compose', 'env_file',
                                                                               'requirements'))
        lines = [f'checkout: {self.checkout} (main)', 'series: 19.0 (from the module manifests)',
                 f'community: {self.source} (from --community)', 'enterprise: none (from --no-enterprise)',
                 f'workspace: {directory} (new)', f'create {workspace} (mode 0600):',
                 *(f'  {line}' if line else '' for line in workspace_text(self.source, paths,
                                                                        environment).splitlines())]
        if directory == self.checkout:
            lines.append(f'exclude /oasis-workspace.toml and /.oasis/ in {self.checkout / ".git/info/exclude"} '
                         '(this clone only; .gitignore unchanged)')
        lines += [f'create {conf} (mode 0600): path-free; db_port {port}; db_user and db_password empty',
                  f'create {compose}: PostgreSQL 17 (postgres:17) as service db on 127.0.0.1:{port}, compose project '
                  f'{self.compose_name(directory)}',
                  f'create {env} (mode 0600): ODOO_DB_USER oasis_shop and a generated ODOO_DB_PASSWORD',
                  f'create {requirements / "runtime.in"}: -r {self.source}/requirements.txt',
                  f'create {requirements / "dev.in"}: -c runtime.txt, -r runtime.in',
                  f'create {(directory / paths["logs"]).resolve()}/', f'create {(directory / paths["data_dir"]).resolve()}/',
                  f'compile {requirements}/runtime.txt, dev.txt and lock.sha256 with Python 3.12 (uv pip compile)',
                  f'create the environment {directory / environment} with Python 3.12 (uv venv) and sync dev.txt '
                  '(uv pip sync)']
        return '\n'.join(lines) + '\n'

    # -- open questions ---------------------------------------------------------------------------

    def test_without_answers_every_path_is_an_open_question_with_the_layout_recommended(self):
        before = self.tree()
        arguments = (*V3, '--community', str(self.source), *SOURCES)
        plan = json.loads(self.setup_cmd(*arguments, '--plan', '--json').stdout)
        recommended = layout('.oasis/')
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']), (True, False, list(PATHS)))
        listed = {question['id']: question for question in plan['questions']}
        for key in PATHS:
            with self.subTest(key=key):
                self.assertEqual(listed[key], {
                    'id': key, 'text': question_text(key, '19.0', self.checkout),
                    'options': [{'value': recommended[key], 'label': 'the recommended layout'}],
                    'recommended': recommended[key], 'flag': flag(key), 'answer': None, 'origin': None})
        # Version 3 reads no Python: the environment's is the series' default, never asked.
        self.assertNotIn('python', listed)
        self.assertEqual((listed['workspace_version']['answer'], listed['environment']['answer']), ('3', 'create'))
        # The text plan shows what the recommended answers would create and lists each open question.
        result = self.setup_cmd(*arguments)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        tail = result.stdout.splitlines()[-len(PATHS) - 1:]
        self.assertEqual(tail, [f'open question {key}: {question_text(key, "19.0", self.checkout)}. Answer with '
                                f'{flag(key)} (recommended: {recommended[key]}).' for key in PATHS]
                         + [test_setup.OPEN_PLAN.rstrip('\n')])
        self.assertIn(f'create {self.checkout / ".oasis/config/19.0/odoo.conf"} (mode 0600)', result.stdout)
        # --apply refuses every open question and changes nothing; the machine file is never written.
        refused = self.setup_cmd(*arguments, '--apply')
        self.assertEqual((refused.returncode, refused.stdout), (2, ''))
        self.assertEqual(refused.stderr.splitlines(), [
            *(f'ERROR: open question {key}: {question_text(key, "19.0", self.checkout)}. Answer with {flag(key)} '
              f'(recommended: {recommended[key]}).' for key in PATHS),
            'ERROR: nothing changed: answer the open questions, then run oasis setup --apply again.'])
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_community_recommends_the_source_near_the_checkout_and_enterprise_has_no_recommendation(self):
        near = self.odoo_source(self.scratch / 'work' / 'odoo')
        arguments = (*V3, '--answer', 'environment=create', *answers(layout('.oasis/')), '--plan', '--json')
        plan = json.loads(self.setup_cmd(*arguments).stdout)
        listed = {question['id']: question for question in plan['questions']}
        self.assertEqual((plan['complete'], plan['open']), (True, ['community', 'enterprise']))
        self.assertEqual((listed['community']['recommended'], listed['community']['options']),
                         (str(near), [{'value': str(near), 'label': 'found near the checkout'}]))
        self.assertEqual((listed['enterprise']['recommended'], listed['enterprise']['options']),
                         (None, [{'value': 'none', 'label': 'no Odoo Enterprise source'}]))
        # Without a source near the checkout community has no answer: the plan stops, every question listed.
        shutil.rmtree(near)
        plan = json.loads(self.setup_cmd(*V3, '--plan', '--json').stdout)
        self.assertEqual((plan['complete'], plan['open']), (False, ['community', 'enterprise', *PATHS]))

    # -- apply ------------------------------------------------------------------------------------

    def test_the_layout_answers_apply_a_version3_workspace_in_the_clone(self):
        paths = layout('.oasis/')
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *answers(paths), '--apply')
        port = self.port_of(result.stdout)
        workspace = self.checkout / 'oasis-workspace.toml'
        environment = '.oasis/venv/19.0'
        plan = self.plan_lines(port, self.checkout, paths, environment)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(plan + f'verified: {self.checkout} loads its configuration from '
                                                        f'{workspace}\n'), result.stdout)
        self.assertEqual(workspace.read_text(), workspace_text(self.source, paths, environment))
        self.assertFalse(self.machine.exists())
        values = self.reader(self.checkout)
        oasis = self.checkout / '.oasis'
        self.assertEqual({key: values[key] for key in ('WORKSPACE_VERSION', 'ODOO_CONFIG', 'ENV_FILE', 'COMPOSE_FILE',
                                                       'REQUIREMENTS_DIR', 'LOGS_DIR', 'DATA_DIR', 'PROJECT_ENVIRONMENT',
                                                       'PYTHON_VERSION', 'ODOO_SOURCE')},
                         {'WORKSPACE_VERSION': '3', 'ODOO_CONFIG': f'{oasis}/config/19.0/odoo.conf',
                          'ENV_FILE': f'{oasis}/config/19.0/.env', 'COMPOSE_FILE': f'{oasis}/config/19.0/compose.yml',
                          'REQUIREMENTS_DIR': f'{oasis}/config/19.0/requirements', 'LOGS_DIR': f'{oasis}/logs/19.0',
                          'DATA_DIR': f'{oasis}/data/19.0', 'PROJECT_ENVIRONMENT': f'{oasis}/venv/19.0',
                          'PYTHON_VERSION': '3.12', 'ODOO_SOURCE': str(self.source)})
        self.assertRegex((oasis / 'config/19.0/.env').read_text(), test_setup.ENV_FILE)
        self.assertIn(f'uv venv --python 3.12 {oasis}/venv/19.0', self.log.read_text())
        self.assertEqual(self.git(self.checkout, 'status', '--porcelain', '--untracked-files=all'), '')

    def test_a_project_folder_gets_the_layout_without_oasis_and_answers_are_written_as_given(self):
        directory = self.scratch / 'work'
        arguments = (*V3, '--workspace', str(directory), '--community', str(self.source), *SOURCES)
        plan = json.loads(self.setup_cmd(*arguments, '--plan', '--json').stdout)
        self.assertEqual({question['id']: question['recommended'] for question in plan['questions']
                          if question['id'] in PATHS}, layout(''))
        paths = {**layout(''), 'config': 'etc/shop.conf', 'logs': str(self.scratch / 'var' / 'logs'),
                 'addons_paths': '., shop_sale/..'}
        result = self.setup_cmd(*arguments, *answers(paths), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        written = {**paths, 'addons_paths': '.,shop_sale/..'}
        self.assertEqual((directory / 'oasis-workspace.toml').read_text(),
                         workspace_text(self.source, written, 'venv/19.0'))
        values = self.reader(self.checkout)
        self.assertEqual((values['ODOO_CONFIG'], values['LOGS_DIR'], values['ADDON_ROOTS']),
                         (str(directory / 'etc/shop.conf'), str(self.scratch / 'var' / 'logs'),
                          f'{self.checkout}\n{self.checkout}'))
        self.assertTrue((directory / 'etc/shop.conf').is_file() and (self.scratch / 'var/logs').is_dir())

    def test_an_existing_env_file_keeps_its_values(self):
        # S3: the user edits the env file; setup keeps every value and prints none.
        env = self.checkout / '.oasis/config/19.0/.env'
        env.parent.mkdir(parents=True)
        env.write_text('ODOO_DB_USER=mine\nODOO_DB_PASSWORD=kept-by-the-user\n')
        env.chmod(0o600)
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *answers(layout('.oasis/')), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn(f'kept {env}\n', result.stdout)
        self.assertNotIn('kept-by-the-user', result.stdout)
        self.assertEqual(env.read_text(), 'ODOO_DB_USER=mine\nODOO_DB_PASSWORD=kept-by-the-user\n')

    def test_the_machine_file_is_neither_read_nor_written(self):
        self.write_machine('broken = [\n')
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *answers(layout('.oasis/')), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(self.machine.read_text(), 'broken = [\n')

    # -- a re-run -------------------------------------------------------------------------------

    def assert_nothing_to_change(self, root):
        """A plain setup of root (plan, --apply, --plan --json, a terminal) keeps everything: no traceback, no
        question, no change; the broken machine file is never read."""
        before = self.tree()
        done = f'nothing to set up: run oasis --project {root} doctor\n'
        for arguments in ((), ('--apply',)):
            with self.subTest(root=root.name, arguments=arguments):
                result = subprocess.run([sys.executable, '-B', str(test_setup.CLI), '--project', str(root), 'setup',
                                         *arguments], capture_output=True, text=True, env=self.env,
                                        stdin=subprocess.DEVNULL, cwd=self.scratch)
                self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
                self.assertTrue(result.stdout.startswith(f'checkout: {root} ('), result.stdout)
                self.assertIn(f'\nworkspace: {self.workspace} (existing)\n', result.stdout)
                self.assertTrue(result.stdout.endswith(done), result.stdout)
        plan = json.loads(subprocess.run([sys.executable, '-B', str(test_setup.CLI), '--project', str(root), 'setup',
                                          '--plan', '--json'], capture_output=True, text=True, env=self.env,
                                         stdin=subprocess.DEVNULL, cwd=self.scratch).stdout)
        self.assertEqual((plan['changes'], plan['questions'], plan['open']), ([], [], []))
        status, stdout, written = on_terminal(['--project', str(root), 'setup'], self.env, self.scratch, [])
        self.assertEqual(status, 0, written)
        self.assertTrue(stdout.endswith(done), stdout)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.machine.read_text(), 'broken = [\n')

    def test_a_plain_rerun_on_a_version3_workspace_in_the_clone_changes_nothing(self):
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *answers(layout('.oasis/')), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.workspace = self.checkout / 'oasis-workspace.toml'
        self.write_machine('broken = [\n')
        self.assert_nothing_to_change(self.checkout)

    def test_a_plain_rerun_from_every_checkout_of_a_version3_project_folder_changes_nothing(self):
        # The checkout that wrote it, a second clone of the same series and a linked worktree of the first.
        directory = self.scratch / 'work'
        result = self.setup_cmd(*V3, '--workspace', str(directory), '--community', str(self.source), *SOURCES,
                                *answers(layout('')), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.workspace = directory / 'oasis-workspace.toml'
        self.write_machine('broken = [\n')
        second = directory / 'shop2'
        self.git(directory, 'clone', '-q', str(self.checkout), str(second))
        self.git(self.checkout, 'worktree', 'add', '-q', '-b', 'feat', str(directory / 'shop-feat'))
        for root in (self.checkout, second, directory / 'shop-feat'):
            self.assert_nothing_to_change(root)
        self.assertEqual(self.reader(second)['ODOO_CONFIG'], str(directory / 'config/19.0/odoo.conf'))

    # -- refusals ---------------------------------------------------------------------------------

    def test_another_python_is_refused_and_the_default_one_is_accepted(self):
        before = self.tree()
        message = ('--python 3.13: workspace_version 3 reads no Python, so setup creates the environment of Odoo 19.0 '
                   'only with its default Python, 3.12: drop --python, or use an existing environment with '
                   '--environment <dir>.')
        for chosen in (('--python', '3.13'), ('--answer', 'python=3.13')):
            with self.subTest(chosen=chosen):
                self.assert_refused(self.setup_cmd(*V3, '--community', str(self.source), '--no-enterprise', *chosen,
                                                   *answers(layout('.oasis/'))), message, before)
        result = self.setup_cmd(*V3, '--community', str(self.source), '--no-enterprise', '--python', '3.12',
                                *answers(layout('.oasis/')))
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.endswith(DRY_RUN), result.stdout)

    def test_invalid_answers_are_refused_and_change_nothing(self):
        before = self.tree()
        base = (*V3, '--community', str(self.source), *SOURCES)
        self.assert_refused(self.setup_cmd(*base, '--answer', 'config='),
                            f'Invalid answer  for config: answer one path (relative to {self.checkout}, or absolute).',
                            before)
        self.assert_refused(self.setup_cmd(*base, '--answer', 'addons_paths=.,'),
                            'Invalid answer ., for addons_paths: answer paths relative to each checkout, separated by '
                            'commas.', before)
        self.assert_refused(self.setup_cmd('--answer', 'workspace_version=2', '--community', str(self.source),
                                           *SOURCES), 'Invalid answer 2 for workspace_version: answer 3.', before)

    def test_without_workspace_version_3_a_path_answer_is_not_asked(self):
        # PRESERVE: the v1 flow asks no path; an answer to one is refused as unused.
        before = self.tree()
        result = self.setup_cmd('--community', str(self.source), *SOURCES, '--answer', 'python=3.12',
                                '--answer', 'config=etc/odoo.conf')
        self.assertEqual((result.returncode, result.stdout), (2, ''))
        self.assertEqual(result.stderr, 'ERROR: --answer: setup does not ask config for this checkout; nothing '
                                        'changed: drop it.\n')
        self.assertEqual(self.tree(), before)

    # -- a terminal -------------------------------------------------------------------------------

    def test_on_a_terminal_enter_takes_each_recommended_path(self):
        before = self.tree()
        recommended = layout('.oasis/')
        steps = [(f'{question_text(key, "19.0", self.checkout)} [Enter: {recommended[key]}]: ', b'\n')
                 for key in PATHS]
        # A wrong answer is asked again.
        steps[4:5] = [(steps[4][0], b'.,\n'),
                      ('Invalid answer ., for addons_paths: answer paths relative to each checkout, separated by '
                       f'commas.\n{steps[4][0]}', b'\n')]
        steps += [(f'Python environment for Odoo 19.0: Enter creates {self.checkout / ".oasis/venv/19.0"}, or type '
                   'the absolute path of an existing environment to use instead: ', b'\n'),
                  ('[Enter: add]: ', b'\n')]
        status, stdout, written = on_terminal(['--project', str(self.checkout), 'setup', *V3, '--community',
                                               str(self.source), '--no-enterprise'], self.env, self.scratch, steps)
        self.assertEqual(status, 0, written)
        self.assertNotIn('Python of the new environment', written)
        port = self.port_of(stdout)
        self.assertEqual(stdout, self.plan_lines(port, self.checkout, recommended, '.oasis/venv/19.0') + DRY_RUN)
        self.assertEqual(self.tree(), before)


@unittest.skipUnless(shutil.which('git'), 'git is required')
class Version3SeriesTests(unittest.TestCase):
    """A 15.0 checkout of a version 3 workspace file that configures 19.0 only."""
    setUp_shop = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    tree = test_setup.SetupTests.tree
    assert_refused = test_setup.SetupTests.assert_refused
    reader = Version3SetupTests.reader

    def setUp(self):
        self.setUp_shop()
        self.directory = self.scratch / 'work'
        self.workspace = self.directory / 'oasis-workspace.toml'
        self.original = ('workspace_version = 3\n\n' + section(self.source, layout(''), 'venv/19.0'))
        self.workspace.write_text(self.original)
        self.workspace.chmod(0o600)
        self.source15 = self.scratch / 'sources' / '15.0'
        (self.source15 / 'odoo').mkdir(parents=True)
        (self.source15 / 'odoo' / 'release.py').write_text("version_info = (15, 0, 0, 'final', 0, '')\n")
        (self.source15 / 'requirements.txt').write_text('psycopg2\n')
        self.checkout15 = self.directory / 'shop15'
        (self.checkout15 / 'shop_sale').mkdir(parents=True)
        (self.checkout15 / 'shop_sale' / '__manifest__.py').write_text(
            "{'name': 'Shop Sale', 'version': '15.0.1.0.0', 'depends': ['sale']}\n")
        self.git(self.checkout15, 'init', '-q')

    def setup15(self, *args):
        return subprocess.run([sys.executable, '-B', str(test_setup.CLI), '--project', str(self.checkout15), 'setup',
                               *args], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL,
                              cwd=self.scratch)

    def test_without_the_answer_a_new_series_of_a_version3_file_is_refused(self):
        before = self.tree()
        self.assert_refused(self.setup15('--community', str(self.source15), *SOURCES),
                            f'{self.checkout15} is an Odoo 15.0 checkout (from the module manifests) and {self.workspace} '
                            'is a workspace_version 3 file with no [series."15.0"] section: pass --answer '
                            'workspace_version=3 to add one, every path asked (docs/setup.md#writing-workspace_version-3).',
                            before)

    def test_the_answer_appends_a_section_with_every_path_asked(self):
        before19 = self.reader(self.checkout)
        arguments = (*V3, '--community', str(self.source15), *SOURCES)
        plan = json.loads(self.setup15(*arguments, '--plan', '--json').stdout)
        self.assertEqual(plan['open'], list(PATHS))
        self.assertEqual({question['id']: question['recommended'] for question in plan['questions']
                          if question['id'] in PATHS}, layout('', '15.0'))
        result = self.setup15(*arguments, *answers(layout('', '15.0')), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn(f'add [series."15.0"] to {self.workspace}:\n', result.stdout)
        self.assertEqual(self.workspace.read_text(), self.original + '\n' + SECTION_COMMENT.format(series='15.0')
                         + section(self.source15, layout('', '15.0'), 'venv/15.0', '15.0', 'shop15'))
        values = self.reader(self.checkout15)
        self.assertEqual((values['ODOO_VERSION'], values['ODOO_CONFIG'], values['PYTHON_VERSION'], values['DEV_PREFIX']),
                         ('15.0', str(self.directory / 'config/15.0/odoo.conf'), '3.9', 'shop15_dev_'))
        self.assertTrue((self.directory / 'config/15.0/compose.yml').is_file())
        # The 19.0 series is unchanged.
        self.assertEqual(self.reader(self.checkout), before19)


if __name__ == '__main__':
    unittest.main()
