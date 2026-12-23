"""Fresh development initialization through the public CLI, isolated from Odoo/PG."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import hashlib
import json
import os
from pathlib import Path
import pty
import select
import shlex
import shutil
import signal
import subprocess
import sys
import time
import unittest

import test_lifecycle

ROOT = Path(__file__).resolve().parents[1]
# The entry point the usage lines name (v0.26.0 S5).
ENTRY = (ROOT / 'oasis').resolve()
PROFILE = '''
[development]
administrator_login = 'local_admin'
[[development.users]]
login = 'planner'
name = 'Local Planner'
groups = ['example.group_planner']
[[development.users]]
login = 'manager'
name = 'Local Manager'
groups = ['example.group_manager']
'''

# These doubles implement only the Odoo public operations used by the new command.
FAKE_ODOO = '''
import copy, hashlib, json, os
from pathlib import Path
from types import SimpleNamespace

# Workspace files must not be group-writable (trust rule); keep test results independent of the caller's umask.
os.umask(0o022)
path = Path(os.environ['FAKE_STATE'])
def read():
    return json.loads(path.read_text()) if path.exists() else {}
def save(value):
    path.write_text(json.dumps(value))
def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()
class Config:
    def parse_config(self, args):
        Path(os.environ['FAKE_STATE'] + '.config').write_text(json.dumps(args))
tools = SimpleNamespace(config=Config())
class Database:
    # The signature of odoo/service/db.py in 15.0 and 19.0 (phone left out: oasis never passes it).
    def exp_create_database(self, database, demo, lang, user_password='admin', login='admin', country_code=None):
        if read():
            raise RuntimeError('existing database')
        save({'demo': demo, 'lang': lang, 'country': country_code,
              'users': {login: {'id': 2, 'password': digest(user_password), 'groups': [1, 2]}}, 'commits': 0})
class Common:
    def exp_authenticate(self, database, login, password, agent):
        user = read().get('users', {}).get(login, {})
        return user.get('id') if user.get('password') == digest(password) else False
service = SimpleNamespace(db=Database(), common=Common())
class Cursor:
    def __init__(self):
        self.data = copy.deepcopy(read())
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def commit(self):
        self.data['commits'] += 1
        save(self.data)
class Registry:
    @classmethod
    def new(cls, database):
        return cls()
    def cursor(self):
        return Cursor()
modules = SimpleNamespace(registry=SimpleNamespace(Registry=Registry))
class Users:
    def __init__(self, env):
        self.env = env
    def with_context(self, **kwargs):
        return self
    def search(self, domain, **kwargs):
        return domain[0][2] in self.env.cr.data['users']
    def create(self, values):
        uid = len(self.env.cr.data['users']) + 2
        # The groups field of res.users is the series' (group_ids in 19.0, groups_id in 15.0).
        [field] = [key for key in ('group_ids', 'groups_id') if key in values]
        self.env.cr.data['users'][values['login']] = {
            'id': uid, 'password': digest(values['password']),
            'groups': values[field][0][2], 'groups_field': field,
            'company': values['company_id'], 'companies': values['company_ids'][0][2]}
        return SimpleNamespace(id=uid)
class Environment:
    def __init__(self, cr, uid, context):
        self.cr = cr
        self.company = SimpleNamespace(id=1)
    def __getitem__(self, key):
        assert key == 'res.users'
        return Users(self)
    def ref(self, xmlid):
        refs = {'base.group_user': 1, 'base.group_system': 2,
                'example.group_planner': 3, 'example.group_manager': 4}
        # FAKE_REFS: the roles of modules this Odoo has besides those (a 19.0 module's, say).
        refs.update(json.loads(os.environ.get('FAKE_REFS', '{}')))
        return SimpleNamespace(_name='res.groups', id=refs[xmlid])
api = SimpleNamespace(Environment=Environment, SUPERUSER_ID=1)
'''

# What the output says of each account's password (v0.20.0 S7, S8): never a value.
ADMIN_DEFAULT = "Account local_admin (administrator), password: Odoo's default\n"
GENERATED = 'password: generated, not stored or shown (local_admin can set one in Odoo)'
TYPED = 'password: typed on the terminal'
USERS_GENERATED = f'Account planner, {GENERATED}\nAccount manager, {GENERATED}\n'
ACCOUNTS = ADMIN_DEFAULT + USERS_GENERATED
# Synthetic copies of the files Odoo's database manager form lists its languages and countries from (15.0 and 19.0:
# odoo/addons/base/data, read by exp_list_lang and exp_list_countries of odoo/service/db.py).
LANGUAGES = ('"id","name","code","iso_code"\n"base.lang_en","English (US)","en_US","en"\n'
             '"base.lang_fr","French / Français","fr_FR","fr"\n"base.lang_es_AR","Spanish (AR) / Español (AR)","es_AR","es_AR"\n')
COUNTRIES = ('<?xml version="1.0" encoding="utf-8"?>\n<odoo>\n<data noupdate="1">\n'
             '<record id="us" model="res.country"><field name="name">United States</field>'
             '<field name="code">us</field></record>\n'
             '<record id="ar" model="res.country"><field name="name">Argentina</field>'
             '<field name="code">ar</field></record>\n'
             '<record id="ARS" model="res.currency"><field name="name">ARS</field></record>\n'
             '</data>\n</odoo>\n')
LANGUAGE_OPTIONS = [{'value': 'en_US', 'label': 'English (US)'}, {'value': 'fr_FR', 'label': 'French / Français'},
                    {'value': 'es_AR', 'label': 'Spanish (AR) / Español (AR)'}]
COUNTRY_NONE = {'value': 'none', 'label': "none: no country (the database manager form's empty choice)"}


def digest(password):
    return hashlib.sha256(password.encode()).hexdigest()


class DevelopmentUsersTests(unittest.TestCase):
    def setUp(self):
        test_lifecycle.LifecycleTests.setUp(self)
        self.profile = self.root / 'oasis-workspace.toml'
        self.profile.write_text(self.profile.read_text() + PROFILE)
        self.state = self.root / 'state.json'
        self.env['FAKE_STATE'] = str(self.state)
        (self.source / 'odoo/__init__.py').write_text(FAKE_ODOO)
        for package in ('service', 'modules'):
            directory = self.source / 'odoo' / package
            directory.mkdir()
            (directory / '__init__.py').write_text('')
        (self.source / 'odoo/service/db.py').write_text(
            'from .. import Database\nexp_create_database = Database().exp_create_database\n')
        (self.source / 'odoo/service/common.py').write_text(
            'from .. import Common\nexp_authenticate = Common().exp_authenticate\n')
        (self.source / 'odoo/modules/registry.py').write_text('from .. import Registry\n')
        (self.source / 'odoo-bin').write_text('')
        self.python.write_text('#!' + sys.executable + '\n'
            'import json, os, sys\n'
            'from pathlib import Path\n'
            'if sys.argv[1] == "-c": print("3.12"); sys.exit(0)\n'
            'if "--version" in sys.argv: print("Odoo Server 19.0"); sys.exit(0)\n'
            'if sys.argv[1].endswith("odoo-bin"):\n'
            ' p=Path(os.environ["FAKE_STATE"]); d=json.loads(p.read_text()); '
            'd["installed"]=True; d.setdefault("installs", []).append(sys.argv[1:]); '
            'p.write_text(json.dumps(d)); sys.exit(0)\n'
            # The runner: FAKE_RUNNER_EXIT ends it with that status, FAKE_RUNNER_RAISE with a traceback (exit 1),
            # FAKE_RUNNER_SLEEP records the pid of its parent in that file and waits; nothing is created.
            'if os.environ.get("FAKE_RUNNER_EXIT"): sys.exit(int(os.environ["FAKE_RUNNER_EXIT"]))\n'
            'if os.environ.get("FAKE_RUNNER_RAISE"): raise RuntimeError("runner crashed")\n'
            'if os.environ.get("FAKE_RUNNER_SLEEP"):\n'
            ' import time; Path(os.environ["FAKE_RUNNER_SLEEP"]).write_text(str(os.getppid())); time.sleep(30)\n'
            # FAKE_RUNNER_PYTHON runs the runner with that interpreter (an Odoo 15 environment's 3.8 or 3.9),
            # after the FAKE_RUNNER_PRELUDE script when one is given.
            'if os.environ.get("FAKE_RUNNER_PYTHON"):\n'
            ' r = os.environ["FAKE_RUNNER_PYTHON"]\n'
            ' os.execv(r, [r, "-B", *filter(None, [os.environ.get("FAKE_RUNNER_PRELUDE")]), *sys.argv[2:]])\n'
            'os.execv(sys.executable, [sys.executable, *sys.argv[1:]])\n')
        self.python.chmod(0o755)

    def command(self, *args, confirm=True):
        """create-database through the entry point. A creating call (a module, then a database) confirms its
        database, as the refusal names it (v0.20.0 S5: Tier B); confirm=False leaves --confirm out."""
        extra = ['--confirm', args[-1]] if confirm and len(args) >= 2 and not args[-1].startswith('-') else []
        return [sys.executable, '-B', str(ROOT / 'oasis'), '--project', str(self.root),
                'create-database', *args, *extra]

    def invoke(self, *args, confirm=True):
        return subprocess.run(self.command(*args, confirm=confirm), input='', text=True,
                              capture_output=True, env=self.env, timeout=60)

    def confirmation(self, *args):
        return shlex.join(['oasis', '--project', str(self.root), 'create-database', *args])

    def base_data(self):
        """The Odoo source's language and country lists (synthetic); without them Odoo offers en_US only."""
        directory = self.source / 'odoo/addons/base/data'
        directory.mkdir(parents=True)
        (directory / 'res.lang.csv').write_text(LANGUAGES, encoding='utf-8')
        (directory / 'res_country_data.xml').write_text(COUNTRIES, encoding='utf-8')
        return directory

    def test_a_wrong_confirm_is_refused_naming_the_exact_command(self):
        # v0.25.0 S17: without --confirm it creates the database (test_without_confirm_it_creates_the_database_v0_25_0;
        # it refused there from v0.20.0 S5 to v0.24.0). The configuration is checked first; nothing runs, no password
        # is asked.
        result = self.invoke('coffee', 'cc_dev_coffee', '--confirm', 'cc_dev_other', confirm=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
            'ERROR: --confirm cc_dev_other does not name the database cc_dev_coffee; nothing changed. Run: '
            + self.confirmation('coffee', 'cc_dev_coffee', '--confirm', 'cc_dev_coffee') + '\n'
            + '--confirm repeats what the operation changes: cc_dev_coffee (the database it creates).\n')))
        self.assertFalse(self.state.exists())
        # An invalid configuration is still reported first.
        self.profile.write_text(test_lifecycle.WORKSPACE + PROFILE + "password = 'not-a-real-secret'\n")
        result = self.invoke('coffee', 'cc_dev_coffee', confirm=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'ERROR: Invalid development user configuration.\n'))

    def test_dry_run_prints_the_database_kind_module_demo_language_and_country(self):
        # v0.20.0 S12: without --lang and --country, en_US and no country, as before.
        self.base_data()
        for args, database, kind, demo, language, country in (
                (('coffee', 'cc_dev_coffee'), 'cc_dev_coffee', 'dev', 'no', 'en_US', 'none'),
                (('--with-demo', 'coffee', 'cc_dev_coffee'), 'cc_dev_coffee', 'dev', 'yes', 'en_US', 'none'),
                (('--lang', 'es_AR', '--country=AR', 'coffee', 'cc_test_coffee'), 'cc_test_coffee', 'test', 'no',
                 'es_AR', 'ar')):
            with self.subTest(args=args):
                result = self.invoke(*args, '--dry-run')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
                    f'database: {database}\nkind: {kind}\nmodule: coffee\ndemo: {demo}\nlanguage: {language}\n'
                    f'country: {country}\ndry run: nothing changed\n'), ''))
                self.assertFalse(self.state.exists())
                self.assertFalse(self.commands.exists())

    def plan(self, *args):
        result = self.invoke('--plan', '--json', *args, confirm=False)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())
        return json.loads(result.stdout)

    def test_plan_asks_the_name_kind_module_demo_language_and_country(self):
        # v0.20.0 S6, S12: the questions of Odoo's database manager form, and dev, test or both. v0.25.0 S16: demo
        # data off, en_US and no country are recommended and applied when unanswered; the module is applied only when
        # the checkout has one (two here: open). The languages and countries are the Odoo source's, as the form lists
        # them (by name).
        self.base_data()
        (self.root / 'tea').mkdir()
        (self.root / 'tea/__manifest__.py').touch()
        document = self.plan()
        self.assertEqual((document['format'], document['version'], document['command'], document['checkout'],
                          document['complete'], document['open'], document['databases']),
                         ('oasis-database-plan', 1, 'create-database', str(self.root), False,
                          ['suffix', 'kind', 'module'], []))
        self.assertEqual(document['questions'], [
            {'id': 'suffix', 'text': 'Name of the new database after cc_dev_ or cc_test_ (letters, digits and '
                                     'underscores)',
             'options': [], 'recommended': None, 'flag': '--answer suffix=<name>', 'answer': None, 'origin': None},
            {'id': 'kind', 'text': 'Kind of the new database: dev, test or both',
             'options': [{'value': 'dev', 'label': 'a development database cc_dev_<suffix>'},
                         {'value': 'test', 'label': 'a test database cc_test_<suffix>'},
                         {'value': 'both', 'label': 'both: cc_dev_<suffix> and cc_test_<suffix>'}],
             'recommended': None, 'flag': '--answer kind=<dev|test|both>', 'answer': None, 'origin': None},
            {'id': 'module', 'text': 'Module create-database installs in the new database',
             'options': [{'value': 'coffee', 'label': 'coffee'}, {'value': 'tea', 'label': 'tea'}],
             'recommended': None, 'flag': '--answer module=<module>', 'answer': None, 'origin': None},
            {'id': 'demo', 'text': "Load Odoo's demo data into the new database",
             'options': [{'value': 'no', 'label': 'without demo data'},
                         {'value': 'yes', 'label': "with Odoo's demo data and [development].demo_modules"}],
             'recommended': 'no', 'flag': '--answer demo=<no|yes>', 'answer': 'no', 'origin': 'recommended'},
            {'id': 'language', 'text': 'Language of the new database: Odoo loads it and gives it to the '
                                       'administrator, as its database manager form does',
             'options': LANGUAGE_OPTIONS, 'recommended': 'en_US', 'flag': '--answer language=<code>',
             'answer': 'en_US', 'origin': 'recommended'},
            {'id': 'country', 'text': "Country of the new database's company: Odoo sets the company's country and "
                                      "currency (and the users' time zone when the country has only one), as its "
                                      'database manager form does',
             'options': [COUNTRY_NONE, {'value': 'ar', 'label': 'Argentina'},
                         {'value': 'us', 'label': 'United States'}],
             'recommended': 'none', 'flag': '--answer country=<code|none>', 'answer': 'none',
             'origin': 'recommended'}])
        self.assertNotIn('kind', document['inferred'])
        self.assertEqual(document['inferred']['dev_prefix']['value'], 'cc_dev_')
        self.assertEqual(document['inferred']['test_prefix']['value'], 'cc_test_')
        self.assertIn('not per database', document['inferred']['test_prefix']['origin'])
        for line in ('demo: no (recommended)', 'language: en_US (recommended)', 'country: none (recommended)',
                     'open question module: Module create-database installs in the new database. Answer with '
                     '--answer module=<module> (no recommended answer).'):
            self.assertIn(line, document['lines'])
        self.assertEqual([line for line in document['lines'] if line.startswith('open question')],
                         ['open question suffix: Name of the new database after cc_dev_ or cc_test_ (letters, digits '
                          'and underscores). Answer with --answer suffix=<name> (no recommended answer).',
                          'open question kind: Kind of the new database: dev, test or both. Answer with --answer '
                          'kind=<dev|test|both> (no recommended answer).',
                          'open question module: Module create-database installs in the new database. Answer with '
                          '--answer module=<module> (no recommended answer).'])
        self.assertEqual(document['lines'][-1], 'nothing changed: answer the open questions above '
                         '(docs/dev-database.md#the-plan-of-a-new-database), then run the plan again')

    def test_without_the_source_lists_the_plan_offers_what_odoo_does(self):
        # Odoo's scan_languages falls back to en_US when res.lang.csv cannot be read; without the countries' file
        # only none is left (exp_list_countries fails there).
        questions = {question['id']: question for question in self.plan()['questions']}
        self.assertEqual(questions['language']['options'], [{'value': 'en_US', 'label': 'English'}])
        self.assertEqual(questions['country']['options'], [COUNTRY_NONE])

    ANSWERS = ('--answer', 'suffix=training', '--answer', 'module=coffee')

    def test_answered_plan_prints_the_dry_run_and_the_command(self):
        # v0.25.0 S17: the command has no --confirm (Tier A).
        self.base_data()
        for kind, demo, language, country, options in (
                ('dev', 'no', 'en_US', 'none', ('--lang', 'en_US')),
                ('test', 'yes', 'es_AR', 'AR', ('--with-demo', '--lang', 'es_AR', '--country', 'ar'))):
            with self.subTest(kind=kind):
                database = f'cc_{kind}_training'
                document = self.plan(*self.ANSWERS, '--answer', f'kind={kind}', '--answer', f'demo={demo}',
                                     '--answer', f'language={language}', '--answer', f'country={country}')
                self.assertEqual((document['complete'], document['open']), (True, []))
                command = self.confirmation(*options, 'coffee', database)
                self.assertEqual(document['databases'], [{'database': database, 'kind': kind, 'command': command,
                                                          'module': 'coffee', 'demo': demo == 'yes',
                                                          'language': language,
                                                          'country': None if country == 'none' else 'ar'}])
                self.assertEqual([question['origin'] for question in document['questions']], ['from --answer'] * 6)
                tail = document['lines'][document['lines'].index(f'database: {database}'):]
                self.assertEqual(tail, [f'database: {database}', f'kind: {kind}', 'module: coffee', f'demo: {demo}',
                                        f'language: {language}', f'country: {country.lower()}',
                                        'dry run: nothing changed', f'run: {command}',
                                        'nothing changed: run the command above to create the database'])

    def test_both_gives_the_dry_run_and_the_command_of_each_database(self):
        answers = self.root / 'answers.json'
        answers.write_text(json.dumps({'suffix': 'shop', 'kind': 'both', 'module': 'coffee', 'demo': 'no',
                                       'language': 'en_US', 'country': 'none'}))
        result = self.invoke('--plan', '--answers', str(answers), confirm=False)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        dev = self.confirmation('--lang', 'en_US', 'coffee', 'cc_dev_shop')
        test = self.confirmation('--lang', 'en_US', 'coffee', 'cc_test_shop')
        dry_run = 'module: coffee\ndemo: no\nlanguage: en_US\ncountry: none\ndry run: nothing changed\n'
        self.assertTrue(result.stdout.endswith(
            f'database: cc_dev_shop\nkind: dev\n{dry_run}database: cc_test_shop\nkind: test\n{dry_run}'
            f'run: {dev}\nrun: {test}\n'
            'nothing changed: run each command above to create its database\n'), result.stdout)
        self.assertIn('kind: both (from --answers)\n', result.stdout)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    def test_a_slugged_checkout_names_its_namespace(self):
        (self.root / 'oasis-checkout.toml').write_text("[tooling]\ncheckout_slug = 'wt_1'\n")
        document = self.plan(*self.ANSWERS, '--answer', 'kind=both', '--answer', 'demo=no', '--answer',
                             'language=en_US', '--answer', 'country=none')
        self.assertEqual([entry['database'] for entry in document['databases']],
                         ['cc_dev_wt_1_training', 'cc_test_wt_1_training'])
        self.assertEqual(document['inferred']['checkout_slug']['value'], 'wt_1')

    def test_refused_plan_answers_change_nothing(self):
        self.base_data()
        complete = ('--answer', 'demo=no', '--answer', 'language=en_US', '--answer', 'country=none')
        for args, stderr in (
                (('--answer', 'module=tea'), 'ERROR: Invalid answer tea for module: answer coffee.\n'),
                (('--answer', 'demo=maybe'), 'ERROR: Invalid answer maybe for demo: answer no or yes.\n'),
                (('--answer', 'kind=staging'), 'ERROR: Invalid answer staging for kind: answer dev, test or both.\n'),
                (('--answer', 'language=xx_XX'),
                 'ERROR: Invalid answer xx_XX for language: answer en_US, fr_FR or es_AR.\n'),
                (('--answer', 'country=zz'), 'ERROR: Invalid answer zz for country: answer none, ar or us.\n'),
                (('--answer', 'prefix=acme_dev_'), 'ERROR: --answer: unknown question prefix (this plan asks suffix, '
                                                   'kind, module, demo, language, country).\n'),
                ((*self.ANSWERS, '--answer', 'kind=dev', *complete[:-2], '--answer', 'suffix=x'),
                 'ERROR: The question suffix is answered twice: by --answer and by --answer.\n'),
                (('--answer', 'suffix=', '--answer', 'kind=dev'),
                 'ERROR: Invalid answer for suffix: the name needs at least one character after the prefix.\n'),
                (('--answer', 'suffix=bad-name', '--answer', 'module=coffee', '--answer', 'kind=dev', *complete),
                 'ERROR: Initialization requires a named development or test database.\n'),
                (('--answer', 'suffix=x_r1a2b3c', '--answer', 'module=coffee', '--answer', 'kind=dev', *complete),
                 'ERROR: Database names ending in _r<6 hex> are reserved for disposable runs: cc_dev_x_r1a2b3c\n'),
                # A test database leaves room for verify-module's _update sibling (config.py's test_database rule).
                (('--answer', 'suffix=' + 'x' * 49, '--answer', 'module=coffee', '--answer', 'kind=test', *complete),
                 f'ERROR: Test databases with an _update sibling must be at most 56 bytes: cc_test_{"x" * 49}\n')):
            with self.subTest(args=args):
                result = self.invoke('--plan', '--json', *args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', stderr))
                self.assertFalse(self.state.exists())
                self.assertFalse(self.commands.exists())
        self.profile.write_text(test_lifecycle.WORKSPACE + PROFILE + "password = 'not-a-real-secret'\n")
        result = self.invoke('--plan', *self.ANSWERS, '--answer', 'kind=dev', *complete, confirm=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'ERROR: Invalid development user configuration.\n'))
        self.assertFalse(self.state.exists())

    def test_a_refused_answer_of_a_long_list_names_the_plan_instead_of_every_option(self):
        directory = self.base_data()
        (directory / 'res.lang.csv').write_text('"code","name"\n' + ''.join(
            f'"l{number:02}_XX","Language {number:02}"\n' for number in range(11)), encoding='utf-8')
        result = self.invoke('--plan', '--answer', 'language=en_US', confirm=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
            'ERROR: Invalid answer en_US for language: answer one of the 11 options of the question '
            '(create-database --plan --json lists them).\n')))

    BASE = ('--answer', 'suffix=shop', '--answer', 'kind=dev')

    def test_unanswered_demo_language_and_country_take_their_recommended_answers_v0_25_0(self):
        # v0.25.0 S16: demo (no), language (en_US) and country (none) are applied when unanswered, with the origin
        # recommended (setup's applied answers say `recommended (no terminal)`; the plan has no terminal): with the
        # checkout's one module applied too, the name and the kind are all the plan needs, in JSON and in text.
        self.base_data()
        document = self.plan(*self.BASE)
        self.assertEqual((document['complete'], document['open']), (True, []))
        self.assertEqual({question['id']: (question['recommended'], question['answer'], question['origin'])
                          for question in document['questions']},
                         {'suffix': (None, 'shop', 'from --answer'), 'kind': (None, 'dev', 'from --answer'),
                          'module': ('coffee', 'coffee', 'recommended'), 'demo': ('no', 'no', 'recommended'),
                          'language': ('en_US', 'en_US', 'recommended'),
                          'country': ('none', 'none', 'recommended')})
        command = self.confirmation('--lang', 'en_US', 'coffee', 'cc_dev_shop')
        self.assertEqual(document['databases'], [{'database': 'cc_dev_shop', 'kind': 'dev', 'command': command,
                                                  'module': 'coffee', 'demo': False, 'language': 'en_US',
                                                  'country': None}])
        result = self.invoke('--plan', *self.BASE, confirm=False)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual(result.stdout, '\n'.join(document['lines']) + '\n')
        lines = result.stdout.splitlines()
        self.assertEqual(lines[lines.index('suffix: shop (from --answer)'):], [
            'suffix: shop (from --answer)', 'kind: dev (from --answer)', 'module: coffee (recommended)',
            'demo: no (recommended)', 'language: en_US (recommended)', 'country: none (recommended)',
            'database: cc_dev_shop', 'kind: dev', 'module: coffee', 'demo: no', 'language: en_US', 'country: none',
            'dry run: nothing changed', f'run: {command}',
            'nothing changed: run the command above to create the database'])
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    def test_the_one_module_is_applied_and_several_or_none_stay_open_v0_25_0(self):
        # v0.25.0 S16: the module is applied only when the checkout has exactly one; with two, or none, it stays open
        # with no recommended answer and nothing is planned.
        module = self.plan(*self.BASE)['questions'][2]
        self.assertEqual((module['id'], module['recommended'], module['answer'], module['origin']),
                         ('module', 'coffee', 'coffee', 'recommended'))
        (self.root / 'tea').mkdir()
        (self.root / 'tea/__manifest__.py').touch()
        for options in ([{'value': 'coffee', 'label': 'coffee'}, {'value': 'tea', 'label': 'tea'}], []):
            with self.subTest(modules=len(options)):
                if not options:
                    (self.root / 'tea/__manifest__.py').unlink()
                    (self.root / 'coffee/__manifest__.py').unlink()
                document = self.plan(*self.BASE)
                self.assertEqual((document['complete'], document['open'], document['databases']),
                                 (False, ['module'], []))
                module = document['questions'][2]
                self.assertEqual((module['options'], module['recommended'], module['answer'], module['origin']),
                                 (options, None, None, None))
                self.assertEqual(document['lines'][-2:], [
                    'open question module: Module create-database installs in the new database. Answer with '
                    '--answer module=<module> (no recommended answer).',
                    'nothing changed: answer the open questions above (docs/dev-database.md#the-plan-of-a-new-database), '
                    'then run the plan again'])

    def test_an_explicit_answer_wins_over_the_recommended_one_v0_25_0(self):
        # v0.25.0 S16: an answer, by --answer or --answers, replaces the recommended one.
        self.base_data()
        document = self.plan(*self.BASE, '--answer', 'module=coffee', '--answer', 'demo=yes', '--answer',
                             'language=es_AR', '--answer', 'country=AR')
        self.assertEqual([(question['answer'], question['origin']) for question in document['questions']],
                         [('shop', 'from --answer'), ('dev', 'from --answer'), ('coffee', 'from --answer'),
                          ('yes', 'from --answer'), ('es_AR', 'from --answer'), ('ar', 'from --answer')])
        self.assertEqual(document['databases'][0]['command'], self.confirmation(
            '--with-demo', '--lang', 'es_AR', '--country', 'ar', 'coffee', 'cc_dev_shop'))
        answers = self.root / 'answers.json'
        answers.write_text(json.dumps({'suffix': 'shop', 'kind': 'dev', 'country': 'us'}))
        document = self.plan('--answers', str(answers), '--answer', 'demo=yes')
        self.assertEqual([(question['id'], question['answer'], question['origin'])
                          for question in document['questions']],
                         [('suffix', 'shop', 'from --answers'), ('kind', 'dev', 'from --answers'),
                          ('module', 'coffee', 'recommended'), ('demo', 'yes', 'from --answer'),
                          ('language', 'en_US', 'recommended'), ('country', 'us', 'from --answers')])
        self.assertEqual(document['databases'][0]['command'], self.confirmation(
            '--with-demo', '--lang', 'en_US', '--country', 'us', 'coffee', 'cc_dev_shop'))

    def test_without_confirm_it_creates_the_database_v0_25_0(self):
        # v0.25.0 S17 (reverses v0.20.0 S5): Tier A, so --confirm is no longer required; the database is created after
        # the same checks, as with it.
        for args, demo in ((('coffee', 'cc_dev_coffee'), False), (('--with-demo', 'coffee', 'cc_dev_coffee'), True)):
            with self.subTest(args=args):
                result = self.invoke(*args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
                    'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
                state = json.loads(self.state.read_text())
                self.assertEqual((set(state['users']), state['demo']), ({'local_admin', 'planner', 'manager'}, demo))
                self.assertFalse(self.logins_file().exists())
                self.state.unlink()
                self.commands.unlink(missing_ok=True)

    def test_the_right_confirm_still_creates_and_a_wrong_one_is_refused_v0_25_0(self):
        # v0.25.0 S17: --confirm <database> stays accepted and checked, so existing scripts and the menu keep working.
        result = self.invoke('coffee', 'cc_dev_coffee', '--confirm', 'cc_dev_other', confirm=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
            'ERROR: --confirm cc_dev_other does not name the database cc_dev_coffee; nothing changed. Run: '
            + self.confirmation('coffee', 'cc_dev_coffee', '--confirm', 'cc_dev_coffee') + '\n'
            + '--confirm repeats what the operation changes: cc_dev_coffee (the database it creates).\n')))
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())
        result = self.invoke('coffee', 'cc_dev_coffee', '--confirm', 'cc_dev_coffee', confirm=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
        self.assertEqual(set(json.loads(self.state.read_text())['users']), {'local_admin', 'planner', 'manager'})

    def test_plan_usage_error(self):
        result = self.invoke('--plan', 'cc_dev_x', confirm=False)
        self.assertEqual((result.returncode, result.stdout), (2, ''))
        self.assertEqual(result.stderr, f'Usage: {(ROOT / "oasis").resolve()} create-database --plan [--json] '
                                        '[--answer <id>=<value>]... [--answers <file.json>]\n')
        self.assertFalse(self.commands.exists())

    def test_the_plan_options_go_in_any_order(self):
        # v0.24.0 S8 F2: --answers <file> before --plan exited 2 with the usage; --plan may come anywhere, and the
        # output is the one of the same options after --plan.
        self.base_data()
        answers = self.root / 'answers.json'
        answers.write_text(json.dumps({'suffix': 'shop', 'kind': 'dev', 'module': 'coffee', 'demo': 'no',
                                       'language': 'en_US', 'country': 'none'}))
        expected = self.invoke('--plan', '--answers', str(answers), confirm=False)
        self.assertEqual((expected.returncode, expected.stderr), (0, ''), expected.stdout)
        self.assertIn('run: ' + self.confirmation('--lang', 'en_US', 'coffee', 'cc_dev_shop') + '\n', expected.stdout)
        for args in (('--answers', str(answers), '--plan'), (f'--answers={answers}', '--plan')):
            with self.subTest(args=args):
                result = self.invoke(*args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected.stdout, ''))
        expected = self.invoke('--plan', '--json', *self.ANSWERS, '--answer', 'kind=test', confirm=False)
        self.assertEqual((expected.returncode, expected.stderr), (0, ''), expected.stdout)
        for args in (('--json', '--plan', *self.ANSWERS, '--answer', 'kind=test'),
                     (*self.ANSWERS, '--plan', '--json', '--answer', 'kind=test'),
                     (*self.ANSWERS, '--answer', 'kind=test', '--json', '--plan')):
            with self.subTest(args=args):
                result = self.invoke(*args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected.stdout, ''))
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    def test_plan_anywhere_never_creates(self):
        # v0.24.0 S8 F2: a line with --plan is a plan; options it does not take are its usage error, as after --plan.
        usage = (f'Usage: {(ROOT / "oasis").resolve()} create-database --plan [--json] '
                 '[--answer <id>=<value>]... [--answers <file.json>]\n')
        for args in (('coffee', 'cc_dev_x', '--plan'), ('coffee', 'cc_dev_x', '--confirm', 'cc_dev_x', '--plan'),
                     ('--dry-run', '--plan'), ('--plan', '--dry-run'), ('--json', '--plan', '--plan')):
            with self.subTest(args=args):
                result = self.invoke(*args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', usage))
                self.assertFalse(self.state.exists())
                self.assertFalse(self.commands.exists())

    def test_dry_run_and_confirm_go_before_or_after_the_names(self):
        # PRESERVE (v0.24.0 S8 F2): without --plan, --dry-run and --confirm still go anywhere among the module and
        # the database, with the output of the same options after them.
        expected = self.invoke('coffee', 'cc_dev_coffee', '--dry-run', confirm=False)
        self.assertEqual((expected.returncode, expected.stderr), (0, ''), expected.stdout)
        for args in (('--dry-run', 'coffee', 'cc_dev_coffee'), ('coffee', '--dry-run', 'cc_dev_coffee')):
            with self.subTest(args=args):
                result = self.invoke(*args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected.stdout, ''))
        expected = self.invoke('coffee', 'cc_dev_coffee', '--confirm', 'cc_dev_other', confirm=False)
        self.assertEqual(expected.returncode, 2, expected.stderr)
        for args in (('--confirm', 'cc_dev_other', 'coffee', 'cc_dev_coffee'),
                     ('coffee', '--confirm=cc_dev_other', 'cc_dev_coffee')):
            with self.subTest(args=args):
                result = self.invoke(*args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', expected.stderr))
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    def test_the_language_and_the_country_reach_odoo(self):
        # v0.20.0 S12: exp_create_database gets them (both series take country_code); without the options, en_US
        # and no country, as before.
        self.base_data()
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
        state = json.loads(self.state.read_text())
        self.assertEqual((state['lang'], state['country']), ('en_US', None))
        self.state.unlink()
        result = self.invoke('--lang', 'fr_FR', '--country', 'US', 'coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        state = json.loads(self.state.read_text())
        self.assertEqual((state['lang'], state['country']), ('fr_FR', 'us'))

    def test_l_is_the_same_option_as_lang_v0_25_0(self):
        # v0.25.0 S11: -l <code> does what --lang <code> does, in the dry run, the refusal it names and the database it
        # creates (the --lang form is pinned by test_the_language_and_the_country_reach_odoo).
        self.base_data()
        observed = []
        for option in ('--lang', '-l'):
            with self.subTest(option=option):
                dry = self.invoke(option, 'fr_FR', 'coffee', 'cc_dev_coffee', '--dry-run')
                # v0.25.0 S17: a wrong --confirm is the refusal left (without one it creates the database).
                refused = self.invoke('--with-demo', option, 'fr_FR', 'coffee', 'cc_dev_coffee', '--confirm',
                                      'cc_dev_other', confirm=False)
                self.assertFalse(self.state.exists())
                created = self.invoke(option, 'fr_FR', '--country', 'US', 'coffee', 'cc_dev_coffee')
                state = json.loads(self.state.read_text())
                self.state.unlink()
                observed.append([(result.returncode, result.stdout, result.stderr) for result in (dry, refused, created)]
                                + [(state['lang'], state['country'])])
        self.assertEqual(observed[0][0], (0, 'database: cc_dev_coffee\nkind: dev\nmodule: coffee\ndemo: no\n'
                                             'language: fr_FR\ncountry: none\ndry run: nothing changed\n', ''))
        self.assertEqual(observed[0][1][:2], (2, ''))
        self.assertIn('Run: ' + self.confirmation('--with-demo', '--lang', 'fr_FR', 'coffee', 'cc_dev_coffee',
                                                  '--confirm', 'cc_dev_coffee') + '\n', observed[0][1][2])
        self.assertEqual((observed[0][2][0], observed[0][2][2], observed[0][3]), (0, '', ('fr_FR', 'us')))
        self.assertEqual(observed[1], observed[0])
        self.assertIn("--lang <code> (or -l <code>) is one of the Odoo source's languages", self.invoke('--help').stdout)

    def test_an_unknown_language_or_country_is_refused_before_anything(self):
        directory = self.base_data()
        for args, stderr in (
                (('--lang', 'xx_XX'), f'ERROR: Unknown language xx_XX: Odoo 19.0 lists its languages in '
                                      f'{directory / "res.lang.csv"}; create-database --plan --json shows them. No '
                                      'database was created.\n'),
                (('--country', 'zz'), f'ERROR: Unknown country zz: Odoo 19.0 lists its countries in '
                                      f'{directory / "res_country_data.xml"}; create-database --plan --json shows '
                                      'them. No database was created.\n')):
            for confirm in (True, False):
                with self.subTest(args=args, confirm=confirm):
                    result = self.invoke(*args, 'coffee', 'cc_dev_coffee', confirm=confirm)
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', stderr))
                    self.assertFalse(self.state.exists())
                    self.assertFalse(self.commands.exists())
        (directory / 'res_country_data.xml').write_text('<odoo>', encoding='utf-8')
        result = self.invoke('--country', 'ar', 'coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
            f'ERROR: Cannot read the countries of Odoo 19.0: {directory / "res_country_data.xml"}. No database was '
            'created.\n')))
        self.assertFalse(self.state.exists())

    def test_a_test_database_is_created_the_same_way(self):
        # v0.20.0 S12: <test_prefix>[slug_]<suffix>, as a development one: v0.25.0 S17, without --confirm too.
        result = self.invoke('coffee', 'cc_test_coffee', confirm=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc_test_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
        self.state.unlink()
        self.commands.unlink(missing_ok=True)
        result = self.invoke('coffee', 'cc_test_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc_test_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
        self.assertEqual(set(json.loads(self.state.read_text())['users']), {'local_admin', 'planner', 'manager'})
        self.state.unlink()
        self.commands.unlink()
        too_long = 'cc_test_' + 'x' * 49
        result = self.invoke('coffee', too_long)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', f'Test databases with an _update sibling must be at most 56 bytes: {too_long}\n'))
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    def terminal(self, *args, generated=(), logins=('planner', 'manager')):
        """Run on a terminal, typing a password (twice) for each login but those in generated, which
        get Enter at their first prompt. Only the declared users are asked, never the administrator (v0.20.0
        S7); the typed passwords are kept in self.typed."""
        master, slave = pty.openpty()
        process = subprocess.Popen(self.command(*args), stdin=slave, stdout=slave,
                                   stderr=slave, env=self.env, start_new_session=True)
        os.close(slave)
        output = b''
        pending = b''
        secrets = [hashlib.sha256(os.urandom(32)).hexdigest() for _ in logins]
        self.typed = {login: secret for login, secret in zip(logins, secrets) if login not in generated}
        prompts, replies = [], []
        for login, secret in zip(logins, secrets):
            kinds = ('Password',) if login in generated else ('Password', 'Confirm password')
            prompts += [f'{kind} for {login}: '.encode() for kind in kinds]
            replies += ['' if login in generated else secret] * len(kinds)
        try:
            while True:
                if not select.select([master], [], [], 15)[0]:
                    self.fail('Terminal command did not finish or prompt within 15 seconds.')
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
                pending += chunk
                if prompts and prompts[0] in pending:
                    pending = pending.split(prompts.pop(0), 1)[1]
                    os.write(master, replies.pop(0).encode() + b'\n')
            code = process.wait(timeout=5)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            os.close(master)
        self.assertTrue(all(secret.encode() not in output for secret in secrets),
                        'A password was exposed in terminal output.')
        self.assertNotIn(b'Password for local_admin', output)
        return code, output.decode().replace('\r\n', '\n')

    def test_rejects_unmanaged_empty_and_unsafe_names_without_effects(self):
        for database in ('other_db', 'cc_dev_', 'cc_test_', "cc_dev_bad'"):
            result = self.invoke('coffee', database)
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                (2, '', 'ERROR: Initialization requires a named development or test database.\n'))
            self.assertFalse(self.state.exists())
            self.assertFalse(self.commands.exists())

    def test_slugged_checkout_rejects_main_checkout_name_without_effects(self):
        (self.root / 'oasis-checkout.toml').write_text("[tooling]\ncheckout_slug = 'wt_1'\n")
        for database in ('cc_dev_coffee', 'cc_dev_wt_1_'):
            result = self.invoke('coffee', database)
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                (2, '', 'Databases of checkout wt_1 must use cc_dev_wt_1_<name> or '
                        f'cc_test_wt_1_<name>: {database}\n'))
            self.assertFalse(self.state.exists())
            self.assertFalse(self.commands.exists())

    def test_requires_explicit_module_and_database(self):
        # v0.26.0 S5: both lines name the entry point, then the command.
        usage = (f'Usage: {ENTRY} create-database [--with-demo] [--lang <code>] [--country <code>] <module> '
                 '<database>\n'
                 '       ... <module> <database> [--dry-run | --confirm <database>]; '
                 f'or {ENTRY} create-database --plan '
                 '[--json] [--answer <id>=<value>]... [--answers <file.json>]\n')
        for args in (('coffee',), ('coffee', 'cc_dev_coffee', '--bogus'), ('coffee', 'cc_dev_coffee', '--confirm'),
                     ('coffee', 'cc_dev_coffee', 'extra'), ('--lang', 'coffee', 'cc_dev_coffee'),
                     ('--lang', 'en_US', '--lang', 'en_US', 'coffee', 'cc_dev_coffee'),
                     ('-l', 'coffee', 'cc_dev_coffee'), ('-l', 'en_US', '--lang', 'en_US', 'coffee', 'cc_dev_coffee'),
                     ('coffee', 'cc_dev_coffee', '-l'),
                     ('--country=', 'coffee', 'cc_dev_coffee')):
            with self.subTest(args=args):
                result = self.invoke(*args, confirm=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', usage))
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    def test_rejects_invalid_or_secret_profile_before_runtime(self):
        for profile in (PROFILE + "password = 'not-a-real-secret'\n",
                        PROFILE.replace("['example.group_manager']", '[]'),
                        PROFILE.replace('example.group_manager', 'not-an-xml-id')):
            self.profile.write_text(test_lifecycle.WORKSPACE + profile)
            result = self.invoke('coffee', 'cc_dev_coffee')
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, '')
            self.assertEqual(result.stderr, 'ERROR: Invalid development user configuration.\n')
            self.assertFalse(self.state.exists())
            self.assertFalse(self.commands.exists())

    def logins_file(self, database='cc_dev_coffee'):
        """Where versions before 0.20.0 wrote the generated passwords of database: next to the env file."""
        return self.root / 'dev' / f'{database}.logins'

    def assert_no_password_file(self):
        """No password file (v0.20.0 S8): nothing named for logins next to the env file, nor a temporary one."""
        self.assertEqual([item.name for item in self.logins_file().parent.iterdir() if 'logins' in item.name], [])

    def assert_passwords(self, admin='admin', **typed):
        """The database's administrator has the password admin (Odoo's default unless the env file sets one),
        typed users theirs, and every other declared user a generated one, which is neither admin's nor
        another's."""
        users = json.loads(self.state.read_text())['users']
        self.assertEqual(users['local_admin']['password'], digest(admin))
        for login, password in typed.items():
            self.assertEqual(users[login]['password'], digest(password))
        hashes = [user['password'] for user in users.values()]
        self.assertEqual(len(hashes), len(set(hashes)))

    def test_without_a_terminal_the_administrator_keeps_odoos_default_and_users_get_generated_ones(self):
        # v0.20.0 S7, S8: Odoo's default administrator password; no password file; no value in the output.
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual(result.stdout, 'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n'
                         + ACCOUNTS)
        self.assert_passwords()
        self.assertEqual(set(json.loads(self.state.read_text())['users']), {'local_admin', 'planner', 'manager'})
        self.assert_no_password_file()
        # An existing database is refused, as before.
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            'ERROR: Could not create a fresh development database; existing data was not modified.\n')))
        self.assert_no_password_file()

    def test_the_env_file_administrator_password_is_used_and_never_printed(self):
        secret = hashlib.sha256(os.urandom(32)).hexdigest()
        env_file = self.root / 'dev/.env'
        env_file.write_text(f"ODOO_ADMIN_PASSWORD=not-this-one\nODOO_ADMIN_PASSWORD='{secret}'\n")
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual(result.stdout, (
            'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n'
            f'Account local_admin (administrator), password: from {env_file} ODOO_ADMIN_PASSWORD\n' + USERS_GENERATED))
        self.assert_passwords(admin=secret)
        self.assertNotIn(secret, self.commands.read_text())
        self.assert_no_password_file()
        # On a terminal it is not asked either, and never shown.
        self.state.unlink()
        code, output = self.terminal('coffee', 'cc_dev_other')
        self.assertEqual(code, 0, output)
        self.assertNotIn(secret, output)
        self.assertTrue(output.endswith(
            f'Account local_admin (administrator), password: from {env_file} ODOO_ADMIN_PASSWORD\n'
            f'Account planner, {TYPED}\nAccount manager, {TYPED}\n'), output)
        self.assert_passwords(admin=secret, **self.typed)
        # An empty value keeps Odoo's default.
        self.state.unlink()
        env_file.write_text('ODOO_ADMIN_PASSWORD=\n')
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertTrue(result.stdout.endswith(ACCOUNTS), result.stdout)
        self.assert_passwords()

    def test_an_env_file_administrator_password_oasis_cannot_read_is_refused_before_anything(self):
        env_file = self.root / 'dev/.env'
        env_file.write_text('ODOO_ADMIN_PASSWORD="a$b"\n')
        for confirm in (True, False):
            with self.subTest(confirm=confirm):
                result = self.invoke('coffee', 'cc_dev_coffee', confirm=confirm)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
                    f'ERROR: {env_file} sets ODOO_ADMIN_PASSWORD with compose interpolation ($) or a double-quoted '
                    'escape (\\), which oasis does not read: write the value literally in single quotes.\n')))
                self.assertFalse(self.state.exists())
                self.assertFalse(self.commands.exists())
        if os.geteuid() != 0:
            env_file.chmod(0)
            self.addCleanup(env_file.chmod, 0o600)
            result = self.invoke('coffee', 'cc_dev_coffee')
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (2, '', f'ERROR: Cannot read {env_file}.\n'))
            self.assertFalse(self.state.exists())

    def test_an_earlier_logins_file_is_left_alone_without_a_word(self):
        # v0.21.0 S6: no WARN for the <database>.logins file versions before 0.20.0 wrote; it is never read.
        path = self.logins_file()
        path.write_text('# earlier\nlocal_admin earlier-generated-value\n')
        path.chmod(0o600)
        before = path.read_bytes()
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
        self.assertEqual((path.read_bytes(), path.stat().st_mode & 0o777), (before, 0o600))
        self.assert_passwords()

    def test_on_a_terminal_only_declared_users_are_asked_and_nothing_is_stored(self):
        code, output = self.terminal('coffee', 'cc_dev_coffee', generated=('planner',))
        self.assertEqual(code, 0, output)
        self.assertIn('Enter at a password prompt generates one, which is not stored or shown.\n', output)
        self.assertTrue(output.endswith('Development database initialized: cc_dev_coffee\nAccounts ready: 3\n'
                                        + ADMIN_DEFAULT + f'Account planner, {GENERATED}\n'
                                        f'Account manager, {TYPED}\n'), output)
        self.assert_passwords(**self.typed)
        self.assert_no_password_file()
        # Every password typed: no file either.
        self.state.unlink()
        code, output = self.terminal('coffee', 'cc_dev_other')
        self.assertEqual(code, 0, output)
        self.assertTrue(output.endswith(f'Accounts ready: 3\n{ADMIN_DEFAULT}Account planner, {TYPED}\n'
                                        f'Account manager, {TYPED}\n'), output)
        self.assert_passwords(**self.typed)
        self.assert_no_password_file()

    def test_with_the_administrator_alone_a_terminal_asks_nothing(self):
        self.profile.write_text(test_lifecycle.WORKSPACE + "[development]\nadministrator_login = 'local_admin'\n")
        code, output = self.terminal('coffee', 'cc_dev_coffee', logins=())
        self.assertEqual(code, 0, output)
        self.assertNotIn('Password', output)
        self.assertNotIn('Enter at a password prompt', output)
        self.assertTrue(output.endswith('Development database initialized: cc_dev_coffee\nAccounts ready: 1\n'
                                        + ADMIN_DEFAULT), output)
        self.assert_passwords()
        self.assert_no_password_file()

    def test_initializes_explicit_admin_and_project_roles_without_demo(self):
        code, output = self.terminal('coffee', 'cc_dev_coffee')
        self.assertEqual(code, 0, output)
        self.assertTrue(output.endswith('Development database initialized: cc_dev_coffee\nAccounts ready: 3\n'
                                        + ADMIN_DEFAULT + f'Account planner, {TYPED}\nAccount manager, {TYPED}\n'))
        state = json.loads(self.state.read_text())
        self.assertFalse(state['demo'])
        self.assertTrue(state['installed'])
        self.assertEqual(state['commits'], 1)
        self.assertEqual(set(state['users']), {'local_admin', 'planner', 'manager'})
        self.assertEqual(state['users']['planner']['groups'], [1, 3])
        self.assertEqual(state['users']['manager']['groups'], [1, 4])
        self.assertEqual(state['users']['planner']['company'], 1)
        self.assertEqual(state['users']['planner']['companies'], [1])
        self.assertEqual({user.get('groups_field') for user in state['users'].values()}, {None, 'group_ids'})
        before = self.state.read_bytes()
        code, output = self.terminal('coffee', 'cc_dev_coffee')
        self.assertEqual(code, 1)
        self.assertTrue(output.endswith('ERROR: Could not create a fresh development database; existing data was not modified.\n'))
        self.assertEqual(self.state.read_bytes(), before)

    def test_demo_help_is_explicit_and_has_no_side_effects(self):
        result = self.invoke('--help')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, '')
        self.assertIn(f'Usage: {ENTRY} create-database [--with-demo] [--lang <code>] [--country <code>] <module> '
                      '<database>',
                      result.stdout)
        self.assertIn('the one oasis command that creates a database', result.stdout)
        self.assertIn('native Odoo demo loader', result.stdout)
        self.assertIn("The administrator keeps Odoo's default password", result.stdout)
        self.assertIn('ODOO_ADMIN_PASSWORD', result.stdout)
        # v0.24.0 S8 F2: the help names the plan's options and that they go in any order.
        self.assertIn(f'       {ENTRY} create-database --plan [--json] [--answer <id>=<value>]... '
                      '[--answers <file.json>]\n', result.stdout)
        self.assertIn('--plan and its options go in any order.\n', result.stdout)
        # v0.23.0 S3: a series may hold its own development users.
        self.assertIn("Requires [development] configuration, or the series' own [series.\"<x.y>\".development], which "
                      'replaces it\nwhole for that series', result.stdout)
        self.assertNotIn('.logins', result.stdout)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    def test_opt_in_demo_without_optional_modules(self):
        code, output = self.terminal('--with-demo', 'coffee', 'cc_dev_coffee')
        self.assertEqual(code, 0, output)
        state = json.loads(self.state.read_text())
        self.assertTrue(state['demo'])
        self.assertEqual(len(state['installs']), 1)
        self.assertIn('--with-demo', state['installs'][0])
        self.assertEqual(set(state['users']), {'local_admin', 'planner', 'manager'})

    def test_opt_in_native_demo_preinstalls_declared_modules(self):
        self.profile.write_text(self.profile.read_text().replace(
            "administrator_login = 'local_admin'", "administrator_login = 'local_admin'\ndemo_modules = ['purchase_stock']"))
        code, output = self.terminal('--with-demo', 'coffee', 'cc_dev_coffee')
        self.assertEqual(code, 0, output)
        state = json.loads(self.state.read_text())
        self.assertTrue(state['demo'])
        self.assertEqual(len(state['installs']), 2)
        for call, module in zip(state['installs'], ('purchase_stock', 'coffee')):
            self.assertEqual(call[call.index('-i') + 1], module)
            self.assertIn('--with-demo', call)
            self.assertNotIn('--without-demo', call)
        self.assertEqual(set(state['users']), {'local_admin', 'planner', 'manager'})

    def test_demo_module_configuration_does_not_change_default_install(self):
        self.profile.write_text(self.profile.read_text().replace(
            "administrator_login = 'local_admin'", "administrator_login = 'local_admin'\ndemo_modules = ['purchase_stock']"))
        code, output = self.terminal('coffee', 'cc_dev_coffee')
        self.assertEqual(code, 0, output)
        state = json.loads(self.state.read_text())
        self.assertFalse(state['demo'])
        self.assertEqual(len(state['installs']), 1)
        self.assertIn('--without-demo', state['installs'][0])
        self.assertEqual(state['installs'][0][state['installs'][0].index('-i') + 1], 'coffee')

    def test_demo_option_preserves_the_managed_name_guard(self):
        for name in ('other_db', 'cc_dev_', 'cc_test_'):
            result = self.invoke('--with-demo', 'coffee', name)
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                (2, '', 'ERROR: Initialization requires a named development or test database.\n'))
            self.assertFalse(self.state.exists())
            self.assertFalse(self.commands.exists())

    def test_invalid_demo_modules_rejected_before_side_effects(self):
        for modules in ("'purchase_stock'", "['../unsafe']", "['purchase_stock', 'purchase_stock']"):
            self.profile.write_text(test_lifecycle.WORKSPACE + PROFILE.replace(
                "administrator_login = 'local_admin'", "administrator_login = 'local_admin'\ndemo_modules = " + modules))
            result = self.invoke('--with-demo', 'coffee', 'cc_dev_coffee')
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                (2, '', 'ERROR: Invalid development user configuration.\n'))
            self.assertFalse(self.state.exists())
            self.assertFalse(self.commands.exists())

    def use_odoo_15(self):
        """An Odoo 15.0 checkout (v0.15.0 S2): workspace series, source release, Python 3.9."""
        self.profile.write_text(self.profile.read_text().replace('[series."19.0"]', '[series."15.0"]', 1))
        (self.source / 'odoo/release.py').write_text('version_info = (15, 0, 0, "final", 0)\n')
        self.python.write_text(self.python.read_text().replace('print("3.12")', 'print("3.9")', 1)
                               .replace('Odoo Server 19.0', 'Odoo Server 15.0', 1))

    def test_odoo_15_uses_its_demo_options_and_groups_field(self):
        # 15.0 loads demo data unless --without-demo=all is given and has no --with-demo option;
        # its res.users groups field is groups_id.
        self.use_odoo_15()
        self.profile.write_text(self.profile.read_text().replace(
            "administrator_login = 'local_admin'", "administrator_login = 'local_admin'\ndemo_modules = ['purchase_stock']"))
        conf = str(self.root / 'dev/odoo.conf')
        data = f'--data-dir={self.root / "data"}'
        for demo, flags in ((False, ['--without-demo=all']), (True, [])):
            with self.subTest(demo=demo):
                self.state.unlink(missing_ok=True)
                code, output = self.terminal(*(['--with-demo'] if demo else []), 'coffee', 'cc_dev_coffee')
                self.assertEqual(code, 0, output)
                self.assertIn('Development database initialized: cc_dev_coffee\nAccounts ready: 3\n', output)
                state = json.loads(self.state.read_text())
                self.assertIs(state['demo'], demo)
                self.assertEqual(json.loads(Path(str(self.state) + '.config').read_text()),
                                 ['-c', conf, data, '--no-http', *flags, '--log-level=critical'])
                self.assertEqual(state['installs'], [
                    [str(self.source / 'odoo-bin'), '-c', conf, data, '-d', 'cc_dev_coffee', '-i', module, *flags,
                     '--stop-after-init', '--no-http', '--log-level=critical']
                    for module in (['purchase_stock', 'coffee'] if demo else ['coffee'])])
                self.assertEqual(state['users']['planner']['groups'], [1, 3])
                self.assertEqual({user.get('groups_field') for user in state['users'].values()}, {None, 'groups_id'})
        # 15.0's exp_create_database takes the language and country_code as 19.0's does (v0.20.0 S12).
        self.base_data()
        self.state.unlink()
        result = self.invoke('--lang', 'es_AR', '--country', 'ar', 'coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        state = json.loads(self.state.read_text())
        self.assertEqual((state['lang'], state['country']), ('es_AR', 'ar'))

    # Odoo 20.0 has no odoo/service/db.py (exp_create_database is gone): odoo/modules/db.py creates a database, its
    # create() (odoo/modules/db.py:449-476 of the 20.0 source) running _create_empty_database then _initialize_db, which
    # takes keyword arguments only and raises where 19.0's logged (odoo/service/db.py:69-104 of the 19.0 source).
    # The double keeps those signatures; FAKE_INITIALIZE_RAISE fails the initialization after the database exists.
    MODULES_DB_20 = '''
import os, re
from .. import read, save, digest
DB_NAME_RE = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_.-]+$')
class DatabaseExists(ValueError):
    pass
def _create_empty_database(db_name):
    if read():
        raise DatabaseExists(db_name)
    save({'users': {}, 'commits': 0})
def _initialize_db(db_name, *, demo, user_login='admin', user_password, lang, country_code=None, phone=None):
    if os.environ.get('FAKE_INITIALIZE_RAISE'):
        raise RuntimeError('initialization failed')
    save({'demo': demo, 'lang': lang, 'country': country_code,
          'users': {user_login: {'id': 2, 'password': digest(user_password), 'groups': [1, 2]}}, 'commits': 0})
def create(db_name, *, demo, user_login='admin', user_password, lang, country_code=None, phone=None):
    if not DB_NAME_RE.fullmatch(db_name):
        raise ValueError(db_name)
    _create_empty_database(db_name)
    return _initialize_db(db_name, demo=demo, user_login=user_login, user_password=user_password, lang=lang,
                          country_code=country_code, phone=phone)
'''

    def use_odoo_20(self):
        """An Odoo 20.0 checkout (v0.27.0 S8): workspace series, source release, its odoo/modules/db.py and no
        odoo/service/db.py."""
        self.profile.write_text(self.profile.read_text().replace('[series."19.0"]', '[series."20.0"]', 1))
        (self.source / 'odoo/release.py').write_text('version_info = (20, 0, 0, "final", 0)\n')
        self.python.write_text(self.python.read_text().replace('Odoo Server 19.0', 'Odoo Server 20.0', 1))
        (self.source / 'odoo/service/db.py').unlink()
        (self.source / 'odoo/modules/db.py').write_text(self.MODULES_DB_20)

    def test_odoo_20_creates_the_database_through_odoo_modules_db(self):
        # The field run's failure: on 20.0 create-database said "Could not create a fresh development database".
        self.use_odoo_20()
        self.base_data()
        conf = str(self.root / 'dev/odoo.conf')
        data = f'--data-dir={self.root / "data"}'
        for demo, flags, options in ((False, ['--without-demo'], ['--lang', 'es_AR', '--country', 'ar']),
                                     (True, ['--with-demo'], [])):
            with self.subTest(demo=demo):
                self.state.unlink(missing_ok=True)
                result = self.invoke(*(['--with-demo'] if demo else []), *options, 'coffee', 'cc_dev_coffee')
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
                    'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
                state = json.loads(self.state.read_text())
                self.assertEqual((state['demo'], state['lang'], state['country']),
                                 (demo, *(('es_AR', 'ar') if options else ('en_US', None))))
                self.assertEqual(set(state['users']), {'local_admin', 'planner', 'manager'})
                self.assertEqual({user.get('groups_field') for user in state['users'].values()}, {None, 'group_ids'})
                self.assertEqual(json.loads(Path(str(self.state) + '.config').read_text()),
                                 ['-c', conf, data, '--no-http', *flags, '--log-level=critical'])
                self.assertEqual([call[call.index('-i') + 1] for call in state['installs']], ['coffee'])
        # An existing database is refused before anything changes, as on 15.0 and 19.0.
        before = self.state.read_bytes()
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            'ERROR: Could not create a fresh development database; existing data was not modified.\n')))
        self.assertEqual(self.state.read_bytes(), before)

    def test_odoo_20_without_a_creation_step_changes_nothing(self):
        # Review advisory R4 (v0.27.0): a 20.x whose odoo/modules/db.py lacks one of create's steps must fail before
        # the empty database exists, so "existing data was not modified" stays true.
        self.use_odoo_20()
        modules_db = self.source / 'odoo/modules/db.py'
        modules_db.write_text(self.MODULES_DB_20.replace('def _initialize_db(', 'def _initialize_database('))
        result = subprocess.run(self.command('coffee', 'cc_dev_coffee'), input='', text=True, capture_output=True,
                                env=self.env, timeout=60)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            'ERROR: Could not create a fresh development database; existing data was not modified.\n')))
        self.assertFalse(self.state.exists())

    def test_odoo_20_keeps_the_database_when_its_initialization_fails(self):
        # 20.0's _initialize_db raises once the database exists (19.0's logged, then authentication failed): the
        # database is retained and the administrator's password named, never Odoo's exception.
        self.use_odoo_20()
        result = subprocess.run(self.command('coffee', 'cc_dev_coffee'), input='', text=True, capture_output=True,
                                env={**self.env, 'FAKE_INITIALIZE_RAISE': '1'}, timeout=60)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, ADMIN_DEFAULT, (
            'ERROR: Development setup failed; the new database was retained.\n')))
        self.assertEqual(json.loads(self.state.read_text()), {'users': {}, 'commits': 0})

    def test_another_missing_module_of_odoo_service_db_is_not_taken_for_odoo_20(self):
        # v0.28.0 S1: only odoo.service.db itself missing means odoo/modules/db.py creates the database; a module that
        # odoo/service/db.py imports and the environment lacks is the error it was, and nothing is created.
        self.use_odoo_20()
        (self.source / 'odoo/service/db.py').write_text('import oasis_missing_dependency\n')
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            'ERROR: Could not create a fresh development database; existing data was not modified.\n')))
        self.assertFalse(self.state.exists())

    def test_odoo_20_refuses_a_name_its_db_name_re_refuses_before_creating_it(self):
        # v0.28.0 S1: the runner checks odoo/modules/db.py's DB_NAME_RE (20.0 :45) before the first creation step, as
        # its create() does. Every name oasis accepts (cc_dev_<name>) matches 20.0's pattern, so the double's refuses
        # this one.
        self.use_odoo_20()
        modules_db = self.source / 'odoo/modules/db.py'
        modules_db.write_text(self.MODULES_DB_20.replace("r'^[a-zA-Z0-9][a-zA-Z0-9_.-]+$'", "r'^[a-z]{1,5}$'", 1))
        self.assertNotEqual(modules_db.read_text(), self.MODULES_DB_20)
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', (
            'ERROR: Could not create a fresh development database; existing data was not modified.\n')))
        self.assertFalse(self.state.exists())

    # v0.23.0 S3: development users per series. The field failure: the top-level users had groups of a 19.0 module,
    # and create-database on 15.0 failed on them; a [series."15.0"] section now holds its own.
    SERIES_DEVELOPMENT = '''
[development]
administrator_login = 'local_admin'
demo_modules = ['purchase_stock']
[[development.users]]
login = 'seller'
name = 'Seller 19'
groups = ['sale_19.group_seller']

[series."15.0".development]
administrator_login = 'admin15'
[[series."15.0".development.users]]
login = 'clerk'
name = 'Clerk 15'
groups = ['example.group_planner']
'''
    # The roles a 19.0 database has (its module sale_19); a 15.0 one has none of them.
    REFS_19 = json.dumps({'sale_19.group_seller': 5})

    def use_two_series(self, development=SERIES_DEVELOPMENT):
        """The fixture's workspace with a 15.0 section of its own prefixes, then development."""
        text = test_lifecycle.WORKSPACE
        section = text[text.index('[series."19.0"]'):]
        section_15 = (section.replace('[series."19.0"]', '[series."15.0"]')
                      .replace("'cc_dev_'", "'cc15_dev_'").replace("'cc_test_'", "'cc15_test_'"))
        self.profile.write_text(text + '\n' + section_15 + development)

    def series_checkout(self, series):
        """The checkout chooses series (its oasis-checkout.toml); the source and the environment report it."""
        (self.root / 'oasis-checkout.toml').write_text(f"odoo_version = '{series}'\n")
        (self.source / 'odoo/release.py').write_text(f'version_info = ({series[:2]}, 0, 0, "final", 0)\n')
        pairs = (('print("3.12")', 'print("3.9")'), ('Odoo Server 19.0', 'Odoo Server 15.0'))
        text = self.python.read_text()
        for nineteen, fifteen in pairs:
            text = text.replace(*((nineteen, fifteen) if series == '15.0' else (fifteen, nineteen)))
        self.python.write_text(text)

    def test_each_series_creates_its_own_development_users(self):
        self.use_two_series()
        self.env['FAKE_REFS'] = self.REFS_19
        # 19.0 has no section table: the top-level [development].
        self.series_checkout('19.0')
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc_dev_coffee\nAccounts ready: 2\n' + ADMIN_DEFAULT
            + f'Account seller, {GENERATED}\n'), ''))
        state = json.loads(self.state.read_text())
        self.assertEqual(set(state['users']), {'local_admin', 'seller'})
        self.assertEqual(state['users']['seller']['groups'], [1, 5])
        self.assertEqual({user.get('groups_field') for user in state['users'].values()}, {None, 'group_ids'})
        # 15.0 (whose Odoo has no sale_19): the section's own users, not the top-level ones (the field failure).
        self.state.unlink()
        self.env.pop('FAKE_REFS')
        self.series_checkout('15.0')
        result = self.invoke('coffee', 'cc15_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc15_dev_coffee\nAccounts ready: 2\n'
            "Account admin15 (administrator), password: Odoo's default\n"
            'Account clerk, password: generated, not stored or shown (admin15 can set one in Odoo)\n'), ''))
        state = json.loads(self.state.read_text())
        self.assertEqual(set(state['users']), {'admin15', 'clerk'})
        self.assertEqual(state['users']['clerk']['groups'], [1, 3])
        self.assertEqual({user.get('groups_field') for user in state['users'].values()}, {None, 'groups_id'})
        # The whole table: the top-level demo_modules do not fill the section's (none), so only the module installs.
        self.state.unlink()
        result = self.invoke('--with-demo', 'coffee', 'cc15_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        installs = json.loads(self.state.read_text())['installs']
        self.assertEqual([call[call.index('-i') + 1] for call in installs], ['coffee'])

    def test_without_its_own_table_a_series_uses_the_top_level_development(self):
        # Before v0.23.0 every series read the top-level [development]; a series without its own still does.
        self.use_two_series(PROFILE)
        self.series_checkout('15.0')
        result = self.invoke('coffee', 'cc15_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc15_dev_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
        self.assertEqual(set(json.loads(self.state.read_text())['users']), {'local_admin', 'planner', 'manager'})

    def test_the_plan_names_the_development_table_of_the_series(self):
        self.use_two_series()
        for series, table in (('15.0', '[series."15.0".development]'), ('19.0', '[development]')):
            with self.subTest(series=series):
                self.series_checkout(series)
                [demo] = [question for question in self.plan()['questions'] if question['id'] == 'demo']
                self.assertEqual(demo['options'][1],
                                 {'value': 'yes', 'label': f"with Odoo's demo data and {table}.demo_modules"})

    def test_an_invalid_series_development_table_is_refused_before_anything(self):
        # Checked with the workspace file (tools/config.py), whichever series the checkout uses.
        self.use_two_series(self.SERIES_DEVELOPMENT.replace(
            "administrator_login = 'admin15'\n", "administrator_login = 'admin15'\npassword = 'not-a-real-secret'\n"))
        for series, database in (('15.0', 'cc15_dev_coffee'), ('19.0', 'cc_dev_coffee')):
            with self.subTest(series=series):
                self.series_checkout(series)
                for args in (('coffee', database), ('coffee', database, '--dry-run'), ('--plan',)):
                    result = self.invoke(*args, confirm=False)
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
                        f'ERROR: Invalid series."15.0".development in {self.profile}: unknown key password; it may '
                        'set administrator_login, users and demo_modules.\n')))
                    self.assertFalse(self.state.exists())
                    self.assertFalse(self.commands.exists())

    # Workspace mode: the checkout has no profile; [development] lives in the workspace file.
    WORKSPACE = '''workspace_version = 3

[series."19.0"]
community = 'source/odoo'
environment = 'environments/example'
config = 'projects/a project/dev/odoo.conf'
env_file = 'projects/a project/dev/.env'
compose = 'projects/a project/dev/compose.yml'
requirements = 'projects/a project/dev/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'cc_dev_'
test_prefix = 'cc_test_'
logs = 'logs'
data_dir = 'data'
'''

    def use_workspace(self, development=PROFILE):
        self.profile.unlink()
        workspace = self.root.parent.parent / 'oasis-workspace.toml'
        workspace.write_text(self.WORKSPACE + development)
        return workspace

    def test_workspace_without_a_terminal_keeps_the_default_and_writes_no_password_file(self):
        self.use_workspace()
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertTrue(result.stdout.endswith('Accounts ready: 3\n' + ACCOUNTS), result.stdout)
        self.assert_passwords()
        self.assert_no_password_file()

    def test_workspace_rejects_invalid_or_secret_declaration_before_runtime(self):
        for development in ('', PROFILE + "password = 'not-a-real-secret'\n",
                            PROFILE.replace('example.group_manager', 'not-an-xml-id')):
            with self.subTest(development=development):
                if not self.profile.exists():
                    self.profile.write_text('')
                self.use_workspace(development)
                result = self.invoke('coffee', 'cc_dev_coffee')
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', 'ERROR: Invalid development user configuration.\n'))
                self.assertFalse(self.state.exists())
                self.assertFalse(self.commands.exists())

    def test_workspace_initializes_declared_accounts(self):
        self.use_workspace()
        code, output = self.terminal('coffee', 'cc_dev_coffee')
        self.assertEqual(code, 0, output)
        self.assertIn('Development database initialized: cc_dev_coffee\nAccounts ready: 3\n', output)
        state = json.loads(self.state.read_text())
        self.assertFalse(state['demo'])
        self.assertEqual(set(state['users']), {'local_admin', 'planner', 'manager'})
        self.assertEqual(state['users']['manager']['groups'], [1, 4])

    def test_a_missing_env_file_directory_stops_before_any_service_or_prompt(self):
        self.profile.write_text(self.profile.read_text().replace("env_file = 'dev/.env'", "env_file = 'gone/.env'"))
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
            f'ERROR: {self.root / "gone"} does not exist: run oasis setup --apply; no database was created.\n')))
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())

    @unittest.skipIf(os.geteuid() == 0, 'root writes into a read-only directory')
    def test_a_read_only_env_file_directory_still_creates_the_database(self):
        # Nothing is written next to the env file (v0.20.0 S8).
        directory = self.logins_file().parent
        directory.chmod(0o555)
        self.addCleanup(directory.chmod, 0o755)
        result = self.invoke('coffee', 'cc_dev_coffee')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, (
            'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n' + ACCOUNTS), ''))
        self.assert_passwords()
        self.assert_no_password_file()

    def test_a_runner_failure_it_does_not_report_names_the_administrator_password(self):
        # Exit 1 is any uncaught error of the interpreter, with or without a traceback: never the runner's answer.
        for variable, value, code in (('FAKE_RUNNER_EXIT', '9', 9), ('FAKE_RUNNER_EXIT', '2', 2),
                                      ('FAKE_RUNNER_EXIT', '1', 1), ('FAKE_RUNNER_RAISE', '1', 1)):
            with self.subTest(variable=variable, value=value):
                result = subprocess.run(self.command('coffee', 'cc_dev_coffee'), input='', text=True,
                                        capture_output=True, env={**self.env, variable: value}, timeout=10)
                self.assertEqual((result.returncode, result.stderr), (1, (
                    f'ERROR: Development setup stopped unexpectedly (exit {code}); cc_dev_coffee may exist: '
                    'oasis list-databases shows it.\n')))
                self.assertEqual(result.stdout, ADMIN_DEFAULT)
                self.assert_no_password_file()
                self.assertFalse(self.state.exists())

    def test_a_database_the_runner_created_before_a_later_step_failed_names_the_administrator_password(self):
        # Exit 4: the runner created the database, then a later step failed (dev_users_runtime.py).
        result = subprocess.run(self.command('coffee', 'cc_dev_coffee'), input='', text=True, capture_output=True,
                                env={**self.env, 'FAKE_RUNNER_EXIT': '4'}, timeout=10)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, ADMIN_DEFAULT, 'ERROR: Development setup failed; the new database was retained.\n'))
        self.assert_no_password_file()

    def test_an_interrupt_after_the_runner_started_names_the_administrator_password(self):
        marker = self.root / 'runner.pid'
        process = subprocess.Popen(self.command('coffee', 'cc_dev_coffee'), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env={**self.env, 'FAKE_RUNNER_SLEEP': str(marker)},
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        try:
            deadline = time.monotonic() + 15
            while not (marker.exists() and marker.read_text()):
                self.assertLess(time.monotonic(), deadline, 'the runner did not start')
                time.sleep(0.05)
            # The runner's parent is create-database's Python (the entry point and bash exec into it).
            self.assertEqual(int(marker.read_text()), process.pid)
            os.kill(process.pid, signal.SIGINT)
            stdout, stderr = process.communicate(timeout=15)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
        self.assertEqual((process.returncode, stdout, stderr), (130, ADMIN_DEFAULT, (
            'ERROR: Interrupted while creating cc_dev_coffee; it may exist: oasis list-databases shows it.\n')))
        self.assert_no_password_file()

    def test_a_typed_password_that_does_not_match_its_confirmation_creates_nothing(self):
        master, slave = pty.openpty()
        process = subprocess.Popen(self.command('coffee', 'cc_dev_coffee'), stdin=slave, stdout=slave,
                                   stderr=slave, env=self.env, start_new_session=True)
        os.close(slave)
        output, replies = b'', [(b'Password for planner: ', b'first-typed\n'),
                                (b'Confirm password for planner: ', b'second-typed\n')]
        try:
            while True:
                if not select.select([master], [], [], 15)[0]:
                    self.fail('Terminal command did not finish or prompt within 15 seconds.')
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
                if replies and replies[0][0] in output:
                    output = output.replace(replies[0][0], b'<' + replies[0][0].strip() + b'>', 1)
                    os.write(master, replies.pop(0)[1])
            code = process.wait(timeout=5)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            os.close(master)
        text = output.decode().replace('\r\n', '\n')
        self.assertEqual(code, 2, text)
        self.assertTrue(text.endswith('ERROR: Passwords must match; no database was created.\n'), text)
        self.assertNotIn('typed', text)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists())
        self.assert_no_password_file()

    # The runner runs with the environment's Python (3.7+ for Odoo 15), not the host's: it imports nothing that
    # needs 3.11 (tomllib, through config.py).
    PRELUDE = ('import os, runpy, sys\n'
               "sys.modules['tomllib'] = None\n"
               'sys.argv = sys.argv[1:]\n'
               'sys.path[0] = os.path.dirname(sys.argv[0])\n'
               "runpy.run_path(sys.argv[0], run_name='__main__')\n")

    def assert_initialized_with(self, **variables):
        result = subprocess.run(self.command('coffee', 'cc_dev_coffee'), input='', text=True,
                                capture_output=True, env={**self.env, **variables}, timeout=30)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual(result.stdout, 'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n'
                         + ACCOUNTS)
        state = json.loads(self.state.read_text())
        self.assertEqual(set(state['users']), {'local_admin', 'planner', 'manager'})
        self.assertEqual(state['users']['planner']['groups'], [1, 3])
        conf = str(self.root / 'dev/odoo.conf')
        data = f'--data-dir={self.root / "data"}'
        self.assertEqual(json.loads(Path(str(self.state) + '.config').read_text()),
                         ['-c', conf, data, '--no-http', '--without-demo', '--log-level=critical'])
        self.assertEqual(state['installs'], [[str(self.source / 'odoo-bin'), '-c', conf, data, '-d', 'cc_dev_coffee',
                                              '-i', 'coffee', '--without-demo', '--stop-after-init', '--no-http',
                                              '--log-level=critical']])

    def test_the_runner_works_without_tomllib(self):
        prelude = self.root / 'no_tomllib.py'
        prelude.write_text(self.PRELUDE)
        self.assert_initialized_with(FAKE_RUNNER_PYTHON=sys.executable, FAKE_RUNNER_PRELUDE=str(prelude))

    def test_the_runner_works_with_an_odoo_15_python(self):
        uv = shutil.which('uv')
        found = []
        for version in ('3.8', '3.9'):
            if uv:
                result = subprocess.run([uv, 'python', 'find', '--no-project', version], capture_output=True,
                                        text=True, cwd=self.root, timeout=60)
                if result.returncode == 0 and result.stdout.strip():
                    found.append((version, result.stdout.strip()))
        if not found:
            self.skipTest('no Python 3.8 or 3.9 found by uv python find')
        for version, python in found:
            with self.subTest(version=version):
                self.state.unlink(missing_ok=True)
                self.assert_initialized_with(FAKE_RUNNER_PYTHON=python)

    def run_runner(self, declaration, payload_changes=None):
        """tools/dev_users_runtime.py itself, on the fake Odoo pieces, with the payload dev_users.py sends."""
        conf = str(self.root / 'dev/odoo.conf')
        payload = {'declaration': declaration, 'passwords': ['admin-secret', 'planner-secret'], 'with_demo': False,
                   'lang': 'en_US', 'country': None, 'confirmed': 'cc_dev_coffee',
                   'runtime': {'python': str(self.python), 'odoo_bin': str(self.source / 'odoo-bin'),
                               'odoo_source': str(self.source), 'demo_flags': ['--without-demo'],
                               'groups_field': 'group_ids', 'config_args': ['-c', conf]}}
        payload.update(payload_changes or {})
        return subprocess.run([sys.executable, '-B', str(ROOT / 'tools/dev_users_runtime.py'), str(self.root),
                               'coffee', 'cc_dev_coffee'], input=json.dumps(payload), text=True,
                              capture_output=True, env=self.env, timeout=30)

    def test_the_runner_exits_4_once_the_database_exists_and_3_before(self):
        account = {'login': 'planner', 'name': 'Local Planner', 'groups': ['example.group_planner']}
        declaration = {'administrator_login': 'local_admin', 'users': [account]}
        result = self.run_runner(declaration)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))
        self.assertEqual(set(json.loads(self.state.read_text())['users']), {'local_admin', 'planner'})
        # Before the database exists: an existing one is refused, an unusable payload stops (3, never details).
        before = self.state.read_bytes()
        for changes in ({}, {'runtime': {}}, {'passwords': []}):
            with self.subTest(before=changes):
                result = self.run_runner(declaration, changes)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (3, '', ''))
                self.assertEqual(self.state.read_bytes(), before)
        # After: a missing role, an account the database already has.
        for name, account in (('missing role', {**account, 'groups': ['example.missing']}),
                              ('existing account', {**account, 'login': 'local_admin'})):
            with self.subTest(after=name):
                self.state.unlink()
                result = self.run_runner({'administrator_login': 'local_admin', 'users': [account]})
                self.assertEqual((result.returncode, result.stdout, result.stderr), (4, '', ''))
                self.assertEqual(set(json.loads(self.state.read_text())['users']), {'local_admin'})

    def test_missing_group_retains_new_database_without_partial_role_accounts(self):
        self.profile.write_text(self.profile.read_text().replace('example.group_manager', 'example.missing'))
        code, output = self.terminal('coffee', 'cc_dev_coffee')
        self.assertEqual(code, 1)
        self.assertTrue(output.endswith('ERROR: Development setup failed; the new database was retained.\n'
                                        + ADMIN_DEFAULT), output)
        state = json.loads(self.state.read_text())
        self.assertEqual(set(state['users']), {'local_admin'})
        self.assertEqual(state['commits'], 0)


