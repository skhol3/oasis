"""The Odoo capability table (tools/odoo_versions.py) and the version-neutral tool sources."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
from pathlib import Path
import importlib.util
import re
import sys
import subprocess
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
SPEC = importlib.util.spec_from_file_location('odoo_versions', TOOLS / 'odoo_versions.py')
odoo_versions = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(odoo_versions)


class CapabilityTableTests(unittest.TestCase):
    ODOO_19 = {
        'python': ('3.10', '3.14'), 'python_default': '3.12', 'postgres_min': 13,
        'postgres_default': 17, 'second_port_option': '--gevent-port',
        'demo_off_args': ['--without-demo'], 'demo_on_args': ['--with-demo'],
        'second_port_conf_option': 'gevent_port',
        'test_tags_implies_stop': True, 'test_class_filter': True,
        'dev_option': '--dev', 'dev_features': ['access', 'qweb', 'reload', 'replica', 'xml'],
        'dev_all': ['access', 'qweb', 'reload', 'xml'], 'dev_reload_packages': ['inotify', 'watchdog'],
        'user_groups_field': 'group_ids', 'runtime_requirements': [],
        # v0.22.0 S5: no ldap_override (setup proposes no overrides).
        'configuration_reads_environment': True,
        # v0.22.0 S6: how doctor --environment reads the modules' external_dependencies (module.py:53, :594-599).
        'manifest_names': ['__manifest__.py'], 'manifest_python_markers': True,
        # v0.24.0 S1, S2: the i18n subcommand (odoo/cli/i18n.py).
        'translations_command': 'i18n',
        # v0.27.0 S8: recipes/ renders into references/19.0/.
        'recipes': True}
    # v0.15.0 S2, read from the local 15.0 source (tools/odoo_versions.py cites the lines).
    ODOO_15 = {
        'python': ('3.7', '3.12'), 'python_default': '3.9', 'postgres_min': 12,
        'postgres_default': 14, 'second_port_option': '--longpolling-port', 'second_port_conf_option': 'longpolling_port',
        'demo_off_args': ['--without-demo=all'], 'demo_on_args': [],
        'test_tags_implies_stop': False, 'test_class_filter': True,
        'dev_option': '--dev',
        'dev_features': ['ipdb', 'pdb', 'pudb', 'wdb', 'qweb', 'reload', 'werkzeug', 'xml'],
        'dev_all': ['pdb', 'reload', 'qweb', 'werkzeug', 'xml'], 'dev_reload_packages': ['inotify', 'watchdog'],
        'user_groups_field': 'groups_id',
        'runtime_requirements': [('setuptools<81', 'Odoo 15.0 imports pkg_resources without listing setuptools, '
                                  'which provides it: an environment uv creates has none and uv pip sync would '
                                  'remove it; setuptools advises <81 to keep pkg_resources.')],
        'configuration_reads_environment': False,
        # v0.22.0 S6: __openerp__.py too (module.py:22); pkg_resources skips no entry on its marker (:472-488).
        'manifest_names': ['__manifest__.py', '__openerp__.py'], 'manifest_python_markers': False,
        # v0.24.0 S1, S2: the --i18n-export/--i18n-import options (odoo/tools/config.py:261-275).
        'translations_command': 'options',
        'recipes': True}
    # v0.27.0 S8, read from the 20.0 source (commit ddc89c84; tools/odoo_versions.py cites the lines): 19.0's row but
    # Python 3.12-3.14 and PostgreSQL 16 (release.py:39-41), with no recipes yet.
    ODOO_20 = {**ODOO_19, 'python': ('3.12', '3.14'), 'python_default': '3.12', 'postgres_min': 16,
               'postgres_default': 16, 'recipes': False}
    # The rows, in table order: the one place these tests name the series (v0.33.0 S6).
    TABLE = {'19.0': ODOO_19, '15.0': ODOO_15, '20.0': ODOO_20}

    def test_odoo_19_15_and_20_are_supported_with_their_capabilities(self):
        self.assertEqual(odoo_versions.CAPABILITIES, self.TABLE)
        # 19.0 stays first: the series a tool takes when it has to pick one (setup's machine file check); 20.0 is
        # added after the existing rows (v0.27.0 S8, L3: no series is made a default).
        self.assertEqual(list(odoo_versions.CAPABILITIES), list(self.TABLE))
        self.assertEqual(odoo_versions.supported(), list(self.TABLE))
        self.assertEqual(oasis_test_env.SUPPORTED_SERIES, tuple(self.TABLE))
        self.assertEqual(oasis_test_env.SUPPORTED_TEXT, ', '.join(self.TABLE))

    def test_recipe_series_are_the_supported_series_with_recipes(self):
        # v0.27.0 S8: 20.0 has no recipe yet; the recipe tools name it in their refusal.
        recipes = [version for version, row in self.TABLE.items() if row['recipes']]
        self.assertEqual(odoo_versions.recipe_series(), recipes)
        without = [version for version in self.TABLE if version not in recipes]
        self.assertTrue(without)
        for version in without:
            with self.subTest(version=version):
                self.assertEqual(odoo_versions.no_recipe(version),
                                 f'Odoo {version} has no recipe yet (recipes: {", ".join(recipes)}).')

    def test_capability_reads_one_key(self):
        for version, table in self.TABLE.items():
            for key, value in table.items():
                with self.subTest(version=version, key=key):
                    self.assertEqual(odoo_versions.capability(version, key), value)

    def test_capability_returns_a_copy_of_lists(self):
        odoo_versions.capability('19.0', 'demo_off_args').append('--with-demo')
        self.assertEqual(odoo_versions.capability('19.0', 'demo_off_args'), ['--without-demo'])

    def test_dev_features_form_a_closed_set_in_every_series(self):
        # The dev mode selector is built from this table (v0.12.0 S4): every series declares its
        # option, its features (closed set of plain words), what `all` turns on and the packages
        # of which one makes `reload` work.
        for version in odoo_versions.supported():
            with self.subTest(version=version):
                features = odoo_versions.capability(version, 'dev_features')
                self.assertRegex(odoo_versions.capability(version, 'dev_option'), r'^--[a-z][a-z-]*$')
                self.assertTrue(features)
                self.assertEqual(len(set(features)), len(features))
                for feature in features:
                    self.assertRegex(feature, r'^[a-z]+$')
                self.assertLessEqual(set(odoo_versions.capability(version, 'dev_all')), set(features))
                packages = odoo_versions.capability(version, 'dev_reload_packages')
                self.assertEqual(bool(packages), 'reload' in features)
        odoo_versions.capability('19.0', 'dev_features').append('pdb')
        self.assertNotIn('pdb', odoo_versions.capability('19.0', 'dev_features'))

    def test_default_python_lies_in_the_series_range(self):
        # The Python of a workspace that sets [tooling].environment instead of named environments.
        for version in odoo_versions.supported():
            with self.subTest(version=version):
                self.assertTrue(odoo_versions.python_supported(
                    version, odoo_versions.capability(version, 'python_default')))

    def test_default_postgres_is_supported_by_its_series(self):
        # The PostgreSQL of the compose file oasis setup writes (v0.14.0 L13): never below the minimum.
        for version in odoo_versions.supported():
            with self.subTest(version=version):
                default = odoo_versions.capability(version, 'postgres_default')
                self.assertIs(type(default), int)
                self.assertGreaterEqual(default, odoo_versions.capability(version, 'postgres_min'))

    def test_unknown_version_is_a_clear_error(self):
        for version, shown in (('12.0', '"12.0"'), ('16.0', '"16.0"'), ('15', '"15"'), ('19', '"19"'),
                               (19.0, '19.0'), (15.0, '15.0'), (None, 'null')):
            with self.subTest(version=version):
                with self.assertRaises(odoo_versions.UnsupportedVersion) as caught:
                    odoo_versions.capability(version, 'python')
                self.assertEqual(str(caught.exception),
                                 f'Unsupported Odoo version {shown}; supported: {oasis_test_env.SUPPORTED_TEXT}.')
        self.assertTrue(issubclass(odoo_versions.UnsupportedVersion, ValueError))

    def test_unknown_key_is_a_programming_error(self):
        with self.assertRaises(KeyError):
            odoo_versions.capability('19.0', 'longpolling')

    def test_python_range_is_inclusive_and_numeric(self):
        for python, expected in (('3.10', True), ('3.12', True), ('3.14', True), ('3.9', False),
                                 ('3.15', False), ('2.7', False), ('4.0', False), ('3.100', False)):
            with self.subTest(python=python):
                self.assertIs(odoo_versions.python_supported('19.0', python), expected)
        for python, expected in (('3.7', True), ('3.10', True), ('3.12', True), ('3.6', False), ('3.13', False)):
            with self.subTest(series='15.0', python=python):
                self.assertIs(odoo_versions.python_supported('15.0', python), expected)
        # v0.27.0 S8: 20.0 needs 3.12 to 3.14 (odoo/release.py:39-40 of the 20.0 source).
        for python, expected in (('3.12', True), ('3.13', True), ('3.14', True), ('3.11', False), ('3.10', False),
                                 ('3.15', False)):
            with self.subTest(series='20.0', python=python):
                self.assertIs(odoo_versions.python_supported('20.0', python), expected)
        for python in ('3', '3.12.1', '3.x', ' 3.12', '', 3.12, None, '03.12'):
            with self.subTest(python=python):
                self.assertIs(odoo_versions.python_supported('19.0', python), False)


class CheckoutSkillsTests(unittest.TestCase):
    """v0.29.0 S2: checkout_skills names nothing for a configuration tools/config.py refuses (InvalidConfig, which its
    load raises for every refusal) and lets any other error, a programming error, propagate."""
    CONFIG_SPEC = importlib.util.spec_from_file_location('oasis_config_for_skills', TOOLS / 'config.py')

    def setUp(self):
        self.config = importlib.util.module_from_spec(self.CONFIG_SPEC)
        self.CONFIG_SPEC.loader.exec_module(self.config)
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.directory = Path(self.scratch.name)

    def config_loading(self, load):
        """tools/config.py outside git (git fails, no .git), with load in place of its own."""
        config = self.config

        def git_checkout(directory):
            raise config.GitFailed('exit 128')
        return types.SimpleNamespace(GitFailed=config.GitFailed, InvalidConfig=config.InvalidConfig,
                                     git_checkout=git_checkout, dot_git=lambda directory: None, load=load)

    def test_a_refused_configuration_names_nothing(self):
        def refuse(error):
            def load(root, series_guard=True):
                raise error
            return load
        series = odoo_versions.supported()[0]
        for error in (self.config.InvalidConfig('Invalid TOML.'), self.config.MissingSeries('no section')):
            with self.subTest(error=type(error).__name__):
                self.assertIsNone(odoo_versions.checkout_skills(series, self.directory,
                                                                self.config_loading(refuse(error))))
        # The real loader on a directory without a workspace file refuses it too.
        self.assertIsNone(odoo_versions.checkout_skills(series, self.directory, self.config_loading(self.config.load)))

    def test_any_other_error_propagates(self):
        series = odoo_versions.supported()[0]
        for error in (TypeError('load() got an unexpected keyword argument'), AttributeError('no attribute'),
                      KeyError('ODOO_VERSION'), OSError('unreadable')):
            def load(root, series_guard=True, error=error):
                raise error
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(type(error)):
                    odoo_versions.checkout_skills(series, self.directory, self.config_loading(load))
        # git failing in an unexpected way is not GitFailed either.
        config = self.config_loading(lambda root, series_guard=True: {})
        config.git_checkout = lambda directory: 1 / 0
        with self.assertRaises(ZeroDivisionError):
            odoo_versions.checkout_skills(series, self.directory, config)

    def test_a_configured_checkout_names_its_skills(self):
        series = odoo_versions.supported()[0]
        source = self.directory / 'source'
        (source / 'skills').mkdir(parents=True)
        values = {'ODOO_VERSION': series, 'ODOO_SOURCE': str(source)}
        self.assertEqual(odoo_versions.checkout_skills(
            series, self.directory, self.config_loading(lambda root, series_guard=True: values)), source / 'skills')


class VersionNeutralToolsTests(unittest.TestCase):
    # Version-specific Odoo options are rendered from the table through config.py's
    # ODOO_SECOND_PORT_OPTION and ODOO_DEMO_OFF_ARGS (and odoo_versions.py demo_on_args), never
    # written in a tool. --with-demo is also the oasis option of install-module and
    # create-database (and the menu's flag for them): only those lines may name it.
    FLAGS = re.compile(r'--(gevent-port|longpolling-port|without-demo|with-demo)(?![\w-])')
    OASIS_OPTIONS = {
        ('tools/actions.py', "[flag('demo', '--with-demo'), value('module'), value('database')],"),
        ('tools/create-database',
         'usage_line="Usage: $(usage_name) create-database [--with-demo] [--lang <code>] [--country <code>] <module> '
         '<database>"'),
        ('tools/create-database', "'--with-demo opts in to the native Odoo demo loader and project development.demo_modules.'"),
        ('tools/create-database', 'if [[ ${1:-} == --with-demo ]]; then'),
        ('tools/install-module', 'usage="Usage: $(usage_name) install-module [--with-demo] <module> [database]"'),
        ('tools/install-module', 'if [[ ${1:-} == --with-demo ]]; then'),
        ('tools/database_plan.py', "DEMO_OPTION = '--with-demo'"),
        ('tools/dev_users.py', "DEMO_OPTION = '--with-demo'"),
    }

    def test_no_tool_writes_a_version_specific_odoo_option(self):
        found = []
        for path in sorted(TOOLS.rglob('*')):
            if not path.is_file() or path.name == 'odoo_versions.py' or '__pycache__' in path.parts:
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if self.FLAGS.search(line) and (str(path.relative_to(ROOT)), line.strip()) not in self.OASIS_OPTIONS:
                    found.append(f'{path.relative_to(ROOT)}:{number}: {line.strip()}')
        self.assertEqual(found, [])

    def test_the_guard_sees_every_series_option(self):
        for line in ('run_odoo -i x --with-demo --stop-after-init', "'--longpolling-port=8073'",
                     '--gevent-port 1', 'args=(--without-demo=all)'):
            with self.subTest(line=line):
                self.assertRegex(line, self.FLAGS)
        self.assertNotRegex('--with-demos --without-demo-data', self.FLAGS)

    # The series itself is read from the configuration (ODOO_VERSION) or the table: besides
    # odoo_versions.py, no tool and not the oasis entry point names it. The pattern covers every series of the table
    # (v0.33.0 S6): its text (19.0), its version_info form ((19, 0)) and a release_is_19 name.
    SERIES = re.compile('|'.join(
        rf'(?<![\w.]){re.escape(series)}(?!\d)|\({major}, {minor}\)|release_is_{major}(?!\d)'
        for series in odoo_versions.supported() for major, minor in [series.split('.')]))

    def test_no_tool_names_the_odoo_series(self):
        found = []
        self.assertTrue((ROOT / 'oasis').is_file())
        for path in [*sorted(TOOLS.rglob('*')), ROOT / 'oasis']:
            if not path.is_file() or path.name == 'odoo_versions.py' or '__pycache__' in path.parts:
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if self.SERIES.search(line):
                    found.append(f'{path.relative_to(ROOT)}:{number}: {line.strip()}')
        self.assertEqual(found, [])

    def test_the_series_guard_sees_every_series_of_the_table(self):
        for series in odoo_versions.supported():
            major, minor = series.split('.')
            for line in (f"version = '{series}'", f'if info[:2] == ({major}, {minor}):', f'release_is_{major}=1'):
                with self.subTest(line=line):
                    self.assertRegex(line, self.SERIES)
            for line in (f'3.{series}', f'1{series}', f'{series}1', f'release_is_{major}1'):
                with self.subTest(line=line):
                    self.assertNotRegex(line, self.SERIES)

    def test_capabilities_can_be_read_from_the_shell(self):
        def read(*args):
            return subprocess.run([sys.executable, '-I', '-B', str(TOOLS / 'odoo_versions.py'), *args],
                                  text=True, capture_output=True)
        for key, expected in (('test_class_filter', 'true\n'), ('second_port_option', '--gevent-port\n'),
                              ('demo_off_args', '--without-demo\n'), ('postgres_min', '13\n'), ('postgres_default', '17\n'),
                              ('dev_option', '--dev\n'), ('dev_features', 'access qweb reload replica xml\n'),
                              ('dev_all', 'access qweb reload xml\n'), ('dev_reload_packages', 'inotify watchdog\n')):
            with self.subTest(key=key):
                result = read('19.0', key)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected, ''))
        for version, key, expected in (('19.0', 'demo_on_args', '--with-demo\n'), ('15.0', 'demo_on_args', '\n'),
                                       ('15.0', 'demo_off_args', '--without-demo=all\n'),
                                       ('15.0', 'second_port_option', '--longpolling-port\n'),
                                       ('19.0', 'second_port_conf_option', 'gevent_port\n'),
                                       ('15.0', 'second_port_conf_option', 'longpolling_port\n'),
                                       ('15.0', 'test_tags_implies_stop', 'false\n'), ('15.0', 'test_class_filter', 'true\n'),
                                       ('15.0', 'python', '3.7 3.12\n'), ('15.0', 'postgres_default', '14\n'),
                                       ('15.0', 'dev_all', 'pdb reload qweb werkzeug xml\n'),
                                       ('19.0', 'manifest_names', '__manifest__.py\n'),
                                       ('15.0', 'manifest_names', '__manifest__.py __openerp__.py\n'),
                                       ('19.0', 'manifest_python_markers', 'true\n'),
                                       ('15.0', 'manifest_python_markers', 'false\n'),
                                       ('19.0', 'translations_command', 'i18n\n'),
                                       ('15.0', 'translations_command', 'options\n'),
                                       # v0.27.0 S8: the 20.0 row.
                                       ('20.0', 'python', '3.12 3.14\n'), ('20.0', 'python_default', '3.12\n'),
                                       ('20.0', 'postgres_min', '16\n'), ('20.0', 'postgres_default', '16\n'),
                                       ('20.0', 'second_port_option', '--gevent-port\n'),
                                       ('20.0', 'demo_off_args', '--without-demo\n'),
                                       ('20.0', 'user_groups_field', 'group_ids\n'),
                                       ('19.0', 'recipes', 'true\n'), ('15.0', 'recipes', 'true\n'),
                                       ('20.0', 'recipes', 'false\n')):
            with self.subTest(version=version, key=key):
                result = read(version, key)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected, ''))
        for args in (('12.0', 'test_class_filter'), ('19.0', 'no_such_key'), ('19.0',), ()):
            with self.subTest(args=args):
                result = read(*args)
                self.assertEqual((result.returncode, result.stdout), (2, ''))
                self.assertTrue(result.stderr.strip())


if __name__ == '__main__':
    unittest.main()
