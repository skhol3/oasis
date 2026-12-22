"""What differs between Odoo series, in one table; the only place tools write such options.

19.0, 15.0 and 20.0 are listed, each read from its source; values for other series stay out of the
table until they are verified (see odd/tasks/location-independence.md, L6). No series is a
default: no tool picks a row by its place, and the order only lists the series in messages (v0.27.0 S8,
L3 of odd/tasks/v0.27.0.md); 20.0 was added after the existing rows. config.py emits the Odoo
options of the configured series (ODOO_SECOND_PORT_OPTION, ODOO_DEMO_OFF_ARGS) for the shell tools.

20.0 (v0.27.0 S8) was read from the 20.0 source (commit ddc89c84, odoo/release.py:15 20.0 FINAL) and compared with
the 19.0 source: it differs from 19.0 only in python and postgres_min, and in having no recipes yet; every other
value matches its 19.0 line. The comments of its row cite the 20.0 source lines of each value. Outside the table:
20.0 has no odoo/service/db.py, so no exp_create_database (19.0: odoo/service/db.py:178-184, 15.0: :127-132);
odoo/modules/db.py creates a database (create, :449-476: _create_empty_database, :341, then _initialize_db,
:399-446, with keyword-only arguments and raising where 19.0's _initialize_db logged, odoo/service/db.py:69-104).
dev_users_runtime.py uses it when the source has no odoo/service/db.py.

15.0 (v0.15.0 S2) was read from the 15.0 source (commit 3a28e5b0): odoo/__init__.py:19-20
(MIN_PY_VERSION, MAX_PY_VERSION; odoo/cli/server.py:69 refuses a newer Python), odoo/tools/config.py
(--without-demo:111, --longpolling-port:136, --test-tags:165, --dev:287, --stop-after-init:293, `all`:529,
test_enable from test_tags without stop_after_init:534), odoo/tools/debugger.py:8 (the debuggers),
odoo/service/server.py:28-47 and 1340 (reload), odoo/tests/common.py:2842 (the class filter) and
odoo/addons/base/models/res_users.py:367 (groups_id). PostgreSQL: the source enforces no minimum;
12 is the documented one found, 14 the PostgreSQL of the user's 15.0
compose file.

Keys:
- python: lowest and highest supported Python minor version, inclusive ("3.10", "3.14").
  15.0: 3.7-3.12.
- python_default: the Python of a workspace that sets [tooling].environment instead of named
  [environments] (a named environment declares its own); within the range above. The Python of the
  official Debian package Odoo builds for the series (v0.15.0 S9), from the base image of its
  setup/package.dfdebian: 19.0 `FROM ubuntu:noble` (Python 3.12), 15.0 `FROM debian:bullseye`
  (Python 3.9). 20.0: 3.12, the minimum of its range and of the 20.0 documentation ("Odoo requires
  Python 3.12 or later to run", L3 of odd/tasks/v0.27.0.md); its setup/docker/package.dfdebian is
  `FROM ubuntu:resolute`, whose Python was not checked.
- postgres_min: lowest supported PostgreSQL major version.
- postgres_default: the PostgreSQL major version of the compose file `oasis setup` writes (the image
  postgres:<version>); at or above postgres_min. 19.0: 17, a release with years of upstream support
  left, while 13 (the minimum) reached its end of life in November 2025. A choice within the
  supported range, not a value read from the 19.0 source (v0.14.0 L13). 20.0: 16, the minimum
  (release.py:41) and what the 20.0 documentation names ("Changed in version 20: Minimum requirement
  updated from PostgreSQL 13 to PostgreSQL 16", L3 of odd/tasks/v0.27.0.md).
- second_port_option: the option of the second (gevent/longpolling) server port.
- second_port_conf_option: the odoo.conf option of that port (a linked worktree's second port
  starts after it): gevent_port on 19.0, longpolling_port on 15.0 (config.py:136, dest).
- demo_off_args: the options that install without demo data. 19.0 loads no demo data unless
  --with-demo is given, but keeps the explicit off option the tools always passed: whether an
  odoo.conf could turn demo data back on without it is unverified, so the guard stays. 15.0 loads
  demo data unless told otherwise, and its --without-demo takes a value (config.py:111-113: an
  optparse option without an action stores the next argument; its help says "comma-separated, use
  all for all modules"): given alone it would take the next word of the command line, such as
  --stop-after-init or --test-tags, as that value. Any value turns demo data off for every module
  installed (config.py:522-523), so 15.0 passes --without-demo=all.
- demo_on_args: the options that install with demo data (install-module --with-demo,
  create-database --with-demo). 15.0 has no --with-demo option and loads demo data by default:
  nothing to pass.
- test_tags_implies_stop: whether --test-tags implies --stop-after-init. The tests path
  (test-module, and verify-module through it) passes --stop-after-init in every series, so a test
  run ends in a series where it is false (15.0) too.
- test_class_filter: whether --test-tags takes `/module:Class.method` (test-module --only).
- dev_option: the option that turns on developer mode features (`<option>=<feature>,...`).
- dev_features: every feature that option takes, in the order a selector offers them: the
  closed set a dev mode choice is built from (no free text). 19.0: odoo/tools/config.py:428-437
  of the 19.0 source (commit 892856083); it has no debugger features (pdb, ipdb, wdb, pudb,
  werkzeug). 15.0: the debuggers (debugger.py:8), qweb, reload, werkzeug and xml (config.py:287-289).
- dev_all: the features the word `all` turns on (19.0: ALL_DEV_MODE, config.py:29; not replica.
  15.0: config.py:529, in that order).
- dev_reload_packages: the Python packages of which one must be importable for the `reload`
  feature (19.0: odoo/service/server.py:1666-1678; 15.0: server.py:28-47); without any, Odoo logs a
  warning and disables reload. Empty for a series without `reload`.
- user_groups_field: the res.users field of a user's groups (create-database writes it).
- runtime_requirements: what the series needs at run time that the requirements.txt of its source
  does not list, as (requirement, reason) pairs; a new runtime.in that `oasis setup` writes requires
  each after the source's requirements, below a comment with its reason (v0.15.0 S9). 19.0: none.
  15.0: setuptools<81, since Odoo 15 imports pkg_resources without listing setuptools, an environment
  uv creates has none and uv pip sync removes it from one that has it (without it odoo-bin stops with
  "No module named 'pkg_resources'", seen in a field run); setuptools' deprecation warning for
  pkg_resources says to pin Setuptools<81 to keep it.
- manifest_names: the manifest file names Odoo reads in a module directory, in its order; doctor
  --environment reads the external_dependencies of the first one a module of the checkout's
  addons_paths holds (v0.22.0 S6, tools/dependencies.py). 19.0: odoo/modules/module.py:53 (commit
  892856083). 15.0: also __openerp__.py (module.py:22).
- manifest_python_markers: whether Odoo skips an external_dependencies python entry whose PEP 508
  environment marker does not match the Python it runs on. 19.0: true, check_python_external_dependency
  parses the entry as a packaging Requirement and returns on a marker that does not match
  (module.py:588-599), then looks the distribution up by its name (importlib.metadata.version, :601).
  15.0: false, it passes the whole entry to pkg_resources.get_distribution (module.py:472-488), whose
  lookup does not skip on the marker: an installed distribution passes, a missing one fails whatever
  the marker. In both, an entry no distribution provides still passes when the whole entry imports as a
  module (19.0 :605, 15.0 :477), and a bin entry must be found by find_in_path, PATH then odoo.conf's
  bin_path (19.0 :261-265 and odoo/tools/misc.py:142-146; 15.0 module.py:499-502 and misc.py:73-77).
- translations_command: how Odoo exports and loads a module's translations (export-translations,
  load-translations, v0.24.0 S1, S2; tools/translations.sh builds the command lines). 19.0: `i18n`, the
  i18n subcommand (odoo/cli/i18n.py of commit 892856083): `i18n export [-l <code>...] <module>` writes
  <module>/i18n/<module>.pot, or <iso code>.po for each language, into the module (:42-98, :176-200;
  it skips a module that is not installed), and `i18n import -w -l <code> <file>` overwrites the
  terms; it takes -c and -d alone, so --addons-path goes before `i18n` (odoo/cli/command.py, main)
  and data_dir comes from ODOO_DATA_DIR (odoo/tools/config.py, _load_env_options). 15.0: `options`,
  the server's options (odoo/tools/config.py:261-275, :391-397 of commit 3a28e5b0):
  `--i18n-export=<file> [-l <code>] --modules=<module> -d <db>` writes one file per run (the template
  without -l) and `--i18n-import=<file> -l <code> --i18n-overwrite -d <db>` overwrites the terms;
  Odoo runs either and exits (odoo/cli/server.py:162-168) after creating a missing database, which
  oasis refuses first. Both take the language's code (es_ES), not its ISO code (es).
- recipes: whether recipes/ renders the series' recipes into <skill>/references/<series>/ (v0.27.0 S8).
  20.0: false until its recipes are written; tools/render_recipes.py renders, tools/recipe_module.py
  builds and tools/recipe_evals.py checks only the series of recipe_series(), and the last two refuse a
  supported series without recipes with no_recipe() (exit 2). That refusal names the Odoo source's own skills,
  read in place at <community>/skills/ of the checkout (checkout_skills), when that directory exists (v0.28.0 S4:
  oasis never copies or installs them).

Shell tools read one value with `python3 -I -B odoo_versions.py <version> <key>`: a boolean
prints true or false, a list its items quoted for the shell, anything else its text. An
unsupported series or an unknown key exits 2.
"""
import copy
import json
from pathlib import Path
import re
import shlex
import sys

