#!/usr/bin/env python3
"""Check the environment contract of a checkout up front, read-only (`oasis doctor`).

One `PASS|WARN|FAIL <check>[=<value>]` line per check on stdout, then `doctor_failures=<n>`;
exit 1 when n > 0, else 0 (a WARN does not count). Every FAIL line is followed by
`  fix: <command or action>`, what fixes it (v0.14.0 S1). After the configuration lines, one
`PASS <value>_from=<origin>` line per layered value says where it came from (`workspace:<file>`,
`checkout:<file>` or `derived`; S2; the machine file of earlier releases is read only by setup's conversion,
v0.22.0 T8). A workspace_version 3 checkout also gets
`PASS series=<x.y> from=<origin>`, its series exceptions and the isolation of the workspace's
series (v0.15.0 S3, S4). Doctor never starts a service and never
prints file contents: files are tested for existence or parsed for the one fact a check needs (the
env file: which of the database account's variables are empty or written in a way oasis does not read,
never their values; odoo.conf: whether it sets db_password, never its value; module manifests: their
series-style version, S11). Its one connection is postgres_connection (v0.16.0
S2): the environment's Python logs in with Odoo's account to the PostgreSQL odoo.conf names
(tools/db_account.py probe) and reports one word, never a value. The only external programs it runs
are `git --version`, `docker compose version` and the environment's Python (its version and that
probe), and for the pgvector fix line, when the compose file names no literal image, `docker compose ... config`
(postgres_major); tools are found on PATH, like `command -v`, never through a tool manager. When the configured
enterprise source has the `ai` module, the same connection (tools/db_account.py extension) also reads whether the
service offers the PostgreSQL extension `vector` (pgvector, v0.28.0 S5): a WARN, never a FAIL, and doctor never
changes the compose file.

The environment is the user's (v0.22.0 S5): oasis never creates it nor chooses its Python, so an environment of
any Python passes (Odoo itself checks the Python it runs on); a missing one is a FAIL whose fix says to create it
with the user's own tool.

A check that needs another one is left out when that one failed: every configuration check
when the configuration does not load, `docker_compose` without docker, `http_port` when the
odoo.conf cannot be read, `postgres_connection` when python, odoo_conf or env_file failed.
"""
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys

GIT_MINIMUM = (2, 31)
PROBE_TIMEOUT_SECONDS = 20
# How long postgres_major waits for docker compose to resolve the compose file.
COMPOSE_CONFIG_TIMEOUT_SECONDS = 10
PYTHON_PROBE = 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")'
# odoo.conf options that oasis passes on the command line for a workspace checkout.
LOCATION_OPTIONS = ('addons_path', 'data_dir')
DEFAULT_HTTP_PORT = 8069
LINKED_PORT_RANGE = 50
# The variables of the database account in the env file (S7, v0.16.0 S2): a FAIL when one is assigned an
# empty value (setup --apply generates it); a WARN when neither is assigned (another account's naming,
# which setup leaves unchanged).
ACCOUNT_VARIABLES = ('ODOO_DB_USER', 'ODOO_DB_PASSWORD')
ENV_ASSIGNMENT = re.compile(r'\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)')
# What two series of one workspace may not share (v0.15.0 S3), in report order, with the facts each
# compares: the port the compose file publishes to PostgreSQL, the compose project (its top-level
# name), the database prefixes and the env file (the database account).
ISOLATION = (('db_port', ('db_port',)), ('compose_project', ('compose_project',)),
             ('prefixes', ('dev_prefix', 'test_prefix')), ('env_file', ('env_file',)))
