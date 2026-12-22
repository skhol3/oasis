# Workspace file

One `oasis-workspace.toml` configures every checkout of a project: checkouts and linked worktrees at any depth below it read the same file, so a new worktree needs no copy of it, and a linked worktree anywhere else reads the main checkout's file through git (see [Discovery](#discovery-precedence-and-versions)). It is a `workspace_version = 3` file: [one section per series](#one-section-per-series-workspace_version-3), each with every key of its Odoo series, the Odoo source and every path included, so one file holds several series (the 15.0 and 19.0 branches of one repository, each checkout working with the series of its modules). Review the [example workspace file](../odoo-environment/assets/oasis-workspace.example.toml). [`oasis setup`](setup.md) writes it for a clone, every path asked; [Setting up a new workspace](new-workspace.md) has the whole flow, where each value lives, an example tree and accepted and refused paths. A `workspace_version` 1 or 2 file of an earlier release (and the [machine file](#machine-file) it read) is converted by setup and read by no other command (v0.22.0).

## Layout and example

No layout is required: the file may sit in the main checkout or in any directory above the checkouts, and every path is written in it. Two common ones, as setup recommends them:

```text
<checkout>/oasis-workspace.toml               in the clone, excluded from git in .git/info/exclude
<checkout>/.oasis/config/19.0/                odoo.conf, environment file, compose file of Odoo 19.0
<checkout>/.oasis/data/19.0/, .oasis/logs/19.0/  data_dir and logs; .oasis/venv/19.0/ the environment

<project>/oasis-workspace.toml                above the checkouts (oasis setup --workspace <project>)
<project>/codigo/<main checkout>              checkouts and linked worktrees, at any depth
<project>/codigo/<main checkout>-<feature>
<project>/config/19.0/                        odoo.conf, environment file, compose file
<project>/data/19.0/                          Odoo data directory (data_dir = 'data/19.0'; passed as --data-dir)
<project>/logs/19.0/                          compact runs and browser evidence (logs = 'logs/19.0')
```

```toml
# Example only.
workspace_version = 3

[tooling]
agent_destructive = 'ask'

[series."19.0"]
community = '/srv/odoo/19.0/source/odoo'
environment = 'environments/acme'
config = 'config/19.0/odoo.conf'
env_file = 'config/19.0/.env'
compose = 'config/19.0/compose.yml'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
logs = 'logs/19.0'
data_dir = 'data/19.0'
```

## Machine file

`$XDG_CONFIG_HOME/oasis/config.toml` (`~/.config/oasis/config.toml` when `XDG_CONFIG_HOME` is unset, empty or relative) held the Odoo source of each series for `workspace_version` 1 and 2 files. Since v0.22.0 only setup's [conversion](setup.md#converting-to-workspace_version-3) of such a file reads it, copying its `community` and `enterprise` into each section that sets none; no other command reads it and `--origins` names it no more; while it can still feed a conversion, the Gentle Shell layer keeps asking before an agent edits it. A version 3 section sets its own source; remove the machine file once no old workspace file is left to convert.

## Discovery, precedence and versions

