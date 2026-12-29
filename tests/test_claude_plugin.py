"""v0.35.0 S3-S4: the Claude Code adapter, a plugin shipped from this repository with no guard rules of its own.

The repository is a plugin marketplace (.claude-plugin/marketplace.json) whose `oasis` plugin (.claude-plugin/plugin.json)
holds the six odoo-* skills and a PreToolUse hook (hooks/hooks.json) that runs claude/hook.py. The hook asks the core
(`oasis guard check`, `--edit` for a file tool) and passes its decision to Claude Code: a deny and an ask as
`hookSpecificOutput.permissionDecision`, an allow as no output (Claude Code's own permission flow applies). Every
failure is exit 2 with the reason on stderr, which blocks the call.

v0.36.0 S7: the plugin's `bin/oasis`, a relative link to its own entry point, puts `oasis` on the PATH of Claude Code's
Bash tool while the plugin is enabled. The tests run it from a scratch copy laid out as Claude Code's plugin cache, on a
PATH holding no other `oasis`.

The hook runs as a subprocess with a crafted PreToolUse input on stdin. Synthetic projects live in a fresh system temp
directory (git stops below it; HOME and XDG_CONFIG_HOME are scratch), so nothing reads this repository's own
workspace, the user's configuration, ~/.claude or a database. The core failures run a copy of the hook beside a fake
entry point in another scratch directory.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
HOOK = ROOT / 'claude/hook.py'
PLUGIN = ROOT / '.claude-plugin/plugin.json'
MARKETPLACE = ROOT / '.claude-plugin/marketplace.json'
HOOKS = ROOT / 'hooks/hooks.json'
FAILURE = 'oasis guard: Claude Code\'s call was not checked: '
FAILURE_END = ('. Nothing ran: the oasis guard blocks what it cannot decide. Tell the user the guard failed; do not '
               'run it another way.\n')
MODES = ('default', 'plan', 'acceptEdits', 'auto', 'dontAsk', 'bypassPermissions')
EDIT_TOOLS = (('Edit', 'file_path'), ('Write', 'file_path'), ('MultiEdit', 'file_path'),
              ('NotebookEdit', 'notebook_path'))


def scrubbed_env(base: Path) -> dict:
    return {**{key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_', 'CLAUDE'))},
            'HOME': str(base / 'home'), 'XDG_CONFIG_HOME': str(base / 'config'),
            'GIT_CEILING_DIRECTORIES': str(base.parent), 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
            'PYTHONDONTWRITEBYTECODE': '1'}


def skill_names() -> list:
    return sorted(path.name for path in ROOT.glob('odoo-*') if (path / 'SKILL.md').is_file())


class Scratch(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix='oasis-claude-')).resolve()
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.env = scrubbed_env(self.base)
        workspace = (ROOT / 'tests/fixture-workspace.toml').read_text(encoding='utf-8')
        for name in ('home', 'plain', 'config/oasis'):
            (self.base / name).mkdir(parents=True)
        for name, setting in (('shop', 'ask'), ('closed', 'deny')):
            (self.base / name / 'addons/x').mkdir(parents=True)
            (self.base / name / 'addons/x/models.py').write_text('', encoding='utf-8')
            (self.base / name / 'oasis-workspace.toml').write_text(workspace.replace(
                'workspace_version = 3\n', f"workspace_version = 3\n\n[tooling]\nagent_destructive = '{setting}'\n"),
                encoding='utf-8')
            subprocess.run(['git', 'init', '-q', str(self.base / name)], check=True, env=self.env,
                           capture_output=True, timeout=60)

    def event(self, tool, tool_input, cwd='shop', mode='default') -> dict:
        return {'session_id': 's', 'transcript_path': str(self.base / 'home/t.jsonl'), 'cwd': str(self.base / cwd),
                'permission_mode': mode, 'hook_event_name': 'PreToolUse', 'tool_name': tool,
                'tool_input': tool_input, 'tool_use_id': 'toolu_1'}

    def run_hook(self, payload, hook=HOOK):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode('utf-8')
        return subprocess.run([sys.executable, '-I', '-B', str(hook)], input=data, capture_output=True,
                              env=self.env, cwd=self.base / 'plain', timeout=120)

    def core(self, cwd, *args, command=None) -> dict:
        result = subprocess.run([sys.executable, '-B', str(CLI), 'guard', 'check', '--cwd', str(self.base / cwd),
                                 *args], input=command, capture_output=True, text=True, env=self.env,
                                cwd=self.base / 'plain', timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def decided(self, result, decision, reason):
        self.assertEqual((result.returncode, result.stderr), (0, b''))
        self.assertEqual(json.loads(result.stdout), {'hookSpecificOutput': {
            'hookEventName': 'PreToolUse', 'permissionDecision': decision, 'permissionDecisionReason': reason}})
        self.assertTrue(result.stdout.endswith(b'}\n') and result.stdout.count(b'\n') == 1, result.stdout)

    def allowed(self, result):
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b'', b''))

    def failed(self, result, why):
        self.assertEqual((result.returncode, result.stdout), (2, b''), result.stderr)
        self.assertEqual(result.stderr.decode('utf-8'), FAILURE + why + FAILURE_END)


def ask_reason(decision: dict) -> str:
    asks = '; '.join(f"{ask['label']}{ask['why']}" for ask in decision['asks'])
    return f"oasis policy, Tier B ({decision['operation']}): a person confirms it first: {asks}"


class HookDecisionTest(Scratch):
    def test_a_plain_command_prints_nothing_so_claude_codes_own_permission_flow_applies(self):
        self.assertEqual(self.core('shop', '-', command='ls -la')['decision'], 'allow')
        self.allowed(self.run_hook(self.event('Bash', {'command': 'ls -la', 'description': 'list'})))

    def test_a_denied_program_is_a_deny_with_the_cores_reason(self):
        core = self.core('shop', '-', command='psql -l')
        self.assertEqual((core['decision'], core['operation']), ('deny', 'psql'))
        self.decided(self.run_hook(self.event('Bash', {'command': 'psql -l'})), 'deny', core['reason'])

    def test_the_command_reaches_the_core_as_written(self):
        # Standard input, no shell: a command that starts with `-` or holds a line break is the agent's text.
        for command in ('--help', 'echo ok\npsql -l', "psql -c 'select 1' # $(x)"):
            core = self.core('shop', '-', command=command)
            result = self.run_hook(self.event('Bash', {'command': command}))
            if core['decision'] == 'allow':
                self.allowed(result)
            else:
                self.decided(result, core['decision'], core['reason'] if core['decision'] == 'deny'
                             else ask_reason(core))

    def test_a_tier_b_command_is_an_ask_naming_what_the_person_confirms(self):
        command = f"oasis --project {self.base / 'shop'} drop-database cc_dev_old"
        core = self.core('shop', '-', command=command)
        self.assertEqual(core['decision'], 'ask')
        self.decided(self.run_hook(self.event('Bash', {'command': command})), 'ask', ask_reason(core))
        self.assertEqual(ask_reason(core),
                         'oasis policy, Tier B (drop-database): a person confirms it first: drop-database cc_dev_old')

    def test_an_ask_stays_an_ask_in_every_permission_mode(self):
        # L5: Claude Code's mode decides who answers it; the adapter never turns it into an allow or a deny.
        command = 'oasis drop-database cc_dev_old'
        reason = ask_reason(self.core('shop', '-', command=command))
        for mode in MODES:
            with self.subTest(mode=mode):
                self.decided(self.run_hook(self.event('Bash', {'command': command}, mode=mode)), 'ask', reason)

    def test_agent_destructive_deny_is_a_deny(self):
        command = 'oasis drop-database cc_dev_old'
        core = self.core('closed', '-', command=command)
        self.assertEqual((core['decision'], core['note']), ('deny', 'agent_destructive = deny'))
        self.decided(self.run_hook(self.event('Bash', {'command': command}, cwd='closed')), 'deny', core['reason'])

    def test_a_monitor_command_the_bash_monitor_matcher_sends_is_judged_as_a_shell_command(self):
        core = self.core('shop', '-', command='psql -l')
        self.decided(self.run_hook(self.event('Monitor', {'command': 'psql -l', 'description': 'x'})), 'deny',
                     core['reason'])

    def test_each_file_tool_asks_the_core_with_its_path(self):
        setting = self.base / 'shop/oasis-workspace.toml'
        core = self.core('shop/addons', '--edit', str(setting))
        self.assertEqual(core['decision'], 'ask')
        for tool, key in EDIT_TOOLS:
            with self.subTest(tool=tool):
                self.decided(self.run_hook(self.event(tool, {key: str(setting), 'content': 'x'}, cwd='shop/addons')),
                             'ask', ask_reason(core))
                self.allowed(self.run_hook(self.event(tool, {key: str(self.base / 'shop/addons/x/models.py')})))
        self.assertEqual(ask_reason(core), 'oasis policy, Tier B (edit a setting file): a person confirms it first: '
                                           f'editing {setting} (it holds [tooling].agent_destructive)')

    def test_an_edit_of_a_setting_file_under_agent_destructive_deny_is_a_deny(self):
        setting = self.base / 'closed/oasis-workspace.toml'
        core = self.core('closed', '--edit', str(setting))
        self.assertEqual(core['decision'], 'deny')
        self.decided(self.run_hook(self.event('Write', {'file_path': str(setting), 'content': ''}, cwd='closed')),
                     'deny', core['reason'])

    def test_an_edit_ask_stays_an_ask_in_bypass_permissions(self):
        setting = self.base / 'shop/oasis-workspace.toml'
        reason = ask_reason(self.core('shop', '--edit', str(setting)))
        self.decided(self.run_hook(self.event('Edit', {'file_path': str(setting), 'old_string': 'a', 'new_string': 'b'},
                                              mode='bypassPermissions')), 'ask', reason)


class HookFailureTest(Scratch):
    def test_unreadable_input_is_exit_2(self):
        good = self.event('Bash', {'command': 'ls'})
        cases = (
            (b'', 'its input is not a PreToolUse event (not JSON)'),
            (b'{"cwd": ', 'its input is not a PreToolUse event (not JSON)'),
            (b'\xff\xfe', 'its input is not a PreToolUse event (not JSON)'),
            (b'[]', 'its input is not a PreToolUse event (not a JSON object)'),
            ({**good, 'hook_event_name': 'PostToolUse'}, 'its input is not a PreToolUse event (hook_event_name)'),
            ({key: value for key, value in good.items() if key != 'cwd'},
             'its input is not a PreToolUse event (cwd is not an absolute path)'),
            ({**good, 'cwd': 'shop'}, 'its input is not a PreToolUse event (cwd is not an absolute path)'),
            ({**good, 'cwd': '/a\x00b'}, 'its input is not a PreToolUse event (cwd is not an absolute path)'),
            ({**good, 'tool_name': 7}, 'its input is not a PreToolUse event (tool_name)'),
            ({**good, 'tool_input': 'ls'}, 'its input is not a PreToolUse event (tool_input)'),
            ({**good, 'tool_input': {}}, 'Bash has no command'),
            ({**good, 'tool_input': {'command': ['ls']}}, 'Bash has no command'),
            ({**good, 'tool_input': {'command': 'ls \ud800'}}, 'Bash has no command'),
            ({**good, 'tool_name': 'Read', 'tool_input': {'file_path': '/x'}},
             'the tool Read is not one the oasis guard checks'),
            ({**good, 'tool_name': 'mcp__x__bash'}, 'the tool mcp__x__bash is not one the oasis guard checks'),
        )
        for payload, why in cases:
            with self.subTest(payload=payload):
                self.failed(self.run_hook(payload), why)

    def test_a_relative_or_missing_path_is_exit_2(self):
        for tool, key in EDIT_TOOLS:
            for tool_input in ({key: 'shop/oasis-workspace.toml'}, {key: '~/x'}, {key: ''}, {}, {key: None},
                               {key: '/a\x00b'}):
                with self.subTest(tool=tool, tool_input=tool_input):
                    self.failed(self.run_hook(self.event(tool, tool_input)), f'{tool} has no absolute {key}')

    def test_a_notebook_edit_reads_notebook_path_only(self):
        self.failed(self.run_hook(self.event('NotebookEdit', {'file_path': str(self.base / 'shop/n.ipynb')})),
                    'NotebookEdit has no absolute notebook_path')


FAKES = {
    'exits 1': ('import sys\nsys.stderr.write("boom\\n")\nsys.exit(1)\n', '`oasis guard check` exited with 1: boom'),
    'no JSON': ('print("allow")\n', '`oasis guard check` printed no JSON decision'),
    'two lines': ('print("{}")\nprint("{}")\n', '`oasis guard check` printed no JSON decision'),
    'bad decision': ('import json\nprint(json.dumps({"decision": "yes", "reason": "", "operation": None, '
                     '"program": None, "programs": [], "asks": [], "note": None}))\n',
                     '`oasis guard check` printed a decision it does not document'),
    'ask without asks': ('import json\nprint(json.dumps({"decision": "ask", "reason": "r", "operation": "x", '
                         '"program": None, "programs": [], "asks": [], "note": None}))\n',
                         '`oasis guard check` printed a decision it does not document'),
    'too much': ('import sys\nsys.stdout.write("x" * (2 * 1024 * 1024))\n',
                 '`oasis guard check` printed more than 1 MiB on standard output'),
    'timeout': ('import time\ntime.sleep(30)\n', '`oasis guard check` did not answer within 1 s'),
}


class CoreFailureTest(Scratch):
    def plugin(self, fake: str) -> Path:
        root = self.base / 'plugin'
        shutil.rmtree(root, ignore_errors=True)
        (root / 'claude').mkdir(parents=True)
        text = HOOK.read_text(encoding='utf-8')
        self.assertIn('GUARD_TIMEOUT = 10\n', text)
        (root / 'claude/hook.py').write_text(text.replace('GUARD_TIMEOUT = 10\n', 'GUARD_TIMEOUT = 1\n'),
                                             encoding='utf-8')
        (root / 'oasis').write_text(fake, encoding='utf-8')
        return root / 'claude/hook.py'

    def test_every_core_failure_is_exit_2(self):
        for name, (fake, why) in FAKES.items():
            with self.subTest(name):
                hook = self.plugin(fake)
                for tool, tool_input in (('Bash', {'command': 'ls'}),
                                         ('Write', {'file_path': str(self.base / 'shop/x.py'), 'content': ''})):
                    self.failed(self.run_hook(self.event(tool, tool_input), hook=hook), why)

    def test_a_missing_entry_point_is_exit_2(self):
        hook = self.plugin('')
        (hook.parent.parent / 'oasis').unlink()
        result = self.run_hook(self.event('Bash', {'command': 'ls'}), hook=hook)
        self.assertEqual((result.returncode, result.stdout), (2, b''))
        self.assertTrue(result.stderr.decode().startswith(FAILURE + '`oasis guard check` exited with 2'),
                        result.stderr)

    def test_the_core_gets_the_cwd_and_the_command_on_standard_input(self):
        hook = self.plugin('import json, sys\nprint(json.dumps({"decision": "deny", "reason": json.dumps('
                           '[sys.argv[1:], sys.stdin.read()]), "operation": "psql", "program": "psql", '
                           '"programs": ["psql"], "asks": [], "note": None}))\n')
        cwd = str(self.base / 'shop')
        self.decided(self.run_hook(self.event('Bash', {'command': '-x\n'}), hook=hook), 'deny',
                     json.dumps([['guard', 'check', '--cwd', cwd, '-'], '-x\n']))
        path = str(self.base / 'shop/oasis-workspace.toml')
        self.decided(self.run_hook(self.event('Edit', {'file_path': path}), hook=hook), 'deny',
                     json.dumps([['guard', 'check', '--cwd', cwd, '--edit', path], '']))


class PluginCommandTest(Scratch):
    """v0.36.0 S7: `oasis` on the PATH runs the plugin's own copy of the bundle."""

    def setUp(self):
        super().setUp()
        self.plugin = self.base / 'home/.claude/plugins/cache/oasis/oasis/0.36.0'
        for name in ('oasis', 'tools', 'bin'):
            source = ROOT / name
            if source.is_dir() and not source.is_symlink():
                shutil.copytree(source, self.plugin / name, symlinks=True)
            else:
                self.plugin.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, self.plugin / name, follow_symlinks=False)
        # The user's PATH entries first, as Claude Code puts a plugin's bin/ after them; none holds another oasis.
        entries = [entry for entry in os.environ.get('PATH', '').split(os.pathsep)
                   if entry and not os.path.lexists(os.path.join(entry, 'oasis'))]
        self.env['PATH'] = os.pathsep.join([*entries, str(self.plugin / 'bin')])

    def shell(self, command, cwd='plain'):
        result = subprocess.run(['bash', '-c', command], capture_output=True, text=True, env=self.env,
                                cwd=self.base / cwd, timeout=60)
        return result.returncode, result.stdout, result.stderr

    def test_bin_oasis_is_a_relative_link_to_the_entry_point(self):
        self.assertEqual(sorted(os.listdir(ROOT / 'bin')), ['oasis'])
        self.assertTrue((ROOT / 'bin/oasis').is_symlink())
        self.assertEqual(os.readlink(ROOT / 'bin/oasis'), '../oasis')
        self.assertEqual((ROOT / 'bin/oasis').resolve(), CLI)
        self.assertTrue(os.access(CLI, os.X_OK))

    def test_oasis_on_the_path_runs_the_plugins_copy_and_names_a_command_that_works(self):
        entry = self.plugin / 'oasis'
        self.assertEqual(self.shell('command -v oasis'), (0, f"{self.plugin / 'bin/oasis'}\n", ''))
        usage = f'Usage: {entry} doctor [--environment [--quick|--full]]\n'
        # OASIS_ENTRYPOINT, which a usage line names, is the copy's entry point through the link, and it runs.
        self.assertEqual(self.shell('oasis doctor --bogus'), (2, '', usage))
        self.assertEqual(self.shell(f'{entry} doctor --bogus'), (2, '', usage))
        # A printed command names `oasis`, which this PATH runs.
        code, out, err = self.shell('oasis --project . doctor --bogus')
        fix = f"oasis --project {self.base / 'plain'} doctor --bogus"
        self.assertEqual((code, out, err), (2, '', 'ERROR: --project requires an absolute existing project '
                                                   f'directory.\nfix: {fix}\n'))
        self.assertEqual(self.shell(fix), (2, '', usage))

    def test_the_guard_asks_for_a_tier_b_command_by_the_bare_word_and_by_the_plugin_path(self):
        for program in ('oasis', str(self.plugin / 'bin/oasis'), str(self.plugin / 'oasis'), str(ROOT / 'bin/oasis')):
            command = f'{program} drop-database cc_dev_old'
            with self.subTest(command=command):
                core = self.core('shop', '-', command=command)
                self.assertEqual((core['decision'], core['operation']), ('ask', 'drop-database'))
                self.decided(self.run_hook(self.event('Bash', {'command': command})), 'ask', ask_reason(core))