# Odoo's enterprise `ai` module needs the PostgreSQL extension `vector` (v0.28.0 S5; alike in every series with ai):
# ai/__init__.py pgvector_is_available runs CREATE EXTENSION IF NOT EXISTS vector and raises AI_ERROR when the
# server lacks it, as the module's pre_init_hook; ai_auto_install/__init__.py skips ai silently then.
AI_MANIFEST = Path('ai', '__manifest__.py')
AI_ERROR = "PostgreSQL extension 'vector' is required to enable RAG for AI agents"
# The PostgreSQL major of a compose image: postgres:<major>[...] (with an optional registry) or
# pgvector/pgvector:pg<major>; POSTGRES_IMAGE reads it from an `image:` line.
IMAGE_MAJOR = r'''(?:\S*/)?(?:postgres:|pgvector:pg)([0-9]+)'''
POSTGRES_IMAGE = re.compile(r'''\s*image\s*:\s*["']?''' + IMAGE_MAJOR)
RESOLVED_IMAGE = re.compile(IMAGE_MAJOR)
# postgres_major reads it from the image of the database service: the top-level `services:` key (block style),
# a service key under it (optionally quoted, nothing after the colon) and that service's own `image:` key.
SERVICES_KEY = re.compile(r'services\s*:\s*(?:#.*)?')
SERVICE_KEY = re.compile(r'''\s+["']?([^"'\s:#]+)["']?\s*:\s*(?:#.*)?''')
IMAGE_KEY = re.compile(r'\s*image\s*:')


_spec = importlib.util.spec_from_file_location('oasis_siblings', Path(__file__).with_name('siblings.py'))
_spec.loader.exec_module(siblings := importlib.util.module_from_spec(_spec))
sibling = siblings.loader('oasis_doctor_')


class Report:
    def __init__(self):
        self.failures = 0

    def line(self, level: str, check: str, value: str = ''):
        print(f'{level} {check}' + (f'={value}' if value else ''))
        return level != 'FAIL'

    def check(self, check: str, value: str = ''):
        return self.line('PASS', check, value)

    def warn(self, check: str, value: str = ''):
        return self.line('WARN', check, value)

    def fail(self, check: str, value: str, fix: str):
        """A FAIL line, then the command or action that fixes it."""
        self.failures += 1
        self.line('FAIL', check, value)
        print(f'  fix: {fix}')
        return False


def probe(argv: list[str], timeout: int = PROBE_TIMEOUT_SECONDS) -> str | None:
    """stdout of a version probe, or None when it cannot run, times out or exits non-zero."""
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def version_numbers(text: str) -> tuple[int, ...] | None:
    match = re.search(r'(\d+)\.(\d+)(?:\.(\d+))?', text or '')
    return tuple(int(part) for part in match.groups() if part is not None) if match else None


def check_git(report: Report):
    minimum = '.'.join(map(str, GIT_MINIMUM))
    fix = f'install git {minimum} or newer on PATH'
    if shutil.which('git') is None:
        return report.fail('git', 'missing', fix)
    found = version_numbers(probe(['git', '--version']) or '')
    if found is None:
        return report.fail('git', f'unknown minimum={minimum}', fix)
    shown = '.'.join(map(str, found))
    if found[:2] < GIT_MINIMUM:
        return report.fail('git', f'{shown} minimum={minimum}', fix)
    return report.check('git', shown)


def check_docker(report: Report):
    if shutil.which('docker') is None:
        return report.fail('docker', 'missing', 'install Docker with its compose plugin on PATH')
    report.check('docker')
    output = probe(['docker', 'compose', 'version'])
    if output is None:
        return report.fail('docker_compose', 'unavailable',
                           'install the Docker Compose plugin: docker compose version must succeed')
    found = version_numbers(output)
    return report.check('docker_compose', '.'.join(map(str, found)) if found else '')


def check_python(report: Report, values: dict, program: str):
    """The environment's Python is there and answers; any version passes (v0.22.0 S5). The user creates or
    repairs the environment with their own tool: oasis never does."""
    python, environment = values['PYTHON'], values['PROJECT_ENVIRONMENT']
    if not os.path.lexists(python):
        return report.fail('python', 'missing', f'create the environment {environment} with your own tool (uv or '
                                                f'pip), then run {program} doctor')
    found = (probe([python, '-c', PYTHON_PROBE]) or '').strip()
    if not found:
        return report.fail('python', 'unavailable', f'repair the environment {environment} with your own tool (uv '
                                                    f'or pip) so that {python} runs, then run {program} doctor')
    return report.check('python', found)


def declared_release(path: Path) -> str | None:
    """major.minor of the `version_info` assignment of an Odoo release.py, or None."""
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == 'version_info' for target in node.targets):
            value = node.value
            if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) >= 2 and all(
                    isinstance(item, ast.Constant) and type(item.value) is int for item in value.elts[:2]):
                return f'{value.elts[0].value}.{value.elts[1].value}'
    return None


