"""workspace_version 1 and 2 files: refused by every command, setup included (v0.37.0 S2).

oasis reads only workspace_version 3 (tests/test_workspace_v3.py); the conversion of an older file is gone, with the
machine file it read. Every command that reads the workspace file refuses a version 1 or 2 file with exit 2, before
anything runs and whatever else the file holds, and changes nothing: its refusal says that oasis reads only
workspace_version 3 and that oasis setup of oasis v0.36.0 converts the file. policy (no configuration), status --json
(it reports the workspace) and doctor (one FAIL configuration line whose fix is that conversion) still answer. The
workspace directory of such a file gets the same refusal: there is no conversion plan to point a checkout at.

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
FILES = ((VERSION1, 1), (VERSION2, 2))
# The way out of a version 1 or 2 file: doctor's fix line, and the end of every refusal.
CONVERSION = 'convert the file by running oasis setup of oasis v0.36.0'
DOCKER = '#!/bin/sh\nprintf "docker %s\\n" "$*" >> "$FAKE_LOG"\nexit 0\n'


def fresh_config(name):
    """A config.py module of its own (in-process readers)."""
    spec = importlib.util.spec_from_file_location(name, READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def manifest(version):
    return f"{{'name': 'A module', 'version': {version!r}, 'depends': ['base']}}\n"


class OldWorkspaceVersionTests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-old-')).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        self.project = self.scratch / 'acme'
        self.project.mkdir()
        self.workspace = self.project / 'oasis-workspace.toml'
        self.shop = self.project / 'codigo' / 'shop'
        (self.shop / 'shop_sale').mkdir(parents=True)
        (self.shop / 'shop_sale/__manifest__.py').write_text(manifest('19.0.1.0.0'))
        bindir = self.scratch / 'bin'
        bindir.mkdir()
        (bindir / 'docker').write_text(DOCKER)
        (bindir / 'docker').chmod(0o755)
        self.log = self.scratch / 'calls.log'
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))}
        self.env.update({'GIT_CEILING_DIRECTORIES': str(self.scratch), 'PYTHONDONTWRITEBYTECODE': '1',
                         'XDG_CONFIG_HOME': str(self.scratch / 'xdg'), 'XDG_RUNTIME_DIR': str(self.scratch),
                         'XDG_DATA_HOME': str(self.scratch / 'share'), 'HOME': str(self.scratch),
                         'FAKE_LOG': str(self.log), 'PATH': f'{bindir}:{os.environ["PATH"]}'})
        patcher = unittest.mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = fresh_config('oasis_old_versions_config')

    def reader(self, *args):
        return subprocess.run([sys.executable, '-B', str(READER), *args], capture_output=True, text=True,
                              env=self.env)

    def oasis(self, *args, root=None, cwd=None):
        prefix = () if root is False else ('--project', str(root or self.shop))
        return subprocess.run([sys.executable, '-B', str(CLI), *prefix, *args], capture_output=True, text=True,
                              env=self.env, stdin=subprocess.DEVNULL, cwd=cwd or self.scratch)

    def refusal(self, version):
        return (f'{self.workspace} is workspace_version {version}; oasis reads only workspace_version 3: convert the '
                'file by running oasis setup of oasis v0.36.0.')

    def write(self, text):
        self.workspace.write_text(text)
        return self.workspace.read_bytes()

    def assert_refused(self, result, version):
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {self.refusal(version)}\n'))

    def assert_answers(self, root, version, original):
        """The reader, one tool, doctor, status --json and policy on a version 1 or 2 file, from root: the reader and
        the tool refuse, doctor and status --json name the way out, policy answers as anywhere; nothing changes."""
        for args in ((str(root),), ('--origins', str(root))):
            with self.subTest(reader=args[0], root=str(root)):
                self.assert_refused(self.reader(*args), version)
        with self.subTest(tool='module-info', root=str(root)):
            self.assert_refused(self.oasis('module-info', 'shop_sale', root=root), version)
        with self.subTest(command='doctor', root=str(root)):
            doctor = self.oasis('doctor', root=root)
            self.assertEqual((doctor.returncode, doctor.stderr), (1, ''), doctor.stdout)
            self.assertTrue(doctor.stdout.startswith(f'FAIL configuration={self.refusal(version)}\n'
                                                     f'  fix: {CONVERSION}\n'), doctor.stdout)
            self.assertTrue(doctor.stdout.endswith('doctor_failures=1\n'), doctor.stdout)
        with self.subTest(command='status --json', root=str(root)):
            status = self.oasis('status', '--json', root=root)
            self.assertEqual((status.returncode, status.stderr), (0, ''), status.stdout)
            report = json.loads(status.stdout)
            self.assertEqual(report['checks']['workspace'], {'ready': False, 'detail': self.refusal(version)})
            self.assertEqual(report['next'], f'oasis --project {root} doctor')
        with self.subTest(command='policy', root=str(root)):
            policy, anywhere = self.oasis('policy', '--json', root=root), self.oasis('policy', '--json', root=False)
            self.assertEqual((policy.returncode, policy.stdout, policy.stderr), (0, anywhere.stdout, ''))
            self.assertEqual(anywhere.returncode, 0)
            json.loads(policy.stdout)
        self.assertEqual(self.workspace.read_bytes(), original)
        self.assertFalse(self.log.exists() and 'compose up' in self.log.read_text())

    # -- setup ---------------------------------------------------------------------------------

    def test_setup_refuses_a_version_1_or_2_file_and_changes_nothing(self):
        moved = self.scratch / 'elsewhere'
        moved.mkdir()
        for text, version in FILES:
            original = self.write(text)
            for args in (('--plan',), ('--plan', '--json'), ('--apply',), (), ('--answer', 'workspace_version=3'),
                         ('--answer', 'workspace_version=3', '--apply'), ('--workspace', str(moved), '--apply')):
                with self.subTest(version=version, args=args):
                    self.assert_refused(self.oasis('setup', *args), version)
                    self.assertEqual(self.workspace.read_bytes(), original)
            # From the workspace directory itself and from the checkout: the same refusal.
            for root in (self.project, self.shop):
                with self.subTest(version=version, root=str(root)):
                    self.assert_refused(self.oasis('setup', '--plan', root=root), version)
            self.assertEqual(sorted(path.name for path in self.project.iterdir()), ['codigo', 'oasis-workspace.toml'])
            self.assertFalse(moved.joinpath('oasis-workspace.toml').exists())
            self.assertFalse(self.log.exists())

    def test_setup_refuses_it_whatever_the_machine_file_says(self):
        # The machine file is read no more: a source it gives changes nothing.
        machine = self.scratch / 'xdg' / 'oasis' / 'config.toml'
        machine.parent.mkdir(parents=True)
        machine.write_text("[series.\"19.0\"]\ncommunity = '/machine/odoo'\n")
        for text, version in FILES:
            with self.subTest(version=version):
                original = self.write(text.replace("community = 'source/19.0/odoo'\n", '')
                                      .replace("community = 'source/{series}/odoo'\n", ''))
                self.assert_refused(self.oasis('setup', '--plan'), version)
                self.assertEqual(self.workspace.read_bytes(), original)

    # -- every other reader -------------------------------------------------------------------

    def test_every_reader_refuses_a_version_1_or_2_file_naming_the_way_out(self):
        for text, version in FILES:
            with self.subTest(version=version):
                original = self.write(text)
                with self.assertRaises(self.config.ConvertedVersion) as caught:
                    self.config.load(self.shop)
                self.assertEqual(str(caught.exception), self.refusal(version))
                with self.assertRaises(self.config.ConvertedVersion) as caught:
                    self.config.workspace_document(self.workspace)
                self.assertEqual(str(caught.exception), self.refusal(version))
                # A shell tool (through common.sh) and a Python tool stop the same way, before docker.
                for args in (('start', '--print-command'), ('list-databases',), ('module-info', 'shop_sale'),
                             ('test-module', 'shop_sale'), ('doctor', '--environment')):
                    with self.subTest(version=version, args=args):
                        self.assert_refused(self.oasis(*args), version)
                self.assertFalse(self.log.exists())
                self.assertEqual(self.workspace.read_bytes(), original)

    def test_doctor_status_and_policy_still_answer_naming_the_way_out(self):
        for text, version in FILES:
            with self.subTest(version=version):
                self.assert_answers(self.shop, version, self.write(text))

    def test_whatever_else_the_file_holds_the_version_refusal_comes_first(self):
        # The checks of a version 1 or 2 file are gone with its reading: an invalid one gets the same refusal.
        base = VERSION2[:VERSION2.index('[series."15.0"]')]
        for text in (base.replace('[tooling]\n', 'series = 1\n\n[tooling]\n'), base + "[series.\"18.0\"]\nconfig = 'x'\n",
                     base + "[series]\n\"19.0\" = 'x'\n", base + "[series.\"19.0\"]\naddons_paths = ['x']\n",
                     base.replace('[tooling]\n', "[tooling]\nseries_exceptions = ['report_xlsx']\n"),
                     base.replace("odoo_version = '19.0'\n", "odoo_version = '7.0'\n"),
                     "workspace_version = 1\n"):
            with self.subTest(text=text):
                original = self.write(text)
                version = 1 if text.startswith('workspace_version = 1') else 2
                self.assert_refused(self.reader(str(self.shop)), version)
                self.assert_refused(self.oasis('setup', '--plan'), version)
                self.assertEqual(self.workspace.read_bytes(), original)
        for line, shown in (('workspace_version = 4\n', '4'), ('workspace_version = 0\n', '0'),
                            ('workspace_version = true\n', 'true'), ("workspace_version = '1'\n", '"1"')):
            with self.subTest(shown=shown):
                self.write(VERSION2.replace('workspace_version = 2\n', line))
                result = self.reader(str(self.shop))
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', f'ERROR: Unsupported workspace_version {shown} in {self.workspace}.\n'))

    # -- the workspace directory, a checkout below it, a clone holding the file ---------------------

    def test_the_workspace_directory_of_one_series_with_a_checkout_below_it_gets_the_same_refusal(self):
        # v0.22.2 S1 named the checkout below the folder, where setup converted the file; there is no conversion now.
        original = self.write(VERSION1)
        self.assert_answers(self.project, 1, original)
        self.assert_answers(self.shop, 1, original)
        # No checkout below it: the folder reads as a checkout, with the same refusal.
        shutil.rmtree(self.shop.parent)
        self.assert_answers(self.project, 1, original)

    def test_the_workspace_directory_of_two_series_gets_the_same_refusal(self):
        original = self.write(VERSION2)
        self.assert_answers(self.project, 2, original)
        cafe = self.project / 'codigo' / 'cafe'
        (cafe / 'cafe_sale').mkdir(parents=True)
        (cafe / 'cafe_sale/__manifest__.py').write_text(manifest('15.0.1.0.0'))
        for root in (self.project, cafe, self.shop):
            self.assert_answers(root, 2, original)
        # A folder holding a module of its own is a checkout: the same refusal.
        (self.project / 'acme_base').mkdir()
        (self.project / 'acme_base/__manifest__.py').write_text(manifest('19.0.1.0.0'))
        self.assert_answers(self.project, 2, original)

    def test_a_checkout_gets_the_refusal_whatever_the_sections_of_its_version1_file(self):
        (self.project / 'oasis-checkout.toml').write_text("odoo_version = '19.0'\n")
        for text in ("series = 'x'\n" + VERSION1, VERSION1 + '\n[series."99.0"]\nx = 1\n',
                     VERSION1 + '\n[series]\n"19.0" = 3\n'):
            original = self.write(text)
            for root in (self.shop, self.project):
                with self.subTest(text=text, root=str(root)):
                    self.assert_answers(root, 1, original)

    @unittest.skipUnless(shutil.which('git'), 'git is required')
    def test_a_clone_holding_its_version1_file_gets_the_refusal(self):
        original = self.write(VERSION1)
        subprocess.run(['git', 'init', '-q', str(self.project)], check=True, env=self.env, capture_output=True)
        self.assert_answers(self.project, 1, original)


if __name__ == '__main__':
    unittest.main()