CAPABILITIES = {
    '19.0': {
        'python': ('3.10', '3.14'),
        'python_default': '3.12',
        'postgres_min': 13,
        'postgres_default': 17,
        'second_port_option': '--gevent-port',
        'second_port_conf_option': 'gevent_port',
        'demo_off_args': ['--without-demo'],
        'demo_on_args': ['--with-demo'],
        'test_tags_implies_stop': True,
        'test_class_filter': True,
        'dev_option': '--dev',
        'dev_features': ['access', 'qweb', 'reload', 'replica', 'xml'],
        'dev_all': ['access', 'qweb', 'reload', 'xml'],
        'dev_reload_packages': ['inotify', 'watchdog'],
        'user_groups_field': 'group_ids',
        'runtime_requirements': [],
        # -d reads PGDATABASE and -c expands variables and ~ (odoo/tools/config.py:377, :1063-1066).
        'configuration_reads_environment': True,
        'manifest_names': ['__manifest__.py'],
        'manifest_python_markers': True,
        'translations_command': 'i18n',
        'recipes': True,
    },
    '15.0': {
        'python': ('3.7', '3.12'),
        # setup/package.dfdebian of the 15.0 source: FROM debian:bullseye, whose Python is 3.9.
        'python_default': '3.9',
        'postgres_min': 12,
        'postgres_default': 14,
        'second_port_option': '--longpolling-port',
        'second_port_conf_option': 'longpolling_port',
        'demo_off_args': ['--without-demo=all'],
        'demo_on_args': [],
        'test_tags_implies_stop': False,
        'test_class_filter': True,
        'dev_option': '--dev',
        'dev_features': ['ipdb', 'pdb', 'pudb', 'wdb', 'qweb', 'reload', 'werkzeug', 'xml'],
        'dev_all': ['pdb', 'reload', 'qweb', 'werkzeug', 'xml'],
        'dev_reload_packages': ['inotify', 'watchdog'],
        'user_groups_field': 'groups_id',
        'runtime_requirements': [('setuptools<81', 'Odoo 15.0 imports pkg_resources without listing setuptools, '
                                  'which provides it: an environment uv creates has none and uv pip sync would '
                                  'remove it; setuptools advises <81 to keep pkg_resources.')],
        # -d has no variable and -c is taken as given (odoo/tools/config.py:239, :426-427).
        'configuration_reads_environment': False,
        'manifest_names': ['__manifest__.py', '__openerp__.py'],
        'manifest_python_markers': False,
        'translations_command': 'options',
        'recipes': True,
    },
    # Added after the existing rows (v0.27.0 S8, L3).
    '20.0': {
        # odoo/release.py:39-40 (MIN_PY_VERSION (3, 12), MAX_PY_VERSION (3, 14)); odoo/init.py:16 asserts the minimum
        # and odoo/cli/server.py:67 refuses a newer Python.
        'python': ('3.12', '3.14'),
        # The documented minimum (L3); within the range above.
        'python_default': '3.12',
        # odoo/release.py:41 (MIN_PG_VERSION = 16; odoo/sql_db.py:721-722 warns below it); the documented minimum, the
        # compose file's (L3).
        'postgres_min': 16,
        'postgres_default': 16,
        'second_port_option': '--gevent-port',  # odoo/tools/config.py:298
        'second_port_conf_option': 'gevent_port',  # config.py:298, dest
        # Demo data off by default (config.py:261-265).
        'demo_off_args': ['--without-demo'],  # config.py:263-265
        'demo_on_args': ['--with-demo'],  # config.py:261
        # -t/--test-tags (config.py:324) with test_enable implying stop_after_init (config.py:834-836).
        'test_tags_implies_stop': True,
        'test_class_filter': True,  # `[/module][:class][.method]`, odoo/tests/tag_selector.py:11-20
        'dev_option': '--dev',  # config.py:462
        'dev_features': ['access', 'qweb', 'reload', 'replica', 'xml'],  # config.py:465-471, its help
        'dev_all': ['access', 'qweb', 'reload', 'xml'],  # config.py:31 (ALL_DEV_MODE)
        'dev_reload_packages': ['inotify', 'watchdog'],  # odoo/service/server.py:31-48, :1600-1612
        'user_groups_field': 'group_ids',  # odoo/addons/base/models/res_users.py:260
        'runtime_requirements': [],  # no pkg_resources import in odoo/ or addons/
        # -d reads PGDATABASE and -c expands variables and ~ (odoo/tools/config.py:409, :1177-1180).
        'configuration_reads_environment': True,
        'manifest_names': ['__manifest__.py'],  # odoo/modules/module.py:57
        # check_python_external_dependency skips a non-matching marker, then reads importlib.metadata
        # (module.py:617-635); a bin entry uses find_in_path (module.py:310-313, odoo/tools/misc.py:136-140).
        'manifest_python_markers': True,
        'translations_command': 'i18n',  # odoo/cli/i18n.py, the same file as 19.0's
        # No recipes yet (S8): recipes/ renders none, recipe_module and recipe_evals refuse it.
        'recipes': False,
    },
}

