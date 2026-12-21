# Checking the environment

One command, `doctor`, for two questions (v0.16.0: `check-environment` became `doctor --environment`; v0.21.0
removed the old name, see [check-environment, removed](#check-environment-removed)):

- `oasis --project /absolute/project doctor` asks *can oasis work here at all?* It checks the environment contract up front and is read-only: it never starts a service and never prints file contents; its one connection logs in to PostgreSQL with the account Odoo uses (`postgres_connection`, below) and, when the enterprise source has Odoo's `ai` module, reads whether that server offers pgvector (`pgvector`, below). In Gentle Shell, `/oasis doctor` shows the same report.
- `oasis --project /absolute/project doctor --environment [--quick|--full]` asks *is the project's environment there, and what is it missing?* The environment is yours (v0.22.0): you create and repair it with your own tool (uv or pip), and oasis never creates, syncs or changes it, never chooses its Python and keeps no locks. `--quick` (the default) checks, in order:
  - The runtime files `start` needs: `odoo-bin` of the Odoo source, `odoo.conf`, the compose file and the env file. Each missing one is `FAIL missing_file=<path>`, followed on stderr by `  fix: run oasis --project <checkout> setup --plan to see what setup would write, or point the workspace file at it`, and counted.
  - The environment: `PASS environment=<dir>` when it has a `pyvenv.cfg` and an executable `bin/python`; otherwise `FAIL environment=missing` (`  fix: create the environment <dir> with your own tool (uv or pip), then run oasis --project <checkout> doctor --environment`) or `FAIL environment=incomplete` (`  fix: repair the environment <dir> with your own tool (uv or pip): it has no executable bin/python; then run ...`). Without one, the checks that run its Python are left out.
  - Its Python: `PASS python_version=<x.y>`, whatever the version (Odoo itself checks the Python it runs on), or `FAIL python_version=unavailable` when it does not answer.
  - `odoo_version`: what `odoo-bin --version` reports with that Python, `PASS odoo_version=<x.y>` or `FAIL odoo_version=<found or unavailable> expected=<x.y>`.
  - The [missing dependencies](#missing-dependencies), by name.
  - `debugpy` (v0.23.0), optional: `PASS debugpy=<version>` when the environment's Python imports it, else `WARN debugpy=missing` followed by `  fix: optional, only oasis start --debug needs it: install debugpy into <environment> with your own tool, for example uv pip install --python <python> debugpy or <python> -m pip install debugpy`. Both lines go to stdout and never count in `environment_failures`; oasis installs nothing ([Debugging Odoo with an editor](debugging.md)). Without a usable environment there is no line.
  - `compose_config`: `docker compose config -q` of the compose file (`PASS compose_config=valid`, `FAIL compose_config=invalid`).
  - `FAIL env_file=unsupported_value <names>` and doctor's `  fix:` line on stderr when the env file writes an account variable Odoo would get with compose interpolation or a double-quoted escape ([The database account](setup.md#the-database-account)); `--full` then does not try the connection.

  `--quick` ends with `SKIP postgres_connection=use_--full`. `--full` also checks that the database service runs and logs in to PostgreSQL with the account Odoo uses (`postgres_connection`: the environment's Python and psycopg2 connect to the `db_host` and `db_port` of `odoo.conf` with the `db_user` and `db_password` it sets, else those of the env file; see [The database account](setup.md#the-database-account)), so it needs the database service running. A stopped service is `FAIL postgres_service=not_running`, followed on stderr by `  fix: oasis --project <checkout> start-postgres` (v0.16.0). It prints `PASS postgres_connection=ready` or `FAIL postgres_connection=<authentication_failed|not_running|no_driver|failed|unchecked>` (`unchecked`: the probe printed none of the other words, an error of the environment's Python), never a value or the server's message; `authentication_failed` is followed on stderr by the same `  fix:` line as doctor's. Both modes end with `environment_mode=<quick|full>` and `environment_failures=<n>` (exit 1 when `n > 0`). `FAIL` lines and their `fix:` lines go to stderr.

## Missing dependencies

Since v0.22.0 both modes of `doctor --environment` list what the environment is missing, by distribution name, and never install anything (`dependencies`, after `odoo_version`). The environment's Python runs `tools/dependencies.py` (`<environment>/bin/python -I -B`: it imports no project code, reads manifests with `ast.literal_eval` and works on Python 3.7 and later) and compares, [PEP 503](https://peps.python.org/pep-0503/)-normalized, the names of the installed distributions with:

- Odoo's requirements: `requirements.txt` of the configured `community` source, with its environment markers (`python_version`, `sys_platform`, `platform_system`, ...) evaluated for the environment's Python, as pip evaluates them. Versions are not compared.
- The project's requirement files: `runtime.in` and `dev.in` of the `requirements` directory, when they exist, and the files they include with `-r` (Odoo's `requirements.txt` is read once). `-c` and other options are ignored.
- The `external_dependencies` of each module of the checkout's `addons_paths`, the way the series' Odoo checks them when it installs the module (`manifest_names` and `manifest_python_markers` in `tools/odoo_versions.py`): on 19.0 a `python` entry whose marker does not match is skipped and only `__manifest__.py` is read; on 15.0 every entry is required as written and `__openerp__.py` is read too. An entry that names an importable module passes in both, as in Odoo (the module is located, never imported). A `bin` entry must be an executable on `PATH` (`shutil.which`, as Odoo's `find_in_path`; `bin_path` of `odoo.conf` is not read).

```text
FAIL missing_dependencies=3
  missing: lxml (requirements.txt, acme_sale manifest)
  missing: pylint (/home/you/odoo/config/19.0/requirements/dev.in)
  fix: install the Python distributions above into /home/you/odoo/envs/19.0 with your own tool, for example uv pip install --python /home/you/odoo/envs/19.0/bin/python lxml pylint or /home/you/odoo/envs/19.0/bin/python -m pip install lxml pylint; then run oasis --project /home/you/odoo/code/19.0/acme doctor --environment
  missing_bin: wkhtmltopdf (acme_report manifest)
  fix: install wkhtmltopdf with the system package manager, then run oasis --project /home/you/odoo/code/19.0/acme doctor --environment
```

Nothing missing is `PASS dependencies`. The `FAIL` block goes to stderr and counts once in `environment_failures`. Without a usable environment the check is `SKIP dependencies=no_environment`; an answer the check does not read (an error of the environment's Python) is `FAIL dependencies=unchecked`, with a fix to repair the environment.

## Removed in v0.22.0

oasis no longer manages the Python environment (v0.22.0), so these checks and lines are gone; what replaces them
is the environment check above and the [missing dependencies](#missing-dependencies):

- `doctor --environment` no longer stops with exit 2 when the environment's Python is not the declared one
  (`Python <x.y> is required; found <a.b>.`, then `Move <environment> away and run oasis bootstrap --apply ...`):
  any Python passes (`PASS python_version=<x.y>`).
- Its lines `file:<path>` and `missing_file:<path>` of `runtime.in`, `runtime.txt`, `dev.in`, `dev.txt` and
  `lock.sha256`, `dependency_locks=current|stale_or_modified`, `virtualenv=<prefix>`,
  `virtualenv_prefix_mismatch=<prefix>`, `uv=<version>|missing`, `package_compatibility=valid|invalid` (`uv pip
  check`), `locked_environment=exact|drifted` with `locked_packages=<n>`, `missing_package=<name>==<version>`,
  `version_mismatch=<name>: ...`, `missing_packages=<n>` and `version_mismatches=<n>`, `dependency_audit=clean|failed`,
  and the `SKIP locked_environment=use_--full` and `SKIP dependency_audit=use_--full` lines of `--quick`. The
  `<environment>/.oasis-created` mark is no longer read nor written, and an adopted environment is no different
  from any other.
- `doctor`'s `code_python` check (every report's `PASS code_python=<x.y> files=<n>` line, its `FAIL` and `WARN`
  lines and `tools/code_python.py`), its `FAIL python=<found> expected=<version>` (any version passes), and the
  `machine:<machine file>` origin of the `*_from` lines.
- The commands `oasis bootstrap` and `oasis audit-dependencies`, which exit 2 with `ERROR: Unsupported oasis
  command: <name>` like any unknown command (the [changelog](../CHANGELOG.md) of 0.22.0 says what to run
  instead), and `tools/locks.py`, `tools/check_environment.py`, `tools/audit_dependencies.py`,
  `tools/known_problems.py` and `tools/environment_origin.py`.

## check-environment, removed

`check-environment [--quick|--full]` is the name `doctor --environment` had before v0.16.0; it was a deprecated
alias until v0.21.0, which removed it: `oasis check-environment` exits 2 with `ERROR: Unsupported oasis command:
check-environment`, like any unknown command, and neither the tool script nor the project wrapper
`dev/scripts/check-environment` ships any more. Run `oasis --project <checkout> doctor --environment
[--quick|--full]`. It is refused in a checkout without a workspace file, where `doctor` alone still runs (one
`FAIL configuration`). The agent tool `oasis_doctor_environment` (named `oasis_check_environment` until v0.25.0) runs
`doctor --environment`
([Agent contract](agent-contract.md): Tier A).

## The doctor report

`doctor` prints one `PASS|WARN|FAIL <check>[=<value>]` line per check, then `doctor_failures=<n>`, and exits 1 when `n > 0` (a `WARN` does not count), else 0. A check that needs another one is left out when that one failed. Each `FAIL` line is followed by one indented line with the command or action that fixes it (only `FAIL` lines count):

```text
FAIL env_file=empty ODOO_DB_USER,ODOO_DB_PASSWORD
  fix: set ODOO_DB_USER and ODOO_DB_PASSWORD in /w/shop/config/19.0/.env, or run oasis setup --apply, which fills them with generated values (or those odoo.conf sets), every other line kept
FAIL python=missing
  fix: create the environment /w/shop/venv/19.0 with your own tool (uv or pip), then run oasis doctor
```

| Failure | `fix:` |
| --- | --- |
| `configuration`: no workspace file (`Missing tooling configuration: ...`) or no section for the checkout's series (`... has no [series."<x.y>"] section: ...`); `odoo_conf=missing`, `compose=missing` | `oasis setup --apply` |
| `configuration`: a `workspace_version` 1 or 2 file (`<file> is workspace_version <v>; oasis reads only workspace_version 3: ...`, v0.22.0) | `oasis --project <checkout> setup --plan`: the plan of its [conversion](setup.md#converting-to-workspace_version-3) |
| `env_file=missing` | `create <env file> with ODOO_DB_USER and ODOO_DB_PASSWORD set, or run oasis setup --apply, which creates it with generated values (or those odoo.conf sets)`: the user sets the account, else setup generates it ([The database account](setup.md#the-database-account)) |
| `configuration`: any other error | `correct the setting the error names, then run oasis doctor again` |
| `git` | `install git 2.31 or newer on PATH` |
| `docker`, `docker_compose` | `install Docker with its compose plugin on PATH`; `install the Docker Compose plugin: docker compose version must succeed` |
| `python=missing` | `create the environment <environment> with your own tool (uv or pip), then run oasis doctor` (v0.22.0: oasis never creates it) |
| `python=unavailable` | `repair the environment <environment> with your own tool (uv or pip) so that <python> runs, then run oasis doctor` |
| `odoo_release=missing`, `odoo_release=<found> expected=<x.y>` | `set community under [series."<x.y>"] in <workspace file> to an Odoo <x.y> source` |
| `module_series` | `run oasis in a checkout of an Odoo <x.y> branch, or set the version of <module> to <x.y>.x.y.z if it is an Odoo <x.y> module, or list <module> in series_exceptions under [series."<x.y>"] in <workspace file>`, then, for a supported series, `; for Odoo <a.b> here, set odoo_version = '<a.b>' in <checkout>/oasis-checkout.toml` (the file has its section) or `; for Odoo <a.b> here, run oasis setup to add a [series."<a.b>"] section to <workspace file>` (see [Workspace file](workspace-file.md#discovery-precedence-and-versions)). Since v0.22.0 it no longer names `setup --answer series_exceptions=add --apply`: setup never edits an existing section ([Modules of another series](setup.md#modules-of-another-series)) |
| `series_isolation=db_port`, `series_isolation=compose_project` | `publish another port to 5432 in <compose file> and set db_port in <odoo.conf> to it`; `set another top-level name: in <compose file>`; both `set compose under [series."<x.y>"] in <workspace file> to a compose file of its own` when the series share one compose file |
| `series_isolation=prefixes`, `series_isolation=env_file` | `set dev_prefix and test_prefix under [series."<x.y>"] in <workspace file> to a pair of its own`; `set env_file under [series."<x.y>"] in <workspace file> to a file of its own` |
| `odoo_conf=unreadable`, `compose=unreadable`, `env_file=unreadable` | `make <file> readable by you` |
| `odoo_conf=invalid`; `compose=missing_top_level_name` | `correct the syntax of <odoo.conf>`; `add a top-level name: to <compose file>` |
| `env_file=empty <names>` | `set <names> in <env file>, or run oasis setup --apply, which fills them with generated values (or those odoo.conf sets), every other line kept` (one name: `fills it with a generated value (or the one odoo.conf sets)`): setup writes them in place, every other byte of the file kept ([The database account](setup.md#the-database-account)) |
| `env_file=unsupported_value <names>` | `write <names> in <env file> literally in single quotes: oasis does not read compose interpolation ($) or double-quoted escapes (\), so Odoo would get another credential` |
| `postgres_connection=authentication_failed` | when `odoo.conf` sets `db_user` or `db_password` to other values than the env file: `<odoo.conf> sets <options> to other values than <env file>: remove <options> from <odoo.conf> so Odoo uses the account of <env file>, then run oasis doctor again`; when `odoo.conf` points at the compose service (`db_host` `127.0.0.1` or `localhost` and the port the compose file publishes to 5432) and a running container of its compose project publishes that port (v0.22.0, as docker reports it): `the PostgreSQL that <odoo.conf> names refuses the account Odoo uses: its volume was initialized with other credentials than <env file>; oasis --project <checkout> recreate-postgres-volume --confirm <compose project> recreates it with them (Tier B: it deletes every database of the service)`; when oasis cannot read the port the compose file publishes to 5432 (`it cannot be read`, `several ports`, or `an entry other than - [<address>:]<port>:5432` under `ports:`): `the PostgreSQL that <odoo.conf> names (db_host <host>, db_port <port>) refuses the account Odoo uses, and oasis could not read the port <compose file> publishes to 5432 (<why>), so it cannot tell whether that server is the service of <compose file>: if it is, oasis --project <checkout> recreate-postgres-volume --confirm <compose project> recreates its volume with the account of <env file> (Tier B: it deletes every database of the service); if it is not, correct that account on that server; then run oasis doctor again`; when another container publishes that port, or none does: `the PostgreSQL that <odoo.conf> names (db_host <host>, db_port <port>) refuses the account Odoo uses, and it is not the service of <compose file>: <port <port> is published by the container <name> (compose project <project>) | no docker container publishes port <port>, so another process listens on it>: stop it, or publish another free port to 5432 in <compose file> and set the same db_port in <odoo.conf>; then run oasis --project <checkout> start-postgres and oasis doctor again` (when docker does not answer: `... and oasis could not ask docker which container publishes port <port> (<why>) ...` with both fixes); otherwise `the PostgreSQL that <odoo.conf> names (db_host <host>, db_port <port>) refuses the account Odoo uses, and it is not the service of <compose file> (published on 127.0.0.1:<port>): correct that account on that server, or set db_host = 127.0.0.1 and the db_port <compose file> publishes in <odoo.conf>; then run oasis doctor again` |
| `logs_dir=not_writable`, `data_dir=not_writable` | `make <path> a directory you can write`: the directory, or, when it does not exist yet, its nearest existing parent (also when that is a file) |
| `http_port=invalid` | `set http_port in <odoo.conf> to a port number` |

The commands the fix lines name start with `oasis`. `doctor` and `setup` are the commands the entry point runs in a checkout without a workspace file: doctor then reports `FAIL configuration=Missing tooling configuration: ...` with `fix: oasis setup --apply`.

| Check | Passes when | Otherwise |
| --- | --- | --- |
| `configuration` | the workspace file loads; the value is `workspace` | `FAIL configuration=<error>`; the checks after `proc` are left out |
| `odoo_version` | always, when the configuration loads (only supported series load): the checkout's series | |
| `series`, `series_exceptions` | always, when the configuration loads: `series=<x.y> from=<checkout\|manifests\|workspace>`, where the checkout's series came from (see [The checkout's series](workspace-file.md#the-checkouts-series)); `series_exceptions=<modules>` when its section lists any | a series without a section fails `configuration` |
| `series_isolation` | with several series: no two series resolve to the same database port (published by their compose files), compose project, `dev_prefix` or `test_prefix`, or env file; the value lists the series (`19.0,15.0`) | `FAIL series_isolation=<db_port\|compose_project\|prefixes\|env_file> series=<x.y>,<x.y>`, one per group of series sharing it (see [Isolation](workspace-file.md#isolation)) |
| `agent_destructive` | always, when the configuration loads: the value of `[tooling].agent_destructive` (`ask`, `deny` or `allow`; `ask` when absent), see [Bash guard](bash-guard.md#the-setting) | an invalid value fails `configuration` |
| `odoo_source_from`, `enterprise_source_from`, `project_environment_from`, `checkout_slug_from` | always, when the configuration loads, one line per layered value that is set: where it came from (`tools/config.py --origins`, see [Workspace file](workspace-file.md#what-the-tools-read-from-it)), as `workspace:<workspace file>`, `checkout:<checkout>/oasis-checkout.toml` or `derived` (a linked worktree's slug from its directory name); v0.22.0 removed `machine:<machine file>`. No Enterprise, no slug: no line | |
| `git` | `git --version` reports 2.31 or newer | `FAIL git=missing`, `FAIL git=<version> minimum=2.31` |
| `docker`, `docker_compose` | `docker` is on PATH and `docker compose version` succeeds | `FAIL docker=missing` (no `docker_compose` line), `FAIL docker_compose=unavailable` |
| `flock` | `flock` is on PATH | `WARN flock=missing`: the database service starts without the cross-checkout lock |
| `proc` | `/proc` is mounted | `WARN proc=missing`: server records cannot tell a live server |
| `python` | the environment's Python exists and answers: `PASS python=<x.y>`, any version (v0.22.0: oasis never chooses it; Odoo checks the Python it runs on) | `FAIL python=missing`, `FAIL python=unavailable` (it does not run or prints no version) |
| `odoo_release` | `odoo/release.py` of the Odoo source declares `odoo_version` | `FAIL odoo_release=missing` (no `odoo/release.py`), `FAIL odoo_release=<found> expected=<version>` (`unknown` when it declares none) |
| `module_series` | no line when no module of the `addons_paths` declares another series than `odoo_version` (manifests without a series-style version are ignored) | `FAIL module_series=<found> module=<module> expected=<version>`; every other command refuses such a checkout (see [Workspace file](workspace-file.md#discovery-precedence-and-versions)) |
| `odoo_conf` | odoo.conf exists and parses | `FAIL odoo_conf=missing\|unreadable\|invalid`; in a workspace checkout, `WARN odoo_conf=addons_path,data_dir` (the options it still holds that oasis passes on the command line) |
| `odoo_conf_password` | no line when odoo.conf sets no `db_password` (empty, `False` and `None` are unset, as Odoo reads them) | `WARN odoo_conf_password`, followed by a `  fix:` line: `oasis setup --apply moves it to <env file> and removes <options> from <odoo.conf> (those lines only)` when the env file holds the same account (or assigns it an empty value, which setup fills from odoo.conf); otherwise `remove <options> from <odoo.conf> once the account of <env file> is the one PostgreSQL accepts (oasis doctor checks it); oasis setup --apply removes it itself when both files hold the same values`. Never a value |
| `compose` | the compose file declares a top-level `name:` | `FAIL compose=missing`, `FAIL compose=unreadable`, `FAIL compose=missing_top_level_name` |
| `env_file` | the env file exists, can be read, and does not assign an empty value to `ODOO_DB_USER` or `ODOO_DB_PASSWORD`, as an older `oasis setup` left them (`NAME=`, `NAME=""`, `NAME=''`, also after `export` or before a ` # comment`; the last assignment counts), and writes the ones Odoo gets (those `odoo.conf` leaves unset) as oasis reads them: no compose interpolation (`$`) outside single quotes and no `\` in double quotes. A file that assigns neither (another account's names) is respected: `WARN env_file=unassigned ODOO_DB_USER,ODOO_DB_PASSWORD`, with the fix `setup leaves <env file> unchanged (an existing file is respected); to use the account oasis generates, add the empty lines ODOO_DB_USER= and ODOO_DB_PASSWORD= to it, then run oasis setup --apply`. Only the names are printed, never a value or a line | `FAIL env_file=missing`, `FAIL env_file=unreadable`, `FAIL env_file=empty <names>`, `FAIL env_file=unsupported_value <names>`, `WARN env_file=unassigned <names>` |
| `logs_dir`, `data_dir` | the section's `logs` and `data_dir` directory, or its nearest existing parent, is writable | `FAIL logs_dir=not_writable`, `FAIL data_dir=not_writable` |
| `http_port` | the port `start` would use is free, or is this checkout's running server (`server=this_checkout`) | `WARN http_port=<port> in_use` |
| `postgres_connection` | the environment's Python logs in to the PostgreSQL `odoo.conf` names (`db_host` and `db_port`, each left to libpq when empty, as Odoo does) with the account Odoo uses: the `db_user` and `db_password` of `odoo.conf`, else `ODOO_DB_USER` and `ODOO_DB_PASSWORD` of the env file (`tools/db_account.py probe`, psycopg2). Left out when `python`, `odoo_conf` or `env_file` failed. Only one word is reported, never a value or the server's message | `FAIL postgres_connection=authentication_failed` (a server answered and refused the account: a volume initialized with other credentials, or `odoo.conf` values that differ from the env file); `WARN postgres_connection=not_running` (nothing answered: every database command starts the service), followed by `  fix: oasis --project <checkout> start-postgres` (v0.16.0: it names no env file); `WARN postgres_connection=unchecked` (no psycopg2 in the environment, or another error) |
| `pgvector` | only when the configured enterprise source has `ai/__manifest__.py` (no line otherwise): the same connection reads `pg_available_extensions` (`tools/db_account.py extension <odoo.conf> <env file> vector`, one read-only query) and the server offers the extension `vector` ([pgvector and Odoo's ai module](#pgvector-and-odoos-ai-module)) | `WARN pgvector=missing`, followed by `  fix: set the image of the <db_service> service in <compose file> to pgvector/pgvector:pg<major> (installing ai fails without it: "PostgreSQL extension 'vector' is required to enable RAG for AI agents"; ai_auto_install skips ai without a message), then oasis --project <checkout> start-postgres` (`<major>` is the one of the image of the database service, `postgres:<major>` or `pgvector/pgvector:pg<major>`: read from its `image:` line, else, when that image comes through a YAML anchor, a merge key or a variable, from what `docker compose --env-file <env file> -f <compose file> config --format json` resolves (read-only, its output never printed, at most 10 seconds); written literally when neither gives it); `WARN pgvector=unchecked` when `postgres_connection` is not `PASS` or was left out, or the read gave another answer. Never a `FAIL`: a project may not use `ai` |

Tools are found on PATH, as `command -v` finds them, never through a tool manager; the only programs doctor runs are `git --version`, `docker compose version`, `docker compose ... config` (only for the major of a `pgvector=missing` fix line, as above) and the environment's Python (for its version, the connection probe and the pgvector read). A tool-manager shim on PATH can still install on first use (see [Tool-manager side effects](troubleshooting.md#tool-manager-side-effects)). No agent tool runs this report; the agent tool `oasis_doctor_environment` runs `doctor --environment`.

### pgvector and Odoo's ai module

Odoo's enterprise `ai` module (19.0 and 20.0) stores its embeddings in a pgvector column (`ai/models/ai_embedding.py`:
`Vector(size=1536)`, 19.0 line 38, 20.0 line 39) and needs the PostgreSQL extension `vector`. Its `pre_init_hook`
`_pre_init_ai` (`ai/__manifest__.py`: 19.0 line 49, 20.0 line 77) calls `pgvector_is_available` (`ai/__init__.py`
lines 20-30, the same in both), which runs `CREATE EXTENSION IF NOT EXISTS vector` and, when the server does not have
it, stops the install with `PostgreSQL extension 'vector' is required to enable RAG for AI agents.` (`ai/__init__.py`
lines 14-17, `MISSING_PGVECTOR_LOG_MESSAGE`). `ai_auto_install` (`auto_install: True`) calls the same check in its
`post_init_hook` and, when it fails, returns without a message and leaves `ai` uninstalled
(`ai_auto_install/__init__.py` lines 6-14). The compose file `oasis setup` writes uses the official `postgres:<major>`
image, which does not have the extension; the compose user is a superuser, so Odoo creates the extension itself
once the image has it.

`doctor` reads this only when the configured enterprise source has `ai/__manifest__.py`, and only reports it: it
never changes a compose file or a database. To use `ai`, set the `image:` of the database service in the compose
file to `pgvector/pgvector:pg<major>`, the same PostgreSQL major (its data directory stays readable), then run
`oasis --project <checkout> start-postgres`, which recreates the container with the new image and keeps the volume.
`oasis setup` never edits a compose file it keeps ([The database account](setup.md#the-database-account)).
