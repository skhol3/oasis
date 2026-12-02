"""tools/dependencies.py: what the environment is missing, by distribution name (v0.22.0 S6).

The helper runs with the environment's Python (`<env>/bin/python -I -B dependencies.py ...`, as
tools/environment_checks.sh runs it). Each test makes a real environment with `python3 -m venv --without-pip` in
a fresh temporary directory: its metadata is empty, so every name is missing until a test adds a .dist-info
directory to its site-packages. Sources, requirement files and manifests are synthetic.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import ast
import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
HELPER = TOOLS / 'dependencies.py'
AGAIN = "oasis --project '/w/a project' doctor --environment"


def load():
    spec = importlib.util.spec_from_file_location('oasis_dependencies', HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DependenciesTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='oasis-dependencies-')
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name)
        self.environment(sys.executable)
        self.source = self.tmp / 'source'
        self.source.mkdir()
        self.requirements = self.tmp / 'requirements'
        self.requirements.mkdir()
        self.addons = self.tmp / 'addons'
        self.addons.mkdir()
        self.bindir = self.tmp / 'bin'
        self.bindir.mkdir()

    def environment(self, python):
        """A new empty environment of that Python (a real venv without pip)."""
        self.env = self.tmp / 'env'
        subprocess.run([python, '-m', 'venv', '--clear', '--without-pip', str(self.env)], check=True)
        self.python = self.env / 'bin/python'
        self.site = Path(subprocess.run([str(self.python), '-I', '-c', 'import sysconfig; print(sysconfig.get_paths()["purelib"])'],
                                        check=True, text=True, capture_output=True).stdout.strip())

    def manifest(self, module, text, name='__manifest__.py'):
        (self.addons / module).mkdir(exist_ok=True)
        (self.addons / module / name).write_text(text)

    def installed(self, directory, name=None):
        """A fake installed distribution: a .dist-info directory, with METADATA naming it when name is given."""
        path = Path(self.site) / directory
        path.mkdir()
        if name:
            (path / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n')

    def run_helper(self, *extra, names=('__manifest__.py',), markers=True):
        args = [str(self.python), '-I', '-B', str(HELPER), '--environment', str(self.env), '--again', AGAIN,
                '--odoo-requirements', str(self.source / 'requirements.txt'),
                '--project-requirements', str(self.requirements), '--addons', str(self.addons)]
        for name in names:
            args += ['--manifest-name', name]
        if markers:
            args.append('--manifest-markers')
        result = subprocess.run([*args, *extra], text=True, capture_output=True, cwd=self.tmp,
                                env={'PATH': f'{self.bindir}:/usr/bin:/bin', 'LC_ALL': 'C.UTF-8'})
        return result.returncode, result.stdout, result.stderr

    def fix(self, names):
        python = shlex.quote(str(self.python))
        listed = ' '.join(names)
        return (f'  fix: install the Python distributions above into {self.env} with your own tool, for example '
                f'uv pip install --python {python} {listed} or {python} -m pip install {listed}; then run {AGAIN}\n')

    def test_an_empty_environment_misses_every_name_with_where_it_is_required(self):
        # Odoo's requirements.txt with its environment markers evaluated for the environment's Python (versions are
        # not compared, S5), the project's runtime.in and dev.in with what they include, and the modules'
        # external_dependencies (python and bin); a name required in several places is one line naming each.
        (self.source / 'requirements.txt').write_text(
            "Babel==2.9.1 ; python_version < '3.11'  # (Jammy)\n"
            "Babel==2.17.0 ; python_version >= '3.11'\n"
            "lxml==5.2.1; python_version >= '3.8' and sys_platform != 'win32'\n"
            "pypiwin32 ; sys_platform == 'win32'\n"
            "old-only==1.0 ; python_version < '3.0'\n"
            "pytz  # no version pinning\n\n# a comment\n")
        (self.requirements / 'runtime.in').write_text(
            f'# Written by oasis setup\n-r {self.source}/requirements.txt\n-r ../extra.txt\n')
        (self.tmp / 'extra.txt').write_text('requests>=2\nlxml\n')
        (self.requirements / 'dev.in').write_text('-c runtime.txt\n-r runtime.in\npylint\nwebsocket-client\n')
        self.manifest('coffee', "{'name': 'Coffee', 'external_dependencies': "
                                "{'python': ['lxml', 'zeep'], 'bin': ['wkhtmltopdf-oasis-test']}}\n")
        self.manifest('tea', "{'name': 'Tea', 'external_dependencies': {'python': ['zeep']}}\n")
        (self.addons / 'notamodule').mkdir()
        code, stdout, stderr = self.run_helper()
        extra, dev = self.tmp / 'extra.txt', self.requirements / 'dev.in'
        self.assertEqual((code, stderr), (1, ''))
        self.assertEqual(stdout, (
            'FAIL missing_dependencies=8\n'
            '  missing: Babel (requirements.txt)\n'
            f'  missing: lxml (requirements.txt, {extra}, coffee manifest)\n'
            '  missing: pytz (requirements.txt)\n'
            f'  missing: requests ({extra})\n'
            f'  missing: pylint ({dev})\n'
            f'  missing: websocket-client ({dev})\n'
            '  missing: zeep (coffee manifest, tea manifest)\n'
            + self.fix(['Babel', 'lxml', 'pytz', 'requests', 'pylint', 'websocket-client', 'zeep'])
            + '  missing_bin: wkhtmltopdf-oasis-test (coffee manifest)\n'
            f'  fix: install wkhtmltopdf-oasis-test with the system package manager, then run {AGAIN}\n'))

    def test_installed_distributions_are_found_by_normalized_name(self):
        # PEP 503 names on both sides; a .dist-info without METADATA counts by its directory name (the way the
        # helper finds distributions on a Python without importlib.metadata, 3.7).
        (self.source / 'requirements.txt').write_text(
            "Python-Dateutil==2.8.2 ; python_version >= '3.0'\nzope_event\npyusb==1.2.1\n")
        self.manifest('coffee', "{'external_dependencies': {'python': ['websocket-client'], 'bin': ['wkhtml-oasis']}}")
        self.installed('python_dateutil-2.8.2.dist-info', 'python-dateutil')
        self.installed('zope.event-5.0.dist-info', 'zope.event')
        self.installed('pyusb-1.2.1.dist-info')
        code, stdout, _stderr = self.run_helper()
        self.assertEqual((code, stdout.splitlines()[:2]), (1, ['FAIL missing_dependencies=2',
                                                              '  missing: websocket-client (coffee manifest)']))
        self.installed('websocket_client-1.8.0.dist-info', 'websocket_client')
        program = self.bindir / 'wkhtml-oasis'
        program.write_text('#!/bin/sh\n')
        # Not executable: not found, as Odoo's find_in_path (shutil.which on PATH) does not find it either.
        self.assertEqual(self.run_helper()[:2], (1, (
            'FAIL missing_dependencies=1\n  missing_bin: wkhtml-oasis (coffee manifest)\n'
            f'  fix: install wkhtml-oasis with the system package manager, then run {AGAIN}\n')))
        program.chmod(0o755)
        self.assertEqual(self.run_helper(), (0, 'PASS dependencies\n', ''))

    def test_manifest_entries_follow_the_series(self):
        # 19.0 (manifest_python_markers) skips an entry whose marker does not match; 15.0 requires it as written.
        # Both accept an entry that names an importable module (Odoo imports it); only the manifest names of the
        # series are read (15.0 also __openerp__.py).
        self.manifest('coffee', "{'external_dependencies': {'python': [\"pywin-oasis ; sys_platform == 'win32'\", "
                                "'json', 'xml.dom', 'nosuchmodule_oasis.sub']}}")
        self.manifest('legacy', "{'external_dependencies': {'python': ['legacy-oasis']}}", name='__openerp__.py')
        code, stdout, _stderr = self.run_helper()
        self.assertEqual((code, stdout.splitlines()[:2]), (1, [
            'FAIL missing_dependencies=1', '  missing: nosuchmodule_oasis.sub (coffee manifest)']))
        code, stdout, _stderr = self.run_helper(names=('__manifest__.py', '__openerp__.py'), markers=False)
        self.assertEqual((code, stdout.splitlines()[:4]), (1, [
            'FAIL missing_dependencies=3', '  missing: pywin-oasis (coffee manifest)',
            '  missing: nosuchmodule_oasis.sub (coffee manifest)', '  missing: legacy-oasis (legacy manifest)']))

    def test_a_project_requirement_is_a_distribution_name_and_a_manifest_entry_is_checked_as_odoo_does(self):
        # v0.23.0 S5 (field, 15.0): the project's requirements-extra.txt asks for suds-community while the environment
        # holds the distribution suds 1.2.0 (the same code under another name). Odoo reads no requirement file: pip
        # and uv install suds-community from it (the project's lock pins suds-community==1.2.0), so doctor names it,
        # with the file. The module's own entry, 'suds', is what Odoo checks, and both series accept it with either
        # distribution: 15.0 by pkg_resources.get_distribution('suds') or, failing that, import_module('suds'); 19.0
        # by importlib.metadata.version('suds') or the same import fallback.
        extra = self.tmp / 'requirements-extra.txt'
        extra.write_text('suds-community      # oa_l10n_ec_edi: suds\n')
        (self.requirements / 'runtime.in').write_text('-r ../requirements-extra.txt\n')
        self.manifest('oa_l10n_ec_edi', "{'external_dependencies': {'python': ['suds']}}\n")
        series = {'19.0': {}, '15.0': {'names': ('__manifest__.py', '__openerp__.py'), 'markers': False}}

        def holding(directory, name):
            self.environment(sys.executable)
            self.installed(directory, name)
            (Path(self.site) / 'suds').mkdir()
            (Path(self.site) / 'suds' / '__init__.py').write_text('')

        holding('suds-1.2.0.dist-info', 'suds')
        for label, options in series.items():
            with self.subTest(series=label, installed='suds'):
                self.assertEqual(self.run_helper(**options), (1, (
                    f'FAIL missing_dependencies=1\n  missing: suds-community ({extra})\n'
                    + self.fix(['suds-community'])), ''))
        # Without the project's line nothing is missing: the manifest's 'suds' is found by distribution name.
        (self.requirements / 'runtime.in').write_text('')
        for label, options in series.items():
            with self.subTest(series=label, installed='suds', requirement=None):
                self.assertEqual(self.run_helper(**options), (0, 'PASS dependencies\n', ''))
        # suds-community installed: the project's line is satisfied and the manifest's 'suds' passes by import.
        (self.requirements / 'runtime.in').write_text('-r ../requirements-extra.txt\n')
        holding('suds_community-1.2.0.dist-info', 'suds-community')
        for label, options in series.items():
            with self.subTest(series=label, installed='suds-community'):
                self.assertEqual(self.run_helper(**options), (0, 'PASS dependencies\n', ''))

    def test_nothing_is_imported_or_executed(self):
        # Manifests are read with ast.literal_eval and module entries located without importing them.
        marker = self.tmp / 'executed'
        self.manifest('coffee', f"{{'name': __import__('pathlib').Path({str(marker)!r}).write_text('x')}}\n")
        package = Path(self.site) / 'oasisprobe'
        package.mkdir()
        (package / '__init__.py').write_text(f"open({str(marker)!r}, 'w').close()\n")
        (package / 'sub.py').write_text(f"open({str(marker)!r}, 'w').close()\n")
        self.manifest('tea', "{'external_dependencies': {'python': ['oasisprobe', 'oasisprobe.sub']}}")
        self.assertEqual(self.run_helper(), (0, 'PASS dependencies\n', ''))
        self.assertFalse(marker.exists())

    def test_missing_files_and_unreadable_manifests_are_left_out(self):
        # No requirements.txt, no runtime.in or dev.in, a manifest that is not a literal: nothing to check.
        self.manifest('coffee', '')
        self.manifest('tea', "{'external_dependencies': ['not', 'a', 'dict']}")
        self.manifest('mate', "{'external_dependencies': {'python': 'lxml', 'bin': [1]}}")
        self.assertEqual(self.run_helper(), (0, 'PASS dependencies\n', ''))

    def test_markers_are_evaluated_as_pep_508_says(self):
        dependencies = load()
        values = {**dependencies.marker_environment(), 'python_version': '3.9', 'python_full_version': '3.9.18',
                  'sys_platform': 'linux', 'platform_system': 'Linux', 'os_name': 'posix'}
        for marker, expected in (
                ("python_version > '3.7' and python_version <= '3.9'", True),
                ("sys_platform != 'win32' and python_version == '3.10'", False),
                ("python_version >= '3.12' or (sys_platform == 'linux' and python_version < '3.10')", True),
                ('python_version == "3.9"', True), ("python_version == '3.9.0'", True),
                ("python_full_version == '3.9.*'", True), ("python_full_version != '3.9.*'", False),
                ("python_version ~= '3.8'", True), ("python_full_version ~= '3.8.1'", False),
                ("'linux' in sys_platform", True), ("'win' not in sys_platform", True),
                ("platform_system == 'Windows'", False), ("'3.10' > python_version", True),
                ("extra == 'test'", False),
                # A marker the helper cannot read applies: the entry is checked rather than dropped.
                ("python_version >> '3'", True), ("unknown_variable == 'x'", True), ("python_version <", True)):
            with self.subTest(marker=marker):
                self.assertIs(dependencies.applies(marker, values), expected)

    def test_the_helper_runs_with_an_odoo_15_python(self):
        # Run, not only parsed: an environment of Python 3.8 or 3.9 found by uv python find (skipped without one),
        # its markers evaluated for that Python and its distributions found without warnings.
        uv = shutil.which('uv')
        found = []
        for version in ('3.8', '3.9'):
            if uv:
                result = subprocess.run([uv, 'python', 'find', '--no-project', version], capture_output=True,
                                        text=True, cwd=self.tmp, timeout=60)
                if result.returncode == 0 and result.stdout.strip():
                    found.append((version, result.stdout.strip()))
        if not found:
            self.skipTest('no Python 3.8 or 3.9 found by uv python find')
        (self.source / 'requirements.txt').write_text(
            "xlrd==1.1.0; python_version < '3.8'\nxlrd==1.2.0; python_version >= '3.8'\n"
            "gevent==20.9.0 ; sys_platform != 'win32' and python_version > '3.7' and python_version <= '3.9'\n"
            "Werkzeug==2.0.2 ; python_version > '3.9'\n")
        self.manifest('coffee', "{'external_dependencies': {'python': [\"pywin-oasis ; sys_platform == 'win32'\"]}}")
        for version, python in found:
            with self.subTest(version=version):
                self.environment(python)
                self.installed('gevent-20.9.0.dist-info', 'gevent')
                args = [str(self.python), '-W', 'error', '-I', '-B', str(HELPER), '--environment', str(self.env),
                        '--again', AGAIN, '--odoo-requirements', str(self.source / 'requirements.txt'),
                        '--addons', str(self.addons), '--manifest-name', '__manifest__.py']
                result = subprocess.run(args, text=True, capture_output=True, cwd=self.tmp)
                self.assertEqual((result.returncode, result.stderr), (1, ''))
                self.assertEqual(result.stdout.splitlines()[:3], [
                    'FAIL missing_dependencies=2', '  missing: xlrd (requirements.txt)',
                    '  missing: pywin-oasis (coffee manifest)'])

    def test_the_helper_runs_on_python_3_7(self):
        # The environment's Python may be 3.7 (15.0): the helper parses with that grammar and imports only the
        # standard library (importlib.metadata only when it exists).
        source = HELPER.read_text()
        tree = ast.parse(source, feature_version=(3, 7))
        self.assertIn('from __future__ import annotations', source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module)
        self.assertLessEqual(imported, {'__future__', 'argparse', 'ast', 'importlib', 'importlib.machinery',
                                        'importlib.metadata', 'importlib.util', 'os', 'platform', 're', 'shlex',
                                        'shutil', 'sys'})


if __name__ == '__main__':
    unittest.main()