PYTHON = re.compile(r'3\.(?:0|[1-9][0-9]?)')


class UnsupportedVersion(ValueError):
    """An Odoo series that is not in CAPABILITIES."""


def supported() -> list[str]:
    return list(CAPABILITIES)


def recipe_series() -> list[str]:
    """The supported series with recipes (v0.27.0 S8), in table order."""
    return [version for version, row in CAPABILITIES.items() if row['recipes']]


def no_recipe(version: str, skills=None) -> str:
    """What a recipe tool says for a supported series without recipes (v0.27.0 S8); with skills (checkout_skills),
    it also sends the agent to the Odoo source's own skills, read in place (v0.28.0 S4)."""
    message = f'Odoo {version} has no recipe yet (recipes: {", ".join(recipe_series())}).'
    if skills is not None:
        message += f" Read the Odoo source's own skills in place: {skills}/."
    return message


def checkout_skills(version: str, start, config):
    """<community>/skills of the checkout holding start (its nearest existing directory) when that checkout is
    configured for the series version and the directory exists, else None (v0.28.0 S4). The checkout is found as the
    oasis entry point finds one without --project: the git top level, else the directory outside git; config is
    tools/config.py, passed in so this table imports nothing. Only a pointer: git failing inside a repository
    (GitFailed) and a configuration the loader refuses (InvalidConfig, which config.load raises for every refusal,
    a missing workspace file included) name no directory; any other error is a programming error and propagates
    (v0.29.0 S2)."""
    directory = Path(start).absolute()
    while not directory.is_dir():
        directory = directory.parent
    try:
        _kind, root, _main = config.git_checkout(directory)
    except config.GitFailed:
        if config.dot_git(directory) is not None:
            return None
        root = directory
    try:
        values = config.load(root, series_guard=False)
    except config.InvalidConfig:
        return None
    source = Path(values.get('ODOO_SOURCE') or '.')
    if values.get('ODOO_VERSION') != version or not source.is_absolute():
        return None
    skills = source / 'skills'
    return skills if skills.is_dir() else None