class DirectScriptTests(unittest.TestCase):
    """v0.20.0 L19 (the slice verifier's defect 1): create-database's Python scripts, called directly (python3
    <install>/tools/dev_users.py ...), create a database only with the confirmation create-database checks, after the
    same name guards; dev_users_runtime.py runs only with the payload dev_users.py sends."""
    setUp = DevelopmentUsersTests.setUp
    run_runner = DevelopmentUsersTests.run_runner
    command = DevelopmentUsersTests.command
    invoke = DevelopmentUsersTests.invoke

    def direct(self, *args):
        return subprocess.run([sys.executable, '-B', str(ROOT / 'tools/dev_users.py'), *args], input='', text=True,
                              capture_output=True, env=self.env, timeout=60)

    def arguments(self, database='cc_dev_coffee', demo='false', language='en_US', country=''):
        return (str(self.root), 'coffee', database, demo, language, country)

    def assert_nothing_created(self):
        self.assertFalse(self.state.exists())
        self.assertFalse(self.commands.exists(), self.commands.read_text() if self.commands.exists() else '')

    def test_without_the_confirmation_it_refuses_and_creates_nothing(self):
        command = shlex.join(['oasis', '--project', str(self.root), 'create-database', 'coffee', 'cc_dev_coffee',
                              '--confirm', 'cc_dev_coffee'])
        refusal = ('ERROR: dev_users.py creates the database cc_dev_coffee only with --confirm cc_dev_coffee, the '
                   'confirmation create-database passes; nothing changed. Run: ' + command + '\n')
        for args in (self.arguments(), ('--confirm', 'cc_dev_other', *self.arguments()),
                     ('--confirm=cc_dev_coffee', *self.arguments())):
            with self.subTest(args=args[:2]):
                result = self.direct(*args)
                if args[0] == '--confirm=cc_dev_coffee':
                    # Only `--confirm <database>` as the first two arguments: anything else is the usage error.
                    self.assertEqual((result.returncode, result.stdout, result.stderr),
                                     (2, '', 'ERROR: Invalid development user configuration.\n'))
                else:
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', refusal))
                self.assert_nothing_created()
        # The refusal repeats the options it was given.
        result = self.direct(*self.arguments(database='cc_test_x', demo='true', language='es_AR', country='ar'))
        self.assertEqual(result.returncode, 2)
        self.assertIn('Run: ' + shlex.join(['oasis', '--project', str(self.root), 'create-database', '--with-demo',
                                            '--lang', 'es_AR', '--country', 'ar', 'coffee', 'cc_test_x', '--confirm',
                                            'cc_test_x']) + '\n', result.stderr)
        self.assert_nothing_created()

    def test_the_name_guards_refuse_before_anything_even_confirmed(self):
        long_dev = 'cc_dev_' + 'x' * 57
        long_test = 'cc_test_' + 'x' * 49
        cases = (('other_db', 'ERROR: Initialization requires a named development or test database.\n'),
                 ('cc_dev_', 'ERROR: Initialization requires a named development or test database.\n'),
                 ('cc_test_', 'ERROR: Initialization requires a named development or test database.\n'),
                 ("cc_dev_bad'", 'ERROR: Initialization requires a named development or test database.\n'),
                 ('cc_dev_bad-name', 'ERROR: Initialization requires a named development or test database.\n'),
                 (long_dev, f'Database names must be at most 63 bytes: {long_dev}\n'),
                 ('cc_dev_x_trash_20261124_101500', 'Database names ending in _trash_<YYYYMMDD>_<HHMMSS> are reserved '
                                                    'for the trash: cc_dev_x_trash_20261124_101500\n'),
                 ('cc_test_coffee_r1a2b3c', 'Database names ending in _r<6 hex> are reserved for disposable runs: '
                                            'cc_test_coffee_r1a2b3c\n'),
                 (long_test, f'Test databases with an _update sibling must be at most 56 bytes: {long_test}\n'))
        for database, message in cases:
            for mode in (('--confirm', database), ('--validate',)):
                with self.subTest(database=database, mode=mode[0]):
                    result = self.direct(*mode, *self.arguments(database=database))
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', message))
                    self.assert_nothing_created()
        # The create-database command line refuses the same names with the same lines (tools/common.sh).
        for database, message in cases:
            with self.subTest(command=database):
                result = self.invoke('coffee', database)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', message))
                self.assert_nothing_created()

    def test_a_slugged_checkout_keeps_its_namespace(self):
        (self.root / 'oasis-checkout.toml').write_text("[tooling]\ncheckout_slug = 'wt_1'\n")
        for database in ('cc_dev_coffee', 'cc_dev_wt_1_'):
            with self.subTest(database=database):
                result = self.direct('--confirm', database, *self.arguments(database=database))
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', (
                    f'Databases of checkout wt_1 must use cc_dev_wt_1_<name> or cc_test_wt_1_<name>: {database}\n')))
                self.assert_nothing_created()

    def test_with_the_confirmation_it_creates_the_database_as_create_database_does(self):
        result = self.direct('--confirm', 'cc_dev_coffee', *self.arguments())
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, 'Development database initialized: cc_dev_coffee\nAccounts ready: 3\n'
                         + ACCOUNTS)
        self.assertEqual(set(json.loads(self.state.read_text())['users']), {'local_admin', 'planner', 'manager'})

    def test_the_runner_refuses_a_call_dev_users_did_not_make(self):
        account = {'login': 'planner', 'name': 'Local Planner', 'groups': ['example.group_planner']}
        declaration = {'administrator_login': 'local_admin', 'users': [account]}
        refusal = ('ERROR: dev_users_runtime.py runs only under create-database (tools/dev_users.py), which confirms '
                   'the database; nothing was created.\n')
        for changes in ({'confirmed': None}, {'confirmed': 'cc_dev_other'}, {'confirmed': ''}):
            with self.subTest(changes=changes):
                result = self.run_runner(declaration, changes)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (3, '', refusal))
                self.assertFalse(self.state.exists())
        payload = json.dumps({'declaration': declaration, 'passwords': ['a', 'b']})
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/dev_users_runtime.py'), str(self.root),
                                 'coffee', 'cc_dev_coffee'], input=payload, text=True, capture_output=True,
                                env=self.env, timeout=30)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (3, '', refusal))
        # Arguments alone, with no payload on stdin: refused, never waiting for one.
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/dev_users_runtime.py'), str(self.root),
                                 'coffee', 'cc_dev_coffee'], stdin=subprocess.DEVNULL, text=True, capture_output=True,
                                env=self.env, timeout=30)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (3, '', refusal))
        self.assertFalse(self.state.exists())


if __name__ == '__main__':
    unittest.main()
