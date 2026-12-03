"""oasis scaffold <name> [--path <addons path>] (v0.24.0 S4), with the lifecycle fakes and a fake of Odoo's
`odoo-bin scaffold` that writes a template-like module."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_lifecycle as lifecycle

ROOT = Path(__file__).resolve().parents[1]

# A template-like manifest as odoo/cli/scaffold.py renders its default template (both series: `'version': '0.1'`,
# a trailing newline after the rendered text); synthetic, not Odoo's text.
MANIFEST = '''{
    'name': "%s",

    'summary': "One line",

    # 'version' is set below
    'author': "My Company",
    'category': 'Uncategorized',
    'version': '0.1',

    'depends': ['base'],
    'data': [
        'views/views.xml',
    ],
}
'''
MODELS = '# from odoo import models, fields, api\n\n'
VIEWS = '<odoo>\n</odoo>\n'

# What the fake writes: odoo-bin scaffold <name> <dest> renders <dest>/<name>/... (FAKE_SCAFFOLD selects a failure).
SCAFFOLD = '''\
import json
import os
from pathlib import Path
import signal
import sys

Path(os.environ['FAKE_LOG'] + '.scaffold').write_text(json.dumps(sys.argv[1:]))
name, dest = sys.argv[3], sys.argv[4]
mode = os.environ.get('FAKE_SCAFFOLD', '')
if mode == 'early':
    print('cannot render', file=sys.stderr)
    sys.exit(1)
module = Path(dest) / name
(module / 'models').mkdir(parents=True)
(module / '__init__.py').write_text('from . import models\\n')
if mode == 'partial':
    print('render failed', file=sys.stderr)
    sys.exit(3)
if mode == 'terminate':
    os.kill(os.getppid(), signal.SIGTERM)
    sys.exit(1)
manifest = %r %% name
if mode == 'no-version':
    manifest = manifest.replace("    'version': '0.1',\\n", '')
(module / '__manifest__.py').write_text(manifest)
(module / 'models/models.py').write_text(%r)
(module / 'views').mkdir()
(module / 'views/views.xml').write_text(%r)
print('scaffold output')
''' % (MANIFEST, MODELS, VIEWS)


class ScaffoldTests(unittest.TestCase):
    setUp_lifecycle = lifecycle.LifecycleTests.setUp

    def setUp(self):
        self.setUp_lifecycle()
        self.odoo_bin = self.source / 'odoo-bin'
        fake = self.root.parent / 'fake_odoo_scaffold.py'
        fake.write_text(SCAFFOLD)
        # Every call of the environment's Python is recorded, --version included: a refusal runs nothing.
        self.calls = Path(str(self.commands) + '.python')
        self.python.write_text(self.python.read_text().replace(
            '#!/bin/sh\n', '#!/bin/sh\nprintf "%s\\n" "$*" >> "$FAKE_LOG.python"\n', 1).replace(
            'if [ "$2" = "shell" ]; then cat; fi\n',
            f'if [ "$2" = "scaffold" ]; then exec "{sys.executable}" -I -B "{fake}" "$@"; fi\n'))
        self.argv_file = Path(str(self.commands) + '.scaffold')

    def invoke(self, *args, cwd=None):
        return subprocess.run(lifecycle.oasis_argv(self.root, 'scaffold', *args), text=True, cwd=cwd or self.root,
                              env=self.env, capture_output=True)

    def snapshot(self):
        tree = {}
        # The fakes' own logs (commands.log*) are not the tool's writes; refused() checks them apart.
        for path in sorted(self.root.rglob('*')):
            key = str(path.relative_to(self.root))
            if key.startswith('commands.log'):
                continue
            tree[key] = (('link', os.readlink(path)) if path.is_symlink() else 'dir' if path.is_dir()
                         else path.read_bytes())
        return tree

    def usage(self):
        return f'Usage: {ROOT / "oasis"} scaffold <name> [--path <addons path>]\n'

    def several(self, paths="['addons', 'extra addons']"):
        lifecycle.write_config(self.root, lifecycle.WORKSPACE + f'addons_paths = {paths}\n')
        for name in ('addons', 'extra addons'):
            (self.root / name).mkdir()

    def refused(self, args, stderr, cwd=None):
        before = self.snapshot()
        result = self.invoke(*args, cwd=cwd)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', stderr))
        self.assertEqual(self.snapshot(), before)
        for path in (self.commands, self.calls, self.argv_file):
            self.assertFalse(path.exists(), path)

    def created(self, module, series):
        manifest = (module / '__manifest__.py').read_text()
        self.assertEqual(manifest, MANIFEST.replace("'version': '0.1'", f"'version': '{series}.1.0.0'")
                         % module.name)
        self.assertEqual((module / 'models/models.py').read_text(), MODELS)
        self.assertEqual((module / 'views/views.xml').read_text(), VIEWS)
        self.assertEqual((module / '__init__.py').read_text(), 'from . import models\n')

    def created_with_one_addons_path(self, series):
        name = 'coffee_shop'
        result = self.invoke(name)
        module = self.root / name
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'scaffold output\nModule created: {module} (version {series}.1.0.0)\n', ''))
        # Odoo's own command, run by the environment's Python: odoo-bin scaffold <name> <addons path>.
        self.assertEqual(json.loads(self.argv_file.read_text()),
                         [str(self.odoo_bin), 'scaffold', name, str(self.root)])
        self.assertEqual(self.calls.read_text().splitlines(),
                         [f'{self.odoo_bin} --version', f'{self.odoo_bin} scaffold {name} {self.root}'])
        self.created(module, series)

    def test_one_addons_path_creates_the_module_with_the_19_0_version(self):
        self.created_with_one_addons_path('19.0')

    def test_one_addons_path_creates_the_module_with_the_15_0_version(self):
        lifecycle.use_odoo_15(self)
        self.created_with_one_addons_path('15.0')

    def test_path_selects_one_of_several_addons_paths(self):
        self.several()
        extra = self.root / 'extra addons'
        for given, cwd in (('extra addons', None), (str(extra), None), ('extra addons/', self.root.parent),
                           ('./extra addons', None)):
            with self.subTest(given=given):
                result = self.invoke('--path', given, 'coffee_shop', cwd=cwd)
                module = extra / 'coffee_shop'
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, f'scaffold output\nModule created: {module} (version 19.0.1.0.0)\n', ''))
                self.assertEqual(json.loads(self.argv_file.read_text()),
                                 [str(self.odoo_bin), 'scaffold', 'coffee_shop', str(extra)])
                self.created(module, '19.0')
                self.assertFalse((self.root / 'addons/coffee_shop').exists())
                # A second run finds the directory and refuses it.
                self.refused_after_success(given, module, cwd)

    def refused_after_success(self, given, module, cwd):
        for path in (self.commands, self.calls, self.argv_file):
            path.unlink()
        self.refused(('coffee_shop', '--path', given), f'Module path already exists: {module}\n', cwd=cwd)
        shutil.rmtree(module)

    def test_path_names_the_only_addons_path(self):
        result = self.invoke('coffee_shop', '--path', '.')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.created(self.root / 'coffee_shop', '19.0')

    def test_an_invalid_name_is_refused_before_anything(self):
        for name in ('Coffee', '1coffee', '_coffee', 'coffee-shop', 'coffee shop', 'café', 'coffee/x', '..',
                     'coffee.shop'):
            with self.subTest(name=name):
                self.refused((name,), f'Invalid module name: {name}; use a lowercase letter, then lowercase '
                                      'letters, digits or underscores (^[a-z][a-z0-9_]*$).\n')

    def test_an_existing_directory_or_file_is_refused(self):
        (self.root / 'notes').write_text('x')
        for name in ('coffee', 'dev', 'notes'):
            with self.subTest(name=name):
                self.refused((name,), f'Module path already exists: {self.root / name}\n')
        (self.root / 'linked').symlink_to(self.root / 'missing')
        self.refused(('linked',), f'Module path already exists: {self.root / "linked"}\n')

    def test_a_path_that_is_not_an_addons_path_is_refused(self):
        self.several()
        (self.root / 'other').mkdir()
        listed = f'{self.root / "addons"}, {self.root / "extra addons"}'
        for given in ('other', str(self.root), 'addons/coffee', '/nonexistent', '../a project/addonsx'):
            with self.subTest(given=given):
                self.refused(('coffee_shop', '--path', given),
                             f'--path {given} is not an addons path of this checkout; use one of: {listed}\n')

    def test_several_addons_paths_need_path(self):
        self.several()
        self.refused(('coffee_shop',), 'This checkout has several addons paths; pass --path with one of: '
                                       f'{self.root / "addons"}, {self.root / "extra addons"}\n')

    def test_an_addons_path_that_is_not_a_directory_is_refused(self):
        lifecycle.write_config(self.root, lifecycle.WORKSPACE + "addons_paths = ['addons']\n")
        self.refused(('coffee_shop',), f'Addons path is not a directory: {self.root / "addons"}\n')

    def test_wrong_arguments_print_the_usage(self):
        for args in ((), ('--path',), ('coffee_shop', '--path'), ('coffee_shop', '--path', ''),
                     ('coffee_shop', 'other'), ('coffee_shop', '--path=.'), ('coffee_shop', '--path', '.', '--path',
                                                                                '.'),
                     ('--help', 'coffee_shop'), ('-t', 'theme'), ('coffee_shop', '-h')):
            with self.subTest(args=args):
                self.refused(args, self.usage())

    def test_help(self):
        result = self.invoke('--help')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(result.stdout.startswith(self.usage()), result.stdout)
        for text in ('odoo-bin scaffold', "environment's Python", '<series>.1.0.0', 'several addons paths',
                     'checkout root', '^[a-z][a-z0-9_]*$', 'exit 2', "odoo-bin's", 'removed'):
            with self.subTest(text=text):
                self.assertIn(text, result.stdout)
        for path in (self.commands, self.calls, self.argv_file):
            self.assertFalse(path.exists(), path)

    def test_a_wrong_runtime_refuses_before_odoo_bin_scaffold(self):
        self.python.write_text(self.python.read_text().replace('Odoo Server 19.0', 'Odoo Server 15.0'))
        before = self.snapshot()
        result = self.invoke('coffee_shop')
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.startswith('Odoo runtime 19.0 is required; '), result.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.argv_file.exists())

    def test_a_failed_odoo_bin_leaves_no_module_and_keeps_its_status(self):
        module = self.root / 'coffee_shop'
        for mode, code, odoo_stderr in (('partial', 3, 'render failed\n'), ('early', 1, 'cannot render\n')):
            with self.subTest(mode=mode):
                self.env['FAKE_SCAFFOLD'] = mode
                before = self.snapshot()
                result = self.invoke('coffee_shop')
                after = (f'removed {module}' if mode == 'partial' else 'nothing was created')
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (code, '', f'{odoo_stderr}odoo-bin scaffold failed (exit {code}); {after}.\n'))
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(json.loads(self.argv_file.read_text()),
                                 [str(self.odoo_bin), 'scaffold', 'coffee_shop', str(self.root)])

    def test_a_template_without_one_version_entry_is_removed(self):
        self.env['FAKE_SCAFFOLD'] = 'no-version'
        module = self.root / 'coffee_shop'
        result = self.invoke('coffee_shop')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, 'scaffold output\n', (
            f"Cannot set the version in {module / '__manifest__.py'}: it has no single 'version' entry; "
            f'removed {module}.\n')))
        self.assertFalse(os.path.lexists(module))

    def test_an_interruption_removes_the_module(self):
        self.env['FAKE_SCAFFOLD'] = 'terminate'
        module = self.root / 'coffee_shop'
        result = self.invoke('coffee_shop')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (143, '', f'Interrupted: removed {module}.\n'))
        self.assertFalse(os.path.lexists(module))

    def test_scaffold_is_a_tier_a_command_with_its_docs(self):
        import test_policy
        rows = {row['operation']: row for row in test_policy.policy.operations()}
        self.assertEqual([operation for operation in rows if operation.split()[0] == 'scaffold'], ['scaffold'])
        row = rows['scaffold']
        self.assertEqual((row['tier'], row['kind'], row['confirm'], row['example']),
                         ('A', 'oasis', None, 'oasis --project /p scaffold coffee_shop'))
        self.assertIn('(scaffold.md)', (ROOT / 'docs/README.md').read_text(encoding='utf-8'))
        doc = (ROOT / 'docs/scaffold.md').read_text(encoding='utf-8')
        for message in ('Invalid module name: <name>', 'Module path already exists: <path>',
                        'is not an addons path of this checkout; use one of:',
                        'This checkout has several addons paths; pass --path with one of:',
                        'Addons path is not a directory: <path>', 'odoo-bin scaffold failed (exit <code>)'):
            self.assertIn(message, doc)


if __name__ == '__main__':
    unittest.main()