- Discovery: the checkout root is the `--project` directory; without `--project`, the git top level of the current directory (the current directory itself outside git; when git fails inside a repository the command stops with `Cannot determine the project root of <dir>: git failed (<reason>); pass --project.`). In Gentle Shell it is the git top level of the session directory, compared by real path, so a session directory reached through a symlink resolves to the checkout root. oasis walks up from it to the nearest `oasis-workspace.toml`, as git finds `.git`, up to the filesystem root. When none is found and the checkout is a linked git worktree, oasis asks git for its main checkout (`git rev-parse --git-common-dir`) and uses the file the main checkout reads, so a worktree can live in any directory; its slug still comes from its own directory name, its `oasis-checkout.toml` and `addons_paths` from its own root, and the other paths from the workspace file's directory. The upward search comes first, so a workspace file above the worktree wins, and the file found through git is checked like any other (see [Trust](#trust)). Without one every command stops with `Missing tooling configuration: no oasis-workspace.toml at or above <checkout>.` (exit 2).
- Versions: the top level sets `workspace_version = 3` ([one section per series](#one-section-per-series-workspace_version-3)). A `workspace_version` 1 or 2 file stops every command but setup (exit 2) with `<file> is workspace_version <v>; oasis reads only workspace_version 3: run oasis --project <checkout> setup --plan to see its conversion, then setup --apply.`; `policy`, `status --json` (its next command: `setup --plan --json`) and `doctor` (`FAIL configuration=...` with the fix `oasis --project <checkout> setup --plan`) still run. Any other value stops every command with `Unsupported workspace_version <v> in <file>.` (`<v>` in JSON form: strings in quotes, `(missing)` when absent). A file that is not valid TOML gives `Invalid TOML in <file>.`
- Precedence, each value in one place: `oasis-checkout.toml` (series, slug, environment name) over the workspace's `[series."<x.y>"]` over the series table (`tools/odoo_versions.py`: the default Python, the Odoo options). For the environment: the checkout's named environment, else the section's `environment`, else the `default` named environment.
- Series of the modules: a checkout whose modules carry a series-style version of another series than its own is refused before anything runs (exit 2), for example a worktree of a 16.0 branch whose checkout file names 19.0: `The module <module> declares Odoo 16.0 (version 16.0.1.0.0 in <manifest>), but <checkout> is configured for Odoo 19.0 by <workspace file>: run oasis in a checkout of an Odoo 19.0 branch, or set the version of <module> to 19.0.x.y.z if it is an Odoo 19.0 module, or list <module> in series_exceptions under [series."19.0"] in <workspace file>; oasis does not support Odoo 16.0 (supported: 19.0, 15.0).` For a supported series it ends with the series model instead: `; for Odoo 15.0 here, run oasis setup to add a [series."15.0"] section to <workspace file>`, or, when the file has a section for that series, `; for Odoo 15.0 here, set odoo_version = '15.0' in <checkout>/oasis-checkout.toml`. The modules of the checkout series' [`series_exceptions`](#series-exceptions) are skipped. Only `<addons path>/<module>/__manifest__.py` of each `addons_paths` entry is read, never imported (hidden directories skipped), and most manifests are not parsed: a manifest with no series-style number is skipped, and one whose `version` key appears once, as a plain string literal (`'version': '19.0.1.0.0',`), is decided from that string alone: ignored when it is not series-style, accepted when it is the configured series. Only a version of another series, or a manifest whose version cannot be read that way (the key repeated, a non-literal value), is parsed whole with `ast.literal_eval`, and the refusal follows the parsed dict; a manifest that does not parse is ignored. The first offending module, in `addons_paths` order then by name, is named. A version counts when it is `<major>.<minor>.<x>.<y>.<z>` and the series is supported or looks like an Odoo release (`<major>.0`, major 8 to 99); others (`1.0`, `1.2.3.4.5`, `15.1.1.0.0`) are ignored. `doctor` reports it as one `FAIL module_series=...` and goes on; `setup` refuses it for an existing workspace file or a `--series` that disagrees, but a new checkout's series it infers itself from the same manifests. Since v0.22.0 the fix no longer names `oasis setup --answer series_exceptions=add --apply`: setup never edits an existing section ([Modules of another series](setup.md#modules-of-another-series)).

## Section keys

- The keys of a `[series."<x.y>"]` section: `community` and `enterprise` (the Odoo source; `enterprise` optional, `false` or absent for none), `environment` (or named `[environments]`, below), `config`, `env_file`, `compose`, `addons_paths`, `db_service`, `dev_prefix` and `test_prefix` (`<name>_dev_` and `<name>_test_`), `logs` and `data_dir`, and optional `requirements`, `test_database`, `lint_rcfile` (see [Lint module](lint-module.md)) and `series_exceptions`; the guards are in [Project contract](../odoo-environment/references/project-contract.md). An optional `[development]` table declares the accounts of `create-database`, and a section may hold its own, `[series."<x.y>".development]`, which replaces it whole for that series (v0.23.0; see [Development users per series](dev-database.md#development-users-per-series)); advisory sections such as `[odoo].version` must agree with the section. The series' version and Python are not keys: they derive from the section's series (the series' default Python, 3.12 on 19.0). `env_file` is the one file of the series' database account (`ODOO_DB_USER` and `ODOO_DB_PASSWORD`, mode 0600): `oasis setup` generates it, the compose service reads it and every command that starts Odoo passes it to Odoo through the environment, so `odoo.conf` holds no password (see [The database account](setup.md#the-database-account)). Every relative path resolves from the workspace file's directory, except `addons_paths`, which resolves from each checkout (`'.'` is the checkout itself), because the modules live in every checkout. Absolute paths are accepted for every path key and used as written; `~` and `$HOME` are not expanded. The environment target rule: once resolved, it may be any directory, whatever its name or place, that is a Python environment (it has `pyvenv.cfg`) or does not exist yet (you create it there with your own tool); it may not be or contain the checkout, nor be or contain the Odoo source, even with a `pyvenv.cfg`. Otherwise every command stops with `Unsafe tooling environment target: <dir> is or contains the checkout <checkout>.`, `Unsafe tooling environment target: <dir> is or contains the Odoo source <source>.` or `Unsafe tooling environment target: <dir> exists and is not a Python environment (no pyvenv.cfg).` (see [Paths](new-workspace.md#paths)).
- `agent_destructive` (optional, under `[tooling]`, the only key of that table) decides what the Gentle Shell layer does when an agent runs a Tier B command (`drop-database`, `stop --postgres`, `trash empty --confirm`, `create-worktree`, ...; see [Agent contract](agent-contract.md)): `'ask'` (the default) shows the user a dialog first, `'deny'` blocks them, `'allow'` lets them run without a dialog, so no person confirms them, in headless and subagent sessions too (see [Bash guard](bash-guard.md)). It is the one switch of the tiers in Gentle Shell; another harness applies them only as it is set up to (see [What enforces a tier](agent-contract.md#what-enforces-a-tier)). Any other value, or a value that is not a string, stops every command with `Invalid tooling agent_destructive: use ask, deny or allow.` `oasis-checkout.toml` cannot set it, and no tool argument changes it; the agent's changes to the workspace file go through the same dialog (see [Bash guard](bash-guard.md#the-setting-files)); `doctor` prints `PASS agent_destructive=<value>`.

## Checkout file and named environments

- `checkout_slug` is per checkout, so the workspace file refuses it. An optional `oasis-checkout.toml` in the checkout may set only that key and `environment` (the name of a named environment) under `[tooling]`, and, at the top level, `odoo_version`, the checkout's series (see [The checkout's series](#the-checkouts-series)); any other key or table is refused with `oasis-checkout.toml may only set odoo_version, [tooling].checkout_slug and [tooling].environment: <key>` (`tooling.logs`, `odoo`, ...).
- Named environments: instead of the section's `environment`, the workspace may declare `[environments.<name>]` tables with only a `path` (relative to the workspace file, with the same rules as `environment`). A checkout uses `default` unless its `oasis-checkout.toml` sets `environment`; a section that sets its own `environment` uses it without a name. Errors: `Unknown environment <name>; <file> declares: <names or (none)>.`, `Invalid [environments] in <file>.`, `Invalid environment <name> in <file>.`, `Unknown key environments."<name>".<key> in <file>; a workspace_version 3 named environment sets only path.` and `Missing key environments."<name>".path in <file>; a workspace_version 3 named environment sets path.` Any Python the series supports works: the environment is yours, and `PYTHON_VERSION` is the series' `python_default` (`tools/odoo_versions.py`: 3.12 on 19.0).

```toml
# <checkout>/oasis-checkout.toml, example only.
odoo_version = '19.0'

[tooling]
checkout_slug = 'mrp_2'
environment = 'next'
```

```toml
# In oasis-workspace.toml, example only, in place of the section's environment.
[environments.default]
path = 'environments/acme'

[environments.next]
path = 'environments/acme-next'
```

## One section per series (workspace_version 3)

`workspace_version = 3` (v0.22.0) has no series at the top level and no implicit default: each supported series of the workspace has its own `[series."<x.y>"]` section with every key of that series, and every path is written there, none derived from where a file is nor defaulted. It is the only format [`oasis setup`](setup.md#writing-workspace_version-3) writes: a new workspace, or a new series of a workspace file, every path asked with the recommended layout `config/<x.y>/`, `logs/<x.y>` and `data/<x.y>`; a version 1 or 2 file is [converted](setup.md#converting-to-workspace_version-3) by it, every path its series use today written in their sections, and nothing moves.

- Top level: only `workspace_version`, `[tooling]` (optional) with only `agent_destructive`, named `[environments]`, `[development]` and the advisory tables. `odoo_version` is refused (`Unknown key odoo_version in <file>; with workspace_version 3 each series has its own [series."<version>"] section (a checkout chooses one with odoo_version in its oasis-checkout.toml).`), as is a series key written as a top-level value (`Unknown key logs in <file>; with workspace_version 3 it belongs in a [series."<version>"] section.`) or in `[tooling]` (`[tooling].config belongs in a [series."<version>"] section of <file>; with workspace_version 3 [tooling] holds only agent_destructive.`); any other `[tooling]` key, `python` or a typo, gives `Unknown key tooling.<key> in <file>; with workspace_version 3 [tooling] holds only agent_destructive.` A file without a section stops with `No [series."<version>"] section in <file>; with workspace_version 3 each series has its own.`
- A section sets `community`, `environment` (unless named `[environments]` give it), `config`, `env_file`, `compose`, `addons_paths`, `db_service`, `dev_prefix`, `test_prefix`, `logs` and `data_dir`, and may set `enterprise` (a path, or `false` or absent for none), `requirements` (optional and not written by setup: the directory whose `runtime.in` and `dev.in` `doctor --environment` compares with the environment; without it `REQUIREMENTS_DIR` is empty and only Odoo's `requirements.txt` and the modules' `external_dependencies` are compared), `test_database`, `lint_rcfile` and `series_exceptions`, each with the [key rules](#section-keys), and the table `development`, the series' own development users (v0.23.0; never written by setup: [Development users per series](dev-database.md#development-users-per-series)). A missing one stops every command (exit 2), whichever series the checkout uses: `Missing key series."19.0".logs in <file>; a workspace_version 3 series section sets: community, environment (unless [environments] gives it), config, env_file, compose, addons_paths, db_service, dev_prefix, test_prefix, logs, data_dir.` Any other key, `python` included, gives `Unknown key series."<v>".<key> in <file>; a workspace_version 3 series section may set: community, enterprise, environment, config, env_file, compose, requirements, addons_paths, db_service, dev_prefix, test_prefix, test_database, logs, data_dir, lint_rcfile, series_exceptions, development.` Every section's `addons_paths` is a non-empty list of paths, else `Invalid series."<v>".addons_paths in <file>: use a list of paths.` Other errors: `Invalid [series] in <file>.`, `Unknown series "<v>" in <file>; supported: <series>.`, `Invalid [series."<v>"] in <file>.`, `Invalid series."<v>".series_exceptions in <file>: use a list of module names.` and `Invalid series."<v>".development in <file>: <reason>.` (a development table that breaks the rules of `[development]`; the reasons are in [Development users per series](dev-database.md#development-users-per-series)).
- Paths are used as written: `{series}` is not replaced, since each section is written for its own series. The section's `community` and `enterprise` are the Odoo source, and `--origins` shows `ODOO_SOURCE_FROM=workspace`.

### The checkout's series

Each checkout (and each linked worktree) works with one series, chosen in this order:

1. `odoo_version` at the top of its `oasis-checkout.toml` (`from=checkout`); an unsupported value stops with `Unsupported odoo_version <v> in <checkout>/oasis-checkout.toml; supported: <series>.`
2. Else the series its module manifests declare (`from=manifests`): the `<addons path>/<module>/__manifest__.py` of each `addons_paths` entry of every section, read as the [series guard](#discovery-precedence-and-versions) reads them, the modules listed in any section's `series_exceptions` and the series oasis does not support left out. Modules of several supported series stop with `The modules of <checkout> declare several Odoo series: 15.0 (<first module>), 19.0 (<first module>); set odoo_version in <checkout>/oasis-checkout.toml to the series of this checkout, or list the modules of the other series in series_exceptions under its [series."<version>"] in <file>.`
3. Else the one section (`from=workspace`). With several sections and no answer every command stops with `<checkout> declares no Odoo series (no odoo_version in <checkout>/oasis-checkout.toml, no module manifest of a configured series) and <file> configures several: 19.0, 15.0; set odoo_version in <checkout>/oasis-checkout.toml.` The workspace directory itself, read as a checkout (no module manifest in the `addons_paths` of any section, no `oasis-checkout.toml`), is not one (v0.22.1) with several sections, and with one section when it is not the top level of a git work tree and a checkout is found below it (a clone that holds its workspace file, even with no module yet, and a folder with no checkout below it are read as a checkout of the one section): every command stops with `<dir> is the workspace directory of <file>, not a checkout of it: run oasis from a checkout of that workspace (cd <first checkout> first); checkouts found below it: <up to three> [and more].` (or `(cd /path/to/a/checkout first); no checkout found below it.`), and `oasis setup` with `...: run setup from a checkout of that workspace: cd <first checkout> && oasis setup --plan; ...`. A checkout below it is a directory with a `.git` entry or a module manifest in those `addons_paths` that stay inside it (`..` is not followed), looked for breadth first, three levels deep at most, hidden directories and symbolic links skipped.

A series without a section stops every command with `<checkout> is an Odoo 15.0 checkout (the series of its module manifests), but <file> has no [series."15.0"] section: run oasis setup to add it.` (or `(odoo_version in <checkout>/oasis-checkout.toml)`); [`oasis setup`](setup.md#another-odoo-series) in that checkout appends the section, every path asked. `doctor` shows the series and its origin as `PASS series=<x.y> from=<origin>`.

### Series exceptions

`series_exceptions` lists the modules of a checkout of that series whose manifests declare another series on purpose (a module ported without changing its version, for example `report_xlsx` declaring `16.0.2.0.2` in a 15.0 branch). The series guard does not refuse them for that series, and the series detection leaves them out. `doctor` shows them as `PASS series_exceptions=report_xlsx` (comma-separated).

### Isolation

Two series of one workspace may not share a database: `doctor` fails, for each group of series that resolve to the same value, `FAIL series_isolation=db_port series=19.0,15.0` (the host port the compose file publishes to 5432), `compose_project` (its top-level `name:`), `prefixes` (`dev_prefix` or `test_prefix`) and `env_file` (the database account), each with the fix for the series after the first; otherwise it shows `PASS series_isolation=19.0,15.0` (see [The doctor report](checking-environment.md#the-doctor-report)).

### Example

A repository with 19.0 branches and 15.0 branches, each series with its own source, environment, PostgreSQL, account, prefixes, data and logs:

```toml
# Example only: acme/oasis-workspace.toml with workspace_version 3
workspace_version = 3

[tooling]
agent_destructive = 'ask'

[series."19.0"]
community = '/srv/odoo/19.0/source/odoo'
environment = '/srv/odoo/19.0/environments/acme'
config = 'config/19.0/odoo.conf'
env_file = 'config/19.0/.env'
compose = 'config/19.0/compose.yml'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
logs = 'logs/19.0'
data_dir = 'data/19.0'

[series."15.0"]
community = '/srv/odoo/15.0/source/odoo'
enterprise = '/srv/odoo/15.0/source/enterprise'
environment = '/srv/odoo/15.0/environments/acme'
config = 'config/15.0/odoo.conf'
env_file = 'config/15.0/.env'
compose = 'config/15.0/compose.yml'
requirements = 'config/15.0/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme15_dev_'
test_prefix = 'acme15_test_'
logs = 'logs/15.0'
data_dir = 'data/15.0'
series_exceptions = ['report_xlsx']
```

```text
acme/codigo/billing           a 15.0 branch: config/15.0/odoo.conf, acme15_dev_, logs/15.0, /srv/odoo/15.0/environments/acme
acme/codigo/shop              a 19.0 branch: config/19.0/odoo.conf, acme_dev_, logs/19.0, /srv/odoo/19.0/environments/acme
acme/config/15.0/compose.yml  its own PostgreSQL, published on another port, its own top-level name
```

## Trust

- Trust: a found `oasis-workspace.toml` or `oasis-checkout.toml` is read only when the file and its directory are owned by the current user or root and are not group- or other-writable (a symlinked file is also checked at its target); otherwise every command stops with `Refusing untrusted workspace file <file>: <path> is not owned by the current user or root.` or `Refusing untrusted workspace file <file>: <path> is writable by group or others.` Directories above the workspace's own (for example `/tmp`) are not checked. setup's conversion checks the [machine file](#machine-file) the same way, with `Refusing untrusted machine file <file>: ...`.

## What the tools read from it

- `tools/config.py` emits the checkout's paths, prefixes and identity, then `LOGS_DIR`, `WORKSPACE_ROOT` (the workspace directory) and, after it, `ODOO_VERSION`, `ODOO_SECOND_PORT_OPTION` and `ODOO_DEMO_OFF_ARGS` (the Odoo series and its options from `tools/odoo_versions.py`, the only file that writes version-specific Odoo options), `ENVIRONMENT_NAME` (the named environment, empty otherwise), `PYTHON_VERSION`, `DATA_DIR` (the resolved `data_dir`), `AGENT_DESTRUCTIVE` (`[tooling].agent_destructive`, `ask` when absent), then `WORKSPACE_VERSION=3` and `SERIES_EXCEPTIONS` (the checkout series' exceptions, one per line). Every value, `ODOO_VERSION` first, is the checkout's series', so every tool follows it. `REQUIREMENTS_DIR` is empty without a `requirements` key.
- `tools/config.py --origins <checkout>` prints, once the configuration is valid, where its layered values came from (for `doctor`): `ODOO_SOURCE_FROM` and `ENTERPRISE_SOURCE_FROM` (`workspace`; empty without Enterprise), `PROJECT_ENVIRONMENT_FROM` (`checkout` when `oasis-checkout.toml` selects the named environment, else `workspace`), `CHECKOUT_SLUG_FROM` (`checkout`, `derived` from a linked worktree's directory name, empty without a slug) and `ODOO_VERSION_FROM` (`checkout`, `manifests` or `workspace`, see [The checkout's series](#the-checkouts-series)). v0.22.0 removed its `MACHINE_FILE` and `MACHINE_ENVIRONMENTS_DIR`. The assignments above are unchanged. `doctor` shows the non-empty ones as `PASS odoo_source_from=workspace:<file>`, `PASS enterprise_source_from=...`, `PASS project_environment_from=workspace:<file>` and `PASS checkout_slug_from=checkout:<file>` (or `derived`), see [The doctor report](checking-environment.md#the-doctor-report).
- Odoo series options: `start` passes the second server port with `ODOO_SECOND_PORT_OPTION` (`--gevent-port` on 19.0) and recognizes it when given; `test-module`, `install-module` (and so `verify-module`) and `create-database` render the demo-off options from `ODOO_DEMO_OFF_ARGS`. On 19.0 the table keeps `--without-demo`, so every Odoo command line is unchanged.
- `create-worktree` only runs `git worktree add` and prints `workspace: <dir>` after the slug line: nothing is copied or linked (see [create-worktree](checkouts-and-worktrees.md#create-worktree)). The new folder reads the main checkout's workspace file, above it or through git; a folder below another workspace file is refused (`The new worktree <path> would read <file>, not the main checkout's <file>; choose another --path.`).
- `create-database` reads the checkout series' `[series."<x.y>".development]` from the workspace file, else `[development]`, and `lint-module` reads the section's `lint_rcfile`, resolved from the workspace file's directory like the other paths. `prune-test-databases`, the trash and `list-databases` take the slug of another worktree from its `oasis-checkout.toml` (else from the folder name), so the main checkout skips that worktree's namespace; a worktree whose slug cannot be read stops them (exit 2) with `Cannot read the checkout slug of <worktree>: <reason>`.
