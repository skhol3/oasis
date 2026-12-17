"""`oasis setup` converts a version 1 or 2 workspace file to version 3 (v0.22.0 S4; T8: the only plan it offers for
one, without --answer workspace_version=3, which it still takes).

The file is rewritten with one [series."x.y"] section per series and every current path written in it (the
machine file's sources, the default logs, the data_dir Odoo uses today); nothing on disk moves, so tools/config.py
resolves every checkout to the same paths before and after. The python keys are dropped (S5) and the plan says so.

Every project lives in a fresh system temp directory (HOME, XDG_CONFIG_HOME and XDG_DATA_HOME too), git is kept out
with a ceiling, and no real project, ~/.config or install target is read.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
READER = ROOT / 'tools' / 'config.py'
ANSWER = ('--answer', 'workspace_version=3')
DRY_RUN = 'dry run: nothing changed; run with --apply to set up'
CONVERT = ('convert {workspace} from workspace_version {version} to workspace_version 3 (the file is rewritten whole and '
           'its comments are not kept; no file or folder is moved):')
# The plan line of a conversion from a checkout of a series the file has no section for (v0.22.0 T8).
NEW_SERIES = ('{root} is an Odoo {series} checkout ({origin}) and {workspace} has no [series."{series}"] section: once '
              'converted, run oasis --project {root} setup --plan to add it')
SEVERAL = ('other checkouts of {workspace}: after the conversion a checkout with no series of its own (no odoo_version '
           'in its oasis-checkout.toml, no module manifest of a configured series) is refused; set odoo_version in '
           'its oasis-checkout.toml')
HEADER = ('# Converted by oasis setup to workspace_version 3: one section per series, every path written in it '
          '(docs/setup.md#converting-to-workspace_version-3).\n')
VERSION1 = '''# A comment the conversion does not keep.
workspace_version = 1
odoo_version = '19.0'

[tooling]
environment = 'environments/acme'
config = 'config/odoo.conf'
env_file = 'config/.env'
compose = 'config/compose.yml'
requirements = 'config/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
test_database = 'acme_test_suite'
lint_rcfile = 'config/pylintrc'
agent_destructive = 'deny'

[development]
administrator_login = 'admin'

[series."15.0"]
dev_prefix = 'other_dev_'
'''
VERSION2 = '''workspace_version = 2
odoo_version = '19.0'

[tooling]
community = 'sources/{series}/odoo'
environment = 'environments/acme-{series}'
config = 'config/{series}/odoo.conf'
env_file = 'config/{series}/.env'
compose = 'config/{series}/compose.yml'
requirements = 'config/{series}/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
data_dir = 'data/{series}'

[series."15.0"]
enterprise = '/srv/odoo/15.0/enterprise'
python = '3.10'
dev_prefix = 'acme15_dev_'
test_prefix = 'acme15_test_'
series_exceptions = ['report_xlsx']
'''
NAMED = '''workspace_version = 1
odoo_version = '19.0'

[tooling]
community = '/srv/odoo/19.0/odoo'
enterprise = false
config = 'config/odoo.conf'
env_file = 'config/.env'
compose = 'config/compose.yml'
requirements = 'config/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
logs = 'var/logs'

[environments.default]
path = 'environments/acme'
python = '3.12'

[environments.next]
path = 'environments/acme-next'
python = '3.13'
'''


# What a version 1 or 2 file gave a checkout before v0.22.0 T8: config.py's layered_configuration of the checked file,
# as setup reads it (a planned document is not refused), its source filled from the machine file (machine_series) where
# the file sets none, as oasis read it then, and its assignments.
OLD_READER = '''import importlib.util, shlex, sys
spec = importlib.util.spec_from_file_location('oasis_old_reader', sys.argv[1])
config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config)
root = config.Path(sys.argv[2]).resolve()
planned = config.checked_workspace(config.workspace_file(root))
document, base, workspace, name, _origins = config.layered_configuration(root, planned=planned)
_machine, defaults = config.machine_series(document['tooling']['version'])
for key in ('community', 'enterprise'):
    if key not in document['tooling'] and key in defaults:
        document['tooling'][key] = defaults[key]
for key, value in config.assignments(document, root, base, workspace, name).items():
    print(f'{key}={shlex.quote(value)}')
'''


def manifest(version):
    return f"{{'name': 'A module', 'version': {version!r}, 'depends': ['base']}}\n"


class ConvertTests(unittest.TestCase):
    def setUp(self):
        previous = os.umask(0o022)
        self.addCleanup(os.umask, previous)
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-convert-')).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        (self.scratch / 'home').mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))}
        self.env.update({'GIT_CEILING_DIRECTORIES': str(self.scratch), 'PYTHONDONTWRITEBYTECODE': '1',
                         'HOME': str(self.scratch / 'home'), 'XDG_CONFIG_HOME': str(self.scratch / 'xdg'),
                         'XDG_DATA_HOME': str(self.scratch / 'share')})
        self.project = self.scratch / 'acme'
        self.project.mkdir()
        self.workspace = self.project / 'oasis-workspace.toml'
        self.machine = self.scratch / 'xdg' / 'oasis' / 'config.toml'

    # -- fixtures ---------------------------------------------------------------------------

    def write(self, path, text, mode=0o600):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)

    def checkout(self, name, *modules, checkout_file=None):
        root = self.project / 'codigo' / name
        root.mkdir(parents=True)
        for module, version in modules:
            self.write(root / module / '__manifest__.py', manifest(version), 0o644)
        if checkout_file is not None:
            self.write(root / 'oasis-checkout.toml', checkout_file)
        return root

    def setup_cmd(self, root, *args):
        return subprocess.run([sys.executable, '-B', str(CLI), '--project', str(root), 'setup', *args],
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL, cwd=self.scratch)

    def values(self, root):
        """root's assignments; of a version 1 or 2 file (which every reader refuses since v0.22.0 T8), the ones it
        gave before, read as setup reads it for the conversion (OLD_READER)."""
        workspace = self.workspace.read_text()
        old = 'workspace_version = 1' in workspace or 'workspace_version = 2' in workspace
        command = ([sys.executable, '-B', '-c', OLD_READER, str(READER), str(root)] if old
                   else [sys.executable, '-B', str(READER), str(root)])
        result = subprocess.run(command, capture_output=True, text=True, env=self.env)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stderr)
        return dict(line.split('=', 1) for line in shlex.split(result.stdout))

    def converted(self, root, roots, changed):
        """Apply the conversion from root; every checkout of roots resolves to the values it had, but what changed
        gives ({checkout: {variable: value}}) and the version 3 variables."""
        before = {checkout: self.values(checkout) for checkout in roots}
        result = self.setup_cmd(root, *ANSWER, '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout + result.stderr)
        self.assertTrue(result.stdout.endswith(f'verified: {root} loads its configuration from {self.workspace}\n'
                                               f'next steps:\n  1. oasis --project {root} doctor\n'), result.stdout)
        for checkout in roots:
            after = self.values(checkout)
            expected = {**before[checkout], 'WORKSPACE_VERSION': '3', **changed.get(checkout, {})}
            expected.setdefault('SERIES_EXCEPTIONS', '')
            self.assertEqual(after, expected)
        return result

    # -- version 1 ----------------------------------------------------------------------------

    def test_a_version1_file_with_the_machine_sources_and_no_logs_nor_data_dir_keeps_every_path(self):
        community, enterprise = self.scratch / 'sources/19.0/odoo', self.scratch / 'sources/19.0/enterprise'
        self.write(self.machine, f"[series.\"19.0\"]\ncommunity = '{community}'\nenterprise = '{enterprise}'\n")
        self.write(self.workspace, VERSION1)
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        data = self.scratch / 'share' / 'Odoo'
        text = (HEADER + "workspace_version = 3\n\n[tooling]\nagent_destructive = 'deny'\n\n[development]\n"
                "administrator_login = 'admin'\n\n[series.\"19.0\"]\n"
                f"community = '{community}'\nenterprise = '{enterprise}'\nenvironment = 'environments/acme'\n"
                "config = 'config/odoo.conf'\nenv_file = 'config/.env'\ncompose = 'config/compose.yml'\n"
                "requirements = 'config/requirements'\naddons_paths = ['.']\ndb_service = 'db'\n"
                "dev_prefix = 'acme_dev_'\ntest_prefix = 'acme_test_'\ntest_database = 'acme_test_suite'\n"
                f"logs = 'logs'\ndata_dir = '{data}'\nlint_rcfile = 'config/pylintrc'\n")
        conf = self.project / 'config/odoo.conf'
        plan = [f'checkout: {root} (outside git)', f'workspace: {self.workspace} (existing, workspace_version 1)',
                f'convert {self.workspace} from workspace_version 1 to workspace_version 3 (the file is rewritten '
                'whole and its comments are not kept; no file or folder is moved):',
                *(f'  {line}' if line else '' for line in text.splitlines()),
                f'series."19.0".community: {community} (from the machine file {self.machine})',
                f'series."19.0".enterprise: {enterprise} (from the machine file {self.machine})',
                f'series."19.0".logs: logs (the default without logs: {self.project / "logs"})',
                f'series."19.0".data_dir: {data} (Odoo\'s default data directory: neither {self.workspace} nor '
                f'{conf} sets data_dir)',
                'drop [series."15.0"] (workspace_version 1 does not read it)']
        original = self.workspace.read_bytes()
        result = self.setup_cmd(root, *ANSWER)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '\n'.join([*plan, DRY_RUN]) + '\n', ''))
        self.assertEqual(self.workspace.read_bytes(), original)
        before = self.values(root)
        self.assertEqual(before['DATA_DIR'], '')
        result = self.converted(root, [root], {root: {'DATA_DIR': str(data)}})
        self.assertTrue(result.stdout.startswith('\n'.join(plan) + '\n'), result.stdout)
        self.assertEqual(self.workspace.read_text(), text)
        self.assertEqual(self.workspace.stat().st_mode & 0o777, 0o600)
        # A second run finds a version 3 file: the answer is refused, nothing changes.
        result = self.setup_cmd(root, *ANSWER)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', f'ERROR: {self.workspace} is already workspace_version 3: setup converts only '
                                 'versions 1 and 2.\n'))
        self.assertEqual(self.workspace.read_text(), text)

    def test_named_environments_keep_their_paths_and_lose_their_python_and_odoo_conf_gives_data_dir(self):
        # The machine file's Enterprise stays off: enterprise = false is kept.
        self.write(self.machine, "[series.\"19.0\"]\ncommunity = '/m/odoo'\nenterprise = '/m/enterprise'\n")
        self.write(self.workspace, NAMED)
        filestore = self.scratch / 'filestore'
        self.write(self.project / 'config/odoo.conf', f'[options]\ndata_dir = {filestore}\n')
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        other = self.checkout('next', ('acme_sale', '19.0.1.0.0'), checkout_file="[tooling]\nenvironment = 'next'\n")
        result = self.setup_cmd(root, *ANSWER)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        for line in ["  enterprise = false", "  [environments.default]", "  path = 'environments/acme'",
                     "  [environments.next]", "  path = 'environments/acme-next'",
                     f"  data_dir = '{filestore}'", "  logs = 'var/logs'",
                     f'series."19.0".data_dir: {filestore} (data_dir from {self.project / "config/odoo.conf"})',
                     "drop environments.\"default\".python = '3.12' (workspace_version 3 reads no Python: "
                     'PYTHON_VERSION becomes the default of the series, 19.0: 3.12)',
                     "drop environments.\"next\".python = '3.13' (workspace_version 3 reads no Python: "
                     'PYTHON_VERSION becomes the default of the series, 19.0: 3.12)']:
            self.assertIn(line, lines)
        self.assertNotIn('  environment = ', '\n'.join(lines))
        self.converted(root, [root, other], {root: {'DATA_DIR': str(filestore)},
                                             other: {'DATA_DIR': str(filestore), 'PYTHON_VERSION': '3.12'}})

    # -- version 2 ----------------------------------------------------------------------------

    def test_a_version2_file_with_two_series_gets_one_section_each_with_series_expanded(self):
        self.write(self.workspace, VERSION2)
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        old = self.checkout('old', ('acme_sale', '15.0.1.0.0'), ('report_xlsx', '16.0.2.0.2'))
        result = self.setup_cmd(root, *ANSWER, '--plan', '--json')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        plan = json.loads(result.stdout)
        self.assertEqual((plan['complete'], plan['ready_to_apply'], plan['open']), (True, True, []))
        self.assertEqual(plan['changes'], [{
            'kind': 'convert', 'path': str(self.workspace),
            'summary': f'convert {self.workspace} from workspace_version 2 to workspace_version 3 (the file is '
                       'rewritten whole and its comments are not kept; no file or folder is moved)'}])
        self.assertEqual([(item['id'], item['answer'], item['origin']) for item in plan['questions']],
                         [('workspace_version', '3', 'from --answer')])
        sections = '\n'.join(plan['lines'])
        for series, prefix in (('19.0', 'acme'), ('15.0', 'acme15')):
            self.assertIn(f'  [series."{series}"]\n  community = \'sources/{series}/odoo\'\n', sections)
            self.assertIn(f"  dev_prefix = '{prefix}_dev_'\n  test_prefix = '{prefix}_test_'\n"
                          f"  logs = 'logs/{series}'\n  data_dir = 'data/{series}'\n", sections)
        self.assertIn("  enterprise = '/srv/odoo/15.0/enterprise'\n", sections)
        self.assertIn("  series_exceptions = ['report_xlsx']", sections)
        self.assertIn('series."15.0".logs: logs/15.0 (the default without logs: '
                      f'{self.project / "logs/15.0"})', plan['lines'])
        self.assertIn("drop series.\"15.0\".python = '3.10' (workspace_version 3 reads no Python: PYTHON_VERSION "
                      'becomes the default of the series, 15.0: 3.9)', plan['lines'])
        self.assertNotIn('odoo_version', '\n'.join(line for line in plan['lines'] if line.startswith('  ')))
        # Several sections: a checkout that relied on the default series must name its own.
        self.assertEqual(plan['lines'][-1], SEVERAL.format(workspace=self.workspace))
        self.converted(root, [root, old], {old: {'PYTHON_VERSION': '3.9'}})

    def test_a_tooling_python_is_reported_once_with_its_consequence(self):
        # [tooling].python is dropped once, not again in every section that inherits it; a section's own python
        # keeps its line.
        self.write(self.workspace, VERSION2.replace("db_service = 'db'\n", "db_service = 'db'\npython = '3.11'\n", 1))
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        old = self.checkout('old', ('acme_sale', '15.0.1.0.0'), ('report_xlsx', '16.0.2.0.2'))
        result = self.setup_cmd(root, *ANSWER)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual([line for line in result.stdout.splitlines() if 'python' in line], [
            "drop series.\"15.0\".python = '3.10' (workspace_version 3 reads no Python: PYTHON_VERSION becomes the "
            'default of the series, 15.0: 3.9)',
            "drop tooling.python = '3.11' (workspace_version 3 reads no Python: PYTHON_VERSION becomes the default of "
            'the series, 19.0: 3.12, 15.0: 3.9)'])
        self.converted(root, [root, old], {old: {'PYTHON_VERSION': '3.9'}})

    # -- refusals -----------------------------------------------------------------------------

    def assert_refused(self, root, stderr, *args, code=2):
        """setup refuses with code and exactly stderr; the workspace file keeps its bytes and mode."""
        original, mode = self.workspace.read_bytes(), self.workspace.stat().st_mode & 0o777
        result = self.setup_cmd(root, *ANSWER, *args)
        self.assertEqual((result.returncode, result.stderr), (code, stderr), result.stdout)
        self.assertNotIn('verified:', result.stdout)
        self.assertEqual((self.workspace.read_bytes(), self.workspace.stat().st_mode & 0o777), (original, mode))
        return result

    def test_a_failed_verification_gives_the_file_back_its_bytes(self):
        # The plan does not check the environment; the verification (config.load) refuses a directory that is
        # not a Python environment once the new file is written.
        self.write(self.machine, "[series.\"19.0\"]\ncommunity = '/m/odoo'\n")
        self.write(self.workspace, VERSION1)
        environment = self.project / 'environments/acme'
        environment.mkdir(parents=True)
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        result = self.assert_refused(root, (
            f'ERROR: Verification failed (Unsafe tooling environment target: {environment} exists and is not a '
            'Python environment (no pyvenv.cfg).); every change was undone.\n'), '--apply', code=1)
        self.assertIn(CONVERT.format(workspace=self.workspace, version=1), result.stdout)

    def test_a_value_the_conversion_cannot_write_is_refused(self):
        cannot = f'ERROR: Cannot convert {self.workspace} to workspace_version 3'
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        # No community in the workspace file nor in a machine file.
        self.write(self.workspace, VERSION1)
        self.assert_refused(root, f'ERROR: No Odoo source for 19.0: create the machine file {self.machine} with '
                                  f'community under [series."19.0"], or set [tooling].community in {self.workspace}.\n')
        # Odoo's default data directory from a relative XDG_DATA_HOME.
        self.write(self.machine, "[series.\"19.0\"]\ncommunity = '/m/odoo'\n")
        self.env['XDG_DATA_HOME'] = 'share'
        self.assert_refused(root, f'{cannot}: the data directory of Odoo 19.0 (share/Odoo) is not absolute; set '
                                  'data_dir yourself.\n')
        self.env['XDG_DATA_HOME'] = str(self.scratch / 'share')
        # A value TOML cannot give back equal (nan) in a table the conversion keeps.
        self.write(self.workspace, VERSION1 + '\n[extra]\nratio = nan\n')
        self.assert_refused(root, f'{cannot}: the file setup would write does not read back as planned; edit the '
                                  'file yourself.\n')

    # -- the only plan of an old file (v0.22.0 T8) ---------------------------------------------

    def test_a_plain_setup_plans_the_conversion_of_a_version1_or_2_file(self):
        self.write(self.machine, "[series.\"19.0\"]\ncommunity = '/m/odoo'\n")
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        for text, version in ((VERSION1, 1), (VERSION2, 2)):
            with self.subTest(version=version):
                self.write(self.workspace, text)
                original = self.workspace.read_bytes()
                plain, answered = self.setup_cmd(root), self.setup_cmd(root, *ANSWER)
                self.assertEqual((plain.returncode, plain.stderr), (0, ''), plain.stdout)
                self.assertIn(CONVERT.format(workspace=self.workspace, version=version) + '\n', plain.stdout)
                self.assertTrue(plain.stdout.endswith(DRY_RUN + '\n'), plain.stdout)
                self.assertEqual(plain.stdout, answered.stdout)
                plan = json.loads(self.setup_cmd(root, '--plan', '--json').stdout)
                self.assertEqual((plan['ready_to_apply'], plan['questions'], [item['kind'] for item in plan['changes']]),
                                 (True, [], ['convert']))
                self.assertEqual(self.workspace.read_bytes(), original)
        before = self.values(root)
        result = self.setup_cmd(root, '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertTrue(result.stdout.endswith(f'next steps:\n  1. oasis --project {root} doctor\n'), result.stdout)
        self.assertEqual(self.values(root), {**before, 'WORKSPACE_VERSION': '3'})

    def test_a_checkout_of_a_series_the_file_has_no_section_for_converts_it_then_adds_the_section(self):
        # The conversion comes first, from any checkout; the section of a new series is then setup's next plan.
        self.write(self.machine, "[series.\"19.0\"]\ncommunity = '/m/odoo'\n")
        self.write(self.workspace, VERSION1)
        main = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        old = self.checkout('old', ('acme_sale', '15.0.1.0.0'))
        bare = self.checkout('bare')
        line = NEW_SERIES.format(root=old, series='15.0', origin='from the module manifests', workspace=self.workspace)
        before = self.values(main)
        plan = self.setup_cmd(old)
        self.assertEqual((plan.returncode, plan.stderr), (0, ''), plan.stdout)
        self.assertIn(CONVERT.format(workspace=self.workspace, version=1) + '\n', plan.stdout)
        self.assertTrue(plan.stdout.endswith(f'{line}\n{DRY_RUN}\n'), plan.stdout)
        result = self.setup_cmd(old, '--apply')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertTrue(result.stdout.endswith(
            f'verified: {self.workspace} reads as workspace_version 3; it has no [series."15.0"] section for {old} '
            f'yet\nnext steps:\n  1. oasis --project {old} setup --plan\n'), result.stdout)
        self.assertEqual(self.values(main), {**before, 'WORKSPACE_VERSION': '3', 'SERIES_EXCEPTIONS': '',
                                             'DATA_DIR': str(self.scratch / 'share/Odoo')})
        # The next plan is the new section's, every path asked: without a terminal the paths take their recommended
        # answers (v0.25.0 S15) and only the source is open.
        section = self.setup_cmd(old, '--no-enterprise')
        self.assertEqual((section.returncode, section.stderr), (0, ''), section.stdout)
        self.assertIn(f'\nworkspace: {self.workspace} (existing, workspace_version 3)\n', section.stdout)
        self.assertIn('\nopen question community: Odoo Community source for 15.0 (absolute path). ', section.stdout)
        self.assertNotIn('open question config', section.stdout)
        self.write(self.workspace, VERSION1)
        result = self.setup_cmd(bare, *ANSWER)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn(CONVERT.format(workspace=self.workspace, version=1) + '\n', result.stdout)
        self.assertTrue(result.stdout.endswith(DRY_RUN + '\n'), result.stdout)

    def option_refused(self, option, root, version):
        return (f'{option}: {self.workspace} is workspace_version {version}, and setup only converts it, with no option '
                f'but --apply, --plan or --json: run oasis --project {root} setup --plan to see its conversion.')

    def test_the_data_directory_an_odoo_conf_names_is_read_as_odoo_reads_it(self):
        # The T8 part 1 verifier's regression (v0.22.0 L21): conf_data_dir, the data_dir of a kept odoo.conf that the
        # conversion writes: ~ and a relative value made absolute (from the directory setup runs in, Odoo's working
        # directory), several lines refused naming only the file, an odoo.conf Odoo cannot read leaves Odoo's default.
        self.write(self.machine, "[series.\"19.0\"]\ncommunity = '/m/odoo'\n")
        self.write(self.workspace, VERSION1)
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        conf = self.project / 'config/odoo.conf'
        default = self.scratch / 'share' / 'Odoo'
        for value, data in (('~/filestore', self.scratch / 'home/filestore'), ('rel/data', self.scratch / 'rel/data'),
                            ('/srv/filestore', Path('/srv/filestore'))):
            with self.subTest(value=value):
                self.write(conf, f'[options]\ndata_dir = {value}\n')
                result = self.setup_cmd(root)
                self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
                self.assertIn(f'series."19.0".data_dir: {data} (data_dir from {conf})\n', result.stdout)
                self.assertIn(f"  data_dir = '{data}'\n", result.stdout)
        for text in ('[options]\ndata_dir = /a\n  /b\n', '[options]\ndata_dir = /a\x00b\n'):
            with self.subTest(text=text):
                self.write(conf, text)
                result = self.setup_cmd(root)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', f'ERROR: Invalid data_dir in {conf}: it must be one directory path.\n'))
        for text in ('[options]\ndata_dir = /a\ndata_dir = /b\n', 'data_dir = /a\n', '[options]\ndata_dir =\n'):
            with self.subTest(text=text):
                self.write(conf, text)
                result = self.setup_cmd(root)
                self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
                self.assertIn(f"series.\"19.0\".data_dir: {default} (Odoo's default data directory: neither "
                              f'{self.workspace} nor {conf} sets data_dir)\n', result.stdout)

    def test_what_cannot_be_converted_is_refused_and_changes_nothing(self):
        self.write(self.workspace, VERSION2.replace("environment = 'environments/acme-{series}'\n", '')
                   + "\n[environments.default]\npath = 'environments/acme-{series}'\npython = '3.12'\n")
        root = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        bare = self.checkout('bare')
        original = self.workspace.read_bytes()
        cases = [
            ((root, *ANSWER), f'Cannot convert {self.workspace} to workspace_version 3: the path '
                              'environments/acme-{series} of environments."default" uses {series}, which '
                              'workspace_version 3 does not replace (its named environments are shared by every '
                              'section); edit the file yourself.'),
            ((root, '--answer', 'workspace_version=2'), 'Invalid answer 2 for workspace_version: answer 3.'),
            ((root, *ANSWER, '--name', 'acme'), self.option_refused('--name', root, 2)),
            # v0.22.0 L21: an option the conversion does not take names the conversion, without the answer too.
            ((root, '--workspace', str(self.project)), self.option_refused('--workspace', root, 2))]
        for args, message in cases:
            with self.subTest(args=args[1:]):
                result = self.setup_cmd(*args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {message}\n'))
                self.assertEqual(self.workspace.read_bytes(), original)
        # A checkout that uses the default series of version 2: version 3 has none.
        self.write(self.workspace, VERSION2)
        original = self.workspace.read_bytes()
        result = self.setup_cmd(bare, *ANSWER)
        self.assertEqual((result.returncode, result.stdout), (2, ''))
        self.assertIn(f'ERROR: Cannot convert {self.workspace} to workspace_version 3: {bare} declares no Odoo series',
                      result.stderr)
        self.assertEqual(self.workspace.read_bytes(), original)
        # Without a workspace file the answer plans a new version 3 file (v0.22.0 T3, tests/test_setup_version3.py),
        # its sources open questions (its paths take their recommended answers, v0.25.0 S15): nothing is written.
        self.workspace.unlink()
        result = self.setup_cmd(bare, *ANSWER, '--series', '19.0')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertIn('\nopen question community: Odoo Community source for 19.0 (absolute path). Answer with '
                      '--community <dir> (no recommended answer).\nopen question enterprise: ', result.stdout)
        self.assertNotIn('open question config', result.stdout)
        self.assertFalse(self.workspace.exists())

    def test_the_workspace_folder_is_not_a_checkout_and_setup_names_the_checkouts_below_it(self):
        # v0.22.1 S1, the field case: setup run in the workspace folder itself (no module, no oasis-checkout.toml)
        # of a version 2 file of two series says to run it from a checkout, naming those it finds below the folder,
        # instead of advising an oasis-checkout.toml there. Plan and apply, from the folder and with --project to it.
        self.write(self.workspace, VERSION2)
        original = self.workspace.read_bytes()
        not_a_checkout = (f'ERROR: {self.project} is the workspace directory of {self.workspace}, not a checkout of '
                          'it: run setup from a checkout of that workspace: cd {checkout} && oasis setup --plan; {found}.\n')

        def assert_refused(checkout, found):
            for args in ((), ('--plan',), ('--apply',), ('--plan', '--json')):
                for command in (['setup', *args], ['--project', str(self.project), 'setup', *args]):
                    with self.subTest(command=command):
                        result = subprocess.run([sys.executable, '-B', str(CLI), *command], capture_output=True,
                                                text=True, env=self.env, stdin=subprocess.DEVNULL, cwd=self.project)
                        self.assertEqual((result.returncode, result.stdout, result.stderr),
                                         (2, '', not_a_checkout.format(checkout=checkout, found=found)))
                        self.assertEqual(self.workspace.read_bytes(), original)
        (self.project / 'logs' / '19.0').mkdir(parents=True)
        assert_refused('/path/to/a/checkout', 'no checkout found below it')
        cafe = self.checkout('cafe', ('cafe_sale', '15.0.1.0.0'))
        main = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        assert_refused(cafe, f'checkouts found below it: {cafe}, {main}')
        # A git checkout (its .git entry) is one too; three are named.
        for name in ('one', 'two'):
            (self.project / 'repos' / name / '.git').mkdir(parents=True)
        assert_refused(cafe, f'checkouts found below it: {cafe}, {main}, {self.project / "repos/one"} and more')
        # Once converted from a checkout, the version 3 file gives the folder the same refusal.
        self.converted(main, [main, cafe], {cafe: {'PYTHON_VERSION': '3.9'}})
        original = self.workspace.read_bytes()
        assert_refused(cafe, f'checkouts found below it: {cafe}, {main}, {self.project / "repos/one"} and more')

    def test_the_workspace_folder_of_one_series_is_not_a_checkout_when_a_checkout_is_below_it(self):
        # v0.22.1 L3 (field Run B: a version 1 file of one series was offered its conversion from the folder): the
        # conversion runs from a checkout, so the folder (no module, no oasis-checkout.toml, outside git) with a
        # checkout below it is refused, before and after the conversion; from the checkout it converts.
        community = self.scratch / 'sources/19.0/odoo'
        self.write(self.machine, f"[series.\"19.0\"]\ncommunity = '{community}'\n")
        self.write(self.workspace, VERSION1[:VERSION1.index('\n[series."15.0"]')])
        main = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        refusal = (f'ERROR: {self.project} is the workspace directory of {self.workspace}, not a checkout of it: run '
                   f'setup from a checkout of that workspace: cd {main} && oasis setup --plan; checkouts found below '
                   f'it: {main}.\n')

        def assert_refused(*answer):
            original = self.workspace.read_bytes()
            for args in ((), ('--plan',), ('--apply',), *answer):
                for command in (['setup', *args], ['--project', str(self.project), 'setup', *args]):
                    with self.subTest(command=command):
                        result = subprocess.run([sys.executable, '-B', str(CLI), *command], capture_output=True,
                                                text=True, env=self.env, stdin=subprocess.DEVNULL, cwd=self.project)
                        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', refusal))
                        self.assertEqual(self.workspace.read_bytes(), original)
        assert_refused(ANSWER, (*ANSWER, '--apply'))
        self.converted(main, [main], {main: {'DATA_DIR': str(self.scratch / 'share' / 'Odoo')}})
        assert_refused()

    # -- every other command in the workspace folder of a version 1 or 2 file (v0.22.2 S1) ----------

    def oasis(self, *args, cwd=None):
        return subprocess.run([sys.executable, '-B', str(CLI), *args], capture_output=True, text=True, env=self.env,
                              stdin=subprocess.DEVNULL, cwd=cwd or self.scratch)

    def folder_refusal(self, version, checkout, found):
        return (f'{self.project} is the workspace directory of {self.workspace}, not a checkout of it, and '
                f'{self.workspace} is workspace_version {version} (oasis reads only workspace_version 3): run setup '
                'from a checkout of that workspace to see its conversion (then setup --apply there): '
                f'cd {checkout} && oasis setup --plan; {found}.')

    def assert_names_the_checkout(self, refusal, checkout):
        """The reader, a tool, doctor and status --json in the workspace folder (from it and with --project to it)
        name checkout with the conversion plan, never the folder; the file is unchanged."""
        original = self.workspace.read_bytes()
        for args in (('--origins', str(self.project)), (str(self.project),)):
            with self.subTest(reader=args):
                result = subprocess.run([sys.executable, '-B', str(READER), *args], capture_output=True, text=True,
                                        env=self.env)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {refusal}\n'))
        for prefix in ((), ('--project', str(self.project))):
            with self.subTest(prefix=prefix):
                tool = self.oasis(*prefix, 'module-info', 'acme_sale', cwd=self.project)
                self.assertEqual((tool.returncode, tool.stdout, tool.stderr), (2, '', f'ERROR: {refusal}\n'))
                doctor = self.oasis(*prefix, 'doctor', cwd=self.project)
                self.assertEqual(doctor.returncode, 1, doctor.stdout + doctor.stderr)
                self.assertIn(f'FAIL configuration={refusal}\n  fix: cd {checkout} && oasis setup --plan\n',
                              doctor.stdout)
                status = self.oasis(*prefix, 'status', '--json', cwd=self.project)
                self.assertEqual((status.returncode, status.stderr), (0, ''), status.stdout)
                report = json.loads(status.stdout)
                self.assertEqual(report['checks']['workspace'], {'ready': False, 'detail': refusal})
                self.assertEqual(report['next'], shlex.join(['oasis', '--project', str(checkout), 'setup', '--plan',
                                                             '--json']))
        self.assertEqual(self.workspace.read_bytes(), original)

    def assert_converted_refusal(self, root, version):
        """A checkout (or a folder that is one) keeps the version refusal naming itself (v0.22.0 T8)."""
        refusal = (f'{self.workspace} is workspace_version {version}; oasis reads only workspace_version 3: run oasis '
                   f'--project {root} setup --plan to see its conversion, then setup --apply.')
        result = subprocess.run([sys.executable, '-B', str(READER), str(root)], capture_output=True, text=True,
                                env=self.env)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {refusal}\n'))
        doctor = self.oasis('--project', str(root), 'doctor')
        self.assertIn(f'FAIL configuration={refusal}\n  fix: oasis --project {root} setup --plan\n', doctor.stdout)
        status = json.loads(self.oasis('--project', str(root), 'status', '--json').stdout)
        self.assertEqual((status['checks']['workspace']['detail'], status['next']),
                         (refusal, shlex.join(['oasis', '--project', str(root), 'setup', '--plan', '--json'])))

    def test_commands_in_the_folder_of_a_version1_file_of_one_series_name_the_checkout_below_it(self):
        # v0.22.2 S1 (field: doctor in the folder of a one-series version 1 file said fix: oasis --project <folder>
        # setup --plan, one extra step): the folder (no module, no oasis-checkout.toml, outside git, a checkout below
        # it) gets the refusal of the workspace directory, naming the checkout and its conversion plan.
        self.write(self.workspace, VERSION1[:VERSION1.index('\n[series."15.0"]')])
        # No checkout below it: the folder is read as a checkout, so the version refusal names it, as before.
        (self.project / 'config').mkdir()
        self.assert_converted_refusal(self.project, 1)
        main = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        self.assert_names_the_checkout(self.folder_refusal(1, main, f'checkouts found below it: {main}'), main)
        # The checkout keeps the version refusal, naming itself.
        self.assert_converted_refusal(main, 1)

    def test_a_checkout_keeps_the_version_refusal_whatever_the_sections_of_its_version1_file(self):
        # v0.22.2 L2: the series table of the workspace directory is built only there, so the refusal of a checkout
        # (below the folder, or the folder with its oasis-checkout.toml) never depends on sections version 1 ignores.
        main = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        self.write(self.project / 'oasis-checkout.toml', "odoo_version = '19.0'\n")
        base = VERSION1[:VERSION1.index('\n[series."15.0"]')]
        for text in ("series = 'x'\n" + base, base + '\n[series."99.0"]\nx = 1\n', base + '\n[series]\n"19.0" = 3\n'):
            self.write(self.workspace, text)
            for root in (main, self.project):
                with self.subTest(text=text, root=root):
                    self.assert_converted_refusal(root, 1)

    @unittest.skipUnless(shutil.which('git'), 'git is required')
    def test_a_clone_holding_its_version1_file_keeps_the_version_refusal(self):
        # v0.22.2 S1: a git top level holding its one-series workspace file is a checkout, even with no module yet and
        # a checkout below it.
        self.write(self.workspace, VERSION1[:VERSION1.index('\n[series."15.0"]')])
        subprocess.run(['git', 'init', '-q', str(self.project)], check=True, env=self.env, capture_output=True)
        self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        self.assert_converted_refusal(self.project, 1)

    def test_commands_in_the_folder_of_a_version2_file_of_two_series_name_the_checkout_below_it(self):
        # v0.22.2 S1: two series, as the conversion writes them, name the checkouts below the folder; a checkout
        # holding its modules keeps the version refusal.
        self.write(self.workspace, VERSION2)
        # v0.22.2 L2: no checkout below it yet: the placeholder doctor names, never the folder setup refuses.
        self.assert_names_the_checkout(self.folder_refusal(2, '/path/to/a/checkout', 'no checkout found below it'),
                                       '/path/to/a/checkout')
        cafe = self.checkout('cafe', ('cafe_sale', '15.0.1.0.0'))
        main = self.checkout('main', ('acme_sale', '19.0.1.0.0'))
        self.assert_names_the_checkout(self.folder_refusal(2, cafe, f'checkouts found below it: {cafe}, {main}'), cafe)
        self.assert_converted_refusal(main, 2)
        # A folder holding a module of its own is a checkout: the version refusal names it.
        self.write(self.project / 'acme_base' / '__manifest__.py', manifest('19.0.1.0.0'), 0o644)
        self.assert_converted_refusal(self.project, 2)


if __name__ == '__main__':
    unittest.main()