def check_release(report: Report, values: dict, source_fix: str):
    """source_fix: where to point the community source at the right series (its origin's file)."""
    path = Path(values['ODOO_SOURCE']) / 'odoo' / 'release.py'
    expected = values['ODOO_VERSION']
    if not path.is_file():
        return report.fail('odoo_release', 'missing', source_fix)
    found = declared_release(path)
    if found != expected:
        return report.fail('odoo_release', f'{found or "unknown"} expected={expected}', source_fix)
    return report.check('odoo_release', found)


def check_module_series(report: Report, values: dict, config):
    """One FAIL when a module of the addons paths declares another Odoo series (S11); no line otherwise."""
    mismatch = config.series_mismatch(values)
    if mismatch is None:
        return True
    expected = values['ODOO_VERSION']
    return report.fail('module_series', f'{mismatch["series"]} module={mismatch["module"]} expected={expected}',
                       config.series_fix(mismatch, expected, values))


def series_facts(config, document: dict, workspace: Path, series: str, published_port) -> dict:
    """What ISOLATION compares for one series of the workspace (None when it cannot be read: a missing or
    unreadable compose file leaves its project and port unknown, and the isolation check skips them)."""
    tooling = config.series_tooling(document, workspace, series)

    def path(key):
        value = tooling.get(key)
        return (workspace.parent / value).resolve() if isinstance(value, str) and value and '\x00' not in value else None

    def text(key):
        value = tooling.get(key)
        return value if isinstance(value, str) else None
    compose = path('compose')
    project = port = None
    if compose is not None:
        try:
            project = compose_project(compose)
        except (OSError, UnicodeError):
            pass
        try:
            port = published_port(compose)
        except (OSError, UnicodeError):
            pass
    return {'compose': compose, 'config': path('config'), 'compose_project': project, 'db_port': port,
            'dev_prefix': text('dev_prefix'), 'test_prefix': text('test_prefix'), 'env_file': path('env_file')}


def isolation_fix(check: str, group: list[str], facts: dict, workspace: Path) -> str:
    """How to give the series of group after the first their own value of check."""
    others = group[1:]
    sections = ' and '.join(f'[series."{series}"]' for series in others)
    if check in ('db_port', 'compose_project') and len({facts[series]['compose'] for series in group}) == 1:
        return f'set compose under {sections} in {workspace} to a compose file of its own'
    composes = ' and '.join(str(facts[series]['compose']) for series in others)
    if check == 'db_port':
        confs = ' and '.join(str(facts[series]['config']) for series in others)
        return f'publish another port to 5432 in {composes} and set db_port in {confs} to it'
    if check == 'compose_project':
        return f'set another top-level name: in {composes}'
    if check == 'prefixes':
        return f'set dev_prefix and test_prefix under {sections} in {workspace} to a pair of its own'
    return f'set env_file under {sections} in {workspace} to a file of its own'


def check_series_isolation(report: Report, values: dict, config):
    """A workspace with series sections (version 2 or 3) and several series: one FAIL per group of series that
    share what ISOLATION names, else `PASS series_isolation=<series>`; no line for one series or version 1."""
    if not config.sectioned(values):
        return True
    workspace = Path(values['WORKSPACE_ROOT']) / config.WORKSPACE_NAME
    try:
        document = config.checked_workspace(workspace)
    except ValueError:
        return True
    names = config.declared_series(document, workspace)
    if len(names) < 2:
        return True
    published_port = sibling('setup').published_port
    facts = {series: series_facts(config, document, workspace, series, published_port) for series in names}
    passed = True
    for check, keys in ISOLATION:
        groups = []
        for key in keys:
            shared = {}
            for series in names:
                if facts[series][key] is not None:
                    shared.setdefault(facts[series][key], []).append(series)
            groups += [group for group in shared.values() if len(group) > 1 and group not in groups]
        for group in groups:
            passed = report.fail('series_isolation', f'{check} series={",".join(group)}',
                                 isolation_fix(check, group, facts, workspace)) and passed
    if passed:
        report.check('series_isolation', ','.join(names))
    return passed


