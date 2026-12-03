# oasis — Odoo development harness

oasis is an Odoo development harness for agents and the terminal: the guarded `oasis` CLI, six
agent skills, and a thin Gentle Shell layer that wraps the CLI with compact, token-saving
output. It runs tests, databases and servers per checkout without letting an agent bypass the
database prefix guards.

Odoo 19.0 and 15.0 are supported; [`tools/odoo_versions.py`](tools/odoo_versions.py) is the one
table of what differs between them for the tools. The skills are named `odoo-<topic>` and each SKILL.md
is common to every series. The code skills (backend, views and frontend, security, testing) send the agent
to task recipes, such as a new model, a view, an access rule or a tour, written for each series in
`references/<series>/` (since 0.19.0): on a 15.0 checkout the agent follows the 15.0 recipe, whose example
works as written there. Each recipe ends with what changed from the previous series and links the official
Odoo page of its series. The recipes are rendered from one source per recipe in `recipes/`
([format](recipes/README.md)). The environment and module lifecycle skills keep a `references/<series>.md`.
Contract change in 0.19.0: the 0.18.0 files `references/<recipe>.md` of the code skills moved to
`references/<series>/<recipe>.md`.

*Odoo Agent Skills & Infrastructure Scripts.* This repository is the source of the reusable global package installed at `~/.agents/skills/oasis`, **not a seventh skill** and not a project staging directory. Contributor rules are in `AGENTS.md` in the source repository (not installed).

Built with Gentle Shell (`github.com/Gentleman-Programming/gentle-shell`).

## Install or update

Two installs, each with its own job. Install both to get everything.

| Install | What you get | Where it works |
| --- | --- | --- |
| `./install.sh` from this repository | The six `odoo-<topic>` skills and the `oasis` CLI in `~/.agents/skills/oasis` | Any agent (Claude Code, Codex, Gentle Shell) and the terminal |
| The package from a release tag | The `oasis_*` agent tools, `/oasis`, the `alt+o` panel and the bash guard | Gentle Shell |

The package does not bring the skills; `install.sh` does not add the tools, `/oasis` or the panel
to Gentle Shell.

```bash
# Skills and CLI: from this repository, after the test suite passes
python3 -B -m unittest discover -s tests
./install.sh    # also links ~/.local/bin/oasis, so `oasis` is on the PATH (since v0.22.1)

# Gentle Shell package: <tag> is a release from the changelog, for example v0.14.0
gentle-shell install git:github.com/skhol3/oasis@<tag>
```