def capability(version, key: str):
    """The value of key for the Odoo series version (a copy: callers cannot change the table).

    An unknown series raises UnsupportedVersion; an unknown key is a programming error (KeyError).
    """
    if not isinstance(version, str) or version not in CAPABILITIES:
        raise UnsupportedVersion(f'Unsupported Odoo version {json.dumps(version)}; '
                                 f'supported: {", ".join(CAPABILITIES)}.')
    return copy.deepcopy(CAPABILITIES[version][key])


def python_supported(version, python) -> bool:
    """Whether python ("3.<minor>") lies within the supported range of the Odoo series."""
    if not isinstance(python, str) or not PYTHON.fullmatch(python):
        return False
    low, high = (tuple(int(part) for part in bound.split('.'))
                 for bound in capability(version, 'python'))
    return low <= tuple(int(part) for part in python.split('.')) <= high


def main(arguments: list[str]) -> int:
    if len(arguments) != 2:
        print('Usage: odoo_versions.py <version> <key>', file=sys.stderr)
        return 2
    version, key = arguments
    try:
        value = capability(version, key)
    except UnsupportedVersion as exc:
        print(exc, file=sys.stderr)
        return 2
    except KeyError:
        print(f'Unknown capability {json.dumps(key)}.', file=sys.stderr)
        return 2
    if isinstance(value, bool):
        print('true' if value else 'false')
    elif isinstance(value, (list, tuple)):
        print(shlex.join(str(item) for item in value))
    else:
        print(value)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
