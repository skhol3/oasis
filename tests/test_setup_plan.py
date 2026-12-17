"""`oasis setup --plan --json` and answers without a terminal (v0.16.0 S3; the anticipated problems and their
questions python_ldap and requirement:<name> are gone since v0.22.0 S5).

The fixture is tests/test_setup.py's: scratch directories, git with an empty configuration, a scratch HOME and
XDG_CONFIG_HOME and a fake uv. The path questions of the new section (v0.22.0 T8, tests/test_setup_version3.py) are
answered with the recommended layout (PATHS) unless a test says otherwise.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import test_setup
from test_setup import CREATE, DRY_RUN, PATHS

PATH_IDS = ['config', 'env_file', 'compose', 'addons_paths', 'logs', 'data_dir']

OPEN_PLAN = ('nothing changed: answer the open questions above (docs/setup.md#questions-and-answers), then run '
             'with --apply to set up\n')


def development_question(workspace, answer, origin):
    """The question development of a new workspace (v0.16.0 S6) as the JSON plan lists it."""
    return {'id': 'development',
            'text': f"create-database needs a [development] table in {workspace}: add one with administrator_login = "
                    "'admin' (its password: Odoo's default, or ODOO_ADMIN_PASSWORD of the env file)?",
            'options': [{'value': 'add', 'label': "add [development] with administrator_login = 'admin'"},
                        {'value': 'none', 'label': 'none: no [development] table (create-database then needs one '
                                                   'added by hand)'}],
            'recommended': 'add', 'flag': '--answer development=<add|none>', 'answer': answer, 'origin': origin}


class PlanJsonTests(unittest.TestCase):
    setUp = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    setup_cmd = test_setup.SetupTests.setup_cmd
    tree = test_setup.SetupTests.tree
    write_machine = test_setup.SetupTests.write_machine
    compose_name = test_setup.SetupTests.compose_name
    plan = test_setup.SetupTests.plan
    port_of = test_setup.SetupTests.port_of
    assert_refused = test_setup.SetupTests.assert_refused

    def json_plan(self, *args):
        result = self.setup_cmd('--plan', '--json', *args)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual(result.stdout.count('\n'), 1)
        return json.loads(result.stdout)

    def answers(self, document):
        """An answers file outside the scratch tree that tree() compares."""
        directory = Path(tempfile.mkdtemp(prefix='oasis-answers-'))
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        path = directory / 'answers.json'
        path.write_text(json.dumps(document))
        return path

    def test_the_json_plan_lists_the_inferred_values_the_changes_and_the_questions(self):
        before = self.tree()
        plan = self.json_plan('--community', str(self.source), '--no-enterprise', *PATHS)
        self.assertEqual(self.tree(), before)
        self.assertFalse(self.log.exists())
        environment = self.checkout / '.oasis/venv/19.0'
        port = plan['inferred']['db_port']['value']
        self.assertEqual({key: plan[key] for key in ('format', 'version', 'checkout', 'complete', 'open',
                                                     'ready_to_apply')},
                         {'format': 'oasis-setup-plan', 'version': 1, 'checkout': str(self.checkout),
                          'complete': True, 'open': [], 'ready_to_apply': True})
        self.assertEqual(plan['inferred'], {
            'checkout': {'value': str(self.checkout), 'origin': 'main'},
            'series': {'value': '19.0', 'origin': 'from the module manifests'},
            'community': {'value': str(self.source), 'origin': 'from --community'},
            'enterprise': {'value': None, 'origin': 'from --no-enterprise'},
            'workspace': {'value': str(self.checkout), 'origin': 'new'},
            'name': {'value': 'shop', 'origin': 'from the checkout name'},
            'environment': {'value': str(environment), 'origin': 'recommended (no terminal)'},
            'db_port': {'value': port, 'origin': 'a free port'}})
        # The lines are the human plan, byte for byte.
        self.assertEqual(plan['lines'], self.plan(port).splitlines())
        config = self.checkout / '.oasis/config/19.0'
        changes = {(change['kind'], change['path']): change['summary'] for change in plan['changes']}
        # v0.22.0 S3: the summary says the account is generated unless the user creates the file first.
        self.assertEqual(changes[('create', str(config / '.env'))],
                         f'create {config / ".env"} (mode 0600): ODOO_DB_USER oasis_shop and a generated '
                         f'ODOO_DB_PASSWORD, unless {config / ".env"} is created first with ODOO_DB_USER and '
                         'ODOO_DB_PASSWORD set (setup then keeps them)')
        self.assertEqual(changes[('create', str(self.checkout / 'oasis-workspace.toml'))],
                         f'create {self.checkout / "oasis-workspace.toml"} (mode 0600)')
        self.assertEqual(changes[('mkdir', str(config))], f'create the directory {config}/')
        # v0.22.0 S5: no lock compiled, no environment created.
        self.assertEqual([change for change in plan['changes'] if change['kind'] in ('compile', 'environment')], [])
        self.assertNotIn('ODOO_DB_PASSWORD=', json.dumps(plan))
        # Without a terminal, the environment takes its recommended answer (v0.25.0 S15; the plan shows what it would
        # write), as development does. The path questions come first, answered.
        self.assertEqual([(question['id'], question['origin']) for question in plan['questions'][:-2]],
                         [(key, 'from --answer') for key in PATH_IDS])
        self.assertEqual(plan['questions'][-2:], [
            {'id': 'environment', 'text': 'The Python environment of Odoo 19.0: an existing one (a directory with '
                                          'pyvenv.cfg) or where you will create it; a path relative to '
                                          f'{self.checkout}, or absolute',
             'options': [{'value': '.oasis/venv/19.0', 'label': 'the recommended layout'}],
             'recommended': '.oasis/venv/19.0', 'flag': '--environment <path>', 'answer': '.oasis/venv/19.0',
             'origin': 'recommended (no terminal)'},
            development_question(self.checkout / 'oasis-workspace.toml', 'add', 'recommended (no terminal)')])
        # Answered as an agent relays it: ready to apply, each answer with where it came from.
        plan = self.json_plan('--community', str(self.source), '--no-enterprise', *CREATE)
        self.assertEqual((plan['open'], plan['ready_to_apply']), ([], True))
        self.assertEqual([(question['id'], question['answer'], question['origin'])
                          for question in plan['questions'][-2:]],
                         [('environment', '.oasis/venv/19.0', 'from --answer environment'),
                          ('development', 'add', 'recommended (no terminal)')])
        self.assertEqual(plan['inferred']['environment'], {'value': str(environment),
                                                           'origin': 'from --answer environment'})
        # v0.16.0 S6: the answer none leaves the table out; an answer is reported with where it came from.
        plan = self.json_plan('--community', str(self.source), '--no-enterprise', *CREATE, '--answer',
                              'development=none')
        self.assertEqual(plan['questions'][-1],
                         development_question(self.checkout / 'oasis-workspace.toml', 'none', 'from --answer'))
        self.assertNotIn('  [development]', plan['lines'])
        self.assertEqual((plan['open'], plan['ready_to_apply']), ([], True))

    def test_without_an_answer_the_plan_lists_the_open_question_and_apply_names_its_flag(self):
        before = self.tree()
        refusal = 'Odoo Community source for 19.0 (absolute path). Answer with --community <dir> (no recommended answer).'
        text = self.setup_cmd('--no-enterprise', *PATHS)
        self.assertEqual((text.returncode, text.stdout, text.stderr),
                         (0, f'checkout: {self.checkout} (main)\nopen question community: {refusal}\n' + OPEN_PLAN, ''))
        plan = self.json_plan('--no-enterprise', *PATHS)
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open'], plan['changes']),
                         (False, False, ['community'], []))
        self.assertEqual(plan['inferred']['series'], {'value': '19.0', 'origin': 'from the module manifests'})
        self.assertEqual(plan['questions'][0], {
            'id': 'community', 'text': 'Odoo Community source for 19.0 (absolute path)', 'options': [],
            'recommended': None, 'flag': '--community <dir>', 'answer': None, 'origin': None})
        self.assertEqual(self.tree(), before)
        self.assert_refused(self.setup_cmd('--apply', '--no-enterprise', *PATHS), refusal, before)
        # A source found near the checkout is the recommended option, never chosen alone.
        found = self.odoo_source(self.scratch / 'work' / 'odoo')
        before = self.tree()
        plan = self.json_plan('--no-enterprise', *PATHS)
        self.assertEqual(plan['questions'][0]['options'], [{'value': str(found), 'label': 'found near the checkout'}])
        self.assertEqual(plan['questions'][0]['recommended'], str(found))
        self.assertEqual(self.tree(), before)

    def test_an_answers_file_or_answer_flags_answer_as_the_flags_do(self):
        port = self.port_of(self.setup_cmd('--community', str(self.source), '--no-enterprise').stdout)
        before = self.tree()
        path = self.answers({'community': str(self.source), 'enterprise': 'none', 'environment': '.oasis/venv/19.0',
                             **test_setup.layout()})
        for arguments in (('--answers', str(path)),
                          ('--answer', f'community={self.source}', '--answer', 'enterprise=none', *CREATE)):
            with self.subTest(arguments=arguments):
                result = self.setup_cmd(*arguments)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, self.plan(port) + DRY_RUN, ''))
        self.assertEqual(self.tree(), before)
        self.assert_refused(self.setup_cmd('--answers', str(path), '--community', str(self.source)),
                            f'The question community is answered twice: by --community and by --answers {path}.',
                            before)
        unknown = self.answers({'colour': 'blue'})
        self.assert_refused(self.setup_cmd('--answers', str(unknown)),
                            f'--answers {unknown}: unknown question colour (setup asks series, community, enterprise, '
                            'environment, workspace, series_exceptions, development, workspace_version, config, '
                            'env_file, compose, addons_paths, logs, data_dir and db_port).',
                            before)
        for content in ('[1]', '{"community": 1}', 'not json'):
            with self.subTest(content=content):
                unknown.write_text(content)
                self.assert_refused(self.setup_cmd('--answers', str(unknown)),
                                    f'--answers {unknown} must be a JSON object of question ids and text answers.',
                                    before)
        self.assert_refused(self.setup_cmd('--answer', 'community'),
                            '--answer community: use --answer <question id>=<value>.', before)

    def test_an_answer_to_a_question_setup_does_not_ask_is_refused(self):
        before = self.tree()
        for mode in ((), ('--apply',), ('--json',)):
            with self.subTest(mode=mode):
                self.assert_refused(
                    self.setup_cmd('--community', str(self.source), '--no-enterprise', *CREATE, '--answer',
                                   'series_exceptions=add', *mode),
                    '--answer: setup does not ask series_exceptions for this checkout; nothing changed: drop it.',
                    before)
        # An existing configuration asks no path (v0.22.0 T8: only a new section does).
        applied = self.setup_cmd('--apply', '--community', str(self.source), '--no-enterprise', *CREATE)
        self.assertEqual((applied.returncode, applied.stderr), (0, ''), applied.stdout)
        before = self.tree()
        for mode in ((), ('--apply',), ('--json',)):
            with self.subTest(mode=mode, configured=True):
                self.assert_refused(self.setup_cmd('--answer', 'config=config/odoo.conf', *mode),
                                    '--answer: setup does not ask config for this checkout; nothing changed: drop it.',
                                    before)

    def test_the_json_plan_of_an_existing_workspace_says_what_it_keeps_and_where_it_came_from(self):
        applied = self.setup_cmd('--apply', '--community', str(self.source), '--no-enterprise', *CREATE)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        before = self.tree()
        plan = self.json_plan()
        config = self.checkout / '.oasis/config/19.0'
        self.assertEqual(plan['inferred'], {
            'checkout': {'value': str(self.checkout), 'origin': 'main'},
            'workspace': {'value': str(self.checkout), 'origin': 'existing'},
            'series': {'value': '19.0', 'origin': 'from the workspace file'},
            'db_port': {'value': self.port_of(applied.stdout), 'origin': f'from {config / "odoo.conf"}'},
            'environment': {'value': str(self.checkout / '.oasis/venv/19.0'), 'origin': 'missing'}})
        self.assertEqual({key: plan[key] for key in ('complete', 'ready_to_apply', 'open', 'questions', 'changes')},
                         {'complete': True, 'ready_to_apply': True, 'open': [], 'questions': [], 'changes': []})
        text = self.setup_cmd()
        self.assertEqual((text.returncode, text.stderr), (0, ''))
        self.assertEqual(plan['lines'], text.stdout.splitlines()[:len(plan['lines'])])
        self.assertEqual(plan['lines'][-1], test_setup.missing_environment(self.checkout / '.oasis/venv/19.0',
                                                                           self.checkout))
        self.assertEqual(self.tree(), before)

    def test_an_environment_answer_is_the_environment_flag(self):
        environment = test_setup.SetupTests.existing_environment(self, 'shop', '3.12.3')
        flags = ('--community', str(self.source), '--no-enterprise')
        before = self.tree()
        answered = self.json_plan(*flags, '--answer', f'environment={environment}')
        given = self.json_plan(*flags, '--environment', str(environment))
        self.assertEqual((answered['inferred']['environment'], given['inferred']['environment']),
                         ({'value': str(environment), 'origin': 'from --answer environment'},
                          {'value': str(environment), 'origin': 'from --environment'}))
        self.assertEqual(answered['lines'], given['lines'])
        self.assertEqual(answered['lines'][-1], f'kept the environment {environment}')
        self.assertEqual(self.setup_cmd(*flags, '--answer', f'environment={environment}').stdout,
                         self.setup_cmd(*flags, '--environment', str(environment)).stdout)
        self.assert_refused(self.setup_cmd(*flags, '--environment', str(environment), '--answer',
                                           f'environment={environment}'),
                            'The question environment is answered twice: by --environment and by --answer.', before)
        self.assertFalse((self.scratch / 'python-ran').exists())

    def test_json_never_applies_and_help_names_the_new_options(self):
        result = self.setup_cmd('--apply', '--json')
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.startswith('Usage: '))
        self.assertFalse(self.log.exists())
        help_text = self.setup_cmd('--help').stdout
        for option in ('--json', '--answers <file.json>', '--answer <id>=<value>', 'environment (a path)'):
            self.assertIn(option, help_text)


if __name__ == '__main__':
    unittest.main()