Then `/reload` open sessions. To move the package to another release, remove the installed tag
and install the new one ([Install or update](docs/install.md#moving-the-package-to-another-release)).
Releases are listed in the [changelog](CHANGELOG.md).

CI: `.github/workflows/tests.yml` runs `node --test pi/tests/*.test.ts` and `python3 -B -m unittest discover -s tests` on Python 3.12 for every pull request and push to `main`, plus a short job that runs the tests of what executes inside Odoo 15 environments (`tools/dev_users_runtime.py`, `tools/dependencies.py`) with Python 3.8 and 3.9, both installed in that job, which fails when one of those tests skips.

The suites (`tests/`, `pi/tests/`) are in this repository only: `install.sh` does not install them. They use
synthetic projects and fake tools under `tests/fixturesroot`, removed after each test, and need no project
checkout, database or install; passing them does not authorize an operation on a real environment or database.

[Docs →](docs/install.md) · [Gentle Shell package →](docs/gentle-shell-layer.md#installing-the-package)

## Five-minute start

1. In a clone of the project, read the plan of `oasis setup`, then apply it yourself. It infers
   the series, asks every path of the series (the Odoo source, the environment, `odoo.conf`, the env
   file, the compose file, logs, data), each with a recommended answer, keeps what exists and creates
   the rest: the workspace file (`workspace_version = 3`), a path-free `odoo.conf`, a PostgreSQL compose
   file and the env file with the database account. The Python environment is yours: setup only asks its
   path; create it there with uv or pip ([Setting up a new workspace](docs/new-workspace.md)):

   ```bash
   cd /path/to/a/checkout && oasis setup --plan   # the plan; nothing changes
   oasis setup --apply                            # in the same checkout: creates only what is missing
   ```

   Run it in a checkout (the clone), not in the folder that holds `oasis-workspace.toml` above the checkouts.
   `oasis` is on the PATH through the `~/.local/bin/oasis` link `./install.sh` creates (it says when
   `~/.local/bin` is not on the PATH); without it, run `~/.agents/skills/oasis/oasis` in its place. Instead of
   `cd`, `oasis --project /absolute/path/to/a/checkout setup --plan` runs the same plan: `--project` takes an
   absolute path only.

2. Start the database service and run `doctor` until `doctor_failures=0` (each `FAIL` says how to
   fix it); `doctor --environment` lists, by name, the dependencies the environment is missing. The
   database account is in the environment file, which the service and Odoo both read: set it there before
   `--apply`, or else setup generates it; no step needs a password read, copied or typed
   ([The database account](docs/setup.md#the-database-account)). `setup-postgres` starts the
   service the way every database command does and names no environment file, so an agent harness
   that refuses commands naming one runs it too:

   ```bash
   oasis setup-postgres
   oasis doctor
   oasis doctor --environment
   ```

3. Run a module's tests on a disposable database, with a compact summary:

   ```bash
   oasis test-module --compact your_module
   ```

4. With the package, run `/oasis` for the checkout's status and `alt+o` for the action menu; in
   Gentle Shell, `/oasis setup` shows the status and the `oasis setup` plan and installs the subagent
   overlay.

## Features

### Gentle Shell layer and agent tools

Agent tools (`oasis_test_module`, `oasis_update_module`, `oasis_model_info`, ...) with validated
parameters and compact output, prompt context, the `/oasis` command and a bash guard that keeps
the agent away from direct `odoo-bin`, `dropdb`, `psql` and asks the user before Tier B commands.
[Docs →](docs/gentle-shell-layer.md)

### Agent contract

One policy table in the core (`tools/policy.py`, `oasis policy --json`) lists every
operation, its tier (A: the agent alone; B: the agent proposes, a person confirms; C: a person
only) and why; docs, skills and the bash guard follow it. [Docs →](docs/agent-contract.md)

Contract change in v0.16.0: the Gentle Shell guard takes its tiers from that table. Agents now run
`setup --apply`, `migrate` without `--apply` and `worktree-init --dry-run` (Tier A); `worktree-init`
and `migrate --apply` (Tier B) wait for the user's confirmation in a dialog, honoring
`[tooling].agent_destructive`, like `drop-database`, instead of being blocked; `gc --apply` is
Tier A in the skills too. In the CLI, `drop-database`, `gc --apply --trash`, `migrate --apply` and
`worktree-init` run only with `--confirm <exact name>` (the database, the project root, the
workspace file, the worktree path); without it they exit 2 and name the exact command. The menu,
`/oasis worktree` and `/oasis migrate` pass it after your confirmation. New Tier B command:
`recreate-postgres-volume --confirm <compose project>` runs `docker compose -p <compose project> down -v`
(the project's containers and networks, every named volume of its compose file and every anonymous
volume of its containers: every database of its PostgreSQL) and starts the service again with the
account of the env file; it replaces a raw `docker compose down -v`.

oasis generates the database account (`oasis setup`, one 0600 env file read by the compose service
and by Odoo; `odoo.conf` stays password-free), so no oasis workflow requires reading, copying or
typing a password, and no command takes or prints one. An existing project keeps its files: setup
fills an env file's empty account variables in place (never adds absent ones) and moves `db_user` and `db_password` out of `odoo.conf`
only when the env file holds the same values (otherwise it warns and changes nothing), and
`create-database` gives the administrator Odoo's default password (`admin`), or
`ODOO_ADMIN_PASSWORD` of the env file when you set one, and writes no password file (an earlier
`<database>.logins` is left alone). [Docs →](docs/setup.md#the-database-account)

No command needs a terminal: `oasis setup --plan --json` prints the plan as one JSON object (what it
inferred and from where, the changes, the questions with their options, the recommended answer and the
flag that answers each), and `--answer <id>=<value>` or `--answers <file.json>` answers them; every path of
a series is a question whose id is its key (`config`, `env_file`, `compose`, `addons_paths`, `logs`,
`data_dir`, `environment`, `community`, `enterprise`). Without a terminal an unanswered question is listed in
the plan and `--apply` refuses, naming its flag.
`oasis status --json` says what is ready, what is missing and the next oasis command to run
(`setup-postgres` for a stopped database service). A new workspace gets the `[development]` table
`create-database` needs (the question `development`, recommended `add`: `administrator_login =
'admin'`, its password generated), so no step edits the workspace file by hand.
[Docs →](docs/setup.md#questions-and-answers)

### Checkouts and worktrees

The main checkout and every linked worktree get their own database namespace, server, port and
logs; `worktree-init` prepares a new worktree. [Docs →](docs/checkouts-and-worktrees.md)

### Tests and databases

Disposable test databases dropped after each run, a reusable destination when you want one,
`--only` and `--reuse` while fixing a test, `gc` for what interrupted runs leave, and
[development databases with role accounts](docs/dev-database.md). [Docs →](docs/testing.md)

- Development users per series (v0.23.0): a `[series."<x.y>".development]` table replaces `[development]` whole for
  that series in `create-database`. [Docs →](docs/dev-database.md#development-users-per-series)
- `adopt-database <old> [<new name or suffix>] [--terminate] --confirm <old>` (v0.23.0, Tier B) renames a database
  made before oasis, with its filestore, into this checkout's namespace; without `--confirm` it prints the plan.
  [Docs →](docs/dev-database.md#adopting-a-database-made-before-oasis)
- `scaffold <name> [--path <addons path>]` (v0.24.0) creates a module with Odoo's own `odoo-bin scaffold` template
  in an addons path of the checkout and sets its version to `<series>.1.0.0`. [Docs →](docs/scaffold.md)

### Servers, debugging and the Odoo shell

One Odoo server per checkout with its own ports (`start`, `restart`, `stop`, `status`).
[Docs →](docs/servers-and-ports.md)

- `start --debug[=<port>]` (v0.23.0) runs Odoo under debugpy on `127.0.0.1` (5678 by default), waiting for VS Code
  or Zed to attach; `restart` keeps it. debugpy is yours to install; `doctor --environment` says whether it is there.
  [Docs →](docs/debugging.md)
- `odoo-shell <database> --script <file.py>` (v0.23.0) runs a file in Odoo's shell and exits with its result;
  nothing is committed unless it calls `env.cr.commit()`. [Docs →](docs/servers-and-ports.md#the-odoo-shell)

### Static inspection

`model-info`, `view-info`, `xmlid-info` and `module-info` map models, views, XML ids and modules
from source, and `lint-module` runs Pylint, all without starting Odoo.
[Docs →](docs/static-inspection.md)

### Action menu

`oasis menu` in a terminal, or the Gentle Shell panel (`alt+o`), lists the everyday operations
of a checkout and runs them by hand. [Docs →](docs/action-menu.md)

### Environment and workspace file

[`oasis setup`](docs/setup.md) configures a clone; one [`oasis-workspace.toml`](docs/workspace-file.md)
configures every checkout, with one `[series."<x.y>"]` section per series that holds every path of it, its Odoo
source and environment included. The Python environment is yours (create and repair it with uv or pip): `doctor`
and `doctor --environment` check it and list, by name, the dependencies it is missing, never installing them.
[Docs →](docs/checking-environment.md)

Contract change in v0.12.0: the legacy per-checkout profile `.odoo19-agent.toml` is no longer
read. A checkout that still has one is refused (exit 2) with
`<checkout>/.odoo19-agent.toml is the old profile format, no longer read: run oasis migrate --plan to see its conversion to oasis-workspace.toml, then oasis migrate --apply.`;
`doctor` reports it as one `FAIL configuration`. `oasis migrate`, the only
command that still reads it, converts the profiles of every checkout into one workspace file (both removed in
v0.21.0, see below).

Contract note in v0.16.0 (S5): `check-environment [--quick|--full]` is a deprecated alias of
`doctor --environment [--quick|--full]`. Both names keep working through `oasis`, the
project wrappers and the tool script, with the same lines, exit codes and usage line as before; the help of
`oasis`, `doctor --help` and the policy table (both Tier A) say so, and the `oasis_check_environment` tool runs
`doctor --environment`. `doctor`'s usage line now names the option: `Usage: <program> doctor
[--environment [--quick|--full]]`. setup, bootstrap and migrate stay three commands (none would be an
identical alias). v0.21.0 removed `check-environment` and `migrate`, v0.22.0 `bootstrap` (see below).

Contract change in v0.17.0: the `odoo19` name is gone, with no transition. `./install.sh` installs into
`~/.agents/skills/oasis` and moves a previous install out of `~/.agents/skills/odoo19` into its backups (only when
it holds `.oasis-install.json`; anything else there is left and named in a warning; until v0.21.0, which no longer
moves it). The `odoo19` entry point, the `odoo19-*` skills, the inactive `odoo19_*` Gentle Shell tools and
`/odoo19` are removed: run `~/.agents/skills/oasis/oasis`, `/oasis` and the `oasis_*` tools. A project whose
wrappers in `dev/scripts/` were copied from an earlier version still calls `~/.agents/skills/odoo19/tools`; `oasis
doctor` reports it as `FAIL project_wrappers=old_install_dir` (until v0.21.0, which removed the check), and its fix
line names the edit: replace `.agents/skills/odoo19/` with `.agents/skills/oasis/` in each wrapper it lists (or
copy them again from `~/.agents/skills/oasis/project-wrappers/`, until v0.21.0 removed the templates; see below).
An overlay or allowlist that names an `odoo19_*` tool needs the `oasis_*` name; `/oasis setup` updates an outdated
overlay. Only the `OASIS_*` variables are read: a legacy `ODOO19_*` one (`ODOO19_PROJECT_ROOT`,
`ODOO19_ENTRYPOINT`, `ODOO19_TOOLS_DIR`, `ODOO19_COMPOSE_LOCK_TIMEOUT`) is ignored, and neither the entry point nor
a project wrapper sets one. A workspace without `[tooling].logs` keeps its logs in `logs` next to
`oasis-workspace.toml`, as `oasis setup` writes the key (`logs/<x.y>` with `workspace_version = 2`, until v0.22.0), no longer in
each checkout's `dev/logs/odoo19/`: runs already there stay where they are and are no longer read by
`oasis_test_summary` (the runs before 0.8.0 under `<logs>/odoo19/` still are, until v0.21.0). The legacy
`.odoo19-agent.toml` is still refused naming `oasis migrate` (until v0.21.0, which removed the refusal and `oasis
migrate`; see below).

Contract change in v0.20.0: the exit code of `bootstrap --apply` reports its own work, the locks and the sync: 0
once they succeeded, also when its trailing `doctor --environment --full` fails outside the sync (for example
PostgreSQL not running yet), whose failures it prints as doctor results followed by `sync=succeeded`,
`doctor=failed exit=<n>: ...` and the command to run next. Non-zero, as before: a failure of its own work (a refusal
or a failed compile, exit 2; `uv venv` or `uv pip sync`, their code) and the doctor's `FAIL locked_environment=drifted`
for the environment it just synced (exit 1, nothing added). A script that read exit 1 from `bootstrap --apply` as
any failed check runs `doctor --environment --full` after it instead. v0.22.0 removed `bootstrap` (see below).

Contract change in v0.20.0: without a terminal, `oasis setup` no longer chooses the Python environment it would
create (a new workspace or a new series section) and its Python. Both are open questions, `environment` and
`python`, with their recommended answers (create at the path the question shows; the configuration's Python), in
the plan and in `--plan --json` (`open`, `ready_to_apply: false`), and `setup --apply` refuses them (exit 2,
nothing changed) until answered: `--answer environment=create` or `--environment <dir>`, and `--python <x.y>`
(which answers both: a Python only makes sense for a new environment). A script or agent that ran `setup --apply`
without a terminal adds `--answer environment=create --python <x.y>`, the recommended answers its plan lists. On a
terminal setup asks them as before. A new series section next to an adopted `[tooling]` environment gets one named
after the project (`<name><major>`), no longer `<that environment>-<x.y>`. v0.22.0 removed the question `python`,
`--python` and `environment=create`: setup never creates an environment (see below).

Contract change in v0.20.0: `create-database` (named `init-dev-database` until this version) is the one oasis command that creates a database, through
Odoo's own database creation (what the database manager form uses), and only with `--confirm <database>`
(Tier B in `oasis policy --json`; without it, exit 2 naming the exact command; `--dry-run` prints what would be
created). `create-database --plan [--json]` asks what an agent relays: the name (the suffix after the
workspace's prefix), dev, test or both, the module, demo data (recommended no), the language (recommended
en_US) and the country (`none` or a code), then prints the dry run and the `--confirm` command of each
database; it also creates test databases (`<test_prefix>[<slug>_]<suffix>`) and takes `--lang <code>` and
`--country <code>`. The `create-database <name>` of v0.19.0 and earlier, which created an empty PostgreSQL database, is replaced by
`create-database --plan` and `--confirm`; `oasis init-dev-database` exits 2 (`Unsupported oasis command`), with no
alias: use `create-database` in scripts and wrappers.
`install-module` never creates a database: on a missing one it exits 2 with `Database <name> does not exist;
create it with: oasis --project <checkout> create-database --plan` before Odoo starts (`update-module` and
`odoo-shell` name the same plan). `status --json` and `setup`'s next steps name the plan. `test-module` and
`verify-module` (`--reuse`, `[tooling].test_database`) are unchanged.

Contract change in v0.20.0: `start-database` is renamed `setup-postgres` and `recreate-database-volume` is
renamed `recreate-postgres-volume`, because "database" now names an Odoo database. The old names keep working
as deprecated aliases with the same output, exit codes, tier and `--confirm`, after one stderr line: `WARNING:
<old> is a deprecated alias of <new>: run <new> instead.` (removed in v0.21.0, see below). `start` and
`restart` refuse a database that does not exist (`-d`, else each name of `odoo.conf`'s `db_name`) with exit 2,
naming `create-database --plan`, because Odoo would create it. `tools/dev_users.py` creates a database only with `--confirm <database>` as its first two
arguments, after the name guards. Odoo's database manager (`/web/database/manager`) and its selector stay available when `start` runs without
a database, by choice: a database created there is outside oasis (Odoo's default master password applies).

v0.20.0: `oasis doctor` has a new check, `code_python`, right after `python`: the environment's Python
compiles the checkout's `.py` files (none of the code runs, no `.pyc` is written). Every report has a
`PASS code_python=<x.y> files=<n>` line; a file that Python cannot load is `FAIL code_python=<x.y>
<file>:<line>: <message>; needs Python <a.b> or newer (best-effort)` with its fix; a file oasis' own Python
rejects too is `WARN code_python=syntax_error`; a timeout or no answer is a `WARN`. `oasis setup` warns in its
plan when the Python of an environment it adopts or creates may not parse the code; it never blocks
`--apply`. v0.22.0 removed the check (see below).

Contract change in v0.21.0 (S6): the transition from earlier versions is gone. `.odoo19-agent.toml` is no longer
read nor refused: a checkout with only that file gets the ordinary `Missing tooling configuration: no
oasis-workspace.toml at or above <checkout>.`, and next to a workspace file it changes nothing. `oasis migrate`, its
`/oasis migrate`, its menu actions and its policy rows are removed (`oasis migrate` exits 2 with `Unsupported oasis
command: migrate`). `./install.sh` no longer moves `~/.agents/skills/odoo19` away, `oasis doctor` no longer has the
`project_wrappers` check, the bash guard no longer treats `odoo19`, `~/.agents/skills/odoo19/tools` or
`ODOO19_PROJECT_ROOT` as oasis's, a `lock.sha256` whose entries are relative to the checkout (the format before
v0.12.0) is stale (`FAIL dependency_locks=stale_or_modified`), `oasis_test_summary` no longer reads the runs before
0.8.0 under `<logs>/odoo19/`, and `create-database` prints no WARN for an earlier `<database>.logins`. What a project
from an earlier version runs:

- A checkout that still has `.odoo19-agent.toml`: install v0.20.0 (`git checkout v0.20.0 && ./install.sh` in this
  repository), run `oasis --project <checkout> migrate --plan`, then the `migrate --apply --confirm <workspace
  file>` it names, then install this version again. Or create the workspace file with `oasis setup` and delete the
  old file.
- Project wrappers in `dev/scripts/` that call `~/.agents/skills/odoo19/tools`: replace `.agents/skills/odoo19/`
  with `.agents/skills/oasis/` in each (`grep -l .agents/skills/odoo19/ dev/scripts/*` lists them), or call
  `oasis --project <checkout> <command>` instead and delete them (the templates are gone too: S11 below).
- An install before 0.17.0 still in `~/.agents/skills/odoo19`: move it out of `~/.agents/skills` yourself.
- A `lock.sha256` relative to the checkout: in the requirements directory run `sha256sum runtime.in runtime.txt
  dev.in dev.txt > lock.sha256` (`overrides.txt` last when it exists), which writes the same digests relative to
  its own directory; `bootstrap --apply` would compile the locks again instead (since v0.22.0 nothing reads
  `lock.sha256`).
- A `<database>.logins` next to the env file holds the passwords versions before 0.20.0 generated: delete it once
  you no longer need them.

Contract change in v0.21.0 (S7): the deprecated aliases are gone. `start-database`, `recreate-database-volume` and
`check-environment` exit 2 with `ERROR: Unsupported oasis command: <name>`, like any unknown command; their tool
scripts, the `dev/scripts/check-environment` project wrapper, the *Deprecated aliases* line of `oasis --help` and
their policy rows are removed, and the bash guard treats them as no oasis command. Call the new names:

- `start-database`: `oasis --project <checkout> setup-postgres`.
- `recreate-database-volume`: `oasis --project <checkout> recreate-postgres-volume --confirm <compose project>`
  (Tier B, the same `--confirm`).
- `check-environment [--quick|--full]`, also `dev/scripts/check-environment`: `oasis --project <checkout> doctor
  --environment [--quick|--full]`, the same checks, lines and exit codes; delete the wrapper from `dev/scripts/`.
  The `oasis_check_environment` tool keeps its name and runs it.

Contract change in v0.21.0 (S11): the project wrapper templates are gone. The bundle no longer has (nor installs)
`project-wrappers/`, the scripts a project could copy into its `dev/scripts/` to run a tool without the entry point;
`oasis` is the one door. A project's existing copies keep working while the tool names exist: each still runs
`~/.agents/skills/oasis/tools/<command>` (or the directory in `OASIS_TOOLS_DIR`) for the project two levels above
it, and the bash guard treats them as plain programs, as before. Call `oasis --project <checkout> <command>`
instead (the same tool, its lines and exit codes; a usage line names the entry point instead of the copy), and
delete the copies from `dev/scripts/` when convenient.

Contract change in v0.22.0 (S1-S4): the workspace file is `workspace_version = 3`, one `[series."<x.y>"]` section
per series with every path of that series written in it (`community`, optional `enterprise`, `environment`,
`config`, `env_file`, `compose`, `addons_paths`, `db_service`, `dev_prefix`, `test_prefix`, `logs`, `data_dir`, and
the optional `requirements`, `test_database`, `lint_rcfile`, `series_exceptions`); nothing is derived from where a
file is nor defaulted, and `{series}` is not replaced. The top level keeps only `workspace_version`, `[tooling]` with
only `agent_destructive`, `[development]`, named `[environments]` (only `path`) and the advisory tables. A
`workspace_version` 1 or 2 file stops every command but setup with exit 2: `<file> is workspace_version <v>; oasis
reads only workspace_version 3: run oasis --project <checkout> setup --plan to see its conversion, then setup
--apply.` (`doctor` reports it as `FAIL configuration` with `fix: oasis --project <checkout> setup --plan`; `status
--json` names `setup --plan --json`). No command reads the machine file `~/.config/oasis/config.toml` any more (nor
`--origins` names it) but setup's conversion; setup never writes it. setup writes only version 3, asks every path of
a new section as a question whose id is its key (recommended: `config/<x.y>/odoo.conf`, `config/<x.y>/.env`,
`config/<x.y>/compose.yml`, `logs/<x.y>`, `data/<x.y>`, `venv/<x.y>`, under `.oasis/` in the clone), and the
`--config-dir` option is gone (a usage error), with the v1/v2-only flows it served (adopting a series folder,
adding a section to or filling a version 1 or 2 file). What a project configured before v0.22.0 runs, once, from
any of its checkouts (a clone, not the folder that holds the workspace file; since v0.22.1 setup run in that folder
says so and names the checkouts it finds below it). The commands below can be copied as written once
`/path/to/a/checkout` is replaced; `oasis` is on the PATH through the `~/.local/bin/oasis` link of `./install.sh`
since v0.22.1 (without it, run `~/.agents/skills/oasis/oasis` in its place), and `--project`, the alternative to
`cd`, takes an absolute path only (`oasis --project /absolute/path/to/a/checkout setup --plan`):

- `cd /path/to/a/checkout && oasis setup --plan`, then `oasis setup --apply` in the same checkout: the plan is the
  conversion of the workspace file, shown whole, and `--apply` rewrites that file only (its comments are not kept).
  Nothing on disk moves: the environments, PostgreSQL volumes and compose projects, logs and filestores stay, and
  every path the checkouts use today is written in its section, the machine file's `community` and `enterprise`
  copied into each section that set none, the old `logs` default and the `data_dir` Odoo uses today written out.
  The `python` keys are dropped and listed. Once no old workspace file is left to convert, the machine file can be
  removed (the Gentle Shell guard keeps asking before an agent edits it until then).
- A checkout of a series the file has no section for: after the conversion, `cd /path/to/that/checkout && oasis
  setup --plan` (then `oasis setup --apply`) adds that section. A version 2 checkout that relied on the default
  series sets `odoo_version` in its `oasis-checkout.toml` first (the plan says so).
- Then, in each checkout, `oasis doctor` and `oasis doctor --environment`.

Contract change in v0.22.0 (S5, S6): oasis no longer manages the Python environment. The environment is yours:
create it, sync it and repair it with uv or pip; oasis never creates, syncs or changes it, never chooses its Python
and keeps no locks. Any Python passes `doctor`, `start` and `lint-module` (Odoo checks the Python it runs on).

- Removed commands: `oasis bootstrap` and `oasis audit-dependencies` exit 2 with `ERROR: Unsupported oasis command:
  <name>`, and their policy rows are gone. Instead of `bootstrap --apply`, create or sync the environment yourself
  (for example `uv venv --python <x.y> <environment>` and `uv pip install --python <environment>/bin/python -r
  <community>/requirements.txt`, or `uv pip sync` of locks you keep); instead of `audit-dependencies`, run `oasis
  --project <checkout> doctor --environment`, whose `FAIL missing_dependencies=<n>` lists by name what Odoo's
  `requirements.txt`, the modules' `external_dependencies` and the `runtime.in` and `dev.in` of a `requirements`
  directory need, with an example install command (`PASS dependencies` when nothing is missing).
- setup: `--python` and the answers `python`, `python_ldap`, `requirement:<name>` and `requirements` are refused as
  unknown, and `--answer environment=create` is refused (`setup never creates an environment`). The question
  `environment` takes a path, relative to the workspace or absolute: an existing environment (a `pyvenv.cfg`) or
  where you will create one (the plan says `not created: the environment <dir> (setup never creates one): ...` and
  the first next step names it); `~` and `{series}` are refused. setup writes no `runtime.in`, `dev.in`,
  `overrides.txt`, lock or `lock.sha256` and no `.oasis-created` mark (existing ones are left alone), no
  `requirements` key, and runs no uv. `--plan --json`: `inferred.python` is gone, `inferred.environment.origin`
  is `from --environment`, `from --answer environment`, `from --answers environment`, `answered` or `open` (`existing` or `missing` for an
  existing configuration), `changes` never hold `compile` nor `environment`, and the new kind `convert` is the
  conversion. A script that passed `--answer environment=create --python <x.y>` passes `--environment <path>`.
- doctor: the `code_python` check and its lines are gone, `python` passes any version (`FAIL python=<found>
  expected=<x.y>` is gone; `missing` and `unavailable` now say to create or repair the environment with your own
  tool), and the `*_from` lines no longer show `machine:<file>`. `doctor --environment` no longer stops on another
  Python than the declared one and no longer prints `file:`/`missing_file:` of the requirement files and locks,
  `dependency_locks`, `virtualenv`, `virtualenv_prefix_mismatch`, `uv`, `package_compatibility`,
  `locked_environment` (with `locked_packages`, `missing_package`, `version_mismatch`), `dependency_audit` nor
  their `SKIP` lines; it prints `environment=<dir>|missing|incomplete`, `python_version=<x.y>|unavailable`,
  `dependencies` and, for each missing runtime file (odoo-bin, odoo.conf, compose, env file), `FAIL
  missing_file=<path>`. A script that read those lines reads `environment_failures=<n>` and these.
- `status --json` has no `locks` check (`ready`, `missing` and `checks` never name it), and a missing environment's
  `next` is `doctor`, no longer `bootstrap --apply`.
- [Checking the environment](docs/checking-environment.md#removed-in-v0220) lists every removed line.

Contract change in v0.22.0 (S7): `oasis start --help` (or `-h`) alone prints oasis's usage and help instead of
odoo-bin's (with other options, such as `--version`, they still reach odoo-bin); `restart` without `--dev` keeps the running server's `--dev`
features; setup skips a port that any container docker knows publishes, running or stopped, and asks `db_port`
(`--answer db_port=<port>`) when docker cannot tell (it never starts docker); `doctor` names `recreate-postgres-volume`
only when a running container of the checkout's compose project publishes the port `odoo.conf` connects to. Messages
name the version 3 keys: the Odoo runtime refusal says `Point community under [series."<x.y>"] at an Odoo <x.y>
source`, setup-postgres hides the env file as `series."<x.y>".env_file`, and the help of test-module,
verify-module, update-module, gc and lint-module names the keys of the series section.

Contract change in v0.22.1 (S2): `./install.sh` with its default target (`~/.agents/skills/oasis`) also creates
`~/.local/bin/oasis`, a symbolic link to `~/.agents/skills/oasis/oasis`, so `oasis` runs from the PATH. It creates
the link only where nothing is: a link already pointing there is left with no line; any other file, or a link
elsewhere, is left as it is with `install.sh: warning: <link> exists and is not a link to <entry point>: left as it
is; run <entry point>, or replace it: ln -sfn <entry point> <link>` on stderr. When `~/.local/bin` is not on the
PATH it says so on stderr (`install.sh: warning: <dir> is not on PATH: add it to your shell profile ...`), and a
new link adds the stdout line `linked <link> -> <entry point>` after the installed line. `--target <dir>` (another
target) never touches `~/.local/bin`. `./install.sh --help` has a third line saying so. Nothing else changed: the
skills, docs and wrappers that name `~/.agents/skills/oasis/oasis` keep working.

Fixed in v0.22.1 (S1): a command run in the folder that holds `oasis-workspace.toml`, with no module manifest and no
`oasis-checkout.toml` of its own, no longer advises an `oasis-checkout.toml` there (several series) or reads that
folder as a checkout (one series, when it is not a git top level and a checkout is found below it: a clone that holds
its workspace file, or a folder with no checkout below it, is read as before). It says
`<dir> is the workspace directory of <file>, not a checkout of it: run oasis from a checkout of that workspace (cd
<checkout> first); checkouts found below it: <up to three> [and more].`; `oasis setup` (plan and apply, also for a
version 1 or 2 file) says `...: run setup from a checkout of that workspace: cd <checkout> && oasis setup --plan;
...` ([The checkout's series](docs/workspace-file.md#the-checkouts-series)). Same exit code (2); `doctor` reports
it as its `FAIL configuration` line.

Contract change in v0.23.0: the new command `adopt-database` and the options `start --debug[=<port>]`, `restart
--debug[=<port>]` and `odoo-shell --script <file.py>` are additions, and two messages changed. `odoo-shell`'s usage
line is `Usage: <entry point> <database> [--script <file.py>]` (was `... <database>`), printed (exit 2) before the
Odoo runtime is checked. The refusal of an unknown series key now ends `... lint_rcfile, series_exceptions,
development.`, since a section may hold its own `development` table. `doctor --environment` prints a new `PASS
debugpy=<version>` or `WARN debugpy=missing` line that never counts in `environment_failures`. A project needs no
change; a script that compared the old usage line or key list word for word compares the new one.

## Documentation

| Documentation | Purpose |
| --- | --- |
| [docs/README.md](docs/README.md) | Index of the documentation by reader |
| [Install or update](docs/install.md) | Which install does what: `install.sh` (skills and CLI) and the package (tools, `/oasis`, panel) |
| [Gentle Shell layer](docs/gentle-shell-layer.md) | The agent tools, prompt context and `/oasis` |
| [Agent contract](docs/agent-contract.md) | The policy table: each operation's tier (A, B, C) and why, as JSON for any agent |
| [Bash guard](docs/bash-guard.md) | Which agent bash commands run, wait for the user's confirmation or are blocked; `agent_destructive` |
| [Subagents](docs/subagents.md) | The overlay that gives Gentle Shell subagents the `oasis_*` tools |
| [Setting up a new workspace](docs/new-workspace.md) | From a clone to `doctor` and a database with `oasis setup`; where each value lives, an example tree, the steps by hand |
| [Setting up a checkout with oasis setup](docs/setup.md) | `oasis setup`: the plan, then `--apply` creates only what is missing |
| [New project setup](docs/project-setup.md) | Workspace file and the entry point |
| [Checking the environment](docs/checking-environment.md) | `doctor` and `doctor --environment`: the environment and the dependencies it is missing, by name |
| [Workspace file](docs/workspace-file.md) | One `oasis-workspace.toml` for every checkout |
| [Path-free odoo.conf](docs/path-free-odoo-conf.md) | What oasis passes on the Odoo command line |
| [Checkouts and worktrees](docs/checkouts-and-worktrees.md) | Checkout identity, databases per checkout, `worktree-init` |
| [Servers and ports](docs/servers-and-ports.md) | `start`, `stop`, `status` and ports per checkout; `odoo-shell` and `--script` |
| [Debugging Odoo with an editor](docs/debugging.md) | `start --debug[=port]` runs Odoo under debugpy; attaching from VS Code and Zed |
| [Tests and test databases](docs/testing.md) | `test-module`, `verify-module`, `--only`, `--reuse` |
| [Disposable test databases](docs/disposable-test-databases.md) | Per-run databases and `gc` |
| [Module translations](docs/translations.md) | `export-translations` and `load-translations`: a module's `.pot` and `.po` files and a database |
| [Database trash](docs/trash.md) | `drop-database` moves to the trash; `trash restore`, `gc --trash` |
| [Development database](docs/dev-database.md) | `create-database` with role accounts and demo data; development users per series; `adopt-database` for a database made before oasis |
| [Static inspection](docs/static-inspection.md) | `model-info`, `view-info`, `xmlid-info`, `module-info` |
| [Lint one module](docs/lint-module.md) | `lint-module` with the project's Pylint rcfile |
| [Scaffold a module](docs/scaffold.md) | `scaffold <name> [--path <addons path>]` with Odoo's template |
| [Action menu](docs/action-menu.md) | `oasis menu` and the Gentle Shell panel |
| [Troubleshooting](docs/troubleshooting.md) | Tool-manager shims and known failures |
| [How oasis is built](docs/architecture.md) | Layers, commands by job, shared modules, the policy and the known growth problems |
| [Changelog](CHANGELOG.md) | Releases and contract changes |

## License

Apache-2.0 ([LICENSE](LICENSE)). The recipes link to the official Odoo documentation and cite Odoo source lines; they copy no Odoo text.
