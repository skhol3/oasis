"""`oasis find-module` (v0.25.0 S11): the core owns the rule (v0.33.0 S5); an adapter's tool runs this command, for
any agent, through the public entry point, on a scratch project with two addons paths. No runtime, service or
database: external programs are traps that fail the test when called, and the scanned tree must stay unchanged.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
# v0.26.0 S5: the usage line names the entry point, then the command.
USAGE = f'ERROR: Usage: {(ROOT / "oasis").resolve()} find-module [--limit <n>] [--] <word>...\n'
LIMIT_ERROR = 'ERROR: --limit takes a whole number from 1 to 30.\n'
# Test-only synthetic workspace (modelled on tests/fixtures/model_info/project): two addons paths, in this order.
WORKSPACE = '''workspace_version = 3

[series."19.0"]
community = '../source/odoo'
environment = '.venv'
config = 'dev/odoo.conf'
env_file = 'dev/missing-environment-file'
compose = 'dev/compose.yml'
requirements = 'dev/requirements'
addons_paths = ['addons', 'vendor']
db_service = 'db'
dev_prefix = 'cc_dev_'
test_prefix = 'cc_test_'
logs = 'logs'
data_dir = 'data'
'''
# (addons path, module directory, __manifest__.py text); None: a directory without a manifest, not a module.
MODULES = (
    ('addons', 'coffee', "{'name': 'Coffee', 'depends': ['base']}\n"),
    ('addons', 'coffee_shop', "{\n    'name': 'Coffee Shop',\n    \"summary\": \"Sell coffee\",\n"
                              "    'category': 'Sales/Point of Sale',\n}\n"),
    ('addons', 'notes', 'not a dict\n'),
    ('addons', 'static', None),
    ('vendor', 'coffee', "{'name': 'Vendor Coffee'}\n"),
    ('vendor', 'roast', "{'name': 'Roast', 'category': 'Manufacturing'}\n"),
    ('vendor', 'mass_production', "{'name': 'Mass Production Order'}\n"),
)


def tree(root):
    return sorted(str(path.relative_to(root)) for path in root.rglob('*'))


def policy_module():
    spec = importlib.util.spec_from_file_location('oasis_policy', ROOT / 'tools/policy.py')
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    return policy


class FindModuleTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.temp = Path(scratch.name)
        self.project = self.temp / 'project'
        for directory in ('source/odoo/odoo/addons', 'source/odoo/addons', 'project'):
            (self.temp / directory).mkdir(parents=True)
        (self.project / 'oasis-workspace.toml').write_text(WORKSPACE)
        for path, module, manifest in MODULES:
            directory = self.project / path / module
            directory.mkdir(parents=True)
            if manifest is not None:
                (directory / '__manifest__.py').write_text(manifest)
        self.effects = self.temp / 'external.log'
        bindir = self.temp / 'fake bin'
        bindir.mkdir()
        for name in ('docker', 'psql', 'odoo', 'odoo-bin', 'uv', 'pip'):
            trap = bindir / name
            trap.write_text('#!/bin/sh\nprintf "%s\\n" "$0 $*" >> "$EXTERNAL_CALL"\nexit 99\n')
            trap.chmod(0o755)
        self.env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'EXTERNAL_CALL': str(self.effects),
                    'PATH': str(bindir) + os.pathsep + os.environ['PATH']}
        self.before = tree(self.project)

    def invoke(self, *args, project=None):
        result = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'oasis'), '--project',
                                 str(project or self.project), 'find-module', *args],
                                cwd=self.temp, env=self.env, text=True, capture_output=True)
        self.assertFalse(self.effects.exists(), 'Unexpected external service/install command')
        self.assertEqual(tree(self.project), self.before, 'find-module must not write in the scanned tree')
        return result

    def assert_result(self, args, code, stdout, stderr=''):
        result = self.invoke(*args)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (code, stdout, stderr))

    def test_a_word_matches_a_whole_word_of_the_technical_or_manifest_name(self):
        self.assert_result(('roast',), 0, 'matches: 1/1\nroast — Roast\n')
        self.assert_result(('Sales',), 0, 'matches: 1/1\ncoffee_shop — Coffee Shop\n')
        # A module without a manifest name prints its technical name alone.
        self.assert_result(('notes',), 0, 'matches: 1/1\nnotes\n')

    def test_a_word_of_three_characters_or_more_matches_the_start_of_a_word(self):
        self.assert_result(('manufact',), 0, 'matches: 1/1\nroast — Roast\n')
        self.assert_result(('prod',), 0, 'matches: 1/1\nmass_production — Mass Production Order\n')
        # Shorter words must match a whole word: `co` is no word of any module.
        self.assert_result(('co',), 0, 'matches: 0/0\n')

    def test_every_addons_path_is_searched_and_the_first_module_of_a_name_wins(self):
        # coffee is in both paths: the first path's (Coffee) is listed; the second's name (Vendor Coffee) is not read.
        self.assert_result(('coffee',), 0, 'matches: 2/2\ncoffee — Coffee\ncoffee_shop — Coffee Shop\n')
        self.assert_result(('vendor',), 0, 'matches: 0/0\n')
        self.assert_result(('roast', 'coffee'), 0,
                           'matches: 3/3\ncoffee — Coffee\ncoffee_shop — Coffee Shop\nroast — Roast\n')
        # A directory without __manifest__.py is not a module.
        self.assert_result(('static',), 0, 'matches: 0/0\n')

    def test_modules_rank_by_distinct_words_matched_and_the_limit_cuts_the_list(self):
        self.assert_result(('coffee', 'shop', 'SHOP!'), 0, 'matches: 2/2\ncoffee_shop — Coffee Shop\ncoffee — Coffee\n')
        self.assert_result(('--limit', '1', 'coffee', 'shop'), 0, 'matches: 1/2\ncoffee_shop — Coffee Shop\n')
        self.assert_result(('coffee', '--limit', '30'), 0, 'matches: 2/2\ncoffee — Coffee\ncoffee_shop — Coffee Shop\n')
        # After `--` every argument is a word, also one that starts with `-`.
        self.assert_result(('--', '-roast-'), 0, 'matches: 1/1\nroast — Roast\n')

    def test_no_match_prints_zero_matches_and_exits_0(self):
        self.assert_result(('inventory',), 0, 'matches: 0/0\n')
        self.assert_result(('--', '!!'), 0, 'matches: 0/0\n')

    def test_a_missing_or_bad_argument_is_a_usage_error(self):
        for args in ((), ('--',), ('--limit', '5'), ('-x', 'coffee'), ('--bogus',), ('--limit',),
                     ('--limit', '5', '--limit', '5', 'coffee'), ('--limit=5', 'coffee')):
            with self.subTest(args=args):
                self.assert_result(args, 2, '', USAGE)
        for limit in ('0', '31', 'x', '-1', '1.5', ''):
            with self.subTest(limit=limit):
                self.assert_result(('--limit', limit, 'coffee'), 2, '', LIMIT_ERROR)

    def test_help_says_what_it_matches_and_prints(self):
        result = self.invoke('--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(USAGE.removeprefix('ERROR: ')), result.stdout)
        for words in ('addons_paths', 'name, summary and category', 'matches: <shown>/<total>', 'matches: 0/0',
                      '1 to 30', 'default 10'):
            self.assertIn(words, ' '.join(result.stdout.split()))

    def test_an_unreadable_configuration_is_refused_as_config_py_refuses_it(self):
        # The tool threw `Cannot read the project configuration: <config.py's stderr>`: the CLI prints that stderr.
        (self.project / 'oasis-workspace.toml').write_text(WORKSPACE.replace("dev_prefix = 'cc_dev_'\n", ''))
        self.before = tree(self.project)
        config = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'tools/config.py'), str(self.project)],
                                cwd=self.temp, env=self.env, text=True, capture_output=True)
        self.assertEqual((config.returncode, config.stdout), (2, ''))
        self.assertTrue(config.stderr.startswith('ERROR: '), config.stderr)
        self.assert_result(('coffee',), 2, '', config.stderr)

    def test_the_entry_point_lists_it_and_the_policy_has_its_row_and_summary(self):
        policy = policy_module()
        self.assertEqual(policy.tier('find-module'), 'A')
        [row] = [row for row in policy.operations() if row['operation'] == 'find-module']
        self.assertEqual((row['kind'], row['confirm']), ('oasis', None))
        self.assertTrue(policy.SUMMARIES['find-module'])
        result = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'oasis'), '--help'],
                                cwd=self.temp, env=self.env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        lines = result.stdout.splitlines()
        [listed] = [line for line in lines if line.startswith('Commands: ')]
        self.assertIn('find-module', listed.removeprefix('Commands: ').split(', '))
        # v0.33.0 S7: 33 commands (worktree-init, the old name of create-worktree, is gone); v0.34.0 S1: 34 (guard); v0.38.0 S7: 35 (tui).
        self.assertEqual(len(listed.removeprefix('Commands: ').split(', ')), 35)
        self.assertIn(f'  {"find-module".ljust(len("recreate-postgres-volume"))}  {policy.SUMMARIES["find-module"]}',
                      lines)


if __name__ == '__main__':
    unittest.main()
