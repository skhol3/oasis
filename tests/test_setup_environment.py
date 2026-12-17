"""`oasis setup` only asks which environment a series uses (v0.22.0 S5, T5).

The question environment (flag --environment <path>, or --answer environment=<path>) takes a path relative to the
workspace directory or absolute, recommended at its place in the layout. An existing path must be a Python
environment (a directory with pyvenv.cfg, never run); a path where nothing exists yet is written as given and the
plan says to create the environment with the user's own tool (uv or pip), then run doctor. setup never creates an
environment nor chooses a Python: no --python, no python question, no environment=create, no python_ldap or
requirement:<name> question, no locks compiled, no code_python WARN. Named environments of a version 1 or 2 file
need only a path. The path questions of the section (v0.22.0 T8: version 3 is the only format setup writes) are
answered with the recommended layout (test_setup.PATHS).

Every directory is scratch, through the fixtures of tests/test_setup.py (fake uv that records any call, scratch
XDG_CONFIG_HOME and HOME, git without configuration); the terminal one runs on a pseudo-terminal
(tests/test_setup_prompt.py).
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
import shlex
import shutil
import subprocess
import sys
import unittest

import test_setup
from test_setup import DRY_RUN, WORKSPACE
from test_setup_prompt import development_prompt, on_terminal

FLAGS = ('--no-enterprise',)


def environment_text(series, directory):
    return (f'The Python environment of Odoo {series}: an existing one (a directory with pyvenv.cfg) or where you '
            f'will create it; a path relative to {directory}, or absolute')


missing_line = test_setup.missing_environment
# A version 3 file with a 15.0 section only: the 19.0 checkout gets a new section.
VERSION3 = '''workspace_version = 3

[series."15.0"]
community = '{source}'
environment = 'envs/15.0'
config = 'config/15.0/odoo.conf'
env_file = 'config/15.0/.env'
compose = 'config/15.0/compose.yml'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'shop15_dev_'
test_prefix = 'shop15_test_'
logs = 'logs/15.0'
data_dir = 'data/15.0'
'''
# The version 1 file of earlier setups, which only setup's conversion reads (v0.22.0 T8).
VERSION1 = '''workspace_version = 1
odoo_version = '19.0'

[tooling]
community = '{source}'
config = '.oasis/config/odoo.conf'
env_file = '.oasis/config/.env'
compose = '.oasis/config/compose.yml'
requirements = '.oasis/config/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'shop_dev_'
test_prefix = 'shop_test_'

[environments.default]
path = 'envs/shop'
'''


@unittest.skipUnless(shutil.which('git'), 'git is required')
class EnvironmentQuestionTests(unittest.TestCase):
    setUp = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    setup_cmd = test_setup.SetupTests.setup_cmd
    tree = test_setup.SetupTests.tree
    compose_name = test_setup.SetupTests.compose_name
    port_of = test_setup.SetupTests.port_of
    assert_refused = test_setup.SetupTests.assert_refused
    existing_environment = test_setup.SetupTests.existing_environment

    def flags(self):
        return ('--community', str(self.source), *FLAGS, *test_setup.PATHS)

    def reader(self):
        result = subprocess.run([sys.executable, '-B', str(test_setup.READER), str(self.checkout)],
                                capture_output=True, text=True, env=self.env)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        return dict(token.split('=', 1) for token in shlex.split(result.stdout))

    def test_without_an_answer_the_environment_takes_the_layout_recommended_and_is_not_created(self):
        # v0.25.0 S15: without a terminal the recommended path is taken, as workspace and development take theirs.
        before = self.tree()
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.flags()).stdout)
        text = environment_text('19.0', self.checkout)
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']), (True, True, []))
        asked = {question['id']: question for question in plan['questions']}
        self.assertNotIn('python', asked)
        self.assertEqual(asked['environment'], {
            'id': 'environment', 'text': text,
            'options': [{'value': '.oasis/venv/19.0', 'label': 'the recommended layout'}],
            'recommended': '.oasis/venv/19.0', 'flag': '--environment <path>', 'answer': '.oasis/venv/19.0',
            'origin': 'recommended (no terminal)'})
        self.assertNotIn('python', plan['inferred'])
        self.assertEqual(plan['inferred']['environment'], {'value': str(self.checkout / '.oasis/venv/19.0'),
                                                           'origin': 'recommended (no terminal)'})
        self.assertEqual([change['kind'] for change in plan['changes'] if change['kind'] in ('compile', 'environment')],
                         [])
        result = self.setup_cmd(*self.flags())
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.endswith(missing_line(self.checkout / '.oasis/venv/19.0', self.checkout) + '\n'
                                               + DRY_RUN), result.stdout)
        self.assertNotIn('open question', result.stdout)
        self.assertEqual(self.tree(), before)
        # --apply writes the recommended path and never creates the environment: the first next step says who does.
        applied = self.setup_cmd('--apply', *self.flags())
        self.assertEqual((applied.returncode, applied.stderr), (0, ''), applied.stdout)
        self.assertIn(missing_line(self.checkout / '.oasis/venv/19.0', self.checkout) + '\n', applied.stdout)
        self.assertIn(f'next steps:\n  1. {test_setup.environment_step(self.checkout / ".oasis/venv/19.0")}\n',
                      applied.stdout)
        self.assertEqual((self.checkout / 'oasis-workspace.toml').read_text(),
                         WORKSPACE.format(base='.oasis/', source=self.source))
        self.assertFalse((self.checkout / '.oasis/venv').exists())
        self.assertFalse(self.log.exists())

    def test_a_recommended_environment_that_is_refused_names_the_question_its_value_and_its_flag(self):
        # v0.25.0 S15: without a terminal the recommended path is taken through the same check as an answer; when
        # something that is not an environment is already there, --plan, --plan --json and --apply refuse (exit 2),
        # naming the question, the refused value and the flag, and change nothing.
        recommended = self.checkout / '.oasis/venv/19.0'
        reason = (f'The environment {recommended} is not a Python environment (no pyvenv.cfg): answer an existing '
                  'environment, or a path where none exists yet.')
        message = (f'The recommended answer .oasis/venv/19.0 of the question environment cannot be taken without a '
                   f'terminal: {reason} Answer with --environment <path>.')
        recommended.mkdir(parents=True)
        for kind in ('a directory', 'a file'):
            if kind == 'a file':
                recommended.rmdir()
                recommended.write_text('')
            before = self.tree()
            for args in (('--plan',), ('--plan', '--json'), ('--apply',)):
                with self.subTest(kind=kind, args=args):
                    self.assert_refused(self.setup_cmd(*args, *self.flags()), message, before)
        # The flag the refusal names answers it.
        result = self.setup_cmd('--plan', *self.flags(), '--environment', 'envs/shop')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn("\n  environment = 'envs/shop'\n", result.stdout)

    def test_a_path_where_no_environment_exists_is_written_and_setup_says_to_create_it(self):
        workspace = self.checkout / 'oasis-workspace.toml'
        environment = self.checkout / 'envs/shop'
        result = self.setup_cmd('--apply', *self.flags(), '--answer', 'environment=envs/shop')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(missing_line(environment, self.checkout) + '\n', result.stdout)
        self.assertNotIn('uv pip compile', result.stdout)
        self.assertNotIn('uv venv', result.stdout)
        self.assertEqual(workspace.read_text(), WORKSPACE.format(base='.oasis/', source=self.source).replace(
            "environment = '.oasis/venv/19.0'", "environment = 'envs/shop'"))
        self.assertTrue(result.stdout.endswith(
            'next steps:\n'
            f'  1. {test_setup.environment_step(environment)}\n'
            f'  2. oasis --project {self.checkout} start-postgres\n'
            f'  3. oasis --project {self.checkout} doctor\n'
            f'  4. oasis --project {self.checkout} create-database --plan\n'), result.stdout)
        # Nothing ran uv, nothing created the environment, no lock was compiled.
        self.assertFalse(self.log.exists())
        self.assertFalse(environment.exists())
        self.assertFalse((self.checkout / '.oasis/config/19.0/requirements/lock.sha256').exists())
        self.assertEqual(self.reader()['PROJECT_ENVIRONMENT'], str(environment))

    def test_an_existing_environment_of_any_python_is_used_as_it_is_and_never_run(self):
        environment = self.existing_environment('shop-313', '3.13.1')
        workspace = self.checkout / 'oasis-workspace.toml'
        result = self.setup_cmd('--apply', *self.flags(), '--environment', str(environment))
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(f'kept the environment {environment}\n', result.stdout)
        # A path and nothing else: no named environment, no python key.
        self.assertEqual(workspace.read_text(), WORKSPACE.format(base='.oasis/', source=self.source).replace(
            "environment = '.oasis/venv/19.0'", f"environment = '{environment}'"))
        self.assertTrue(result.stdout.endswith(
            'next steps:\n'
            f'  1. oasis --project {self.checkout} start-postgres\n'
            f'  2. oasis --project {self.checkout} doctor\n'
            f'  3. oasis --project {self.checkout} create-database --plan\n'), result.stdout)
        self.assertFalse((self.scratch / 'python-ran').exists())
        self.assertFalse(self.log.exists())
        plan = json.loads(self.setup_cmd('--plan', '--json').stdout)
        self.assertEqual(plan['inferred']['environment'], {'value': str(environment), 'origin': 'existing'})

    def test_an_existing_path_that_is_not_an_environment_is_refused(self):
        (self.scratch / 'notenv').mkdir()
        before = self.tree()
        for args in (('--environment', str(self.scratch / 'notenv')), ('--answer', f'environment={self.scratch}/notenv')):
            with self.subTest(args=args):
                self.assert_refused(self.setup_cmd(*self.flags(), *args),
                                    f'The environment {self.scratch / "notenv"} is not a Python environment (no '
                                    'pyvenv.cfg): answer an existing environment, or a path where none exists yet.',
                                    before)

    def test_the_removed_flag_and_answers_are_refused(self):
        before = self.tree()
        usage = self.setup_cmd('--python', '3.12')
        self.assertEqual((usage.returncode, usage.stdout), (2, ''))
        self.assertTrue(usage.stderr.startswith('Usage: '), usage.stderr)
        self.assertNotIn('--python', usage.stderr)
        known = ('series, community, enterprise, environment, workspace, series_exceptions, development, '
                 'workspace_version, config, env_file, compose, addons_paths, logs, data_dir and db_port')
        for answer in ('python=3.12', 'python_ldap=yes', 'requirement:cv2=add'):
            with self.subTest(answer=answer):
                self.assert_refused(self.setup_cmd(*self.flags(), '--answer', answer),
                                    f'--answer: unknown question {answer.split("=")[0]} (setup asks {known}).', before)
        self.assert_refused(self.setup_cmd(*self.flags(), '--answer', 'environment=create'),
                            'Invalid answer create for environment: setup never creates an environment (v0.22.0); '
                            'answer the path of an existing environment, or of the one you will create with your own '
                            'tool.', before)

    def test_no_anticipated_problem_and_no_code_warning(self):
        self.module('shop_extra', "{'name': 'Extra', 'version': '19.0.1.0.0', "
                                  "'external_dependencies': {'python': ['phonenumbers', 'cv2']}}\n")
        (self.checkout / 'shop_sale/types.py').write_text('type Amount = float\n')
        (self.checkout / 'shop_sale/broken.py').write_text('def broken(:\n')
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.flags(), '--environment', 'envs/shop').stdout)
        self.assertEqual((plan['ready_to_apply'], plan['open']), (True, []))
        self.assertEqual([question['id'] for question in plan['questions']],
                         ['config', 'env_file', 'compose', 'addons_paths', 'logs', 'data_dir', 'environment',
                          'development'])
        self.assertNotIn('WARN', '\n'.join(plan['lines']))
        self.assertNotIn('runtime.in', '\n'.join(plan['lines']))

    def test_relative_absolute_and_dotted_answers_resolve_to_the_same_environment(self):
        # The T5 verifier's regression (v0.22.0 L14): one environment however its path is written.
        workspace = self.checkout / 'oasis-workspace.toml'
        environment = self.checkout / 'envs/shop'
        for answer, written in (('envs/shop', 'envs/shop'), (str(environment), 'envs/shop'),
                                ('./envs/../envs/shop', './envs/../envs/shop')):
            with self.subTest(answer=answer):
                workspace.unlink(missing_ok=True)
                result = self.setup_cmd('--apply', *self.flags(), '--environment', answer)
                self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
                self.assertIn(f"\nenvironment = '{written}'\n", workspace.read_text())
                self.assertEqual(self.reader()['PROJECT_ENVIRONMENT'], str(environment))
        self.assertFalse(environment.exists())
        self.assertFalse(self.log.exists())

    def test_a_plain_file_and_a_dangling_symlink_are_not_environments(self):
        plain = self.scratch / 'plain'
        plain.write_text('')
        dangling = self.scratch / 'dangling'
        dangling.symlink_to(self.scratch / 'absent', target_is_directory=True)
        before = self.tree()
        for path in (plain, dangling):
            for args in (('--environment', str(path)), ('--answer', f'environment={path}')):
                with self.subTest(args=args):
                    self.assert_refused(self.setup_cmd(*self.flags(), *args),
                                        f'The environment {path} is not a Python environment (no pyvenv.cfg): answer '
                                        'an existing environment, or a path where none exists yet.', before)

    def test_a_home_or_series_placeholder_in_the_answer_is_refused(self):
        # setup writes the path as given and nothing expands ~ or replaces {series} in it (config.py).
        before = self.tree()
        for answer, message in (
                ('~/venv', f'nothing expands ~: answer {self.scratch / "home/venv"}, or a path relative to '
                           f'{self.checkout}.'),
                ('~', f'nothing expands ~: answer {self.scratch / "home"}, or a path relative to {self.checkout}.'),
                ('envs/{series}', 'nothing replaces {series}: answer envs/19.0.'),
                (f'{self.scratch}/venv-{{series}}', f'nothing replaces {{series}}: answer {self.scratch}/venv-19.0.')):
            for args in (('--environment', answer), ('--answer', f'environment={answer}'),
                         ('--answer', 'workspace_version=3', '--environment', answer)):
                with self.subTest(args=args):
                    self.assert_refused(self.setup_cmd(*self.flags(), *args),
                                        f'Invalid answer {answer} for environment: setup writes the path as given and '
                                        + message, before)

    def test_no_plan_of_any_workspace_version_lists_a_compile_or_an_environment_change_nor_a_python(self):
        # The T5 verifier's regression (v0.22.0 L14): a new workspace (version 3 since T8, with or without the answer
        # that asked for it before) and a new series section of a version 3 file.
        def checked(plan):
            self.assertTrue(plan['complete'], plan)
            self.assertTrue(plan['changes'], plan)
            self.assertEqual([change for change in plan['changes'] if change['kind'] in ('compile', 'environment')],
                             [])
            self.assertNotIn('python', plan['inferred'])
            self.assertNotIn('python', [question['id'] for question in plan['questions']])
        checked(json.loads(self.setup_cmd('--plan', '--json', *self.flags(), '--environment', 'envs/shop').stdout))
        checked(json.loads(self.setup_cmd('--plan', '--json', *self.flags(), '--answer',
                                          'workspace_version=3').stdout))
        workspace = self.checkout / 'oasis-workspace.toml'
        workspace.write_text(VERSION3.format(source=self.source))
        workspace.chmod(0o600)
        before = self.tree()
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.flags(), '--environment', 'envs/19.0').stdout)
        self.assertIn({'kind': 'extend', 'path': str(workspace),
                       'summary': f'add [series."19.0"] to {workspace}'}, plan['changes'])
        checked(plan)
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_setup_writes_no_requirement_input_and_leaves_the_existing_ones_alone(self):
        # Nothing reads runtime.in, dev.in or overrides.txt since v0.22.0 T6, and the requirements key is not
        # written since T8 (doctor reads runtime.in and dev.in of a requirements directory a section sets).
        workspace = self.checkout / 'oasis-workspace.toml'
        requirements = self.checkout / '.oasis/config/19.0/requirements'
        result = self.setup_cmd('--apply', *self.flags(), '--environment', 'envs/shop')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertNotIn('requirements', workspace.read_text())
        self.assertFalse(os.path.lexists(requirements))
        for name in ('runtime.in', 'dev.in', 'overrides.txt', 'requirements/'):
            self.assertNotIn(name, result.stdout)
        self.assertEqual(self.reader()['REQUIREMENTS_DIR'], '')
        workspace.unlink()
        requirements.mkdir()
        mine = {name: f'# mine: {name}\n' for name in ('runtime.in', 'dev.in', 'overrides.txt', 'runtime.txt')}
        for name, text in mine.items():
            (requirements / name).write_text(text)
        result = self.setup_cmd('--apply', *self.flags(), '--environment', 'envs/shop')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        for name in mine:
            self.assertNotIn(name, result.stdout)
        self.assertEqual({path.name: path.read_text() for path in requirements.iterdir()}, mine)
        self.assertFalse(self.log.exists())

    def test_on_a_terminal_enter_takes_the_recommended_environment(self):
        status, stdout, written = on_terminal(
            ['--project', str(self.checkout), 'setup', *self.flags()], self.env, self.scratch,
            [(environment_text('19.0', self.checkout) + ' [Enter: .oasis/venv/19.0]: ', b'\n'),
             (development_prompt(self.checkout / 'oasis-workspace.toml'), b'\n')])
        self.assertEqual(status, 0, written)
        self.assertNotIn('Python of the new environment', written)
        self.assertIn("  environment = '.oasis/venv/19.0'\n", stdout)
        self.assertTrue(stdout.endswith(missing_line(self.checkout / '.oasis/venv/19.0', self.checkout) + '\n'
                                        + DRY_RUN), stdout)

    def test_workspace_version_3_recommends_the_series_environment_of_the_layout(self):
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.flags(), '--answer', 'workspace_version=3').stdout)
        asked = {question['id']: question for question in plan['questions']}
        self.assertEqual((asked['environment']['recommended'], asked['environment']['flag']),
                         ('.oasis/venv/19.0', '--environment <path>'))
        environment = self.existing_environment('shop', '3.11.2')
        result = self.setup_cmd('--apply', *self.flags(), '--answer', 'workspace_version=3', '--environment',
                                str(environment))
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(f"environment = '{environment}'\n", (self.checkout / 'oasis-workspace.toml').read_text())
        self.assertIn(f'kept the environment {environment}\n', result.stdout)
        self.assertFalse(self.log.exists())

    def test_a_named_environment_of_a_version_1_file_without_python_converts_to_its_path(self):
        # Since v0.22.0 S5 a named environment of a version 1 or 2 file may omit python; its conversion keeps the
        # path and drops nothing (tests/test_setup_convert.py has the rest).
        (self.checkout / 'oasis-workspace.toml').write_text(VERSION1.format(source=self.source))
        (self.checkout / 'oasis-workspace.toml').chmod(0o600)
        result = self.setup_cmd('--plan')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn("\n  [environments.default]\n  path = 'envs/shop'\n", result.stdout)
        self.assertNotIn('python', result.stdout)


@unittest.skipUnless(shutil.which('git'), 'git is required')
class SetupMarkTests(unittest.TestCase):
    """Moved from tests/test_adopted_environment.py (v0.22.0 T6 removed the locks and their drift checks)."""
    setUp = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    setup_cmd = test_setup.SetupTests.setup_cmd
    existing_environment = test_setup.SetupTests.existing_environment

    def test_setup_never_marks_an_environment_nor_creates_one(self):
        # v0.22.0 S5: setup creates no environment, so it marks none (the .oasis-created mark of earlier versions);
        # an existing one is left as it is.
        environment = self.existing_environment('shop', '3.12.3')
        result = self.setup_cmd('--apply', '--environment', str(environment), '--community', str(self.source),
                                '--no-enterprise', *test_setup.PATHS)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertFalse((environment / '.oasis-created').exists())
        (self.checkout / 'oasis-workspace.toml').unlink()
        result = self.setup_cmd('--apply', '--community', str(self.source), '--no-enterprise', *test_setup.CREATE)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertFalse((self.checkout / '.oasis/venv/19.0').exists())
        self.assertFalse(self.log.exists())


if __name__ == '__main__':
    unittest.main()
