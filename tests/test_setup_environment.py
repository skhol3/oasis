"""`oasis setup` only asks which environment a series uses (v0.22.0 S5, T5).

The question environment (flag --environment <path>, or --answer environment=<path>) takes a path relative to the
workspace directory or absolute, recommended at its place in the layout. An existing path must be a Python
environment (a directory with pyvenv.cfg, never run); a path where nothing exists yet is written as given and the
plan says to create the environment with the user's own tool (uv or pip), then run doctor. setup never creates an
environment nor chooses a Python: no --python, no python question, no environment=create, no python_ldap or
requirement:<name> question, no locks compiled, no code_python WARN. Named environments of a version 1 or 2 file
need only a path.

Every directory is scratch, through the fixtures of tests/test_setup.py (fake uv that records any call, scratch
XDG_CONFIG_HOME and HOME, git without configuration); the terminal one runs on a pseudo-terminal
(tests/test_setup_prompt.py).
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import shlex
import shutil
import subprocess
import sys
import unittest

import test_setup
from test_setup import DRY_RUN, OPEN_PLAN, WORKSPACE
from test_setup_prompt import development_prompt, on_terminal

FLAGS = ('--no-enterprise',)


def environment_text(series, directory):
    return (f'The Python environment of Odoo {series}: an existing one (a directory with pyvenv.cfg) or where you '
            f'will create it; a path relative to {directory}, or absolute')


missing_line = test_setup.missing_environment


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
        return ('--community', str(self.source), *FLAGS)

    def reader(self):
        result = subprocess.run([sys.executable, '-B', str(test_setup.READER), str(self.checkout)],
                                capture_output=True, text=True, env=self.env)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        return dict(token.split('=', 1) for token in shlex.split(result.stdout))

    def test_without_an_answer_the_environment_is_the_one_open_question_with_the_layout_recommended(self):
        before = self.tree()
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.flags()).stdout)
        text = environment_text('19.0', self.checkout)
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']), (True, False, ['environment']))
        asked = {question['id']: question for question in plan['questions']}
        self.assertNotIn('python', asked)
        self.assertEqual(asked['environment'], {
            'id': 'environment', 'text': text, 'options': [{'value': '.oasis/venv', 'label': 'the recommended layout'}],
            'recommended': '.oasis/venv', 'flag': '--environment <path>', 'answer': None, 'origin': None})
        self.assertNotIn('python', plan['inferred'])
        self.assertEqual(plan['inferred']['environment'], {'value': str(self.checkout / '.oasis/venv'),
                                                           'origin': 'open'})
        self.assertEqual([change['kind'] for change in plan['changes'] if change['kind'] in ('compile', 'environment')],
                         [])
        refusal = f'{text}. Answer with --environment <path> (recommended: .oasis/venv).'
        result = self.setup_cmd(*self.flags())
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.endswith(missing_line(self.checkout / '.oasis/venv', self.checkout) + '\n'
                                               + f'open question environment: {refusal}\n' + OPEN_PLAN),
                        result.stdout)
        refused = self.setup_cmd('--apply', *self.flags())
        self.assertEqual((refused.returncode, refused.stdout, refused.stderr), (2, '', (
            f'ERROR: open question environment: {refusal}\nERROR: nothing changed: answer the open questions, then '
            'run oasis setup --apply again.\n')))
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())

    def test_a_path_where_no_environment_exists_is_written_and_setup_says_to_create_it(self):
        workspace = self.checkout / 'oasis-workspace.toml'
        environment = self.checkout / 'envs/shop'
        result = self.setup_cmd('--apply', *self.flags(), '--answer', 'environment=envs/shop')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(missing_line(environment, self.checkout) + '\n', result.stdout)
        self.assertNotIn('uv pip compile', result.stdout)
        self.assertNotIn('uv venv', result.stdout)
        self.assertEqual(workspace.read_text(), WORKSPACE.format(base='.oasis/').replace(
            "environment = '.oasis/venv'", "environment = 'envs/shop'"))
        self.assertTrue(result.stdout.endswith(
            'next steps:\n'
            f'  1. {test_setup.environment_step(environment)}\n'
            f'  2. oasis --project {self.checkout} setup-postgres\n'
            f'  3. oasis --project {self.checkout} doctor\n'
            f'  4. oasis --project {self.checkout} create-database --plan\n'), result.stdout)
        # Nothing ran uv, nothing created the environment, no lock was compiled.
        self.assertFalse(self.log.exists())
        self.assertFalse(environment.exists())
        self.assertFalse((self.checkout / '.oasis/config/requirements/lock.sha256').exists())
        self.assertEqual(self.reader()['PROJECT_ENVIRONMENT'], str(environment))

    def test_an_existing_environment_of_any_python_is_used_as_it_is_and_never_run(self):
        environment = self.existing_environment('shop-313', '3.13.1')
        workspace = self.checkout / 'oasis-workspace.toml'
        result = self.setup_cmd('--apply', *self.flags(), '--environment', str(environment))
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(f'kept the environment {environment}\n', result.stdout)
        # A path and nothing else: no named environment, no python key.
        self.assertEqual(workspace.read_text(), WORKSPACE.format(base='.oasis/').replace(
            "environment = '.oasis/venv'", f"environment = '{environment}'"))
        self.assertTrue(result.stdout.endswith(
            'next steps:\n'
            f'  1. oasis --project {self.checkout} setup-postgres\n'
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
                 'workspace_version, config, env_file, compose, requirements, addons_paths, logs and data_dir')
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
        self.assertEqual([question['id'] for question in plan['questions']], ['environment', 'development'])
        self.assertNotIn('WARN', '\n'.join(plan['lines']))
        requirements = self.checkout / '.oasis/config/requirements'
        self.assertIn(f'create {requirements / "runtime.in"}: -r {self.source}/requirements.txt', plan['lines'])

    def test_on_a_terminal_enter_takes_the_recommended_environment(self):
        status, stdout, written = on_terminal(
            ['--project', str(self.checkout), 'setup', *self.flags()], self.env, self.scratch,
            [(environment_text('19.0', self.checkout) + ' [Enter: .oasis/venv]: ', b'\n'),
             (development_prompt(self.checkout / 'oasis-workspace.toml'), b'\n')])
        self.assertEqual(status, 0, written)
        self.assertNotIn('Python of the new environment', written)
        self.assertIn("  environment = '.oasis/venv'\n", stdout)
        self.assertTrue(stdout.endswith(missing_line(self.checkout / '.oasis/venv', self.checkout) + '\n' + DRY_RUN),
                        stdout)

    def test_workspace_version_3_recommends_the_series_environment_of_the_layout(self):
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.flags(), '--answer', 'workspace_version=3').stdout)
        asked = {question['id']: question for question in plan['questions']}
        self.assertEqual((asked['environment']['recommended'], asked['environment']['flag']),
                         ('.oasis/venv/19.0', '--environment <path>'))
        environment = self.existing_environment('shop', '3.11.2')
        result = self.setup_cmd('--apply', *self.flags(), '--answer', 'workspace_version=3', '--environment',
                                str(environment), *(argument for key in ('config', 'env_file', 'compose',
                                                                          'requirements', 'addons_paths', 'logs',
                                                                          'data_dir')
                                                    for argument in ('--answer', f'{key}={asked[key]["recommended"]}')))
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(f"environment = '{environment}'\n", (self.checkout / 'oasis-workspace.toml').read_text())
        self.assertIn(f'kept the environment {environment}\n', result.stdout)
        self.assertFalse(self.log.exists())

    def test_a_named_environment_of_a_version_1_file_needs_only_its_path(self):
        test_setup.SetupTests.write_machine(self, f"[series.\"19.0\"]\ncommunity = '{self.source}'\n")
        (self.checkout / 'oasis-workspace.toml').write_text(
            WORKSPACE.format(base='.oasis/').replace("environment = '.oasis/venv'\n", '')
            + f"\n[environments.default]\npath = 'envs/shop'\n")
        (self.checkout / 'oasis-workspace.toml').chmod(0o600)
        values = self.reader()
        self.assertEqual((values['PROJECT_ENVIRONMENT'], values['PYTHON_VERSION']),
                         (str(self.checkout / 'envs/shop'), '3.12'))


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
                                '--no-enterprise')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertFalse((environment / '.oasis-created').exists())
        (self.checkout / 'oasis-workspace.toml').unlink()
        result = self.setup_cmd('--apply', '--community', str(self.source), '--no-enterprise', *test_setup.CREATE)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertFalse((self.checkout / '.oasis/venv').exists())
        self.assertFalse(self.log.exists())


if __name__ == '__main__':
    unittest.main()