def show_series(report: Report, values: dict, found: dict, config):
    """A checkout of a workspace with series sections (version 2 or 3): its series and where it came from, its
    exceptions and the isolation."""
    if not config.sectioned(values):
        return
    report.check('series', f'{values["ODOO_VERSION"]} from={found.get("ODOO_VERSION_FROM", "")}')
    if values['SERIES_EXCEPTIONS']:
        report.check('series_exceptions', ','.join(values['SERIES_EXCEPTIONS'].splitlines()))
    check_series_isolation(report, values, config)


def check_conf_password(report: Report, values: dict, program: str):
    """A WARN, with its fix, when odoo.conf sets db_password (v0.16.0 S2: the account belongs in the env file):
    setup --apply moves it when the env file holds the same account (or gets it from odoo.conf, its account
    being empty); otherwise the fix says which file to correct. No line when odoo.conf sets none or a file cannot
    be read."""
    account = sibling('db_account')
    conf, env_file = values['ODOO_CONFIG'], values['ENV_FILE']
    try:
        if 'db_password' not in account.conf_options(conf):
            return True
        state = account.move(conf, env_file)
    except account.AccountError:
        return True
    if state['differs'] or state['lacks']:
        options = [*state['differs'], *state['lacks']]
        names = ' and '.join(options)
        pronoun = 'them' if len(options) > 1 else 'it'
        fix = (f'remove {names} from {conf} once the account of {env_file} is the one PostgreSQL accepts '
               f'({program} doctor checks it); {program} setup --apply removes {pronoun} itself when both files hold '
               'the same values')
    else:
        names = ' and '.join(state['same'])
        lines = 'those lines' if len(state['same']) > 1 else 'that line'
        fix = f'{program} setup --apply moves it to {env_file} and removes {names} from {conf} ({lines} only)'
    report.warn('odoo_conf_password')
    print(f'  fix: {fix}')
    return True


def check_conf(report: Report, values: dict, conf_reader, program: str):
    """odoo.conf exists and parses, and holds no location options (oasis passes them)."""
    conf = values['ODOO_CONFIG']
    if not os.path.exists(conf):
        return report.fail('odoo_conf', 'missing', f'{program} setup --apply')
    try:
        present = [option for option in LOCATION_OPTIONS if conf_reader.read_option(conf, option) is not None]
    except conf_reader.ConfError as exc:
        if isinstance(exc.__cause__, OSError):
            return report.fail('odoo_conf', 'unreadable', f'make {conf} readable by you')
        return report.fail('odoo_conf', 'invalid', f'correct the syntax of {conf}')
    if present:
        return report.warn('odoo_conf', ','.join(present))
    return report.check('odoo_conf')


def compose_project(path: Path) -> str | None:
    """The top-level `name:` of a compose file (quotes removed), None without a non-empty one; raises
    OSError or UnicodeError when it cannot be read (tools/db_account.py, which recreate-postgres-volume
    reads it with)."""
    return sibling('db_account').compose_project(path)


def check_compose(report: Report, values: dict, program: str):
    """The compose file declares a top-level `name:`, so every checkout shares one project name."""
    path = Path(values['COMPOSE_FILE'])
    if not path.exists():
        return report.fail('compose', 'missing', f'{program} setup --apply')
    try:
        project = compose_project(path)
    except (OSError, UnicodeError):
        return report.fail('compose', 'unreadable', f'make {path} readable by you')
    if project is not None:
        return report.check('compose')
    return report.fail('compose', 'missing_top_level_name', f'add a top-level name: to {path}')


def empty_value(raw: str) -> bool:
    """Whether an env file value is empty: nothing, `""` or `''`, before an optional ` # comment`."""
    return re.sub(r'\s+#.*$', '', raw).strip() in ('', '""', "''")


