"""v0.27.0 S3: one shared usage helper. The Python tools that print a usage line (find_module, lint_module, model_info,
module_info, worktree_init, xml_info) build it with tools/config.py usage(), not with a copy of their own; the line they
print is unchanged (tests/test_cli_usage.py runs every command through the entry point). v0.28.0 S1: each calls it
through one local wrapper, and every tool here and recipe_module.py loads its siblings with the two lines of
tools/siblings.py's docstring."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import ast
import os
from pathlib import Path
import subprocess
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
USERS = ('find_module', 'lint_module', 'model_info', 'module_info', 'worktree_init', 'xml_info')
PRINT_USAGE = ("import importlib.util, sys\n"
               "spec = importlib.util.spec_from_file_location('oasis_config', sys.argv[1])\n"
               "spec.loader.exec_module(config := importlib.util.module_from_spec(spec))\n"
               "print(config.usage(sys.argv[2]))\n")


class SharedUsageTests(unittest.TestCase):
    def usage(self, line, entrypoint=None):
        env = {key: value for key, value in os.environ.items() if key != 'OASIS_ENTRYPOINT'}
        if entrypoint is not None:
            env['OASIS_ENTRYPOINT'] = entrypoint
        return subprocess.run([sys.executable, '-I', '-B', '-c', PRINT_USAGE, str(TOOLS / 'config.py'), line],
                              capture_output=True, text=True, env=env)

    def test_the_usage_line_names_the_entry_point_then_the_command(self):
        for entrypoint, name in ((None, 'oasis'), ('', 'oasis'), ('/opt/project/oasis', '/opt/project/oasis')):
            with self.subTest(entrypoint=entrypoint):
                result = self.usage('find-module [--limit <n>] [--] <word>...', entrypoint)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, f'Usage: {name} find-module [--limit <n>] [--] <word>...\n', ''))

    def test_the_tools_use_the_shared_helper_instead_of_a_copy(self):
        for name in USERS:
            with self.subTest(tool=name):
                source = (TOOLS / f'{name}.py').read_text()
                functions = [node.name for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef)]
                self.assertNotIn('usage', functions)
                self.assertNotIn("f'Usage: ", source)
                self.assertIn(".usage(", source)

    def test_each_tool_calls_the_helper_through_one_local_wrapper(self):
        for name in USERS:
            with self.subTest(tool=name):
                tree = ast.parse((TOOLS / f'{name}.py').read_text())
                functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
                holders = [function.name for function in functions for node in ast.walk(function)
                           if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                           and node.func.attr == 'usage']
                self.assertEqual(holders, ['usage_line'])
                callers = {function.name for function in functions for node in ast.walk(function)
                           if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                           and node.func.id == 'usage_line'}
                self.assertIn('main', callers)

    def test_the_tools_load_their_siblings_as_siblings_py_documents(self):
        idiom = [line.strip() for line in (TOOLS / 'siblings.py').read_text().splitlines()
                 if line.startswith('    _spec')]
        self.assertEqual(len(idiom), 2)
        for name in (*USERS, 'recipe_module'):
            with self.subTest(tool=name):
                lines = [line for line in (TOOLS / f'{name}.py').read_text().splitlines()
                         if line.startswith('_spec')]
                self.assertEqual(lines, idiom, f'tools/{name}.py must load its siblings with exactly these lines of '
                                               'tools/siblings.py\'s docstring, unindented:\n' + '\n'.join(idiom))


if __name__ == '__main__':
    unittest.main()
