"""`oasis setup` writes workspace_version 3 (v0.22.0 S2, S3; T3, T8: the only format it writes).

A new workspace, or a new series of a version 3 file, gets one [series."x.y"] section with every path asked, its
recommended answer the layout (taken without a terminal, v0.25.0 S15): config/<x.y>/{odoo.conf,.env,compose.yml}, logs/<x.y> and
data/<x.y> (under .oasis/ when the workspace is the clone), the addons paths of the checkout, the Odoo source found
near the checkout. The machine file is neither read nor written, the environment is a path recommended at
venv/<x.y> (v0.22.0 S5: never created), no requirements key is written (T8, L18), and an existing env file keeps its
values. --answer workspace_version=3, which asked for it before T8, is still taken and changes nothing.

Every directory is scratch, through the fixtures of tests/test_setup.py (fake uv, scratch XDG_CONFIG_HOME and HOME,
git without configuration); the terminal ones run on a pseudo-terminal (tests/test_setup_prompt.py).
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

import test_setup
from test_setup import MANIFEST
from test_setup_prompt import environment_prompt, on_terminal

V3 = ('--answer', 'workspace_version=3')
SOURCES = ('--no-enterprise',)


def environment(base, series='19.0'):
    """The recommended answer of the environment question of a version 3 section (v0.22.0 S5), as an agent relays it."""
    return ('--environment', f'{base}venv/{series}')
PATHS = ('config', 'env_file', 'compose', 'addons_paths', 'logs', 'data_dir')
HEADER = ('# Written by oasis setup: one section per series, every path written in it (workspace_version 3).\n'
          '# Paths are relative to this file, addons_paths to each checkout (docs/setup.md#writing-workspace_version-3).\n')
SECTION_COMMENT = ('# Added by oasis setup: the Odoo {series} checkouts, every path written in their section '
                   '(docs/setup.md#writing-workspace_version-3).\n')
TEXTS = {'config': 'The odoo.conf of Odoo {series}', 'env_file': 'The env file of Odoo {series} (its database account)',
         'compose': 'The compose file of Odoo {series} (its PostgreSQL service)',
         'logs': 'The logs directory of Odoo {series}',
         'data_dir': "The data directory of Odoo {series} (Odoo's filestore and sessions)"}
DRY_RUN = 'dry run: nothing changed; run with --apply to set up\n'


def layout(base, series='19.0'):
    """The recommended answers of the path questions, base the .oasis/ prefix of a workspace in the clone."""
    return {'config': f'{base}config/{series}/odoo.conf', 'env_file': f'{base}config/{series}/.env',
            'compose': f'{base}config/{series}/compose.yml', 'addons_paths': '.', 'logs': f'{base}logs/{series}', 'data_dir': f'{base}data/{series}'}


def answers(values):
    return [argument for key, value in values.items() for argument in ('--answer', f'{key}={value}')]


def question_text(key, series, directory):
    if key == 'addons_paths':
        return f'The addons paths of Odoo {series}: paths relative to each checkout, separated by commas'
    return TEXTS[key].format(series=series) + f': a path relative to {directory}, or absolute'


def flag(key):
    return '--answer addons_paths=<path>[,<path>...]' if key == 'addons_paths' else f'--answer {key}=<path>'


def wrong_kind(key, path, found):
    """The refusal of an existing path of the wrong kind (v0.25.0 S18)."""
    expected = 'a file' if key in ('config', 'env_file', 'compose') else 'a directory'
    return (f'The {key} {path} is {found} where {expected} is expected: answer {expected}, or a path where nothing '
            f'exists yet. Answer with {flag(key)}.')


def recommended_refused(key, value, reason):
    """The refusal of a recommended answer taken without a terminal (v0.25.0 S15, S18)."""
    return f'The recommended answer {value} of the question {key} cannot be taken without a terminal: {reason}'


def section(source, paths, environment, series='19.0', prefix='shop'):
    addons = ', '.join(f"'{path}'" for path in paths['addons_paths'].split(','))
    return (f'[series."{series}"]\ncommunity = \'{source}\'\nenvironment = \'{environment}\'\n'
            f"config = '{paths['config']}'\nenv_file = '{paths['env_file']}'\ncompose = '{paths['compose']}'\n"
            f"addons_paths = [{addons}]\ndb_service = 'db'\n"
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
        conf, compose, env = (directory / paths[key] for key in ('config', 'compose', 'env_file'))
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
                  test_setup.generated_account(env),
                  f'create {(directory / paths["logs"]).resolve()}/', f'create {(directory / paths["data_dir"]).resolve()}/',
                  test_setup.missing_environment(directory / environment, self.checkout)]
        return '\n'.join(lines) + '\n'

    # -- open questions ---------------------------------------------------------------------------

    def test_without_answers_every_path_takes_the_layout_recommended(self):
        # v0.25.0 S15: without a terminal each path takes its recommended answer, as workspace and development do.
        before = self.tree()
        arguments = (*V3, '--community', str(self.source), *SOURCES, *environment('.oasis/'))
        plan = json.loads(self.setup_cmd(*arguments, '--plan', '--json').stdout)
        recommended = layout('.oasis/')
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']), (True, True, []))
        listed = {question['id']: question for question in plan['questions']}
        for key in PATHS:
            with self.subTest(key=key):
                self.assertEqual(listed[key], {
                    'id': key, 'text': question_text(key, '19.0', self.checkout),
                    'options': [{'value': recommended[key], 'label': 'the recommended layout'}],
                    'recommended': recommended[key], 'flag': flag(key), 'answer': recommended[key],
                    'origin': 'recommended (no terminal)'})
        # No Python is ever asked (v0.22.0 S5); the environment is a path.
        self.assertNotIn('python', listed)
        self.assertEqual((listed['workspace_version']['answer'], listed['environment']['answer']),
                         ('3', '.oasis/venv/19.0'))
        # The text plan shows what the recommended answers create, with no open question.
        result = self.setup_cmd(*arguments)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, self.plan_lines(self.port_of(result.stdout), self.checkout, recommended,
                                                        '.oasis/venv/19.0') + DRY_RUN)
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_community_recommends_the_source_near_the_checkout_and_enterprise_has_no_recommendation(self):
        near = self.odoo_source(self.scratch / 'work' / 'odoo')
        arguments = (*V3, '--answer', 'environment=.oasis/venv/19.0', *answers(layout('.oasis/')), '--plan', '--json')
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
        self.assertEqual((plan['complete'], plan['open']), (False, ['community', 'enterprise']))

    # -- the seven recommended paths without a terminal (v0.25.0 S15) ----------------------------------

    def test_without_a_terminal_a_new_clone_takes_the_seven_recommended_paths(self):
        near = self.odoo_source(self.scratch / 'work' / 'odoo')
        before = self.tree()
        recommended = {**layout('.oasis/'), 'environment': '.oasis/venv/19.0'}
        result = self.setup_cmd('--plan', '--json')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        plan = json.loads(result.stdout)
        # Only the sources stay open (the series comes from the module manifests).
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']),
                         (True, False, ['community', 'enterprise']))
        listed = {question['id']: question for question in plan['questions']}
        for key, value in recommended.items():
            with self.subTest(key=key):
                self.assertEqual({item: listed[key][item] for item in ('recommended', 'answer', 'origin')},
                                 {'recommended': value, 'answer': value, 'origin': 'recommended (no terminal)'})
        self.assertEqual(plan['inferred']['environment'], {'value': str(self.checkout / '.oasis/venv/19.0'),
                                                           'origin': 'recommended (no terminal)'})
        # The text plan shows each path in the file it would write; only the sources are open questions.
        text = self.setup_cmd()
        self.assertEqual((text.returncode, text.stderr), (0, ''))
        self.assertEqual([line for line in text.stdout.splitlines() if line.startswith('open question')], [
            f'open question community: Odoo Community source for 19.0 (absolute path). Answer with --community <dir> '
            f'(recommended: {near}).',
            'open question enterprise: Odoo Enterprise source for 19.0 (absolute path, or none). Answer with '
            '--enterprise <dir> | --no-enterprise (no recommended answer).'])
        for key in ('environment', *PATHS):
            with self.subTest(text=key):
                value = "['.']" if key == 'addons_paths' else f"'{recommended[key]}'"
                self.assertIn(f'\n  {key} = {value}\n', text.stdout)
        self.assertIn(test_setup.missing_environment(self.checkout / '.oasis/venv/19.0', self.checkout), text.stdout)
        self.assertEqual(self.tree(), before)
        # Once the sources are answered, --apply writes the seven recommended paths; the environment is not created.
        applied = self.setup_cmd('--answer', f'community={near}', '--answer', 'enterprise=none', '--apply')
        self.assertEqual((applied.returncode, applied.stderr), (0, ''), applied.stdout)
        self.assertEqual((self.checkout / 'oasis-workspace.toml').read_text(),
                         workspace_text(near, layout('.oasis/'), '.oasis/venv/19.0'))
        self.assertIn(f'  1. {test_setup.environment_step(self.checkout / ".oasis/venv/19.0")}\n', applied.stdout)
        after = self.tree()
        oasis = 'work/shop/.oasis'
        self.assertEqual(sorted(set(after) - set(before)), sorted([
            'work/shop/oasis-workspace.toml', oasis, f'{oasis}/config', f'{oasis}/config/19.0',
            f'{oasis}/config/19.0/odoo.conf', f'{oasis}/config/19.0/.env', f'{oasis}/config/19.0/compose.yml',
            f'{oasis}/logs', f'{oasis}/logs/19.0', f'{oasis}/data', f'{oasis}/data/19.0']))
        self.assertEqual([path for path in before if after.get(path) != before[path]], ['work/shop/.git/info/exclude'])
        self.assertFalse(self.machine.exists())
        self.assertFalse(self.log.exists())

    def test_an_explicit_answer_wins_over_a_recommended_path(self):
        near = self.odoo_source(self.scratch / 'work' / 'odoo')
        result = self.setup_cmd('--plan', '--json', '--answer', 'logs=var/logs', '--environment', 'envs/odoo19')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        plan = json.loads(result.stdout)
        self.assertEqual(plan['open'], ['community', 'enterprise'])
        listed = {question['id']: question for question in plan['questions']}
        self.assertEqual([(listed[key]['answer'], listed[key]['origin']) for key in ('logs', 'environment', 'config')],
                         [('var/logs', 'from --answer'), ('envs/odoo19', 'from --environment'),
                          ('.oasis/config/19.0/odoo.conf', 'recommended (no terminal)')])
        applied = self.setup_cmd('--answer', f'community={near}', '--answer', 'enterprise=none', '--answer',
                                 'logs=var/logs', '--environment', 'envs/odoo19', '--apply')
        self.assertEqual((applied.returncode, applied.stderr), (0, ''), applied.stdout)
        self.assertEqual((self.checkout / 'oasis-workspace.toml').read_text(),
                         workspace_text(near, {**layout('.oasis/'), 'logs': 'var/logs'}, 'envs/odoo19'))
        self.assertTrue((self.checkout / 'var/logs').is_dir())
        self.assertFalse((self.checkout / '.oasis/logs').exists())

    def test_without_a_terminal_workspace_and_development_still_take_their_recommended_answers(self):
        project = self.scratch / 'work' / 'shop-project'
        self.checkout = project / 'code' / 'shop'
        self.module('shop_sale', MANIFEST)
        self.git(self.checkout, 'init', '-q')
        self.odoo_source(project / 'odoo')
        plan = json.loads(self.setup_cmd('--plan', '--json').stdout)
        listed = {question['id']: question for question in plan['questions']}
        self.assertEqual([(listed[key]['answer'], listed[key]['origin']) for key in ('workspace', 'development')],
                         [(str(project), 'recommended (no terminal)'), ('add', 'recommended (no terminal)')])
        self.assertEqual(plan['inferred']['workspace'], {'value': str(project), 'origin': 'new'})

    # -- apply ------------------------------------------------------------------------------------

    def test_the_layout_answers_apply_a_version3_workspace_in_the_clone(self):
        paths = layout('.oasis/')
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *environment('.oasis/'),
                                *answers(paths), '--apply')
        port = self.port_of(result.stdout)
        workspace = self.checkout / 'oasis-workspace.toml'
        venv = '.oasis/venv/19.0'
        plan = self.plan_lines(port, self.checkout, paths, venv)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(plan + f'verified: {self.checkout} loads its configuration from '
                                                        f'{workspace}\n'), result.stdout)
        self.assertEqual(workspace.read_text(), workspace_text(self.source, paths, venv))
        self.assertFalse(self.machine.exists())
        values = self.reader(self.checkout)
        oasis = self.checkout / '.oasis'
        self.assertEqual({key: values[key] for key in ('WORKSPACE_VERSION', 'ODOO_CONFIG', 'ENV_FILE', 'COMPOSE_FILE',
                                                       'REQUIREMENTS_DIR', 'LOGS_DIR', 'DATA_DIR', 'PROJECT_ENVIRONMENT',
                                                       'PYTHON_VERSION', 'ODOO_SOURCE')},
                         {'WORKSPACE_VERSION': '3', 'ODOO_CONFIG': f'{oasis}/config/19.0/odoo.conf',
                          'ENV_FILE': f'{oasis}/config/19.0/.env', 'COMPOSE_FILE': f'{oasis}/config/19.0/compose.yml',
                          'REQUIREMENTS_DIR': '', 'LOGS_DIR': f'{oasis}/logs/19.0',
                          'DATA_DIR': f'{oasis}/data/19.0', 'PROJECT_ENVIRONMENT': f'{oasis}/venv/19.0',
                          'PYTHON_VERSION': '3.12', 'ODOO_SOURCE': str(self.source)})
        self.assertRegex((oasis / 'config/19.0/.env').read_text(), test_setup.ENV_FILE)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.git(self.checkout, 'status', '--porcelain', '--untracked-files=all'), '')

    def test_a_project_folder_gets_the_layout_without_oasis_and_answers_are_written_as_given(self):
        directory = self.scratch / 'work'
        arguments = (*V3, '--workspace', str(directory), '--community', str(self.source), *SOURCES, *environment(''))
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
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *environment('.oasis/'),
                                *answers(layout('.oasis/')), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn(f'kept {env}\n{test_setup.kept_account(env)}\n', result.stdout)
        self.assertNotIn('kept-by-the-user', result.stdout)
        self.assertEqual(env.read_text(), 'ODOO_DB_USER=mine\nODOO_DB_PASSWORD=kept-by-the-user\n')

    def test_the_machine_file_is_neither_read_nor_written(self):
        self.write_machine('broken = [\n')
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *environment('.oasis/'),
                                *answers(layout('.oasis/')), '--apply')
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
        result = self.setup_cmd(*V3, '--community', str(self.source), *SOURCES, *environment('.oasis/'),
                                *answers(layout('.oasis/')), '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.workspace = self.checkout / 'oasis-workspace.toml'
        self.write_machine('broken = [\n')
        self.assert_nothing_to_change(self.checkout)

    def test_a_plain_rerun_from_every_checkout_of_a_version3_project_folder_changes_nothing(self):
        # The checkout that wrote it, a second clone of the same series and a linked worktree of the first.
        directory = self.scratch / 'work'
        result = self.setup_cmd(*V3, '--workspace', str(directory), '--community', str(self.source), *SOURCES,
                                *environment(''), *answers(layout('')), '--apply')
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
        # requirements is no longer asked (v0.22.0 T8, L18): its answer is an unknown question.
        self.assert_refused(self.setup_cmd(*base, '--answer', 'requirements=config/19.0/requirements'),
                            '--answer: unknown question requirements (setup asks series, community, enterprise, '
                            'environment, workspace, series_exceptions, development, workspace_version, config, '
                            'env_file, compose, addons_paths, logs, data_dir and db_port).', before)

    # -- an existing path of the wrong kind (v0.25.0 S18) -----------------------------------------

    def assert_kind_refused(self, recommended, explicit):
        """recommended: the refusal of the recommended answers without a terminal; explicit: (the answer arguments, the
        refusal). Each is refused by --plan, --plan --json and --apply (exit 2), nothing printed or changed."""
        before = self.tree()
        sources = ('--community', str(self.source), *SOURCES)
        for extra, message in ((), recommended), explicit:
            for mode in (('--plan',), ('--plan', '--json'), ('--apply',)):
                with self.subTest(answers=extra, mode=mode):
                    self.assert_refused(self.setup_cmd(*sources, *extra, *mode), message, before)

    def test_a_directory_where_config_goes_is_refused(self):
        conf = self.checkout / '.oasis/config/19.0/odoo.conf'
        conf.mkdir(parents=True)
        (self.checkout / 'etc/shop.conf').mkdir(parents=True)
        self.assert_kind_refused(
            recommended_refused('config', '.oasis/config/19.0/odoo.conf', wrong_kind('config', conf, 'a directory')),
            (('--answer', 'config=etc/shop.conf'),
             wrong_kind('config', self.checkout / 'etc/shop.conf', 'a directory')))

    def test_a_file_where_logs_goes_is_refused(self):
        logs = self.checkout / '.oasis/logs/19.0'
        logs.parent.mkdir(parents=True)
        logs.write_text('')
        (self.scratch / 'var').mkdir()
        (self.scratch / 'var/logs').write_text('')
        self.assert_kind_refused(
            recommended_refused('logs', '.oasis/logs/19.0', wrong_kind('logs', logs, 'a file')),
            (('--answer', f'logs={self.scratch / "var/logs"}'),
             wrong_kind('logs', self.scratch / 'var/logs', 'a file')))

    def test_a_file_where_an_addons_path_goes_is_refused(self):
        # The recommended addons paths are the checkout's addon roots, directories by construction: only an answer
        # can name a file. Each entry resolves from the checkout; one that does not exist is written as today.
        (self.checkout / 'notes.txt').write_text('')
        refusal = wrong_kind('addons_paths', self.checkout / 'notes.txt', 'a file')
        before = self.tree()
        sources = ('--community', str(self.source), *SOURCES)
        for extra in (('--answer', 'addons_paths=.,notes.txt'), ('--answer', 'addons_paths=.,missing,notes.txt')):
            for mode in (('--plan',), ('--plan', '--json'), ('--apply',)):
                with self.subTest(answers=extra, mode=mode):
                    self.assert_refused(self.setup_cmd(*sources, *extra, *mode), refusal, before)
        # --answers answers as --answer does.
        answers_file = self.scratch / 'answers.json'
        answers_file.write_text(json.dumps({'addons_paths': 'notes.txt'}))
        before = self.tree()
        self.assert_refused(self.setup_cmd(*sources, '--answers', str(answers_file), '--apply'), refusal, before)

    def test_a_dangling_link_where_a_file_or_a_directory_goes_is_refused(self):
        compose = self.checkout / '.oasis/config/19.0/compose.yml'
        compose.parent.mkdir(parents=True)
        compose.symlink_to('missing.yml')
        (self.checkout / 'var').mkdir()
        (self.checkout / 'var/data').symlink_to(self.scratch / 'nowhere')
        self.assert_kind_refused(
            recommended_refused('compose', '.oasis/config/19.0/compose.yml',
                                wrong_kind('compose', compose, 'a dangling symbolic link')),
            # compose answered where nothing exists, so the refusal is data_dir's.
            (('--answer', 'compose=etc/compose.yml', '--answer', 'data_dir=var/data'),
             wrong_kind('data_dir', self.checkout / 'var/data', 'a dangling symbolic link')))

    def test_an_existing_path_of_the_right_kind_is_kept(self):
        # A link is judged by what it points to: a link to a file where odoo.conf goes, a directory where the logs go
        # and an addons path that is a link to a directory are kept as before (a kept env file:
        # test_an_existing_env_file_keeps_its_values).
        conf = self.scratch / 'mine.conf'
        conf.write_text('[options]\n')
        (self.checkout / 'etc').mkdir()
        (self.checkout / 'etc/shop.conf').symlink_to(conf)
        logs = self.checkout / '.oasis/logs/19.0'
        logs.mkdir(parents=True)
        (self.scratch / 'extra').mkdir()
        (self.checkout / 'extra').symlink_to(self.scratch / 'extra')
        result = self.setup_cmd('--community', str(self.source), *SOURCES, '--answer', 'config=etc/shop.conf',
                                '--answer', 'addons_paths=.,extra', '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(f'\nkept {conf}\n', result.stdout)
        self.assertIn(f'\nkept {logs}/\n', result.stdout)
        self.assertIn("\n  addons_paths = ['.', 'extra']\n", result.stdout)
        self.assertEqual(conf.read_text(), '[options]\n')

    def test_on_a_terminal_a_path_of_the_wrong_kind_is_asked_again(self):
        (self.checkout / 'etc/shop.conf').mkdir(parents=True)
        before = self.tree()
        recommended = layout('.oasis/')
        steps = [(f'{question_text(key, "19.0", self.checkout)} [Enter: {recommended[key]}]: ', b'\n')
                 for key in PATHS]
        steps[0:1] = [(steps[0][0], b'etc/shop.conf\n'),
                      (wrong_kind('config', self.checkout / 'etc/shop.conf', 'a directory') + f'\n{steps[0][0]}',
                       b'\n')]
        steps += [(environment_prompt('19.0', self.checkout, '.oasis/venv/19.0'), b'\n'), ('[Enter: add]: ', b'\n')]
        status, stdout, written = on_terminal(['--project', str(self.checkout), 'setup', '--community',
                                               str(self.source), '--no-enterprise'], self.env, self.scratch, steps)
        self.assertEqual(status, 0, written)
        port = self.port_of(stdout)
        self.assertEqual(stdout, self.plan_lines(port, self.checkout, recommended, '.oasis/venv/19.0') + DRY_RUN)
        self.assertEqual(self.tree(), before)

    # -- the default (v0.22.0 T8) ---------------------------------------------------------------

    def test_a_new_workspace_is_version3_without_the_answer(self):
        paths = layout('.oasis/')
        arguments = ('--community', str(self.source), *SOURCES, *environment('.oasis/'), *answers(paths))
        plan = json.loads(self.setup_cmd(*arguments, '--plan', '--json').stdout)
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']), (True, True, []))
        self.assertNotIn('workspace_version', [question['id'] for question in plan['questions']])
        # The answer that asked for version 3 before T8 is taken and changes nothing.
        ports = lambda text: re.sub(r'\b\d{4}\b', 'P', text)  # noqa: E731
        plain, answered = self.setup_cmd(*arguments), self.setup_cmd(*V3, *arguments)
        self.assertEqual((plain.returncode, plain.stderr, answered.returncode, answered.stderr), (0, '', 0, ''))
        self.assertEqual(ports(plain.stdout), ports(answered.stdout))
        result = self.setup_cmd(*arguments, '--apply')
        port = self.port_of(result.stdout)
        workspace = self.checkout / 'oasis-workspace.toml'
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(self.plan_lines(port, self.checkout, paths, '.oasis/venv/19.0')),
                        result.stdout)
        self.assertEqual(workspace.read_text(), workspace_text(self.source, paths, '.oasis/venv/19.0'))
        self.assertNotIn('requirements', workspace.read_text())
        self.assertFalse(self.machine.exists())
        self.assertEqual(self.reader(self.checkout)['WORKSPACE_VERSION'], '3')

    # -- a terminal -------------------------------------------------------------------------------

    def test_on_a_terminal_enter_takes_each_recommended_path(self):
        before = self.tree()
        recommended = layout('.oasis/')
        steps = [(f'{question_text(key, "19.0", self.checkout)} [Enter: {recommended[key]}]: ', b'\n')
                 for key in PATHS]
        # A wrong answer is asked again.
        at = PATHS.index('addons_paths')
        steps[at:at + 1] = [(steps[at][0], b'.,\n'),
                            ('Invalid answer ., for addons_paths: answer paths relative to each checkout, separated by '
                             f'commas.\n{steps[at][0]}', b'\n')]
        steps += [(environment_prompt('19.0', self.checkout, '.oasis/venv/19.0'), b'\n'), ('[Enter: add]: ', b'\n')]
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

    def test_without_the_answer_a_new_series_of_a_version3_file_gets_its_section(self):
        # v0.22.0 T8: the answer is no longer needed; with it the plan is the same.
        arguments = ('--community', str(self.source15), *SOURCES, *environment('', '15.0'), *answers(layout('', '15.0')))
        plain, answered = self.setup15(*arguments), self.setup15(*V3, *arguments)
        self.assertEqual((plain.returncode, plain.stderr), (0, ''), plain.stdout)
        ports = lambda text: re.sub(r'\b\d{4}\b', 'P', text)  # noqa: E731
        self.assertEqual(ports(plain.stdout), ports(answered.stdout))
        result = self.setup15(*arguments, '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(self.workspace.read_text(), self.original + '\n' + SECTION_COMMENT.format(series='15.0')
                         + section(self.source15, layout('', '15.0'), 'venv/15.0', '15.0', 'shop15'))

    def test_the_answer_appends_a_section_with_every_path_asked(self):
        before19 = self.reader(self.checkout)
        arguments = (*V3, '--community', str(self.source15), *SOURCES, *environment('', '15.0'))
        plan = json.loads(self.setup15(*arguments, '--plan', '--json').stdout)
        self.assertEqual(plan['open'], [])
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


def series_section(series, prefix):
    """A complete [series."<series>"] section of a version 3 file whose paths need not exist."""
    paths = layout('', series)
    return section(f'/srv/odoo/{series}/odoo', paths, f'environments/{series}', series, prefix)


ONE_SERIES = 'workspace_version = 3\n\n' + series_section('19.0', 'acme')
TWO_SERIES = ONE_SERIES + '\n' + series_section('15.0', 'acme15')


class Version3WorkspaceDirectoryTests(unittest.TestCase):
    """setup in the workspace directory of a version 3 file, and --answer workspace_version on one (moved from the
    conversion's tests, v0.37.0 S2). Every directory is scratch, outside git (a ceiling)."""

    def setUp(self):
        previous = os.umask(0o022)
        self.addCleanup(os.umask, previous)
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-v3-folder-')).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        (self.scratch / 'home').mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))}
        self.env.update({'GIT_CEILING_DIRECTORIES': str(self.scratch), 'PYTHONDONTWRITEBYTECODE': '1',
                         'HOME': str(self.scratch / 'home'), 'XDG_CONFIG_HOME': str(self.scratch / 'xdg'),
                         'XDG_DATA_HOME': str(self.scratch / 'share')})
        self.project = self.scratch / 'acme'
        self.project.mkdir()
        self.workspace = self.project / 'oasis-workspace.toml'

    def write(self, text):
        self.workspace.write_text(text)
        self.workspace.chmod(0o600)

    def checkout(self, name, module, version):
        root = self.project / 'codigo' / name
        (root / module).mkdir(parents=True)
        (root / module / '__manifest__.py').write_text(MANIFEST.replace('19.0.1.0.0', version))
        return root

    def assert_folder_refused(self, checkout, found, arguments=((), ('--plan',), ('--apply',), ('--plan', '--json'))):
        """setup in the workspace directory (from it and with --project to it) refuses it, naming checkout and what
        it found below it; the file is unchanged."""
        original = self.workspace.read_bytes()
        refusal = (f'ERROR: {self.project} is the workspace directory of {self.workspace}, not a checkout of it: run '
                   f'setup from a checkout of that workspace: cd {checkout} && oasis setup --plan; {found}.\n')
        for args in arguments:
            for command in (['setup', *args], ['--project', str(self.project), 'setup', *args]):
                with self.subTest(command=command):
                    result = subprocess.run([sys.executable, '-B', str(test_setup.CLI), *command], capture_output=True,
                                            text=True, env=self.env, stdin=subprocess.DEVNULL, cwd=self.project)
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', refusal))
                    self.assertEqual(self.workspace.read_bytes(), original)

    def test_the_workspace_directory_of_two_series_is_not_a_checkout_and_setup_names_the_checkouts_below_it(self):
        # v0.22.1 S1, the field case: setup run in the workspace folder itself (no module, no oasis-checkout.toml) of a
        # file of two series says to run it from a checkout, naming those it finds below the folder.
        self.write(TWO_SERIES)
        (self.project / 'logs' / '19.0').mkdir(parents=True)
        self.assert_folder_refused('/path/to/a/checkout', 'no checkout found below it')
        cafe = self.checkout('cafe', 'cafe_sale', '15.0.1.0.0')
        main = self.checkout('main', 'acme_sale', '19.0.1.0.0')
        self.assert_folder_refused(cafe, f'checkouts found below it: {cafe}, {main}')
        # A git checkout (its .git entry) is one too; three are named.
        for name in ('one', 'two'):
            (self.project / 'repos' / name / '.git').mkdir(parents=True)
        self.assert_folder_refused(cafe, f'checkouts found below it: {cafe}, {main}, {self.project / "repos/one"} and '
                                         'more')

    def test_the_workspace_directory_of_one_series_is_not_a_checkout_when_a_checkout_is_below_it(self):
        # v0.22.1 L3: the folder (no module, no oasis-checkout.toml, outside git) with a checkout below it is refused.
        self.write(ONE_SERIES)
        main = self.checkout('main', 'acme_sale', '19.0.1.0.0')
        self.assert_folder_refused(main, f'checkouts found below it: {main}', ((), ('--plan',), ('--apply',)))

    def test_the_answer_workspace_version_on_a_version3_file_with_no_section_to_add_is_refused(self):
        self.write(ONE_SERIES)
        main = self.checkout('main', 'acme_sale', '19.0.1.0.0')
        original = self.workspace.read_bytes()
        for args in (V3, (*V3, '--apply'), (*V3, '--plan', '--json')):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, '-B', str(test_setup.CLI), '--project', str(main), 'setup',
                                         *args], capture_output=True, text=True, env=self.env,
                                        stdin=subprocess.DEVNULL, cwd=self.scratch)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', f'ERROR: {self.workspace} is already workspace_version 3: setup converts only '
                                         'versions 1 and 2.\n'))
                self.assertEqual(self.workspace.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