def check_env_file(report: Report, values: dict, program: str):
    """The env file exists, can be read, and assigns no empty value to ACCOUNT_VARIABLES (S7). Only
    the variable names are ever printed, never a value or a line of the file."""
    path = values['ENV_FILE']
    if not os.path.exists(path):
        return report.fail('env_file', 'missing', sibling('db_account').edit_fix(path, ACCOUNT_VARIABLES, program, True))
    try:
        text = Path(path).read_bytes().decode('utf-8', errors='replace')
    except OSError:
        return report.fail('env_file', 'unreadable', f'make {path} readable by you')
    empty = {}
    for line in text.splitlines():
        match = ENV_ASSIGNMENT.fullmatch(line)
        if match and match.group(1) in ACCOUNT_VARIABLES:
            # The last assignment wins, as docker compose reads the file.
            empty[match.group(1)] = empty_value(match.group(2))
    if not empty:
        # Neither variable declared (another account's naming): respected; setup leaves it unchanged too.
        report.warn('env_file', 'unassigned ' + ','.join(ACCOUNT_VARIABLES))
        print(f'  fix: {sibling("db_account").unassigned_advice(path, program)}')
        return True
    names = [name for name in ACCOUNT_VARIABLES if empty.get(name)]
    if names:
        # The user sets them, else setup --apply generates them in place, every other byte kept (v0.16.0 S2,
        # v0.22.0 S3).
        return report.fail('env_file', 'empty ' + ','.join(names), sibling('db_account').edit_fix(path, names, program))
    account = sibling('db_account')
    try:
        names = account.unsupported(values['ODOO_CONFIG'], path)
    except account.AccountError:
        names = []
    if names:
        return report.fail('env_file', 'unsupported_value ' + ','.join(names), account.unsupported_fix(path, names))
    return report.check('env_file')


def check_connection(report: Report, values: dict, program: str) -> str:
    """Odoo's account logs in to the PostgreSQL odoo.conf names (v0.16.0 S2): tools/db_account.py probe with
    the environment's Python and psycopg2. Refused credentials FAIL with what fixes them (odoo.conf's own
    values that differ from the env file's, else the Tier B volume recreate); a service that does not answer is a
    WARN followed by the fix start-postgres, and a probe that cannot run is a WARN. Returns the probe's word
    (`unchecked` for any other answer)."""
    helper = Path(__file__).with_name('db_account.py')
    output = probe([values['PYTHON'], '-I', '-B', str(helper), 'probe', values['ODOO_CONFIG'], values['ENV_FILE']])
    outcome = (output or '').strip()
    if outcome == 'ready':
        report.check('postgres_connection')
        return outcome
    if outcome == 'authentication_failed':
        fix = sibling('db_account').authentication_fix(values['ODOO_CONFIG'], values['ENV_FILE'],
                                                       values['COMPOSE_FILE'], program, values['PROJECT_ROOT'])
        report.fail('postgres_connection', outcome, fix)
        return outcome
    if outcome == 'not_running':
        # Nothing answered: the oasis command that starts the service, which names no env file (v0.16.0 S6).
        report.warn('postgres_connection', 'not_running')
        print(f'  fix: {shlex.join([program, "--project", values["PROJECT_ROOT"], "start-postgres"])}')
        return outcome
    report.warn('postgres_connection', 'unchecked')
    return 'unchecked'


def uses_ai(values: dict) -> bool:
    """Whether the configured enterprise source has the ai module (v0.28.0 S5)."""
    enterprise = values.get('ENTERPRISE_SOURCE') or ''
    return bool(enterprise) and (Path(enterprise) / AI_MANIFEST).is_file()


def resolved_major(compose: str, env_file: str, service: str) -> str:
    """The PostgreSQL major of the image docker compose resolves for service (anchors, merge keys and variables
    applied), else `<major>`: docker compose fails or times out (COMPOSE_CONFIG_TIMEOUT_SECONDS), or its output has no
    postgres or pgvector image for service. Read-only and quiet: `config` changes nothing, and its output is parsed,
    never printed. The same --env-file and -f as the compose_config check of doctor --environment
    (tools/common.sh compose)."""
    output = probe(['docker', 'compose', '--env-file', env_file, '-f', compose, 'config', '--format', 'json'],
                   COMPOSE_CONFIG_TIMEOUT_SECONDS)
    try:
        image = json.loads(output or '')['services'][service]['image']
    except (ValueError, KeyError, TypeError):
        return '<major>'
    match = RESOLVED_IMAGE.match(image) if isinstance(image, str) else None
    return match.group(1) if match else '<major>'


