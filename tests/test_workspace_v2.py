"""workspace_version 1 and 2 files: refused by every command but setup (v0.22.0 T8), which converts them.

oasis reads only workspace_version 3 (tests/test_workspace_v3.py). A version 1 or 2 file is still read by setup,
whose only plan for it is the conversion (tests/test_setup_convert.py); every other reader refuses it with exit 2,
naming that conversion, before anything runs. policy (no configuration), status --json (it reports the workspace)
and doctor (one FAIL configuration line) still run and name the conversion too. A file that does not pass the
version 1 or 2 checks the conversion reads is refused with that check's message first.

Every project lives in a fresh system temp directory, git is kept out with a ceiling, docker is a fake that records
its calls, and no real project, ~/.config or install target is read.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

# Workspace files must not be group-writable (trust rule); keep results independent of the umask.
os.umask(0o022)

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / 'tools' / 'config.py'
CLI = ROOT / 'oasis'
VERSION1 = '''workspace_version = 1
odoo_version = '19.0'

[tooling]
community = 'source/19.0/odoo'
environment = 'environments/acme'
config = 'config/odoo.conf'
env_file = 'config/.env'
compose = 'config/compose.yml'
requirements = 'config/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
'''
VERSION2 = '''workspace_version = 2
odoo_version = '19.0'

[tooling]
community = 'source/{series}/odoo'
environment = 'environments/acme-{series}'
config = 'config/{series}/odoo.conf'
env_file = 'config/{series}/.env'
compose = 'config/{series}/compose.yml'
requirements = 'config/{series}/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
logs = 'logs/{series}'
data_dir = 'data/{series}'

[series."15.0"]
dev_prefix = 'acme15_dev_'
test_prefix = 'acme15_test_'
series_exceptions = ['report_xlsx']
'''
SECTION_KEYS = ('community, enterprise, environment, python, config, env_file, compose, requirements, db_service, '
                'dev_prefix, test_prefix, test_database, logs, data_dir, series_exceptions')
DOCKER = '#!/bin/sh\nprintf "docker %s\\n" "$*" >> "$FAKE_LOG"\nexit 0\n'


def fresh_config(name):
    """A config.py module of its own (in-process readers)."""
    spec = importlib.util.spec_from_file_location(name, READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def supported():
    return ', '.join(fresh_config('oasis_old_versions_table').versions().supported())


class OldWorkspaceVersionTests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-old-')).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        self.project = self.scratch / 'acme'
        self.project.mkdir()
        self.workspace = self.project / 'oasis-workspace.toml'
        self.shop = self.project / 'codigo' / 'shop'
        (self.shop / 'shop_sale').mkdir(parents=True)
        (self.shop / 'shop_sale/__manifest__.py').write_text("{'name': 'Shop', 'version': '19.0.1.0.0'}\n")
        bindir = self.scratch / 'bin'
        bindir.mkdir()
        (bindir / 'docker').write_text(DOCKER)
        (bindir / 'docker').chmod(0o755)
        self.log = self.scratch / 'calls.log'
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))}
        self.env.update({'GIT_CEILING_DIRECTORIES': str(self.scratch), 'PYTHONDONTWRITEBYTECODE': '1',
                         'XDG_CONFIG_HOME': str(self.scratch / 'xdg'), 'XDG_RUNTIME_DIR': str(self.scratch),
                         'HOME': str(self.scratch), 'FAKE_LOG': str(self.log),
                         'PATH': f'{bindir}:{os.environ["PATH"]}'})
        patcher = unittest.mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = fresh_config('oasis_old_versions_config')

    def reader(self, *args):
        return subprocess.run([sys.executable, '-B', str(READER), *args], capture_output=True, text=True,
                              env=self.env)

    def oasis(self, *args):
        return subprocess.run([sys.executable, '-B', str(CLI), '--project', str(self.shop), *args],
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)

    def refusal(self, version):
        return (f'{self.workspace} is workspace_version {version}; oasis reads only workspace_version 3: run oasis '
                f'--project {self.shop} setup --plan to see its conversion, then setup --apply.')

    def assert_rejected(self, message):
        for args in ((str(self.shop),), ('--origins', str(self.shop))):
            with self.subTest(args=args[0]):
                result = self.reader(*args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {message}\n'))

    # -- the refusal --------------------------------------------------------------------------

    def test_every_reader_refuses_a_version_1_or_2_file_naming_the_conversion(self):
        for text, version in ((VERSION1, 1), (VERSION2, 2)):
            with self.subTest(version=version):
                self.workspace.write_text(text)
                self.assert_rejected(self.refusal(version))
                with self.assertRaises(self.config.InvalidConfig) as caught:
                    self.config.load(self.shop)
                self.assertEqual(str(caught.exception), self.refusal(version))
                # A shell tool (through common.sh) and a Python tool stop the same way, before docker.
                for args in (('start', '--print-command'), ('list-databases',), ('module-info', 'shop_sale'),
                             ('test-module', 'shop_sale'), ('doctor', '--environment')):
                    with self.subTest(version=version, args=args):
                        result = self.oasis(*args)
                        self.assertEqual((result.returncode, result.stdout, result.stderr),
                                         (2, '', f'ERROR: {self.refusal(version)}\n'))
                self.assertFalse(self.log.exists())

    def test_workspace_document_refuses_it_without_a_checkout(self):
        self.workspace.write_text(VERSION1)
        with self.assertRaises(self.config.InvalidConfig) as caught:
            self.config.workspace_document(self.workspace)
        self.assertEqual(str(caught.exception), (
            f'{self.workspace} is workspace_version 1; oasis reads only workspace_version 3: run oasis setup --plan '
            'in a checkout that reads it to see its conversion, then setup --apply.'))

    def test_setup_policy_status_and_doctor_still_run_and_name_the_conversion(self):
        self.workspace.write_text(VERSION1)
        setup = self.oasis('setup', '--plan')
        self.assertEqual((setup.returncode, setup.stderr), (0, ''), setup.stdout)
        self.assertIn(f'convert {self.workspace} from workspace_version 1 to workspace_version 3 ', setup.stdout)
        policy = self.oasis('policy', '--json')
        self.assertEqual((policy.returncode, policy.stderr), (0, ''))
        status = self.oasis('status', '--json')
        self.assertEqual((status.returncode, status.stderr), (0, ''), status.stdout)
        report = json.loads(status.stdout)
        self.assertEqual(report['checks']['workspace'], {'ready': False, 'detail': self.refusal(1)})
        self.assertEqual(report['next'], f'oasis --project {self.shop} setup --plan --json')
        doctor = self.oasis('doctor')
        self.assertEqual((doctor.returncode, doctor.stderr), (1, ''))
        self.assertTrue(doctor.stdout.startswith(f'FAIL configuration={self.refusal(1)}\n'
                                                 f'  fix: oasis --project {self.shop} setup --plan\n'), doctor.stdout)
        self.assertFalse(self.log.exists() and 'compose up' in self.log.read_text())

    # -- what the conversion reads first ------------------------------------------------------

    def test_a_file_the_conversion_cannot_read_is_refused_with_its_check_first(self):
        file = self.workspace
        base = VERSION2[:VERSION2.index('[series."15.0"]')]
        for text, message in (
                (base.replace('[tooling]\n', 'series = 1\n\n[tooling]\n'), f'Invalid [series] in {file}.'),
                ("[series.\"18.0\"]\nconfig = 'x'\n", f'Unknown series "18.0" in {file}; supported: {supported()}.'),
                ("[series]\n\"19.0\" = 'x'\n", f'Invalid [series."19.0"] in {file}.'),
                ("[series.\"19.0\"]\naddons_paths = ['x']\n",
                 f'Unknown key series."19.0".addons_paths in {file}; a series section may set: {SECTION_KEYS}.'),
                ("[series.\"19.0\"]\nseries_exceptions = 'report_xlsx'\n",
                 f'Invalid series."19.0".series_exceptions in {file}: use a list of module names.'),
                (base.replace('[tooling]\n', "[tooling]\nseries_exceptions = ['report_xlsx']\n"),
                 f'[tooling].series_exceptions belongs in a [series."<version>"] section of {file}.')):
            with self.subTest(text=text):
                file.write_text(text if text.startswith('workspace_version') else base + text)
                self.assert_rejected(message)
                plan = self.oasis('setup', '--plan')
                self.assertEqual((plan.returncode, plan.stdout, plan.stderr), (2, '', f'ERROR: {message}\n'))
        for line, shown in (('workspace_version = 4\n', '4'), ('workspace_version = 0\n', '0')):
            with self.subTest(shown=shown):
                file.write_text(VERSION2.replace('workspace_version = 2\n', line))
                self.assert_rejected(f'Unsupported workspace_version {shown} in {file}.')

    def test_checked_workspace_still_reads_them_for_the_conversion(self):
        for text, version in ((VERSION1, 1), (VERSION2, 2)):
            with self.subTest(version=version):
                self.workspace.write_text(text)
                document = self.config.checked_workspace(self.workspace)
                self.assertEqual(document['workspace_version'], version)
                self.assertEqual(self.config.series_tooling(document, self.workspace, '15.0')['config'],
                                 'config/odoo.conf' if version == 1 else 'config/15.0/odoo.conf')


if __name__ == '__main__':
    unittest.main()
