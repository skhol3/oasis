"""The agent policy table (tools/policy.py, v0.16.0 S1) and what follows it: its JSON export, the
Gentle Shell guard's generated module, the docs and the skills."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import ast
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('oasis_policy', ROOT / 'tools/policy.py')
policy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(policy)


def tiers():
    return {row['operation']: row['tier'] for row in policy.operations()}


class PolicyTableTests(unittest.TestCase):
    def test_tiers_follow_s1(self):
        table = tiers()
        for operation in ('setup', 'setup --apply', 'start', 'stop', 'restart',
                          'start-postgres',
                          'install-module', 'update-module', 'doctor', 'doctor --environment', 'prune-test-databases',
                          'prune-test-databases --apply',
                          'test-module', 'verify-module', 'create-worktree --dry-run'):
            self.assertEqual(table[operation], 'A', operation)
        for operation in ('create-worktree', 'drop-database', 'trash empty --confirm',
                          'recreate-postgres-volume'):
            self.assertEqual(table[operation], 'B', operation)

    def test_the_tiers_are_a_classification_a_harness_applies_v0_25_0(self):
        # v0.25.0 S10: a tier classifies an operation and a harness applies it (HARNESS); the CLI's --confirm marks a
        # deliberate step and is no guarantee. The rows nothing enforced (create a branch, type a password) are gone;
        # the setting files stay (the Gentle Shell guard asks for them). stop --postgres takes --confirm <compose
        # project> like recreate-postgres-volume, so every Tier B oasis row has a CONFIRM entry.
        rows = {row['operation']: row for row in policy.operations()}
        for name in ('create a branch', 'type a password'):
            self.assertNotIn(name, rows)
            self.assertNotIn(name, policy.as_json())
            self.assertNotIn(name, policy.as_markdown())
        self.assertEqual([operation for operation, row in rows.items() if row['kind'] == 'action'],
                         ['edit a setting file'])
        self.assertEqual(rows['edit a setting file']['tier'], 'B')
        self.assertEqual({key: rows['stop --postgres'][key] for key in ('tier', 'confirm', 'example')},
                         {'tier': 'B', 'confirm': 'compose project',
                          'example': 'oasis --project /p stop --postgres --confirm odoo'})
        self.assertEqual(policy.CONFIRM['stop --postgres'], 'compose project')
        self.assertEqual(policy.TIERS, {
            'A': 'Reversible or rebuildable: a harness lets the agent run it.',
            'B': 'Data loss or hard to undo: a harness asks a person before the agent runs it.',
            'C': 'Only a person does it: a harness denies it to the agent.',
        })
        self.assertEqual(policy.HARNESS, {'A': 'allow', 'B': 'ask', 'C': 'deny'})
        for phrase in ('a harness applies them', 'no guarantee', '[tooling].agent_destructive'):
            self.assertIn(phrase, policy.__doc__)
        data = json.loads(policy.as_json())
        self.assertEqual((data['version'], sorted(data)), (1, ['commands', 'harness', 'operations', 'tiers', 'version']))
        # Every Tier B oasis example carries its --confirm, the form that changes something (pi/tests/policy.test.ts
        # runs each example through the guard).
        for row in rows.values():
            if row['tier'] == 'B' and row['kind'] == 'oasis':
                self.assertIn('--confirm', row['example'], row['operation'])

    def test_creating_a_database_is_tier_a_v0_25_0(self):
        # v0.25.0 S17 (reverses the Tier B of v0.20.0 S5): create-database, the one command that creates a database,
        # is Tier A with no --confirm entry: a new database of the checkout's namespace overwrites nothing and
        # drop-database moves it to the trash. Its plan and dry run keep their rows. drop-database, copy-database and
        # adopt-database stay Tier B (L9). install-module installs into an existing database only: one Tier A row, no
        # --confirm and no --dry-run. The disposable and the kept test databases of test-module/verify-module stay A.
        table, rows = tiers(), {row['operation']: row for row in policy.operations()}
        self.assertEqual({key: rows['create-database'][key] for key in ('tier', 'kind', 'confirm', 'example')},
                         {'tier': 'A', 'kind': 'oasis', 'confirm': None,
                          'example': 'oasis --project /p create-database coffee cc_dev_x'})
        self.assertNotIn('create-database', policy.CONFIRM)
        self.assertIn('drop-database moves it to the trash', rows['create-database']['reason'])
        self.assertEqual([operation for operation in table if operation.split()[0] == 'create-database'],
                         ['create-database --plan', 'create-database --dry-run', 'create-database'])
        for operation in ('drop-database', 'copy-database', 'adopt-database'):
            self.assertEqual(table[operation], 'B', operation)
        self.assertIn('Decision (v0.25.0): `create-database` is Tier A',
                      (ROOT / 'docs/agent-contract.md').read_text(encoding='utf-8'))
        for operation in ('create-database --plan', 'create-database --dry-run', 'install-module',
                          'test-module', 'verify-module'):
            self.assertEqual((table[operation], rows[operation]['confirm']), ('A', None), operation)
        self.assertEqual(sorted(operation for operation in table if operation.split()[0] == 'install-module'),
                         ['install-module'])
        self.assertEqual(rows['install-module']['reason'],
                         'installs a module in an existing managed database; it never creates one (create-database '
                         'does)')
        self.assertEqual(rows['create-database --plan']['example'],
                         'oasis --project /p create-database --plan --json')
        self.assertIn('language and country', rows['create-database --plan']['reason'])
        self.assertIn('the one oasis command that creates a database', rows['create-database']['reason'])
        # v0.20.0 S12: init-dev-database is gone, no alias.
        self.assertEqual([operation for operation in table if operation.split()[0] == 'init-dev-database'], [])

    def test_the_trash_is_emptied_under_trash_v0_25_0(self):
        # v0.25.0 S8: `trash empty` lists the expired entries (Tier A) and `trash empty --confirm` drops them (Tier B,
        # confirmed with the project root); prune-test-databases (gc before v0.25.0 S9) keeps only its disposable test
        # database rows, no alias.
        rows = {row['operation']: row for row in policy.operations()}
        self.assertEqual([operation for operation in rows if operation.split()[0] == 'trash'],
                         ['trash', 'trash empty', 'trash empty --confirm'])
        self.assertEqual([operation for operation in rows if operation.split()[0] == 'prune-test-databases'],
                         ['prune-test-databases', 'prune-test-databases --apply'])
        self.assertEqual([operation for operation in rows if operation.split()[0] == 'gc'], [])
        self.assertEqual({key: rows['trash empty'][key] for key in ('tier', 'kind', 'reason', 'example', 'confirm')},
                         {'tier': 'A', 'kind': 'oasis', 'reason': 'lists the expired trash entries; changes nothing',
                          'example': 'oasis --project /p trash empty', 'confirm': None})
        self.assertEqual({key: rows['trash empty --confirm'][key]
                          for key in ('tier', 'kind', 'reason', 'example', 'confirm')},
                         {'tier': 'B', 'kind': 'oasis', 'reason': 'drops the expired trash entries for good',
                          'example': 'oasis --project /p trash empty --confirm /p', 'confirm': 'project root'})
        self.assertNotIn('--trash', policy.as_json())
        self.assertEqual(policy.SUMMARIES['prune-test-databases'], 'list or drop leftover disposable test databases')
        self.assertEqual(policy.SUMMARIES['trash'],
                         'list the dropped databases; restore brings one back, empty drops the expired')

    def test_adopting_a_database_is_tier_b_v0_23_0(self):
        # v0.23.0 S4: adopt-database renames a database the user owns (made before oasis) into this checkout's
        # namespace: one Tier B row, confirmed with the old database name; without it, it prints the plan only.
        rows = {row['operation']: row for row in policy.operations()}
        self.assertEqual([operation for operation in rows if operation.split()[0] == 'adopt-database'],
                         ['adopt-database'])
        row = rows['adopt-database']
        self.assertEqual((row['tier'], row['kind'], row['confirm']), ('B', 'oasis', 'old database name'))
        self.assertEqual(row['example'], 'oasis --project /p adopt-database cc15_dev_x --confirm cc15_dev_x')
        self.assertIn('`adopt-database <old> [<new name or suffix>] [--terminate]`',
                      (ROOT / 'docs/agent-contract.md').read_text(encoding='utf-8'))

    def test_the_translation_commands_are_tier_a_v0_24_0(self):
        # v0.24.0 S1, S2: export writes the module's .pot/.po files (git restores them), load overwrites the terms of a
        # managed database as update-module does: one Tier A row each, no --confirm.
        rows = {row['operation']: row for row in policy.operations()}
        for name, example in (('export-translations', 'oasis --project /p export-translations coffee cc_dev_x -l es'),
                              ('load-translations', 'oasis --project /p load-translations coffee cc_dev_x -l es')):
            self.assertEqual([operation for operation in rows if operation.split()[0] == name], [name])
            row = rows[name]
            self.assertEqual((row['tier'], row['kind'], row['confirm'], row['example']), ('A', 'oasis', None, example))

    def test_copying_a_database_is_tier_b_v0_24_0(self):
        # v0.24.0 S3: copy-database writes a new database and filestore from one of this checkout: one Tier B row,
        # confirmed with the target database name; without it, it prints the plan only.
        rows = {row['operation']: row for row in policy.operations()}
        self.assertEqual([operation for operation in rows if operation.split()[0] == 'copy-database'],
                         ['copy-database'])
        row = rows['copy-database']
        self.assertEqual((row['tier'], row['kind'], row['confirm']), ('B', 'oasis', 'target database name'))
        self.assertEqual(row['example'], 'oasis --project /p copy-database cc_dev_x cc_dev_y --confirm cc_dev_y')
        self.assertIn('`copy-database <source> <target> [--terminate]`',
                      (ROOT / 'docs/agent-contract.md').read_text(encoding='utf-8'))

    def test_create_worktree_has_its_tiers_and_its_old_name_no_row_v0_33_0(self):
        # v0.32.0 S6: create-worktree is the command, Tier B with --confirm <worktree path>, its dry run Tier A.
        # v0.33.0 S7: worktree-init, its old name, is gone: no row, no summary, no --confirm entry.
        rows = {row['operation']: row for row in policy.operations()}
        self.assertEqual((rows['create-worktree']['tier'], rows['create-worktree']['confirm']), ('B', 'worktree path'))
        self.assertEqual((rows['create-worktree --dry-run']['tier'], rows['create-worktree --dry-run']['confirm']),
                         ('A', None))
        self.assertFalse([row for row in rows if 'worktree-init' in row or 'worktree-init' in str(rows[row])])
        self.assertNotIn('worktree-init', policy.SUMMARIES)
        self.assertNotIn('worktree-init', policy.CONFIRM)
        self.assertEqual(rows['create-worktree']['example'],
                         'oasis --project /p create-worktree feat feature/x --confirm /p-feat')
        self.assertEqual(rows['create-worktree --dry-run']['example'],
                         'oasis --project /p create-worktree feat feature/x --dry-run')
        self.assertEqual(policy.SUMMARIES['create-worktree'], 'add a linked git worktree with its branch for a feature')

    def test_the_guard_decision_is_tier_a_v0_34_0(self):
        # v0.34.0 S1: `oasis guard check` prints the decision of a harness guard and runs nothing: Tier A, no --confirm.
        rows = {row['operation']: row for row in policy.operations()}
        self.assertEqual({key: rows['guard check'][key] for key in ('tier', 'kind', 'confirm')},
                         {'tier': 'A', 'kind': 'oasis', 'confirm': None})
        self.assertEqual([operation for operation in rows if operation.split()[0] == 'guard'], ['guard check'])
        self.assertEqual(policy.SUMMARIES['guard'], 'check: the guard decision (allow, ask, deny) on a shell command, as JSON')

    def test_the_deprecated_aliases_have_no_row(self):
        # v0.21.0 S7: check-environment, start-database and recreate-database-volume are gone; the commands they
        # named keep their rows, tiers and --confirm.
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/policy.py'), '--json'], text=True,
                                capture_output=True)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        rows = {row['operation']: row for row in json.loads(result.stdout)['operations']}
        for name in ('check-environment', 'start-database', 'recreate-database-volume'):
            self.assertNotIn(name, rows)
            self.assertNotIn(name, result.stdout)
        self.assertNotIn('deprecated alias', result.stdout)
        self.assertEqual(rows['doctor --environment']['example'], 'oasis --project /p doctor --environment --quick')
        self.assertEqual((rows['recreate-postgres-volume']['tier'], rows['recreate-postgres-volume']['confirm']),
                         ('B', 'compose project'))
        self.assertEqual((rows['start-postgres']['tier'], rows['start-postgres']['confirm']), ('A', None))

    def test_the_environment_commands_have_no_row_v0_22_0(self):
        # v0.22.0 S5: oasis never manages the Python environment: bootstrap and audit-dependencies are gone, setup
        # --apply creates no environment and doctor --environment reads no locks.
        rows = {row['operation']: row for row in policy.operations()}
        for name in ('bootstrap', 'audit-dependencies'):
            self.assertNotIn(name, rows)
        self.assertEqual(rows['setup --apply']['reason'], 'creates only the missing configuration; rebuildable')
        self.assertEqual(rows['doctor --environment']['reason'],
                         'checks the environment, the Odoo runtime and the database service; reads and reports, '
                         'changes nothing')
        self.assertNotIn('lock', policy.as_json())

    def test_every_row_is_complete_and_unique(self):
        rows = policy.operations()
        self.assertEqual(len({row['operation'] for row in rows}), len(rows))
        for row in rows:
            self.assertIn(row['tier'], policy.TIERS, row)
            self.assertIn(row['kind'], ('oasis', 'program', 'action'), row)
            self.assertTrue(row['reason'] and not row['reason'].endswith('.'), row)
            self.assertEqual(row['example'] is None, row['kind'] == 'action', row)
        self.assertEqual(policy.HARNESS, {'A': 'allow', 'B': 'ask', 'C': 'deny'})
        # Every Tier B oasis command takes --confirm <exact name> (v0.25.0 S10: stop --postgres too).
        self.assertEqual({row['operation'] for row in rows if row['confirm']},
                         {row['operation'] for row in rows if row['tier'] == 'B' and row['kind'] == 'oasis'})

    def test_every_entry_point_command_has_a_row(self):
        # The guard and the docs read the table: a command the entry point runs without a row would
        # have no tier, so each one has at least its own row, and no row names another command.
        tree = ast.parse((ROOT / 'oasis').read_text(encoding='utf-8'))
        [commands] = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                      and [target.id for target in node.targets if isinstance(target, ast.Name)] == ['COMMANDS']]
        rows = {row['operation'].split()[0] for row in policy.operations() if row['kind'] == 'oasis'}
        self.assertEqual(sorted(set(commands) - rows), [], 'oasis COMMANDS without a policy row')
        self.assertEqual(sorted(rows - set(commands)), [], 'policy rows for no oasis command')
        self.assertEqual(tiers()['policy'], 'A')

    def test_every_entry_point_command_has_one_summary_v0_25_0(self):
        # v0.25.0 S7: `oasis --help` and `oasis policy --json` give one summary per command of the entry point, and
        # none for a name it does not run; each is one line of at most 80 characters.
        tree = ast.parse((ROOT / 'oasis').read_text(encoding='utf-8'))
        [commands] = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                      and [target.id for target in node.targets if isinstance(target, ast.Name)] == ['COMMANDS']]
        self.assertEqual(sorted(set(commands) - set(policy.SUMMARIES)), [], 'oasis COMMANDS without a summary')
        self.assertEqual(sorted(set(policy.SUMMARIES) - set(commands)), [], 'summaries for no oasis command')
        for name, summary in policy.SUMMARIES.items():
            self.assertTrue(summary and summary == summary.strip(), name)
            self.assertNotIn('\n', summary, name)
            self.assertLessEqual(len(summary), 80, name)

    def test_the_test_commands_name_the_reset_of_an_explicit_or_configured_database_v0_25_0(self):
        # v0.25.0 S6: the disposable database is only the default; an explicit or configured one is reset and kept.
        rows = {row['operation']: row for row in policy.operations()}
        self.assertEqual(rows['test-module']['reason'],
                         'runs tests on a disposable database dropped afterwards, or on an explicit or configured '
                         'test database it resets and keeps')
        self.assertEqual(rows['verify-module']['reason'],
                         'tests a module, then installs and updates it on a second database: disposable databases '
                         'dropped afterwards, or explicit or configured test databases it resets and keeps')
        for operation in ('test-module', 'verify-module'):
            self.assertEqual((rows[operation]['tier'], rows[operation]['confirm']), ('A', None), operation)

    def test_oasis_policy_json_holds_the_command_summaries_v0_25_0(self):
        # v0.25.0 S7: an added top-level `commands` object; version stays 1.
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'GIT_CEILING_DIRECTORIES': tempfile.gettempdir()}
        with tempfile.TemporaryDirectory() as scratch:
            result = subprocess.run([sys.executable, '-B', str(ROOT / 'oasis'), '--project', scratch, 'policy',
                                     '--json'], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        data = json.loads(result.stdout)
        self.assertEqual(data['version'], 1)
        self.assertEqual(data['commands'], policy.SUMMARIES)

    def test_json_export_is_the_table(self):
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/policy.py'), '--json'],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        data = json.loads(result.stdout)
        # v0.25.0 S7: `commands`, the summary of each entry point command, is an added field.
        self.assertEqual(data, {'version': 1, 'tiers': policy.TIERS, 'harness': policy.HARNESS,
                                'operations': policy.operations(), 'commands': policy.SUMMARIES})

    def test_oasis_policy_json_through_both_entry_points(self):
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'GIT_CEILING_DIRECTORIES': tempfile.gettempdir()}
        with tempfile.TemporaryDirectory() as scratch:
            for program in ('oasis',):
                with self.subTest(program=program):
                    result = subprocess.run([sys.executable, '-B', str(ROOT / program), '--project', scratch,
                                             'policy', '--json'], capture_output=True, text=True, env=env, timeout=30)
                    self.assertEqual((result.returncode, result.stderr), (0, ''))
                    self.assertEqual(result.stdout, policy.as_json())
                    usage = subprocess.run([sys.executable, '-B', str(ROOT / program), '--project', scratch, 'policy'],
                                           capture_output=True, text=True, env=env, timeout=30)
                    self.assertEqual((usage.returncode, usage.stdout), (2, ''))
                    self.assertEqual(usage.stderr, f'Usage: {(ROOT / program).resolve()} policy --json\n')

    def test_stop_database_stays_tier_b_as_a_recorded_decision(self):
        self.assertEqual(tiers()['stop --postgres'], 'B')
        contract = (ROOT / 'docs/agent-contract.md').read_text(encoding='utf-8')
        self.assertIn('Decision (v0.16.0): `stop --postgres` stays Tier B', contract)
        # v0.25.0 S10: it takes --confirm <compose project>, like recreate-postgres-volume.
        self.assertIn('Decision (v0.25.0): `stop --postgres` takes `--confirm <compose project>`', contract)

    def test_usage_error(self):
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/policy.py')],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual((result.returncode, result.stdout),
                         (2, ''))
        self.assertEqual(result.stderr, 'Usage: policy.py --json | --typescript | --markdown | --guard\n')

    def test_guard_module_is_generated_from_the_table(self):
        generated = (ROOT / 'pi/lib/policy.generated.ts').read_text(encoding='utf-8')
        self.assertEqual(generated, policy.as_typescript(),
                         'pi/lib/policy.generated.ts drifted: python3 -B tools/policy.py --typescript '
                         '> pi/lib/policy.generated.ts')

    def test_docs_hold_the_generated_tables(self):
        contract = (ROOT / 'docs/agent-contract.md').read_text(encoding='utf-8')
        self.assertIn(policy.as_markdown(), contract, 'docs/agent-contract.md: python3 -B tools/policy.py --markdown')
        guard = (ROOT / 'docs/bash-guard.md').read_text(encoding='utf-8')
        self.assertIn(policy.as_guard(), guard, 'docs/bash-guard.md: python3 -B tools/policy.py --guard')

    def test_skills_follow_the_table_for_gc_apply(self):
        for path in ('odoo-environment/references/project-contract.md', 'odoo-testing/references/test-targets.md',
                     'odoo-module-lifecycle/SKILL.md'):
            text = (ROOT / path).read_text(encoding='utf-8')
            for phrase in ('only the user runs `gc --apply`', 'user-run `gc --apply`',
                           'only the user runs `prune-test-databases --apply`', 'user-run `prune-test-databases --apply`'):
                self.assertNotIn(phrase, text, path)
            self.assertIn('docs/agent-contract.md', text, path)


if __name__ == '__main__':
    unittest.main()