def postgres_major(compose: str, env_file: str, service: str) -> str:
    """The PostgreSQL major of the image of service (DB_SERVICE) under the compose file's top-level `services:`
    (POSTGRES_IMAGE), read literally; when that finds none (an image given through an anchor, a merge key or a
    variable, or no image line), the one docker compose resolves (resolved_major); else `<major>`."""
    major = literal_major(compose, service)
    return major if major != '<major>' else resolved_major(compose, env_file, service)


def literal_major(compose: str, service: str) -> str:
    """The major of the literal `image:` line of service, else `<major>`: no such service or line, an image that is
    not a postgres or pgvector one, or a file that cannot be read. Read by indentation as YAML block style nests it;
    no YAML parser is used."""
    try:
        lines = Path(compose).read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeError):
        return '<major>'
    in_services, service_indent, inside, child = False, None, False, None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        width = len(line) - len(line.lstrip())
        if width == 0:
            in_services, service_indent, inside = SERVICES_KEY.fullmatch(line) is not None, None, False
            continue
        if not in_services:
            continue
        if service_indent is None:
            service_indent = width
        if width <= service_indent:
            key = SERVICE_KEY.fullmatch(line)
            inside, child = key is not None and key.group(1) == service and width == service_indent, None
            continue
        if inside:
            child = width if child is None else child
            if width == child and IMAGE_KEY.match(line):
                match = POSTGRES_IMAGE.match(line)
                return match.group(1) if match else '<major>'
    return '<major>'


def check_pgvector(report: Report, values: dict, program: str, ready: bool):
    """With the enterprise ai module only: whether the service offers `vector`, read through the connection
    postgres_connection checked (tools/db_account.py extension). PASS, or a WARN naming the pgvector image and
    start-postgres; `unchecked` when the connection is not ready or the read gives another word. Never a FAIL (a
    project may not use ai) and never a change to the compose file."""
    if not uses_ai(values):
        return True
    outcome = ''
    if ready:
        helper = Path(__file__).with_name('db_account.py')
        outcome = (probe([values['PYTHON'], '-I', '-B', str(helper), 'extension', values['ODOO_CONFIG'],
                          values['ENV_FILE'], 'vector']) or '').strip()
    if outcome == 'present':
        return report.check('pgvector')
    if outcome != 'missing':
        return report.warn('pgvector', 'unchecked')
    start = shlex.join([program, '--project', values['PROJECT_ROOT'], 'start-postgres'])
    report.warn('pgvector', 'missing')
    major = postgres_major(values['COMPOSE_FILE'], values['ENV_FILE'], values.get('DB_SERVICE') or '')
    print(f'  fix: set the image of the {values.get("DB_SERVICE") or "database"} service in {values["COMPOSE_FILE"]} '
          f'to pgvector/pgvector:pg{major} (installing ai fails without it: '
          f'"{AI_ERROR}"; ai_auto_install skips ai without a message), then {start}')
    return True


def check_writable(report: Report, check: str, directory: Path):
    """The directory, or its nearest existing parent when it does not exist yet, is writable."""
    candidate = directory
    for candidate in (directory, *directory.parents):
        if os.path.lexists(candidate):
            if candidate.is_dir() and os.access(candidate, os.W_OK | os.X_OK):
                return report.check(check)
            break
    return report.fail(check, 'not_writable', f'make {candidate} a directory you can write')


def own_server_port(state, root: str) -> int | None:
    """The port of this checkout's live server record, or None; read-only (runtime_state.py's
    readers would remove a stale record or tighten a directory mode)."""
    directory = state.checkout_dir(root)
    for path in (state.user_root(), directory):
        try:
            info = os.lstat(path)
        except OSError:
            return None
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            return None
    try:
        seen = state.snapshot(directory / state.RECORD)
    except OSError:
        return None
    if seen is None or seen[0] != 'file':
        return None
    try:
        record = state.parse(seen[1])
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None
    return record['port'] if state.is_live(record) else None


