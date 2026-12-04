"""Translations export and load (v0.24.0 S1, S2): `oasis export-translations <module> <database> [-l <lang>]...`
and `oasis load-translations <module> <database> -l <lang>`, through the public entry point.

The lifecycle fixture (tests/test_lifecycle.py) with its own fakes: the environment's Python records every Odoo argv
and the ODOO_DATA_DIR it sees; docker answers the queries the tools send (whether the database exists, the module's
state, the database's active languages) from FAKE_* variables and records every call. A refusal is checked to start
no Odoo; the ones that come before the database service are checked to run nothing at all. Nothing outside the
scratch fixture is touched.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import re
import shlex
import unittest

import test_lifecycle as lifecycle

ENTRY = str(lifecycle.STAGE / 'oasis')
# The environment's Python: the version probes as in test_lifecycle (use_odoo_15 rewrites them), then one line per
# Odoo run with its argv and the ODOO_DATA_DIR it inherits; FAKE_ODOO_EXIT is its exit code.
FAKE_PYTHON = '''#!/bin/sh
if [ "$1" = "-c" ]; then echo 3.12; exit 0; fi
if [ "$2" = "--version" ]; then echo "Odoo Server 19.0"; exit 0; fi
printf "odoo %s\\n" "$*" >> "$FAKE_LOG"
printf "env ODOO_DATA_DIR=%s\\n" "${ODOO_DATA_DIR-<unset>}" >> "$FAKE_LOG"
exit "${FAKE_ODOO_EXIT:-0}"
'''
# The database service: FAKE_DATABASES (space separated) exist; FAKE_INITIALIZED (t) whether Odoo initialized them;
# FAKE_MODULE_STATE (installed) the module's state, not_found for none; FAKE_LANGS the active languages
# (<iso code>\\t<code> lines).
FAKE_DOCKER = r'''#!/usr/bin/env python3
import os, re, sys
argv = sys.argv[1:]
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write('docker ' + ' '.join(argv) + '\n')
if 'exec' not in argv:
    raise SystemExit(0)
sql = argv[-1]
if 'SELECT 1 FROM pg_database' in sql:
    if re.search(r"datname = '([^']*)'", sql).group(1) in os.environ.get('FAKE_DATABASES', '').split():
        print(1)
elif 'to_regclass' in sql:
    print(os.environ.get('FAKE_INITIALIZED', 't'))
elif 'FROM ir_module_module' in sql:
    state = os.environ.get('FAKE_MODULE_STATE', 'installed')
    if state != 'not_found':
        print(state + '\t19.0.1.0.0')
elif 'FROM res_lang' in sql:
    sys.stdout.write(os.environ.get('FAKE_LANGS', 'en\ten_US\nes\tes_ES\nes_AR\tes_AR\n'))
'''
EXPORT_USAGE = f'Usage: {ENTRY} export-translations <module> <database> [-l <lang>]...\n'
LOAD_USAGE = f'Usage: {ENTRY} load-translations <module> <database> -l <lang>\n'
EXPORT_HELP = EXPORT_USAGE + (
    "Exports the module's terms from an existing managed database (dev_prefix/test_prefix, with the\n"
    'checkout slug in a checkout that has one) where the module is installed, into the module in this\n'
    'checkout: without -l the template <module>/i18n/<module>.pot, with -l <lang> (repeatable)\n'
    '<module>/i18n/<lang>.po, replacing the file that is there. <lang> is the ISO code of a language\n'
    'active in the database (es, es_AR): the name Odoo gives its .po file.\n'
    'Prints exported=<path> for each file. A missing database, a module that is not installed and a\n'
    'language that is not active are refused before Odoo starts (docs/translations.md).\n'
    '--lang <lang> is the same option as -l <lang>.\n')
LOAD_HELP = LOAD_USAGE + (
    'Loads <module>/i18n/<lang>.po of this checkout into an existing managed database (dev_prefix/\n'
    'test_prefix, with the checkout slug in a checkout that has one) where the module is installed,\n'
    'overwriting the terms already there. <lang> is the ISO code of a language active in the database\n'
    '(es, es_AR), the name of its .po file. A missing .po exits 2 naming the export-translations\n'
    'command. Prints loaded=<path>. A missing database, a module that is not installed and a language\n'
    'that is not active are refused before Odoo starts (docs/translations.md).\n'
    '--lang <lang> is the same option as -l <lang>.\n')


class TranslationsFixture(unittest.TestCase):
    setUp_fixture = lifecycle.LifecycleTests.setUp
    invoke = lifecycle.LifecycleTests.invoke
    unchanged = lifecycle.LifecycleTests.unchanged

    def setUp(self):
        self.setUp_fixture()
        self.python.write_text(FAKE_PYTHON)
        (self.bindir / 'docker').write_text(FAKE_DOCKER)
        self.env.pop('ODOO_DATA_DIR', None)
        self.env['FAKE_DATABASES'] = 'cc_dev_coffee cc_test_coffee'
        self.odoo = 'odoo ' + str(self.source / 'odoo-bin')
        self.conf = self.root / 'dev/odoo.conf'
        self.data = self.root / 'data'
        self.i18n = self.root / 'coffee/i18n'

    def log(self):
        return self.commands.read_text().splitlines() if self.commands.exists() else []

    def odoo_runs(self):
        """(argv line, ODOO_DATA_DIR line) of each Odoo run."""
        lines = self.log()
        return [(line, lines[index + 1]) for index, line in enumerate(lines) if line.startswith('odoo ')]

    def assert_refused(self, result, stderr, ran_nothing=False):
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', stderr))
        self.assertEqual(self.odoo_runs(), [])
        if ran_nothing:
            self.unchanged()

    def oasis_command(self, *args):
        return shlex.join(['oasis', '--project', str(self.root), *args])

    def activation(self, language):
        # v0.24.0 field finding F7: the refusal names how to activate the language.
        code = (f"env['res.lang']._activate_lang(env['res.lang'].with_context(active_test=False).search("
                f"[('iso_code', '=', '{language}')], limit=1).code); env.cr.commit()")
        return f'Activate it with: echo {shlex.quote(code)} | {self.oasis_command("odoo-shell", "cc_dev_coffee")}\n'


class ExportTests(TranslationsFixture):
    def test_the_template_without_a_language_on_19(self):
        result = self.invoke('export-translations', 'coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'exported={self.i18n}/coffee.pot\n', ''))
        # 19.0's i18n subcommand takes -c and -d only: the data directory reaches it through ODOO_DATA_DIR.
        self.assertEqual(self.odoo_runs(), [
            (f'{self.odoo} i18n export -c {self.conf} -d cc_dev_coffee coffee', f'env ODOO_DATA_DIR={self.data}')])

    def test_each_language_as_its_code_after_the_module_on_19(self):
        # -l takes several codes (nargs='+'), so the module comes before it; Odoo names each file by the ISO code.
        result = self.invoke('export-translations', 'coffee', 'cc_dev_coffee', '-l', 'es', '-l', 'es_AR', '-l', 'es')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'exported={self.i18n}/es.po\nexported={self.i18n}/es_AR.po\n', ''))
        self.assertEqual(self.odoo_runs(), [
            (f'{self.odoo} i18n export -c {self.conf} -d cc_dev_coffee coffee -l es_ES es_AR',
             f'env ODOO_DATA_DIR={self.data}')])

    def test_lang_is_the_same_option_as_l_v0_25_0(self):
        # v0.25.0 S11: --lang <lang> does what -l <lang> does, alone or mixed with it (the -l form is pinned by
        # test_each_language_as_its_code_after_the_module_on_19).
        observed = []
        for options in (('-l', 'es', '-l', 'es_AR'), ('--lang', 'es', '--lang', 'es_AR'), ('--lang', 'es', '-l', 'es_AR')):
            with self.subTest(options=options):
                if self.commands.exists():
                    self.commands.unlink()
                result = self.invoke('export-translations', 'coffee', 'cc_dev_coffee', *options)
                observed.append((result.returncode, result.stdout, result.stderr, self.odoo_runs()))
        self.assertEqual(observed[0], (0, f'exported={self.i18n}/es.po\nexported={self.i18n}/es_AR.po\n', '', [
            (f'{self.odoo} i18n export -c {self.conf} -d cc_dev_coffee coffee -l es_ES es_AR',
             f'env ODOO_DATA_DIR={self.data}')]))
        self.assertEqual(observed[1:], [observed[0]] * 2)

    def test_a_composed_addons_path_goes_before_the_subcommand_on_19(self):
        # An odoo.conf without addons_path gets the --addons-path install-module gets, before `i18n` (the one option
        # odoo/cli/command.py reads there).
        self.conf.write_text('[options]\n')
        install = self.invoke('install-module', 'coffee', 'cc_dev_coffee')
        self.assertEqual((install.returncode, install.stderr), (0, ''))
        [(line, _env)] = self.odoo_runs()
        # The fake joins the argv with spaces and the fixture's paths hold one: the option ends before --data-dir.
        addons = re.search(r' (--addons-path=.+?) --data-dir=', line).group(1)
        self.commands.unlink()
        result = self.invoke('export-translations', 'coffee', 'cc_dev_coffee', '-l', 'es')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, f'exported={self.i18n}/es.po\n', ''))
        self.assertEqual(self.odoo_runs(), [
            (f'{self.odoo} {addons} i18n export -c {self.conf} -d cc_dev_coffee coffee -l es_ES',
             f'env ODOO_DATA_DIR={self.data}')])

    def test_one_run_per_file_with_the_i18n_options_on_15(self):
        lifecycle.use_odoo_15(self)
        result = self.invoke('export-translations', 'coffee', 'cc_test_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'exported={self.i18n}/coffee.pot\n', ''))
        base = f'{self.odoo} -c {self.conf} --data-dir={self.data}'
        self.assertEqual(self.odoo_runs(), [
            (f'{base} --i18n-export={self.i18n}/coffee.pot --modules=coffee -d cc_test_coffee --stop-after-init',
             'env ODOO_DATA_DIR=<unset>')])
        # 15.0 opens the file itself: oasis creates the i18n directory.
        self.assertTrue(self.i18n.is_dir())
        self.commands.unlink()
        result = self.invoke('export-translations', 'coffee', 'cc_test_coffee', '-l', 'es', '-l', 'es_AR')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, f'exported={self.i18n}/es.po\nexported={self.i18n}/es_AR.po\n', ''))
        self.assertEqual(self.odoo_runs(), [
            (f'{base} --i18n-export={self.i18n}/es.po -l es_ES --modules=coffee -d cc_test_coffee --stop-after-init',
             'env ODOO_DATA_DIR=<unset>'),
            (f'{base} --i18n-export={self.i18n}/es_AR.po -l es_AR --modules=coffee -d cc_test_coffee '
             '--stop-after-init', 'env ODOO_DATA_DIR=<unset>')])

    def test_a_failing_odoo_run_ends_the_export_with_its_code(self):
        self.env['FAKE_ODOO_EXIT'] = '1'
        result = self.invoke('export-translations', 'coffee', 'cc_dev_coffee', '-l', 'es')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', ''))
        lifecycle.use_odoo_15(self)
        self.commands.unlink()
        result = self.invoke('export-translations', 'coffee', 'cc_dev_coffee', '-l', 'es', '-l', 'es_AR')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', ''))
        self.assertEqual(len(self.odoo_runs()), 1)

    def test_help(self):
        result = self.invoke('export-translations', '--help')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, EXPORT_HELP, ''))
        self.unchanged()

    def test_usage_errors_run_nothing(self):
        for args in ((), ('coffee',), ('coffee', 'cc_dev_coffee', '-l'), ('coffee', 'cc_dev_coffee', 'es'),
                     ('coffee', '-l', 'es'), ('coffee', 'cc_dev_coffee', '--lang'), ('--help', 'coffee'),
                     ('coffee', 'cc_dev_coffee', '-l', 'es', 'extra'), ('coffee', 'cc_dev_coffee', '--lang=es')):
            with self.subTest(args=args):
                self.assert_refused(self.invoke('export-translations', *args), EXPORT_USAGE, ran_nothing=True)

    def test_names_are_checked_before_anything_runs(self):
        cases = (
            (('nope', 'cc_dev_coffee'), 'Module not found in this repository: nope\n'),
            (("coffee';", 'cc_dev_coffee'), 'Module must use only letters, numbers, and underscores.\n'),
            (('coffee', 'cc_dev_coffee', '-l', "es';"),
             "Language must be an ISO code such as es, es_AR or sr@latin: es';\n"),
            (('coffee', 'other_db'), 'Managed databases must use cc_dev_<name> or cc_test_<name>: other_db\n'),
            (('coffee', 'cc_dev_coffee_trash_20260101_000000'),
             'Database names ending in _trash_<YYYYMMDD>_<HHMMSS> are reserved for the trash: '
             'cc_dev_coffee_trash_20260101_000000\n'),
            (('coffee', 'cc_test_coffee_r0a1b2c'),
             'Database names ending in _r<6 hex> are reserved for disposable runs: cc_test_coffee_r0a1b2c\n'))
        for args, stderr in cases:
            with self.subTest(args=args):
                self.assert_refused(self.invoke('export-translations', *args), stderr, ran_nothing=True)

    def test_a_missing_database_is_refused_before_odoo_starts(self):
        self.env['FAKE_DATABASES'] = ''
        self.assert_refused(self.invoke('export-translations', 'coffee', 'cc_dev_coffee'),
                            'Database cc_dev_coffee does not exist; create it with: '
                            f'{self.oasis_command("create-database", "--plan")}\n')

    def test_a_module_that_is_not_installed_is_refused_before_odoo_starts(self):
        for variables, state in (({'FAKE_MODULE_STATE': 'uninstalled'}, 'uninstalled'),
                                 ({'FAKE_MODULE_STATE': 'to install'}, 'to install'),
                                 ({'FAKE_MODULE_STATE': 'not_found'}, 'not_found'),
                                 ({'FAKE_INITIALIZED': 'f'}, 'uninitialized')):
            with self.subTest(state=state):
                self.env.update(variables)
                self.assert_refused(self.invoke('export-translations', 'coffee', 'cc_dev_coffee', '-l', 'es'),
                                    f'Module coffee is not installed in cc_dev_coffee (state: {state}); install it '
                                    f'with: {self.oasis_command("install-module", "coffee", "cc_dev_coffee")}\n')
                self.assertFalse(self.i18n.exists())
                for name in variables:
                    del self.env[name]

    def test_a_language_that_is_not_active_is_refused_before_odoo_starts(self):
        lifecycle.use_odoo_15(self)
        for language in ('fr', 'es_ES'):
            with self.subTest(language=language):
                self.assert_refused(
                    self.invoke('export-translations', 'coffee', 'cc_dev_coffee', '-l', 'es', '-l', language),
                    f'Language {language} is not active in cc_dev_coffee; its active languages by ISO code (the .po '
                    'file name): en, es, es_AR\n' + self.activation(language))
                self.assertFalse(self.i18n.exists())


class LoadTests(TranslationsFixture):
    def setUp(self):
        super().setUp()
        self.i18n.mkdir()
        self.po = self.i18n / 'es.po'
        self.po.write_text('msgid ""\nmsgstr ""\n')

    def test_load_overwrites_with_the_import_subcommand_on_19(self):
        result = self.invoke('load-translations', 'coffee', 'cc_dev_coffee', '-l', 'es')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, f'loaded={self.po}\n', ''))
        self.assertEqual(self.odoo_runs(), [
            (f'{self.odoo} i18n import -c {self.conf} -d cc_dev_coffee -w -l es_ES {self.po}',
             f'env ODOO_DATA_DIR={self.data}')])

    def test_lang_is_the_same_option_as_l_v0_25_0(self):
        # v0.25.0 S11: --lang <lang> does what -l <lang> does (the -l form is pinned by
        # test_load_overwrites_with_the_import_subcommand_on_19).
        observed = []
        for option in ('-l', '--lang'):
            with self.subTest(option=option):
                if self.commands.exists():
                    self.commands.unlink()
                result = self.invoke('load-translations', 'coffee', 'cc_dev_coffee', option, 'es')
                observed.append((result.returncode, result.stdout, result.stderr, self.odoo_runs()))
        self.assertEqual(observed[0], (0, f'loaded={self.po}\n', '', [
            (f'{self.odoo} i18n import -c {self.conf} -d cc_dev_coffee -w -l es_ES {self.po}',
             f'env ODOO_DATA_DIR={self.data}')]))
        self.assertEqual(observed[1], observed[0])

    def test_load_overwrites_with_the_i18n_options_on_15(self):
        lifecycle.use_odoo_15(self)
        result = self.invoke('load-translations', 'coffee', 'cc_dev_coffee', '-l', 'es')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, f'loaded={self.po}\n', ''))
        self.assertEqual(self.odoo_runs(), [
            (f'{self.odoo} -c {self.conf} --data-dir={self.data} --i18n-import={self.po} -l es_ES --i18n-overwrite '
             '-d cc_dev_coffee --stop-after-init', 'env ODOO_DATA_DIR=<unset>')])

    def test_a_failing_odoo_run_ends_the_load_with_its_code(self):
        self.env['FAKE_ODOO_EXIT'] = '3'
        result = self.invoke('load-translations', 'coffee', 'cc_dev_coffee', '-l', 'es')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (3, '', ''))

    def test_a_missing_po_exits_2_naming_the_export_command(self):
        result = self.invoke('load-translations', 'coffee', 'cc_dev_coffee', '-l', 'es_AR')
        self.assert_refused(result, f'Missing {self.i18n}/es_AR.po; export it with: '
                            f'{self.oasis_command("export-translations", "coffee", "cc_dev_coffee", "-l", "es_AR")}'
                            '\n', ran_nothing=True)

    def test_help(self):
        result = self.invoke('load-translations', '--help')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, LOAD_HELP, ''))
        self.unchanged()

    def test_usage_errors_run_nothing(self):
        for args in ((), ('coffee', 'cc_dev_coffee'), ('coffee', 'cc_dev_coffee', '-l'),
                     ('coffee', 'cc_dev_coffee', '-l', 'es', '-l', 'es_AR'), ('coffee', '-l', 'es', 'cc_dev_coffee'),
                     ('coffee', 'cc_dev_coffee', '--lang'), ('coffee', 'cc_dev_coffee', '--lang', 'es', '-l', 'es'),
                     ('coffee', 'cc_dev_coffee', '--lang=es'), ('--help', 'coffee')):
            with self.subTest(args=args):
                self.assert_refused(self.invoke('load-translations', *args), LOAD_USAGE, ran_nothing=True)

    def test_names_are_checked_before_anything_runs(self):
        cases = (
            (('nope', 'cc_dev_coffee', '-l', 'es'), 'Module not found in this repository: nope\n'),
            (('coffee', 'cc_dev_coffee', '-l', '../es'),
             'Language must be an ISO code such as es, es_AR or sr@latin: ../es\n'),
            (('coffee', 'other_db', '-l', 'es'),
             'Managed databases must use cc_dev_<name> or cc_test_<name>: other_db\n'))
        for args, stderr in cases:
            with self.subTest(args=args):
                self.assert_refused(self.invoke('load-translations', *args), stderr, ran_nothing=True)

    def test_database_module_and_language_are_refused_before_odoo_starts(self):
        self.env['FAKE_DATABASES'] = ''
        self.assert_refused(self.invoke('load-translations', 'coffee', 'cc_dev_coffee', '-l', 'es'),
                            'Database cc_dev_coffee does not exist; create it with: '
                            f'{self.oasis_command("create-database", "--plan")}\n')
        self.env['FAKE_DATABASES'] = 'cc_dev_coffee'
        self.env['FAKE_MODULE_STATE'] = 'uninstalled'
        self.assert_refused(self.invoke('load-translations', 'coffee', 'cc_dev_coffee', '-l', 'es'),
                            'Module coffee is not installed in cc_dev_coffee (state: uninstalled); install it with: '
                            f'{self.oasis_command("install-module", "coffee", "cc_dev_coffee")}\n')
        del self.env['FAKE_MODULE_STATE']
        self.env['FAKE_LANGS'] = 'en\ten_US\n'
        self.assert_refused(self.invoke('load-translations', 'coffee', 'cc_dev_coffee', '-l', 'es'),
                            'Language es is not active in cc_dev_coffee; its active languages by ISO code (the .po '
                            'file name): en\n' + self.activation('es'))


if __name__ == '__main__':
    unittest.main()