class ManifestTest(unittest.TestCase):
    def test_the_plugin_manifest_names_oasis_at_the_package_version(self):
        plugin = json.loads(PLUGIN.read_text(encoding='utf-8'))
        version = json.loads((ROOT / 'package.json').read_text(encoding='utf-8'))['version']
        self.assertEqual((plugin['name'], plugin['version']), ('oasis', version))
        self.assertNotIn('hooks', plugin)  # hooks/hooks.json loads by default; naming it again would load it twice

    def test_the_plugin_exposes_the_six_skills_at_the_repository_root(self):
        plugin = json.loads(PLUGIN.read_text(encoding='utf-8'))
        self.assertEqual(len(skill_names()), 6)
        self.assertEqual(plugin['skills'], [f'./{name}' for name in skill_names()])
        for path in plugin['skills']:
            resolved = (ROOT / path).resolve()
            self.assertTrue(resolved.is_relative_to(ROOT) and (resolved / 'SKILL.md').is_file(), path)

    def test_the_marketplace_serves_the_plugin_from_the_repository_root(self):
        marketplace = json.loads(MARKETPLACE.read_text(encoding='utf-8'))
        self.assertEqual(marketplace['name'], 'oasis')
        self.assertEqual([(entry['name'], entry['source']) for entry in marketplace['plugins']], [('oasis', './')])

    def test_the_hook_runs_the_adapter_with_no_shell_and_blocks_on_failure(self):
        hooks = json.loads(HOOKS.read_text(encoding='utf-8'))
        self.assertEqual(list(hooks), ['hooks'])
        entries = hooks['hooks']['PreToolUse']
        self.assertEqual(list(hooks['hooks']), ['PreToolUse'])
        self.assertEqual([entry['matcher'] for entry in entries], ['Bash|Monitor', 'Edit|Write|MultiEdit|NotebookEdit'])
        for entry in entries:
            self.assertEqual(len(entry['hooks']), 1)
            hook = entry['hooks'][0]
            self.assertEqual({key: hook[key] for key in ('type', 'command', 'args', 'onFailure')},
                             {'type': 'command', 'command': 'python3',
                              'args': ['-I', '-B', '${CLAUDE_PLUGIN_ROOT}/claude/hook.py'], 'onFailure': 'block'})
            self.assertGreater(hook['timeout'], 10)  # above the hook's own 10 s for the core
        self.assertTrue(HOOK.is_file())

    @unittest.skipUnless(shutil.which('claude'), 'the claude binary is not installed')
    def test_claude_plugin_validate_strict_passes(self):
        scratch = Path(tempfile.mkdtemp(prefix='oasis-claude-validate-'))
        self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
        env = {**{key: value for key, value in os.environ.items() if not key.startswith('CLAUDE')},
               'HOME': str(scratch), 'CLAUDE_CONFIG_DIR': str(scratch / 'claude'), 'DISABLE_AUTOUPDATER': '1'}
        result = subprocess.run(['claude', 'plugin', 'validate', '--strict', str(ROOT)], capture_output=True,
                                text=True, env=env, cwd=scratch, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