def check_port(report: Report, values: dict, conf_reader, state):
    """The HTTP port `start` would use is free, or is this checkout's running server."""
    conf = values['ODOO_CONFIG']
    try:
        interface = conf_reader.option_value(conf, 'http_interface')
        configured = int(conf_reader.option_value(conf, 'http_port') or DEFAULT_HTTP_PORT)
    except conf_reader.ConfError:
        return report.fail('http_port', 'invalid', f'set http_port in {conf} to a port number')
    own = own_server_port(state, values['PROJECT_ROOT'])
    linked = values.get('CHECKOUT_KIND') == 'linked'
    if own is not None and (linked or own == configured):
        return report.check('http_port', f'{own} server=this_checkout')
    try:
        if linked:
            first, last = configured + 1, configured + LINKED_PORT_RANGE
            port = state.free_port(interface, first, last, set())
            if port is None:
                return report.warn('http_port', f'{first}-{last} in_use')
            return report.check('http_port', str(port))
        if not state.port_is_free(interface, configured):
            return report.warn('http_port', f'{configured} in_use')
    except state.PortError:
        return report.warn('http_port', f'{configured} cannot_bind')
    return report.check('http_port', str(configured))


def usage() -> str:
    return f'Usage: {sibling("config").usage_name()} doctor [--environment [--quick|--full]]'


HELP = '''
Checks the environment contract of this checkout, read-only: the configuration (the workspace
file), its agent_destructive setting and where
its layered values came from (workspace or checkout file, or derived), git 2.31 or newer,
docker and `docker compose version`, flock, /proc, the environment's Python (there and answering:
any version passes; oasis never creates the environment, you do with your own tool), the Odoo source
release, the series of the module manifests, odoo.conf,
the compose file's top-level name, the env file (exists, and the database account's variables are not empty and are written as oasis reads them),
whether odoo.conf holds a db_password (a WARN naming setup --apply, which moves it to the env file), the
logs and data directories,
and the HTTP port, and that Odoo's database account logs in to the PostgreSQL odoo.conf names (a refused
account names its fix; a service that does not answer is a WARN whose fix is start-postgres). When the
enterprise source has the ai module: whether that service offers the PostgreSQL extension vector (pgvector), a
WARN whose fix names the image pgvector/pgvector:pg<major> and start-postgres, never a change to the compose
file. With workspace_version 2 or 3: the checkout's series and where it came from, its
series exceptions, and that the workspace's series share no database port, prefixes, compose
project or env file.
Prints PASS|WARN|FAIL <check>[=<value>] per check, `  fix: <command or action>` after each FAIL,
and doctor_failures=<n>; exit 1 when n > 0.
Never starts services or prints file contents or values; it connects only to check that account and pgvector.

--environment runs the environment checks instead (v0.16.0 S5): --quick (the default) checks that the
environment is there (its pyvenv.cfg and Python; a missing one is yours to create with your own tool),
its Python version (any one passes), what Odoo's odoo-bin --version reports, the dependencies the environment
is missing, by name (Odoo's requirements.txt, the requirement files of the requirements directory and the
modules' external_dependencies, read the way the series' Odoo reads them; nothing is installed, the fix names
an install command for you to run) and the compose config;
--full also checks that the database service runs (when it does not, the fix is start-postgres) and
logs in to PostgreSQL with Odoo's account. Prints PASS|FAIL|SKIP <check>=<value> per check, then
environment_mode=<quick|full> and environment_failures=<n>; exit 1 when n > 0.
'''


def configuration_fix(config, root: Path, message: str, error: Exception | None = None) -> str:
    """What fixes a configuration that does not load: setup for a missing workspace file or series
    section, the plan of its conversion for a workspace_version 1 or 2 file, else the setting the error
    names."""
    program = config.program_name()
    if isinstance(error, config.NotACheckout):
        # v0.22.1 S1: the workspace directory itself; doctor runs in a checkout of it, and the conversion of a
        # workspace_version 1 or 2 file is setup's plan there (v0.22.2 S1).
        if error.version in config.CONVERTED_VERSIONS:
            return f'cd {error.example} && {program} {config.CONVERSION_PLAN}'
        return f'cd {error.example} && {program} doctor'
    if isinstance(error, config.ConvertedVersion):
        # v0.22.0 T8: the conversion of a workspace_version 1 or 2 file is setup's plan for it.
        return f'{program} --project {root} setup --plan'
    if config.workspace_file(root) is None or isinstance(error, config.MissingSeries):
        return f'{program} setup --apply'
    return f'correct the setting the error names, then run {program} doctor again'


