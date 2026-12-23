"""workspace_version 3: one [series."x.y"] section per series, no implicit default (v0.22.0 S1, S2).

The top level holds only workspace_version, [tooling].agent_destructive and the non-series tables; every
key of a series, its paths included, is set in its own section, and logs, data_dir and community are
required there (no silent default). The machine file is not read. A checkout's series is its
oasis-checkout.toml odoo_version, else the series of its module manifests, else the one section; with
several sections and no answer it is refused. The emitted variables keep their names, with
WORKSPACE_VERSION=3 appended as version 2 appends 2.

Every project lives in a fresh system temp directory, git is kept out with a ceiling, and no real
project, ~/.config or install target is read.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import os
from pathlib import Path
import shlex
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
SECTION_19 = '''[series."19.0"]
community = 'source/19.0/odoo'
environment = 'environments/acme-19.0'
config = 'config/19.0/odoo.conf'
env_file = 'config/19.0/.env'
compose = 'config/19.0/compose.yml'
requirements = 'config/19.0/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
logs = 'logs/19.0'
data_dir = 'data/19.0'
'''
SECTION_15 = '''[series."15.0"]
community = '/srv/odoo/15.0/odoo'
enterprise = '/srv/odoo/15.0/enterprise'
environment = '/srv/environments/acme-15.0'
config = 'config/15.0/odoo.conf'
env_file = 'config/15.0/.env'
compose = 'config/15.0/compose.yml'
requirements = 'config/15.0/requirements'
addons_paths = ['.', 'addons']
db_service = 'db15'
dev_prefix = 'acme15_dev_'
test_prefix = 'acme15_test_'
test_database = 'acme15_test_suite'
logs = 'logs/15.0'
data_dir = 'data/15.0'
lint_rcfile = 'config/15.0/pylintrc'
series_exceptions = ['report_xlsx']
'''
HEAD = "workspace_version = 3\n\n[tooling]\nagent_destructive = 'deny'\n\n"
ONE = HEAD + SECTION_19
TWO = HEAD + SECTION_19 + '\n' + SECTION_15
SECTION_KEYS = ('community, enterprise, environment, config, env_file, compose, requirements, addons_paths, '
                'db_service, dev_prefix, test_prefix, test_database, logs, data_dir, lint_rcfile, series_exceptions, '
                'development')
# v0.23.0 S3: a section's own development users, the shape of the top-level [development].
DEVELOPMENT_15 = '''
[series."15.0".development]
administrator_login = 'admin15'
demo_modules = ['stock']

[[series."15.0".development.users]]
login = 'clerk'
name = 'Clerk 15'
groups = ['example.group_clerk']
'''
TOP_DEVELOPMENT = '''
[development]
administrator_login = 'local_admin'

[[development.users]]
login = 'seller'
name = 'Seller 19'
groups = ['sale_19.group_seller']
'''
REQUIRED = ('community, environment (unless [environments] gives it), config, env_file, compose, addons_paths, '
            'db_service, dev_prefix, test_prefix, logs, data_dir')


def manifest(version):
    return f"{{'name': 'A module', 'version': {version!r}, 'depends': ['base']}}\n"


def fresh_config(name):
    """A config.py module of its own (in-process readers)."""
    spec = importlib.util.spec_from_file_location(name, READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WorkspaceVersion3Tests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-v3-')).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        self.project = self.scratch / 'acme'
        self.project.mkdir()
        self.workspace = self.project / 'oasis-workspace.toml'
        self.workspace.write_text(ONE)
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(('GIT_', 'OASIS_'))}
        self.env.update({'GIT_CEILING_DIRECTORIES': str(self.scratch), 'PYTHONDONTWRITEBYTECODE': '1',
                         'XDG_CONFIG_HOME': str(self.scratch / 'xdg'), 'XDG_RUNTIME_DIR': str(self.scratch)})
        patcher = unittest.mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = fresh_config('oasis_v3_config')

    # -- fixtures ---------------------------------------------------------------------------

    def checkout(self, name, *modules, checkout_file=None):
        """<project>/codigo/<name> (outside git) with the given (path, version) manifests."""
        root = self.project / 'codigo' / name
        root.mkdir(parents=True)
        for module, version in modules:
            (root / module).mkdir(parents=True)
            (root / module / '__manifest__.py').write_text(manifest(version))
        if checkout_file is not None:
            (root / 'oasis-checkout.toml').write_text(checkout_file)
        return root

    def reader(self, *args):
        return subprocess.run([sys.executable, '-B', str(READER), *args], capture_output=True, text=True,
                              env=self.env)

    def assert_output(self, root, values, origins=None):
        result = self.reader(str(root))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, self.shell(values), ''))
        if origins is not None:
            result = self.reader('--origins', str(root))
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, self.shell(origins), ''))

    def assert_rejected(self, root, message):
        for args in ((str(root),), ('--origins', str(root))):
            with self.subTest(args=args[0]):
                result = self.reader(*args)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {message}\n'))

    def shell(self, values):
        return ''.join(f'{name}={shlex.quote(value)}\n' for name, value in values.items())

    def expected(self, checkout, **changed):
        """Every assignment of a checkout of the 19.0 section, in the order version 2 emits them."""
        project, capability = self.project, self.config.versions().capability
        values = {
            'PROJECT_ROOT': str(checkout), 'PROJECT_NAME': checkout.name,
            'DEV_PREFIX': 'acme_dev_', 'TEST_PREFIX': 'acme_test_', 'TEST_DATABASE': '',
            'ODOO_SOURCE': str(project / 'source/19.0/odoo'),
            'PROJECT_ENVIRONMENT': str(project / 'environments/acme-19.0'),
            'ODOO_CONFIG': str(project / 'config/19.0/odoo.conf'),
            'ENV_FILE': str(project / 'config/19.0/.env'),
            'COMPOSE_FILE': str(project / 'config/19.0/compose.yml'),
            'REQUIREMENTS_DIR': str(project / 'config/19.0/requirements'),
            'ADDON_ROOTS': str(checkout), 'DB_SERVICE': 'db',
            'PYTHON': str(project / 'environments/acme-19.0/bin/python'),
            'ODOO_BIN': str(project / 'source/19.0/odoo/odoo-bin'),
            'ENVIRONMENTS_DIR': str(project / 'environments'),
            'CHECKOUT_KIND': 'none', 'CHECKOUT_SLUG': '', 'CHECKOUT_MAIN_ROOT': '',
            'LOGS_DIR': str(project / 'logs/19.0'), 'WORKSPACE_ROOT': str(project),
            'ODOO_VERSION': '19.0', 'ODOO_SECOND_PORT_OPTION': capability('19.0', 'second_port_option'),
            'ODOO_DEMO_OFF_ARGS': shlex.join(capability('19.0', 'demo_off_args')),
            'ENVIRONMENT_NAME': '', 'PYTHON_VERSION': capability('19.0', 'python_default'),
            'DATA_DIR': str(project / 'data/19.0'), 'AGENT_DESTRUCTIVE': 'deny',
            'WORKSPACE_VERSION': '3', 'SERIES_EXCEPTIONS': '',
        }
        for key, value in changed.items():
            self.assertIn(key, values)
            values[key] = value
        return values

    def expected_15(self, checkout):
        """Every assignment of a checkout of the 15.0 section: its own values, Enterprise inserted after the
        community source as resolve emits it."""
        project, capability = self.project, self.config.versions().capability
        values = self.expected(
            checkout, DEV_PREFIX='acme15_dev_', TEST_PREFIX='acme15_test_', TEST_DATABASE='acme15_test_suite',
            ODOO_SOURCE='/srv/odoo/15.0/odoo', PROJECT_ENVIRONMENT='/srv/environments/acme-15.0',
            ODOO_CONFIG=str(project / 'config/15.0/odoo.conf'), ENV_FILE=str(project / 'config/15.0/.env'),
            COMPOSE_FILE=str(project / 'config/15.0/compose.yml'),
            REQUIREMENTS_DIR=str(project / 'config/15.0/requirements'),
            ADDON_ROOTS=f'{checkout}\n{checkout / "addons"}', DB_SERVICE='db15',
            PYTHON='/srv/environments/acme-15.0/bin/python', ODOO_BIN='/srv/odoo/15.0/odoo/odoo-bin',
            ENVIRONMENTS_DIR='/srv/environments', LOGS_DIR=str(project / 'logs/15.0'), ODOO_VERSION='15.0',
            ODOO_SECOND_PORT_OPTION=capability('15.0', 'second_port_option'),
            ODOO_DEMO_OFF_ARGS=shlex.join(capability('15.0', 'demo_off_args')),
            PYTHON_VERSION=capability('15.0', 'python_default'), DATA_DIR=str(project / 'data/15.0'),
            SERIES_EXCEPTIONS='report_xlsx')
        items = list(values.items())
        at = [key for key, _value in items].index('ODOO_SOURCE') + 1
        return dict(items[:at] + [('ENTERPRISE_SOURCE', '/srv/odoo/15.0/enterprise')] + items[at:])

    def origins(self, odoo_from, enterprise=''):
        # v0.22.0 T8: no machine file keys (only setup's conversion reads that file).
        return {'ODOO_SOURCE_FROM': 'workspace',
                'ENTERPRISE_SOURCE_FROM': enterprise, 'PROJECT_ENVIRONMENT_FROM': 'workspace',
                'CHECKOUT_SLUG_FROM': '', 'ODOO_VERSION_FROM': odoo_from}

    # -- one series ---------------------------------------------------------------------------

    def test_one_section_configures_every_checkout_with_its_own_values(self):
        plain = self.checkout('plain', ('plain', '1.0'))
        self.assert_output(plain, self.expected(plain), self.origins('workspace'))
        shop = self.checkout('shop', ('shop_sale', '19.0.1.0.0'))
        self.assert_output(shop, self.expected(shop), self.origins('manifests'))
        # The configuration readers (lint-module) see the section's keys as [tooling].
        self.workspace.write_text(ONE + "lint_rcfile = 'config/19.0/pylintrc'\n")
        document, base, workspace = self.config.configuration(shop)
        self.assertEqual((document['tooling']['lint_rcfile'], base, workspace),
                         ('config/19.0/pylintrc', self.project, self.workspace))

    def test_the_requirements_key_is_optional(self):
        # v0.22.0 T8 (L18): setup no longer writes it; doctor's dependency check reads runtime.in and dev.in in it only
        # when it is set (tests/test_doctor_environment.py).
        self.workspace.write_text(ONE.replace("requirements = 'config/19.0/requirements'\n", ''))
        shop = self.checkout('shop')
        self.assert_output(shop, self.expected(shop, REQUIREMENTS_DIR=''), self.origins('workspace'))

    def test_paths_are_used_as_written_without_series_placeholders(self):
        # Each section is written for its own series, so {series} is not replaced (as in version 1).
        self.workspace.write_text(ONE.replace("logs = 'logs/19.0'", "logs = 'logs/{series}'"))
        shop = self.checkout('shop')
        self.assertEqual(self.config.load(shop)['LOGS_DIR'], str(self.project / 'logs/{series}'))

    def test_the_machine_file_is_not_read(self):
        machine = self.scratch / 'xdg/oasis/config.toml'
        machine.parent.mkdir(parents=True, mode=0o700)
        machine.write_text("[series.\"19.0\"]\ncommunity = '/machine/19.0/odoo'\n"
                           "enterprise = '/machine/19.0/enterprise'\nenvironments = '/machine/environments'\n")
        machine.chmod(0o600)
        shop = self.checkout('shop')
        self.assert_output(shop, self.expected(shop), self.origins('workspace'))
        # Not even checked: a machine file that v1 and v2 refuse does not stop a v3 workspace.
        machine.write_text('other = 1\n')
        self.assert_output(shop, self.expected(shop), self.origins('workspace'))
        # Without community in the section the machine file does not fill it in.
        machine.write_text("[series.\"19.0\"]\ncommunity = '/machine/19.0/odoo'\n")
        self.workspace.write_text(ONE.replace("community = 'source/19.0/odoo'\n", ''))
        self.assert_rejected(shop, f'Missing key series."19.0".community in {self.workspace}; a workspace_version 3 '
                                   f'series section sets: {REQUIRED}.')

    def test_enterprise_is_optional_and_false_means_none(self):
        shop = self.checkout('shop')
        self.workspace.write_text(ONE + "enterprise = false\n")
        self.assert_output(shop, self.expected(shop), self.origins('workspace'))
        self.workspace.write_text(ONE + "enterprise = '/srv/enterprise'\n")
        values = self.config.load(shop)
        self.assertEqual(values['ENTERPRISE_SOURCE'], '/srv/enterprise')
        self.assertEqual(self.config.origins(shop)['ENTERPRISE_SOURCE_FROM'], 'workspace')

    # -- two series ---------------------------------------------------------------------------

    def test_two_sections_each_checkout_reads_the_section_of_its_series(self):
        self.workspace.write_text(TWO)
        shop = self.checkout('shop', ('shop_sale', '19.0.1.0.0'))
        self.assert_output(shop, self.expected(shop), self.origins('manifests'))
        # The modules of a 15.0 checkout are found with the addons paths of every section (addons/ is 15.0's).
        cafe = self.checkout('cafe', ('addons/cafe_sale', '15.0.1.0.0'), ('report_xlsx', '16.0.2.0.2'))
        self.assert_output(cafe, self.expected_15(cafe), self.origins('manifests', 'workspace'))
        # The checkout file wins over the manifests.
        (shop / 'oasis-checkout.toml').write_text("odoo_version = '15.0'\n")
        self.assertEqual(self.config.load(shop, series_guard=False)['ODOO_VERSION'], '15.0')
        self.assertEqual(self.config.origins(shop)['ODOO_VERSION_FROM'], 'checkout')

    def test_several_sections_without_an_answer_are_refused(self):
        self.workspace.write_text(TWO)
        plain = self.checkout('plain', ('plain', '1.0'))
        self.assert_rejected(plain, (
            f'{plain} declares no Odoo series (no odoo_version in {plain / "oasis-checkout.toml"}, no module '
            f'manifest of a configured series) and {self.workspace} configures several: 19.0, 15.0; set '
            f'odoo_version in {plain / "oasis-checkout.toml"}.'))
        (plain / 'oasis-checkout.toml').write_text("odoo_version = '15.0'\n")
        self.assert_output(plain, self.expected_15(plain), self.origins('checkout', 'workspace'))

    def test_the_workspace_directory_is_not_a_checkout_of_several_sections(self):
        # v0.22.1 S1: the workspace directory itself (no module manifest, no oasis-checkout.toml) read as a checkout
        # of a file of several sections names the checkouts below it, instead of advising an oasis-checkout.toml.
        self.workspace.write_text(TWO)
        refusal = (f'{self.project} is the workspace directory of {self.workspace}, not a checkout of it: run oasis '
                   'from a checkout of that workspace (cd {checkout} first); {found}.')
        self.assert_rejected(self.project, refusal.format(checkout='/path/to/a/checkout',
                                                          found='no checkout found below it'))
        shop = self.checkout('shop', ('shop_sale', '19.0.1.0.0'))
        # Found with the addons paths of every section (addons/ is 15.0's); hidden directories are skipped.
        cafe = self.checkout('cafe', ('addons/cafe_sale', '15.0.1.0.0'))
        (self.project / '.cache' / 'repo' / '.git').mkdir(parents=True)
        self.assert_rejected(self.project, refusal.format(checkout=cafe, found=f'checkouts found below it: {cafe}, '
                                                                              f'{shop}'))
        # doctor reports it as its configuration failure.
        doctor = subprocess.run([sys.executable, '-B', str(CLI), 'doctor'], capture_output=True, text=True,
                                env=self.env, cwd=self.project)
        self.assertEqual(doctor.returncode, 1, doctor.stdout + doctor.stderr)
        self.assertIn('FAIL configuration=' + refusal.format(checkout=cafe, found=f'checkouts found below it: '
                                                                                  f'{cafe}, {shop}') + '\n',
                      doctor.stdout)
        self.assertIn(f'  fix: cd {cafe} && oasis doctor\n', doctor.stdout)
        # A module manifest or an oasis-checkout.toml in it makes it a checkout: the refusal of v0.22.0 is kept.
        checkout_file = self.project / 'oasis-checkout.toml'
        checkout_file.write_text("[tooling]\ncheckout_slug = 'acme'\n")
        plain = (f'{self.project} declares no Odoo series (no odoo_version in {checkout_file}, no module manifest of a '
                 f'configured series) and {self.workspace} configures several: 19.0, 15.0; set odoo_version in '
                 f'{checkout_file}.')
        self.assert_rejected(self.project, plain)
        checkout_file.unlink()
        (self.project / 'plain').mkdir()
        (self.project / 'plain' / '__manifest__.py').write_text(manifest('1.0'))
        self.assert_rejected(self.project, plain)

    def test_the_workspace_directory_of_one_section_is_not_a_checkout_when_checkouts_are_below_it(self):
        # v0.22.1 L3: the one-series workspace folder (no module manifest, no oasis-checkout.toml, outside git) with a
        # checkout below it is refused like the folder of several series, instead of being read as a checkout.
        refusal = (f'{self.project} is the workspace directory of {self.workspace}, not a checkout of it: run oasis '
                   'from a checkout of that workspace (cd {checkout} first); {found}.')
        # No checkout below it (a directory without a module or .git is none): read as a checkout, as before.
        (self.project / 'config' / '19.0').mkdir(parents=True)
        self.assert_output(self.project, self.expected(self.project), self.origins('workspace'))
        shop = self.checkout('shop', ('shop_sale', '19.0.1.0.0'))
        self.assert_rejected(self.project, refusal.format(checkout=shop, found=f'checkouts found below it: {shop}'))
        self.assert_output(shop, self.expected(shop), self.origins('manifests'))
        doctor = subprocess.run([sys.executable, '-B', str(CLI), 'doctor'], capture_output=True, text=True,
                                env=self.env, cwd=self.project)
        self.assertEqual(doctor.returncode, 1, doctor.stdout + doctor.stderr)
        self.assertIn('FAIL configuration=' + refusal.format(checkout=shop, found=f'checkouts found below it: {shop}')
                      + '\n', doctor.stdout)
        self.assertIn(f'  fix: cd {shop} && oasis doctor\n', doctor.stdout)
        # A checkout outside git that holds its modules, or has an oasis-checkout.toml, is read as before.
        checkout_file = self.project / 'oasis-checkout.toml'
        checkout_file.write_text("[tooling]\ncheckout_slug = 'acme'\n")
        self.assert_output(self.project, self.expected(self.project, CHECKOUT_SLUG='acme'),
                           {**self.origins('workspace'), 'CHECKOUT_SLUG_FROM': 'checkout'})
        checkout_file.unlink()
        (self.project / 'acme_sale').mkdir()
        (self.project / 'acme_sale' / '__manifest__.py').write_text(manifest('19.0.1.0.0'))
        self.assert_output(self.project, self.expected(self.project), self.origins('manifests'))

    def test_a_directory_below_whose_modules_are_outside_it_is_no_checkout(self):
        # v0.22.1 L3: an addons path leaving a directory below the workspace folder (..) does not make it a checkout:
        # its modules are not in it, so the folder of one section is read as a checkout, as before.
        self.workspace.write_text(ONE.replace("addons_paths = ['.']", "addons_paths = ['..']"))
        (self.project / 'lib').mkdir()
        (self.project / 'loose').mkdir()
        (self.project / 'loose' / '__manifest__.py').write_text(manifest('19.0.1.0.0'))
        result = self.reader(str(self.project))
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stderr)
        self.assertIn('\nODOO_VERSION=19.0\n', result.stdout)

    @unittest.skipUnless(shutil.which('git'), 'git is required')
    def test_a_clone_holding_its_workspace_file_of_one_section_is_a_checkout_without_modules(self):
        # v0.22.1 L3: the workspace file in the clone (the .oasis/ layout): the git top level is a checkout, even a new
        # repository with no module yet and a directory below it that looks like one.
        subprocess.run(['git', 'init', '-q', str(self.project)], check=True, env=self.env, capture_output=True)
        nested = self.checkout('shop', ('shop_sale', '19.0.1.0.0'))
        result = self.reader(str(self.project))
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stderr)
        self.assertIn(f'PROJECT_ROOT={shlex.quote(str(self.project))}\nPROJECT_NAME=acme\n', result.stdout)
        self.assertIn('\nCHECKOUT_KIND=main\n', result.stdout)
        self.assertIn('\nODOO_VERSION=19.0\n', result.stdout)
        self.assertEqual(self.config.origins(self.project)['ODOO_VERSION_FROM'], 'workspace')
        self.assertEqual(self.config.load(nested)['ODOO_VERSION'], '19.0')

    def test_a_series_without_a_section_is_refused_naming_setup(self):
        shop = self.checkout('shop', checkout_file="odoo_version = '15.0'\n")
        self.assert_rejected(shop, (
            f'{shop} is an Odoo 15.0 checkout (odoo_version in {shop / "oasis-checkout.toml"}), but '
            f'{self.workspace} has no [series."15.0"] section: run oasis setup to add it.'))
        cafe = self.checkout('cafe', ('cafe_sale', '15.0.1.0.0'))
        self.assert_rejected(cafe, (
            f'{cafe} is an Odoo 15.0 checkout (the series of its module manifests), but '
            f'{self.workspace} has no [series."15.0"] section: run oasis setup to add it.'))

    def test_a_module_of_another_configured_series_names_the_checkout_file(self):
        self.workspace.write_text(TWO)
        shop = self.checkout('shop', ('old', '15.0.1.0.0'), checkout_file="odoo_version = '19.0'\n")
        result = self.reader(str(shop))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', 'ERROR: ' + (
            f'The module old declares Odoo 15.0 (version 15.0.1.0.0 in {shop / "old/__manifest__.py"}), but {shop} '
            f'is configured for Odoo 19.0 by {self.workspace}: run oasis in a checkout of an Odoo 19.0 branch, or set '
            'the version of old to 19.0.x.y.z if it is an Odoo 19.0 module, or list old in series_exceptions under '
            f"[series.\"19.0\"] in {self.workspace}; for Odoo 15.0 here, set odoo_version = '15.0' in "
            f'{shop / "oasis-checkout.toml"}.\n')))

    def test_the_documented_example_configures_both_series(self):
        docs = (ROOT / 'docs/workspace-file.md').read_text()
        start = docs.index('# Example only: acme/oasis-workspace.toml with workspace_version 3\n')
        self.workspace.write_text(docs[start:docs.index('```', start)])
        old = self.checkout('billing', ('cafe_sale', '15.0.1.0.0'), ('report_xlsx', '16.0.2.0.2'))
        new = self.checkout('shop', ('shop_sale', '19.0.1.0.0'))
        keys = ('ODOO_VERSION', 'ODOO_SOURCE', 'ENTERPRISE_SOURCE', 'ODOO_CONFIG', 'DEV_PREFIX', 'LOGS_DIR', 'DATA_DIR',
                'WORKSPACE_VERSION', 'SERIES_EXCEPTIONS')
        project = self.project
        self.assertEqual([self.config.load(old).get(key) for key in keys], [
            '15.0', '/srv/odoo/15.0/source/odoo', '/srv/odoo/15.0/source/enterprise',
            str(project / 'config/15.0/odoo.conf'), 'acme15_dev_', str(project / 'logs/15.0'),
            str(project / 'data/15.0'), '3', 'report_xlsx'])
        self.assertEqual([self.config.load(new).get(key) for key in keys], [
            '19.0', '/srv/odoo/19.0/source/odoo', None, str(project / 'config/19.0/odoo.conf'), 'acme_dev_',
            str(project / 'logs/19.0'), str(project / 'data/19.0'), '3', ''])

    # -- what version 3 refuses ---------------------------------------------------------------

    def test_a_missing_path_of_a_section_names_the_key_and_the_section(self):
        shop = self.checkout('shop')
        for key in ('logs', 'data_dir', 'community', 'config', 'addons_paths', 'environment'):
            with self.subTest(key=key):
                line = next(line for line in SECTION_19.splitlines(keepends=True) if line.startswith(f'{key} ='))
                self.workspace.write_text(ONE.replace(line, ''))
                self.assert_rejected(shop, f'Missing key series."19.0".{key} in {self.workspace}; a workspace_version 3 '
                                           f'series section sets: {REQUIRED}.')
        # Every section is checked, whichever series the checkout uses.
        self.workspace.write_text(TWO.replace("data_dir = 'data/15.0'\n", ''))
        self.assert_rejected(shop, f'Missing key series."15.0".data_dir in {self.workspace}; a workspace_version 3 '
                                   f'series section sets: {REQUIRED}.')

    def test_top_level_series_keys_are_refused(self):
        shop = self.checkout('shop')
        file = self.workspace
        for text, message in (
                (ONE.replace('workspace_version = 3\n', "workspace_version = 3\nodoo_version = '19.0'\n"),
                 f'Unknown key odoo_version in {file}; with workspace_version 3 each series has its own '
                 '[series."<version>"] section (a checkout chooses one with odoo_version in its oasis-checkout.toml).'),
                (ONE.replace('workspace_version = 3\n', "workspace_version = 3\nlogs = 'logs'\n"),
                 f'Unknown key logs in {file}; with workspace_version 3 it belongs in a [series."<version>"] section.'),
                (ONE.replace("agent_destructive = 'deny'\n", "agent_destructive = 'deny'\nconfig = 'odoo.conf'\n"),
                 f'[tooling].config belongs in a [series."<version>"] section of {file}; with workspace_version 3 '
                 '[tooling] holds only agent_destructive.'),
                (ONE.replace("agent_destructive = 'deny'\n", "agent_destructive = 'deny'\ncommunity = '/odoo'\n"),
                 f'[tooling].community belongs in a [series."<version>"] section of {file}; with workspace_version 3 '
                 '[tooling] holds only agent_destructive.'),
                (ONE.replace("agent_destructive = 'deny'\n", "checkout_slug = 'all'\n"),
                 "[tooling].checkout_slug belongs in a checkout's oasis-checkout.toml, not in " f'{file}.'),
                (HEAD, f'No [series."<version>"] section in {file}; with workspace_version 3 each series has its own.'),
                (ONE + "python = '3.12'\n",
                 f'Unknown key series."19.0".python in {file}; a workspace_version 3 series section may set: '
                 f'{SECTION_KEYS}.'),
                (ONE + "agent_destructive = 'allow'\n",
                 f'Unknown key series."19.0".agent_destructive in {file}; a workspace_version 3 series section may '
                 f'set: {SECTION_KEYS}.'),
                # A [tooling] key no section accepts either is unknown, not misplaced.
                (ONE.replace("agent_destructive = 'deny'\n", "agent_destructive = 'deny'\npython = '3.12'\n"),
                 f'Unknown key tooling.python in {file}; with workspace_version 3 [tooling] holds only '
                 'agent_destructive.'),
                (ONE.replace("agent_destructive = 'deny'\n", "agent_destructiv = 'deny'\n"),
                 f'Unknown key tooling.agent_destructiv in {file}; with workspace_version 3 [tooling] holds only '
                 'agent_destructive.')):
            with self.subTest(text=text):
                file.write_text(text)
                self.assert_rejected(shop, message)
        # [tooling] is optional; agent_destructive then is ask.
        file.write_text('workspace_version = 3\n\n' + SECTION_19)
        self.assert_output(shop, self.expected(shop, AGENT_DESTRUCTIVE='ask'))
        # A section's values keep the [tooling] rules.
        file.write_text(ONE.replace("dev_prefix = 'acme_dev_'", "dev_prefix = 'other_dev_'"))
        self.assert_rejected(shop, 'Unsafe tooling database prefixes.')

    def test_named_environments_keep_only_a_path(self):
        named = (ONE.replace("environment = 'environments/acme-19.0'\n", '')
                 + "\n[environments.default]\npath = 'environments/acme'\n"
                 "\n[environments.next]\npath = 'environments/acme-next'\n")
        self.workspace.write_text(named)
        shop = self.checkout('shop')
        python = self.config.versions().capability('19.0', 'python_default')
        self.assert_output(shop, self.expected(
            shop, PROJECT_ENVIRONMENT=str(self.project / 'environments/acme'),
            PYTHON=str(self.project / 'environments/acme/bin/python'), ENVIRONMENT_NAME='default'))
        (shop / 'oasis-checkout.toml').write_text("[tooling]\nenvironment = 'next'\n")
        values = self.config.load(shop)
        self.assertEqual((values['PROJECT_ENVIRONMENT'], values['ENVIRONMENT_NAME'], values['PYTHON_VERSION']),
                         (str(self.project / 'environments/acme-next'), 'next', python))
        # A python key is refused: oasis no longer chooses a Python (S5).
        self.workspace.write_text(named.replace("path = 'environments/acme-next'\n",
                                                "path = 'environments/acme-next'\npython = '3.12'\n"))
        self.assert_rejected(shop, f'Unknown key environments."next".python in {self.workspace}; a workspace_version 3 '
                                   'named environment sets only path.')
        # Every named environment sets its path (no silent default, S2).
        self.workspace.write_text(named.replace("path = 'environments/acme-next'\n", ''))
        self.assert_rejected(shop, f'Missing key environments."next".path in {self.workspace}; a workspace_version 3 '
                                   'named environment sets path.')
        # Without a checkout choice and without a section environment, the default one is needed.
        self.workspace.write_text(named.replace('[environments.default]', '[environments.other]'))
        (shop / 'oasis-checkout.toml').unlink()
        self.assert_rejected(shop, f'Unknown environment "default"; {self.workspace} declares: other, next.')

    def test_invalid_tables_series_and_section_values_are_refused(self):
        shop = self.checkout('shop')
        file = self.workspace
        for text, message in (
                ('workspace_version = 3\ntooling = 1\n\n' + SECTION_19, 'Invalid tooling configuration.'),
                ('workspace_version = 3\nseries = 1\n', f'Invalid [series] in {file}.'),
                ('workspace_version = 3\nseries."19.0" = 1\n', f'Invalid [series."19.0"] in {file}.'),
                ('workspace_version = 3\nenvironments = 1\n\n' + SECTION_19, f'Invalid [environments] in {file}.'),
                (ONE + '\n[environments]\nnext = 1\n', f'Invalid environment "next" in {file}.'),
                (ONE + '\n[series."16.0"]\nlogs = \'logs/16.0\'\n',
                 f'Unknown series "16.0" in {file}; supported: {oasis_test_env.SUPPORTED_TEXT}.'),
                (ONE + "series_exceptions = 'report_xlsx'\n",
                 f'Invalid series."19.0".series_exceptions in {file}: use a list of module names.'),
                (TWO.replace("series_exceptions = ['report_xlsx']", "series_exceptions = ['report-xlsx']"),
                 f'Invalid series."15.0".series_exceptions in {file}: use a list of module names.')):
            with self.subTest(text=text):
                file.write_text(text)
                self.assert_rejected(shop, message)

    def test_invalid_addons_paths_are_refused_without_a_traceback(self):
        shop = self.checkout('shop', ('shop_sale', '19.0.1.0.0'))
        for value in ("[['.']]", "[{ path = '.' }]", "'.'", '[]', "['']"):
            for text, series in ((ONE, '19.0'), (TWO, '19.0'), (TWO, '15.0')):
                with self.subTest(value=value, sections=text.count('[series.'), series=series):
                    old = "addons_paths = ['.']\n" if series == '19.0' else "addons_paths = ['.', 'addons']\n"
                    section = text.index(f'[series."{series}"]')
                    file = text[:section] + text[section:].replace(old, f'addons_paths = {value}\n', 1)
                    self.workspace.write_text(file)
                    self.assert_rejected(shop, f'Invalid series."{series}".addons_paths in {self.workspace}: use a '
                                               'list of paths.')

    # -- development users per series (v0.23.0 S3) --------------------------------------------

    def test_a_section_may_hold_its_own_development_users(self):
        # The section's development table is not a [tooling] key: every assignment stays as before, and the
        # series' table replaces the top-level [development] as a whole (no key of one fills the other).
        self.workspace.write_text(TWO + DEVELOPMENT_15 + TOP_DEVELOPMENT)
        shop = self.checkout('shop', checkout_file="odoo_version = '19.0'\n")
        billing = self.checkout('billing', checkout_file="odoo_version = '15.0'\n")
        self.assert_output(shop, self.expected(shop))
        self.assert_output(billing, self.expected_15(billing))
        for root, table, name in (
                (billing, {'administrator_login': 'admin15', 'demo_modules': ['stock'],
                           'users': [{'login': 'clerk', 'name': 'Clerk 15', 'groups': ['example.group_clerk']}]},
                 'series."15.0".development'),
                (shop, {'administrator_login': 'local_admin',
                        'users': [{'login': 'seller', 'name': 'Seller 19', 'groups': ['sale_19.group_seller']}]},
                 'development')):
            with self.subTest(root=root.name):
                document = self.config.configuration(root)[0]
                self.assertNotIn('development', document['tooling'])
                self.assertEqual(self.config.development(document), (table, name))
        # Without a top-level [development], a series without its own has none (MISSING).
        self.workspace.write_text(TWO + DEVELOPMENT_15)
        document = self.config.configuration(shop)[0]
        self.assertEqual(self.config.development(document), (self.config.MISSING, 'development'))

    def test_an_invalid_section_development_table_is_refused_naming_it(self):
        # The checks of [development] (tools/dev_users.py), in every section whichever series the checkout uses.
        shop = self.checkout('shop', checkout_file="odoo_version = '19.0'\n")
        file = self.workspace
        users = '[[series."15.0".development.users]]\n'
        prefix = f'Invalid series."15.0".development in {file}: '
        for table, reason in (
                ('', 'set administrator_login'),
                ("administrator_login = 'admin15'\npassword = 'not-a-real-secret'\n",
                 'unknown key password; it may set administrator_login, users and demo_modules'),
                ("administrator_login = 'admin 15'\n",
                 'the logins (administrator_login and every user login) must be distinct, of letters, digits and '
                 '. _ @ + -'),
                ("administrator_login = 'admin15'\ndemo_modules = 'stock'\n",
                 'demo_modules must be a list of distinct module names'),
                ("administrator_login = 'admin15'\ndemo_modules = ['stock', 'stock']\n",
                 'demo_modules must be a list of distinct module names'),
                ("administrator_login = 'admin15'\nusers = 'clerk'\n",
                 f'users must be a list of {users.strip()} tables'),
                (f"administrator_login = 'admin15'\n{users}login = 'clerk'\nname = 'Clerk'\ngroups = []\n",
                 'each user sets login, name (one line of text) and groups (a non-empty list of XML ids '
                 '<module>.<name>), nothing else'),
                (f"administrator_login = 'admin15'\n{users}login = 'clerk'\nname = 'Clerk'\n"
                 "groups = ['not-an-xml-id']\n", 'each user sets login, name (one line of text) and groups '
                 '(a non-empty list of XML ids <module>.<name>), nothing else'),
                (f"administrator_login = 'admin15'\n{users}login = 'clerk'\nname = 'Clerk'\n"
                 "groups = ['example.group_clerk']\npassword = 'not-a-real-secret'\n", 'each user sets login, name '
                 '(one line of text) and groups (a non-empty list of XML ids <module>.<name>), nothing else'),
                (f"administrator_login = 'clerk'\n{users}login = 'clerk'\nname = 'Clerk'\n"
                 "groups = ['example.group_clerk']\n",
                 'the logins (administrator_login and every user login) must be distinct, of letters, digits and '
                 '. _ @ + -')):
            with self.subTest(table=table):
                file.write_text(TWO + '\n[series."15.0".development]\n' + table)
                self.assert_rejected(shop, prefix + reason + '.')
        file.write_text(TWO.replace("series_exceptions = ['report_xlsx']\n",
                                    "series_exceptions = ['report_xlsx']\ndevelopment = 'admin15'\n"))
        self.assert_rejected(shop, prefix + 'use a table with administrator_login, and optional users and '
                                            'demo_modules.')

    def test_demo_module_names_keep_the_rule_of_development(self):
        # config.MODULE_NAME is the [A-Za-z0-9_]+ tools/dev_users.py checked demo_modules with before v0.23.0 (L3):
        # ASCII letters, digits and _ in any order, nothing else; the same rule in a section's own table.
        reason = 'demo_modules must be a list of distinct module names'
        for name in ('stock', 'l10n_ar_edi', 'Sale_2', '0_module', '_', '9'):
            with self.subTest(accepted=name):
                self.assertIsNone(self.config.development_problem(
                    {'administrator_login': 'admin15', 'demo_modules': [name]}))
        for name in ('', 'stock-x', 'stock.x', 'stock x', 'stock\n', '../stock', 'stöck'):
            with self.subTest(rejected=name):
                self.assertEqual(self.config.development_problem(
                    {'administrator_login': 'admin15', 'demo_modules': [name]}), reason)
        shop = self.checkout('shop', checkout_file="odoo_version = '19.0'\n")
        table = "\n[series.\"15.0\".development]\nadministrator_login = 'admin15'\ndemo_modules = ['{}']\n"
        self.workspace.write_text(TWO + table.format('l10n_ar_0'))
        self.config.configuration(shop)
        self.workspace.write_text(TWO + table.format('stock-x'))
        self.assert_rejected(shop, f'Invalid series."15.0".development in {self.workspace}: {reason}.')

    # -- workspace_document -------------------------------------------------------------------

    def test_workspace_document_without_a_series_reads_only_a_lone_section(self):
        document, name = self.config.workspace_document(self.workspace)
        self.assertEqual((document['tooling']['version'], document['tooling']['logs'], name), ('19.0', 'logs/19.0', ''))
        self.workspace.write_text(TWO)
        with self.assertRaises(self.config.InvalidConfig) as caught:
            self.config.workspace_document(self.workspace)
        self.assertEqual(str(caught.exception), f'{self.workspace} configures several Odoo series: 19.0, 15.0; name '
                                                'the series of the checkout (odoo_version in its oasis-checkout.toml).')
        document, _name = self.config.workspace_document(self.workspace, series='15.0')
        self.assertEqual(document['tooling']['logs'], 'logs/15.0')


class DoctorVersion3Tests(unittest.TestCase):
    """doctor through the entry point shows a version 3 checkout's series and checks the isolation of its sections,
    as with version 2; fake git, docker and flock first on PATH."""

    setUp_fixture = WorkspaceVersion3Tests.setUp
    checkout = WorkspaceVersion3Tests.checkout

    def setUp(self):
        self.setUp_fixture()
        bindir = self.scratch / 'bin'
        bindir.mkdir()
        for name, text in (('git', 'echo "git version 2.47.1"'), ('docker', 'echo "Docker Compose version v2.29.1"'),
                           ('flock', 'exit 0')):
            (bindir / name).write_text(f'#!/bin/sh\n{text}\n')
            (bindir / name).chmod(0o755)
        os.environ['PATH'] = f'{bindir}:/usr/bin:/bin'
        for series, port in (('19.0', 5419), ('15.0', 5415)):
            directory = self.project / 'config' / series
            directory.mkdir(parents=True)
            (directory / 'compose.yml').write_text(f"name: acme{port}\nservices:\n  db:\n    ports:\n"
                                                   f"      - '127.0.0.1:{port}:5432'\n")
            (directory / 'odoo.conf').write_text(f'[options]\ndb_port = {port}\n')
            (directory / '.env').write_text('ODOO_DB_USER=me\n')
        self.workspace.write_text(TWO)

    def doctor(self, root):
        result = subprocess.run([sys.executable, '-B', str(CLI), '--project', str(root), 'doctor'], text=True,
                                capture_output=True, env=dict(os.environ), stdin=subprocess.DEVNULL)
        self.assertEqual(result.stderr, '')
        return result.returncode, result.stdout

    def test_doctor_shows_the_series_and_checks_the_isolation_of_the_sections(self):
        cafe = self.checkout('cafe', ('cafe_sale', '15.0.1.0.0'))
        code, report = self.doctor(cafe)
        self.assertIn('PASS series=15.0 from=manifests\nPASS series_exceptions=report_xlsx\n'
                      'PASS series_isolation=19.0,15.0\nPASS agent_destructive=deny\n', report)
        self.assertEqual(code, 1)  # the environments and sources of this fixture do not exist
        self.workspace.write_text(TWO.replace("'acme15_dev_'", "'acme_dev_'").replace("'acme15_test_", "'acme_test_"))
        code, report = self.doctor(cafe)
        self.assertIn('PASS series=15.0 from=manifests\nPASS series_exceptions=report_xlsx\n'
                      'FAIL series_isolation=prefixes series=19.0,15.0\n'
                      f'  fix: set dev_prefix and test_prefix under [series."15.0"] in {self.workspace} to a pair '
                      'of its own\nPASS agent_destructive=deny\n', report)

    # Moved from the version 2 tests (v0.22.0 T8): the isolation checks of the sections.

    def test_doctor_fails_sections_that_share_a_port_prefixes_a_compose_project_or_an_env_file(self):
        self.workspace.write_text(TWO.replace("'acme15_dev_'", "'acme_dev_'").replace("'acme15_test_", "'acme_test_")
                                  .replace("env_file = 'config/15.0/.env'", "env_file = 'config/19.0/.env'"))
        compose = self.project / 'config/15.0/compose.yml'
        compose.write_text("name: acme5419\nservices:\n  db:\n    ports:\n      - '127.0.0.1:5419:5432'\n")
        (self.project / 'config/15.0/odoo.conf').write_text('[options]\ndb_port = 5419\n')
        cafe = self.checkout('cafe', ('cafe_sale', '15.0.1.0.0'))
        code, report = self.doctor(cafe)
        self.assertIn(
            'PASS series_exceptions=report_xlsx\n'
            'FAIL series_isolation=db_port series=19.0,15.0\n'
            f'  fix: publish another port to 5432 in {compose} and set db_port in '
            f'{self.project / "config/15.0/odoo.conf"} to it\n'
            'FAIL series_isolation=compose_project series=19.0,15.0\n'
            f'  fix: set another top-level name: in {compose}\n'
            'FAIL series_isolation=prefixes series=19.0,15.0\n'
            f'  fix: set dev_prefix and test_prefix under [series."15.0"] in {self.workspace} to a pair of its own\n'
            'FAIL series_isolation=env_file series=19.0,15.0\n'
            f'  fix: set env_file under [series."15.0"] in {self.workspace} to a file of its own\n'
            'PASS agent_destructive=deny\n', report)
        self.assertEqual(code, 1)
        # One compose file for both: the fix is a compose file of its own.
        self.workspace.write_text(TWO.replace("compose = 'config/15.0/compose.yml'", "compose = 'config/19.0/compose.yml'"))
        code, report = self.doctor(cafe)
        own = f'  fix: set compose under [series."15.0"] in {self.workspace} to a compose file of its own\n'
        self.assertIn('PASS series_exceptions=report_xlsx\n'
                      f'FAIL series_isolation=db_port series=19.0,15.0\n{own}'
                      f'FAIL series_isolation=compose_project series=19.0,15.0\n{own}'
                      'PASS agent_destructive=deny\n', report)

    def test_a_section_whose_compose_file_is_missing_or_unreadable_has_unknown_facts(self):
        """Isolation skips what cannot be read; the checkout of that series gets its normal compose FAIL."""
        compose = self.project / 'config/15.0/compose.yml'
        compose.unlink()
        shop = self.checkout('shop', checkout_file="odoo_version = '19.0'\n")
        cafe = self.checkout('cafe', ('cafe_sale', '15.0.1.0.0'))
        own = 'FAIL compose=missing\n  fix: oasis setup --apply\n'
        for state in ('missing', 'unreadable'):
            with self.subTest(state=state):
                if state == 'unreadable':
                    compose.mkdir()  # exists, but cannot be read as a file
                    own = f'FAIL compose=unreadable\n  fix: make {compose} readable by you\n'
                code, report = self.doctor(shop)
                self.assertIn('PASS series=19.0 from=checkout\nPASS series_isolation=19.0,15.0\n'
                              'PASS agent_destructive=deny\n', report)
                self.assertTrue(report.endswith('\ndoctor_failures=%d\n' % report.count('\nFAIL ')), report)
                code, report = self.doctor(cafe)
                self.assertIn('PASS series=15.0 from=manifests\nPASS series_exceptions=report_xlsx\n'
                              'PASS series_isolation=19.0,15.0\nPASS agent_destructive=deny\n', report)
                self.assertIn(own, report)
                self.assertIn('PASS env_file\n', report)  # doctor keeps going after the compose FAIL
                self.assertEqual(code, 1)
        # A shared value of the readable facts is still reported when the compose facts are unknown.
        self.workspace.write_text(TWO.replace("'acme15_dev_'", "'acme_dev_'").replace("'acme15_test_", "'acme_test_"))
        code, report = self.doctor(shop)
        self.assertIn('PASS series=19.0 from=checkout\nFAIL series_isolation=prefixes series=19.0,15.0\n'
                      f'  fix: set dev_prefix and test_prefix under [series."15.0"] in {self.workspace} to a pair '
                      'of its own\nPASS agent_destructive=deny\n', report)

    def test_isolation_reads_a_compose_port_it_cannot_read_as_unknown(self):
        """series_facts keeps going when the port reader raises (it does not rely on its guard)."""
        spec = importlib.util.spec_from_file_location('oasis_v3_doctor', ROOT / 'tools' / 'doctor.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        document = self.config.checked_workspace(self.workspace)
        for error in (PermissionError(13, 'Permission denied'),
                      UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'invalid start byte')):
            with self.subTest(error=type(error).__name__):
                def raising(path, error=error):
                    raise error
                facts = module.series_facts(self.config, document, self.workspace, '15.0', raising)
                self.assertEqual((facts['db_port'], facts['compose_project'], facts['dev_prefix']),
                                 (None, 'acme5415', 'acme15_dev_'))

    def test_doctor_names_setup_for_a_series_without_a_section(self):
        self.workspace.write_text(ONE)
        cafe = self.checkout('cafe', ('cafe_sale', '15.0.1.0.0'))
        code, report = self.doctor(cafe)
        self.assertEqual(code, 1)
        self.assertTrue(report.startswith(
            f'FAIL configuration={cafe} is an Odoo 15.0 checkout (the series of its module manifests), but '
            f'{self.workspace} has no [series."15.0"] section: run oasis setup to add it.\n'
            '  fix: oasis setup --apply\nPASS git=2.47.1\n'), report)


if __name__ == '__main__':
    unittest.main()
