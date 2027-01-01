"""The Gentle Shell (Pi) layer: package manifest and its node:test suite."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
PI_TESTS = sorted((ROOT / 'pi/tests').glob('*.test.ts'))


class PiLayerTests(unittest.TestCase):
    def test_manifest_declares_only_existing_extensions(self):
        manifest = json.loads((ROOT / 'package.json').read_text())
        self.assertIn('pi-package', manifest['keywords'])
        self.assertEqual(manifest['pi'], {'extensions': ['./pi/extensions/oasis.ts']})
        self.assertTrue((ROOT / 'pi/extensions/oasis.ts').is_file())
        self.assertFalse((ROOT / 'pi/extensions/odoo19.ts').exists())

    def test_test_summary_reads_only_the_project_log_locations(self):
        # oasis_test_summary hands the checkout's tools/config.py values and the real file system to
        # lib/tools.ts formatBackgroundRun, which decides (behavior in pi/tests/run-logs.test.ts); v0.33.0 S4: the
        # core's tools/test_summary.py reads the logs it accepted.
        source = (ROOT / 'pi/extensions/oasis.ts').read_text()
        [summary] = re.findall(r'name: "oasis_test_summary",.*?\n  \}\);', source, re.S)
        summary = ' '.join(summary.split())
        self.assertIn('const root = await requireRoot(ctx.cwd);', summary)
        self.assertIn('const { config, error } = await projectConfig(root);', summary)
        self.assertIn('pi.exec("python3", ["-I", "-B", TEST_SUMMARY_PY, ...args], { cwd: root, timeout: TOOL_TIMEOUT_MS })',
                      summary)
        self.assertIn('await formatBackgroundRun(params.module, params.output, config, '
                      '{ realpath: realpathSync, summarize }, options, MAX_LINES)', summary)
        self.assertIn('const TEST_SUMMARY_PY = fileURLToPath(new URL("../../tools/test_summary.py", import.meta.url));',
                      source)
        self.assertIn('import { realpathSync } from "node:fs";', source)

    def test_extension_names_its_prompt_section_and_status_message_oasis(self):
        source = (ROOT / 'pi/extensions/oasis.ts').read_text()
        self.assertIn('export default function oasisLayer(pi: ExtensionAPI)', source)
        self.assertIn('sections.oasis = context;', source)
        self.assertIn('`${event.systemPrompt}\\n\\n<oasis>\\n${context}\\n</oasis>`', source)
        self.assertIn('customType: "oasis-status"', source)
        for legacy in ('sections.odoo19', '<odoo19>', '"odoo19-status"', 'odoo19Layer'):
            self.assertNotIn(legacy, source)
        # v0.17.0 S3: `/oasis` is the one command and the oasis_* tools have no aliases.
        self.assertEqual(re.findall(r'pi\.registerCommand\("([^"]+)"', source), ['oasis'])
        self.assertNotIn('aliasOf', source)
        self.assertNotIn('odoo19_', source)
        self.assertNotIn('odoo19', (ROOT / 'pi/lib/activation.ts').read_text())

    def test_agent_overlay_template_lists_only_registered_tools(self):
        overlay = json.loads((ROOT / 'pi/agent-overlays/oasis.json').read_text())
        tools = ['oasis_test_module', 'oasis_test_summary', 'oasis_find_module', 'oasis_model_info',
                 'oasis_view_info', 'oasis_xmlid_info', 'oasis_module_info',
                 'oasis_module_state', 'oasis_lint_module', 'oasis_doctor_environment']
        # The worker also updates modules; verify stays read-only, so it does not get that tool.
        worker = tools[:2] + ['oasis_update_module'] + tools[2:]
        self.assertEqual(overlay, {'gentle-ai-worker': {'add': worker},
                                   'gentle-ai-verify': {'add': tools}})
        for agent, entry in overlay.items():
            self.assertLessEqual(set(entry), {'add', 'remove'}, agent)
            for key, names in entry.items():
                self.assertIsInstance(names, list, f'{agent}.{key}')
                self.assertTrue(all(isinstance(name, str) for name in names), f'{agent}.{key}')
        source = (ROOT / 'pi/extensions/oasis.ts').read_text()
        registered = set(re.findall(r'\bname:\s*"(oasis_[A-Za-z0-9_]+)"', source))
        listed = {name for entry in overlay.values() for names in entry.values() for name in names}
        self.assertTrue(listed)
        self.assertLessEqual(listed, registered, 'overlay names a tool the extension does not register')
        # Active-capable: every registered tool is in the activation table, which the layer activates.
        activation = (ROOT / 'pi/lib/activation.ts').read_text()
        [table] = re.findall(r'OASIS_TOOLS: readonly string\[\] = \[(.*?)\];', activation, re.S)
        active_capable = set(re.findall(r'"([A-Za-z0-9_]+)"', table))
        self.assertEqual(active_capable, registered)
        self.assertLessEqual(listed, active_capable, 'overlay names a tool the layer never activates')
        self.assertNotIn('registerWithAlias', source)
        self.assertEqual(len(re.findall(r'\bpi\.registerTool\(\{\n    name: "oasis_', source)), len(registered))

    def test_session_entries_use_the_public_pi_api_and_their_text_has_no_pi_imports(self):
        # v0.38.0 S9: the action panel is gone; the renderer of the guard's decision record, and of the results the
        # panel left in earlier sessions, stays (drawn in pi/tests/oasis-command.test.ts).
        source = (ROOT / 'pi/extensions/oasis.ts').read_text()
        self.assertIn('pi.registerEntryRenderer(MENU_ENTRY, renderMenuEntry);', source)
        renderer = (ROOT / 'pi/ui/menu-entry.ts').read_text()
        imports = set(re.findall(r'^import .*? from "([^"]+)";$', renderer, re.M | re.S))
        self.assertEqual(imports, {'@earendil-works/pi-coding-agent', '@earendil-works/pi-tui', '../lib/menu.ts'})
        self.assertEqual(re.findall(r' from "([^"]+)";', (ROOT / 'pi/lib/menu.ts').read_text()), [])
        # No agent tool runs the user's menu.
        tools = re.findall(r'pi\.registerTool\(\{.*?\n  \}\);', source, re.S)
        self.assertTrue(tools)
        self.assertFalse([tool for tool in tools if 'menu(' in tool or '"menu"' in tool])

    @unittest.skipUnless(shutil.which('node') and PI_TESTS, 'node or pi tests unavailable')
    def test_node_suite(self):
        result = subprocess.run(['node', '--test', *map(str, PI_TESTS)], cwd=ROOT,
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout[-4000:] + result.stderr[-2000:])


if __name__ == '__main__':
    unittest.main()