def read_origins(config, root: Path) -> dict:
    """config.py --origins of root (S2), {} when it cannot be read."""
    try:
        return config.origins(root)
    except ValueError:
        return {}


def show_origins(report: Report, config, root: Path, values: dict, found: dict) -> dict:
    """One PASS line per layered value with its origin (read_origins, S2); the origins."""
    if not found:
        return {}
    places = {'workspace': f'workspace:{Path(values["WORKSPACE_ROOT"]) / config.WORKSPACE_NAME}',
              'checkout': f'checkout:{root / config.CHECKOUT_NAME}', 'derived': 'derived'}
    for key in ('ODOO_SOURCE_FROM', 'ENTERPRISE_SOURCE_FROM', 'PROJECT_ENVIRONMENT_FROM', 'CHECKOUT_SLUG_FROM'):
        if found.get(key):
            report.check(key.lower(), places[found[key]])
    return found


def source_fix(values: dict, config) -> str:
    """Where to set the community source of the series: a key of its own section (v0.22.0 L3)."""
    series = values['ODOO_VERSION']
    workspace = Path(values['WORKSPACE_ROOT']) / config.WORKSPACE_NAME
    return f'set community under [series."{series}"] in {workspace} to an Odoo {series} source'


def main(arguments: list[str]) -> int:
    if arguments in (['--help'], ['-h']):
        print(usage() + '\n' + HELP, end='')
        return 0
    if arguments[:1] == ['--environment'] and (arguments[1:] == [] or arguments[1:] in (['--quick'], ['--full'])):
        # The environment checks (v0.16.0 S5). The entry point refuses them where the checkout has no
        # workspace file, where doctor alone still runs.
        checks = Path(__file__).with_name('environment_checks.sh')
        os.execv('/bin/bash', ['bash', str(checks), *arguments[1:]])
    if arguments:
        print(usage(), file=sys.stderr)
        return 2
    config = sibling('config')
    root = config.selected_root()
    if root is None:
        print(f'ERROR: {config.PROJECT_ROOT_REQUIRED}', file=sys.stderr)
        return 2
    report = Report()
    program = config.program_name()
    found = {}
    try:
        # The series guard is a check of its own here (module_series), not a configuration failure.
        values = config.load(root, series_guard=False)
    except ValueError as exc:
        values = None
        message = ' '.join(str(exc).split())
        report.fail('configuration', message, configuration_fix(config, root, message, exc))
    else:
        report.check('configuration', 'workspace')
        report.check('odoo_version', values['ODOO_VERSION'])
        found = read_origins(config, root)
        show_series(report, values, found, config)
        report.check('agent_destructive', values['AGENT_DESTRUCTIVE'])
        found = show_origins(report, config, root, values, found)
    check_git(report)
    check_docker(report)
    if shutil.which('flock') is None:
        report.warn('flock', 'missing')
    else:
        report.check('flock')
    if os.path.isdir('/proc/self'):
        report.check('proc')
    else:
        report.warn('proc', 'missing')
    if values is not None:
        conf_reader = sibling('odoo_addons_path')
        python_ok = check_python(report, values, program)
        check_release(report, values, source_fix(values, config))
        check_module_series(report, values, config)
        conf_ok = check_conf(report, values, conf_reader, program)
        if conf_ok:
            check_conf_password(report, values, program)
        check_compose(report, values, program)
        env_ok = check_env_file(report, values, program)
        check_writable(report, 'logs_dir', Path(values['LOGS_DIR']))
        if values['DATA_DIR']:
            check_writable(report, 'data_dir', Path(values['DATA_DIR']))
        if conf_ok:
            check_port(report, values, conf_reader, sibling('runtime_state'))
        connection = ''
        if python_ok and conf_ok and env_ok:
            connection = check_connection(report, values, program)
        check_pgvector(report, values, program, connection == 'ready')
    print(f'doctor_failures={report.failures}')
    return 1 if report.failures else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
