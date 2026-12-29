# oasis — Odoo development toolkit for coding agents

oasis is a deterministic Odoo development toolkit for coding agents and the terminal, not a harness: a harness is
the agent loop (model calls, tool execution, context, permissions, sessions, UI), such as Pi with Gentle Shell,
Claude Code or Codex. oasis gives an agent in any of them the guarded `oasis` CLI, six agent skills and an
[agent contract](docs/agent-contract.md); the Gentle Shell layer (`pi/`) is an adapter of oasis into one harness
that wraps the CLI with compact, token-saving output. It runs tests, databases and servers per checkout behind database prefix guards that hold for an
agent that runs `oasis`; only an oasis adapter (the Gentle Shell layer, or the [Claude Code plugin](docs/claude-code.md))
also stops an agent from running `odoo-bin`, `psql` or `dropdb` around them ([Guarantee levels](docs/agent-contract.md#guarantee-levels)).

Odoo 19.0, 15.0 and 20.0 are supported; [`tools/odoo_versions.py`](tools/odoo_versions.py) is the one
table of what differs between them for the tools. 20.0 has the CLI and the environment and
module lifecycle skills only: it has no recipes yet, and `recipe_module.py` and `recipe_evals.py` say
`Odoo 20.0 has no recipe yet` (exit 2). The skills are named `odoo-<topic>` and each SKILL.md
is common to every series. The code skills (backend, views and frontend, security, testing) send the agent
to task recipes, such as a new model, a view, an access rule or a tour, written for each series in
`references/<series>/`: on a 15.0 checkout the agent follows the 15.0 recipe, whose example
works as written there. Each recipe ends with what changed from the previous series and links the official
Odoo page of its series. The recipes are rendered from one source per recipe in `recipes/`
([format](recipes/README.md)). The environment and module lifecycle skills keep a `references/<series>.md`.

*Odoo Agent Skills & Infrastructure Scripts.* This repository is the source of the reusable global package installed at `~/.agents/skills/oasis`, **not a seventh skill** and not a project staging directory. Contributor rules are in `AGENTS.md` in the source repository (not installed).

Built with Gentle Shell (`github.com/Gentleman-Programming/gentle-shell`).

## Install or update

Three installs, each with its own job. Install `install.sh` and the one of your harness; with Claude Code alone, the
plugin is enough.

| Install | What you get | Where it works |
| --- | --- | --- |
| `./install.sh` from this repository | The six `odoo-<topic>` skills and the `oasis` CLI in `~/.agents/skills/oasis` | Any agent (Codex, Gentle Shell; Claude Code with `--claude`) and the terminal, at [level 1](docs/agent-contract.md#guarantee-levels) |
| The package from a release tag | The `oasis_*` agent tools, `/oasis`, the `alt+o` panel and the bash guard (the oasis adapter, level 2) | Gentle Shell |
| The plugin from a release tag | The six skills (`oasis:odoo-<topic>`), the oasis guard, a PreToolUse hook (the oasis adapter, level 2), and `oasis` on the PATH of Claude Code's Bash tool (from v0.36.0) | Claude Code |

The package does not bring the skills; `install.sh` does not add the tools, `/oasis` or the panel
to Gentle Shell. For Claude Code the plugin is the recommended way: use it or `./install.sh --claude` (skill copies
in `~/.claude/skills`, no guard), not both, or Claude Code lists each skill twice. The plugin runs its own copy of
`oasis` in Claude Code, so `./install.sh` (without `--claude`) is still needed only for the terminal, Gentle Shell
and the other agents ([Claude Code plugin](docs/claude-code.md#the-oasis-command)).

```bash
# Skills and CLI: from this repository, after the test suite passes
python3 -B -m unittest discover -s tests
./install.sh    # also links ~/.local/bin/oasis, so `oasis` is on the PATH

# Gentle Shell package: <tag> is a release from the changelog, for example v0.14.0
gentle-shell install git:github.com/skhol3/oasis@<tag>

# Claude Code plugin (from v0.35.0): the marketplace oasis pinned at <tag>, then its plugin oasis
claude plugin marketplace add skhol3/oasis#<tag>
claude plugin install oasis@oasis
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
   file, the compose file, logs, data), each with a recommended answer that it takes without a terminal
   (only the Odoo sources stay open until answered; `--answer <id>=<value>` changes any), keeps what
   exists and creates the rest: the workspace file (`workspace_version = 3`), a path-free `odoo.conf`, a
   PostgreSQL compose file and the env file with the database account. The Python environment is yours: setup only asks its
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
   ([The database account](docs/setup.md#the-database-account)). `start-postgres` starts the
   service the way every database command does and names no environment file, so an agent harness
   that refuses commands naming one runs it too:

   ```bash
   oasis start-postgres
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
operation, its tier and why; docs, skills and the bash guard follow it. A tier is a classification an adapter applies
(A: the agent runs it; B: a person confirms it first; C: only a person does it): the CLI's `--confirm` marks a
deliberate step and is no guarantee, an adapter's guard (Gentle Shell's, or the Claude Code plugin's) is what asks a person, with
`[tooling].agent_destructive` (`ask`, `deny`, `allow`) as its one switch, and in a harness without an adapter, or a
mode that skips permission prompts, an agent that passes `--confirm` runs a Tier B command. [Docs →](docs/agent-contract.md)

The Tier B commands that take `--confirm <exact name>` are the ones in `CONFIRM` of `tools/policy.py`:
`drop-database` (the database name), `trash empty` (the project root), `create-worktree` (the worktree path),
`recreate-postgres-volume` and `stop --postgres` (the compose project), `adopt-database` (the old database name)
and `copy-database` (the target database name); without it they exit 2, change nothing and name the exact command
(`trash empty` without `--confirm` only lists the expired entries). The Gentle Shell guard asks before every Tier B
command, with or without its `--confirm`. `create-database` is Tier A: an agent creates a database of
its checkout's namespace by itself, and `--confirm <database>` is optional (when given, it must name the database).
`recreate-postgres-volume --confirm <compose project>` runs
`docker compose -p <compose project> down -v` (the project's containers and networks, every named volume of its compose file and every anonymous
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
`data_dir`, `environment`, `community`, `enterprise`). Without a terminal the paths and the environment take
their recommended answers, and any other unanswered question (the Odoo sources) is listed in the plan
and `--apply` refuses, naming its flag. `create-database --plan --json` asks only the name and the kind (and the
module when the checkout has several) and applies the recommended answers of the rest.
`oasis status --json` says what is ready, what is missing and the next oasis command to run
(`start-postgres` for a stopped database service). A new workspace gets the `[development]` table
`create-database` needs (the question `development`, recommended `add`: `administrator_login =
'admin'`, its password generated), so no step edits the workspace file by hand.
[Docs →](docs/setup.md#questions-and-answers)

### Checkouts and worktrees

The main checkout and every linked worktree get their own database namespace, server, port and
logs; `create-worktree` prepares a new worktree. [Docs →](docs/checkouts-and-worktrees.md)

### Tests and databases

Disposable test databases dropped after each run, a reusable destination when you want one,
`--only` and `--reuse` while fixing a test, `prune-test-databases` for what interrupted runs leave, and
[development databases with role accounts](docs/dev-database.md). [Docs →](docs/testing.md)

- Development users per series: a `[series."<x.y>".development]` table replaces `[development]` whole for
  that series in `create-database`. [Docs →](docs/dev-database.md#development-users-per-series)
- `adopt-database <old> [<new name or suffix>] [--terminate] --confirm <old>` (Tier B) renames a database
  made before oasis, with its filestore, into this checkout's namespace; without `--confirm` it prints the plan.
  [Docs →](docs/dev-database.md#adopting-a-database-made-before-oasis)
- `scaffold <name> [--path <addons path>]` creates a module with Odoo's own `odoo-bin scaffold` template
  in an addons path of the checkout and sets its version to `<series>.1.0.0`. [Docs →](docs/scaffold.md)

### Servers, debugging and the Odoo shell

One Odoo server per checkout with its own ports (`start`, `restart`, `stop`, `status`).
[Docs →](docs/servers-and-ports.md)

- `start --debug[=<port>]` runs Odoo under debugpy on `127.0.0.1` (5678 by default), waiting for VS Code
  or Zed to attach; `restart` keeps it. debugpy is yours to install; `doctor --environment` says whether it is there.
  [Docs →](docs/debugging.md)
- `odoo-shell <database> --script <file.py>` runs a file in Odoo's shell and exits with its result;
  nothing is committed unless it calls `env.cr.commit()`. [Docs →](docs/servers-and-ports.md#the-odoo-shell)

### Static inspection

`find-module` finds a module by words of its name, `model-info`, `view-info`, `xmlid-info` and `module-info`
map models, views, XML ids and modules from source, and `lint-module` runs Pylint, all without starting Odoo.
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

## Contract changes

The [changelog](CHANGELOG.md) has each change in full, and
[From an earlier version](docs/install.md#from-an-earlier-version) has what a project from an earlier version runs.

| Version | What changed |
| --- | --- |
| v0.37.0 | oasis reads only `workspace_version = 3`: every command, `setup` included, refuses a version 1 or 2 file (exit 2, nothing changed) with `<file> is workspace_version <v>; oasis reads only workspace_version 3: convert the file by running oasis setup of oasis v0.36.0.`, and no command reads the machine file `~/.config/oasis/config.toml`. `doctor` names that conversion as its fix and the `next` of `status --json` is `doctor`. A project with such a file installs v0.36.0, runs its `oasis setup --apply` in a checkout, then installs this version again ([From an earlier version](docs/install.md#from-an-earlier-version)). |
| v0.36.0 | `oasis guard check` refuses what it cannot read with certainty (`deny`, `note` null, a reason that says how to rewrite the line), in every session: a command word with an expansion (`$CMD -l`, `"$PYTHON" -m unittest`, `p?ql`, `{psql,-l}`, `$(echo psql)`, `$S/$T`, `eval "$GO"`), unless an assignment earlier on the same line tells it (`O=/x/oasis; $O status` is judged as `/x/oasis status`, also in a later subshell, loop or function body, a value with blanks split as bash does; when the assignment may not have run, with and without the value, the stricter decision; never an array, and within documented bounds) or its literal last part after an expansion names the program (`$S/skills/oasis/oasis drop-database x` asks, `$P/bin/psql` is `psql`, `$X/tools/drop-database` is oasis's tool; `$HOME` and `~` are the home); and, when the line names a denied program, `oasis`, one of its tool scripts or a setting file, a shell or `source` that reads commands the text does not show (`echo 'psql -l' \| sh`, `bash <(...)`, `bash <<<`) or a construct the reader does not read (an unterminated quote, a backslash inside backquotes, `case` inside `$(...)`). The reader now reads `\"` in double quotes, `$'...'` and `$"..."`, a quoted `)` inside `$(...)`, a backslash-newline and `a[1 2]=x` as bash does, so `echo "\"; psql -l; echo \""` runs and `psql\<newline> -l` is `psql -l`. A write to a target held in a variable on a line that names a setting file asks (`f=.../oasis-workspace.toml; echo y >> "$f"`). Name the program literally to keep a line that ran before. `oasis --project <relative path>` stays refused (exit 2); when the path is an existing directory a second line, `fix: oasis --project <absolute path> <command> ...`, follows. The Claude Code plugin puts `oasis` on the PATH of Claude Code's Bash tool (`bin/oasis`); `./install.sh` is still needed for the terminal, Gentle Shell and other agents, and its `~/.local/bin/oasis` comes first when both exist. claude.ai and Cowork do not install a plugin with a `bin/` directory. |
| v0.35.0 | `oasis guard check` judges `odoo-bin`, `psql`, `dropdb` and the other denied programs in the directory they run in: from a session outside an Odoo project, a literal `cd`, `pushd`, `env -C` or `sudo -D` into one denies them, and so does a directory the command does not reveal (`cd "$DIR"`, `eval`, `source`); `psql -l` with no directory change still runs there, and from the first function definition on a line (`f() { ...; }`, `function f if ...; fi`) on, a denied program counts as in a directory the command does not reveal. In every session an assignment before a program no longer hides it (`x=$(date) psql -l`, `a+=x psql -l`). The repository is a Claude Code plugin marketplace (`oasis`) with the plugin `oasis` (new, nothing changes for an existing install): the six skills and a PreToolUse hook that applies `oasis guard check` to Claude Code's Bash and file-edit calls; `claude plugin marketplace add skhol3/oasis#<tag>` and `claude plugin install oasis@oasis` install it, `claude plugin disable oasis@oasis` turns it off. `./install.sh --claude` is unchanged; use it or the plugin, not both (each skill would be listed twice). |
| v0.34.0 | `test-module --compact` and `update-module --compact` no longer end the `result:` line with a space. `install.sh --target <dir>` keeps its staging and backups in `.oasis-state` beside the target's skills directory instead of `~/.local/state/oasis`. |
| v0.33.0 | The six `odoo-*` skills install beside the bundle, as `~/.agents/skills/odoo-*`, instead of inside `~/.agents/skills/oasis`, which keeps the entry point, `tools/` and `docs/`, so wrappers calling `~/.agents/skills/oasis/oasis` keep working. Run `./install.sh` again: it moves the old nested skills to the backups. `./install.sh --claude` also copies the skills to `~/.claude/skills`. `test-module --compact` and `update-module --compact` end with the report the Gentle Shell tools showed (`result:`, `stats:`, `problems:`, `warnings:`, `log:`, `skipped:`, the no-tests note, `logs:`), and take `--max-failures <n>` and `--trace-lines <n>`; the earlier lines keep their text and place, so a reader that assumed nothing follows `stderr_log=` stops at the first `result: ` or `problems: ` line. Help texts that named the Gentle Shell layer name an adapter instead (`menu`, `find-module`, `test-module`, `update-module`). `oasis worktree-init` and `/oasis worktree` are gone (exit 2 like any unknown command): run `create-worktree`. Every `--confirm` line says `--confirm repeats what the operation changes`. |
| v0.32.0 | `worktree-init` is renamed `create-worktree` (`oasis create-worktree`, `/oasis create-worktree`, the menu's *Create a linked worktree (create-worktree)*). For this version `oasis worktree-init` and `/oasis worktree` still work, with the same behaviour and exit codes, and `oasis worktree-init --help` says it is the old name; the next version removes them: change scripts and wrappers that call `worktree-init` to `create-worktree`. The menu's *Check the environment* entry runs `doctor --environment` (it ran `doctor`). Output: `oasis help` prints `oasis --help`; `status`, `drop-database`, `list-databases` and `module-state` answer `--help`, and `status` refuses any argument but `--json`; plain `status` ends with `next: <command>` (`next: none` when everything is ready); every `--confirm` refusal and help adds a line saying what `--confirm` repeats. |
| v0.30.0 | `test-module --compact` prints `failed=0` after `tests=<n>` when the log has Odoo's summary and no test failed (`failed=` was printed only on a failure); `failed_tests=` still follows only when tests failed, and a run that stopped before any test still has no `failed=` line. Output change only: names, options and exit codes are unchanged. |
| v0.26.0 | Every usage line reads `Usage: <entry point> <command> ...` (nineteen commands left out the command or the entry point), and `test-module --compact` adds `failed=<n> failed_tests=<Class.method>...` before `skipped=` when tests failed. Names, options and exit codes are unchanged. |
| v0.25.0 | `gc --trash` and `gc --apply --trash` are gone, with no alias (exit 2, like any unknown option): `trash empty [--older-than <days>] [--confirm <project root>]` replaces them, and `gc` handles only disposable test databases. Four names changed with no alias (the old ones exit 2 like any unknown command or option): `module-status` is `module-state`, `setup-postgres` is `start-postgres`, `gc` is `prune-test-databases` and `stop --database` is `stop --postgres`. `stop --postgres` runs only with `--confirm <compose project>` (the top-level `name:` of the compose file, as `recreate-postgres-volume` takes it): a script that ran `oasis stop --postgres` runs `oasis stop --postgres --confirm <compose project>`. The policy rows `create a branch` and `type a password` are gone (nothing enforced them). The Gentle Shell tools `oasis_module_status` and `oasis_check_environment` are `oasis_module_state` and `oasis_doctor_environment`, with no alias (`/oasis setup` updates the subagent overlay). Without a terminal `oasis setup` takes the recommended answer of the paths and the environment (`config`, `env_file`, `compose`, `addons_paths`, `logs`, `data_dir`, `environment`), so only the Odoo sources stay open. `create-database` is Tier A (it was Tier B since v0.20.0): `--confirm <database>` is optional, and its plan applies the recommended module, demo data, language and country, leaving the name and the kind open. |
| v0.23.0 | `odoo-shell`'s usage line names `[--script <file.py>]`, the refusal of an unknown series key ends with `development`, and `doctor --environment` has an optional `debugpy` line. |
| v0.22.1 | `./install.sh` links `~/.local/bin/oasis` to the entry point, and a command run in the folder that holds `oasis-workspace.toml` says it is the workspace directory and names the checkouts below it. |
| v0.22.0 | The workspace file is `workspace_version = 3` (setup converts 1 and 2), oasis no longer manages the Python environment (`bootstrap`, `audit-dependencies` and `code_python` are gone), and `start --help`, `restart`, setup's ports and the messages naming the series keys changed. |
| v0.21.0 | The transition from earlier versions is gone: `.odoo19-agent.toml` and `oasis migrate`, the deprecated aliases (`start-database`, `recreate-database-volume`, `check-environment`) and the project wrapper templates (`project-wrappers/`). |
| v0.20.0 | `create-database` (was `init-dev-database`) is the one command that creates a database, `start-database` and `recreate-database-volume` became `setup-postgres` and `recreate-postgres-volume`, `bootstrap --apply`'s exit code reports its own work, and setup no longer chooses the environment without a terminal. |
| v0.19.0 | The 0.18.0 files `references/<recipe>.md` of the code skills moved to `references/<series>/<recipe>.md`. |
| v0.17.0 | The `odoo19` name is gone, with no transition ([below](#the-odoo19-name)). |
| v0.16.0 | The Gentle Shell guard takes its tiers from the policy table, Tier B commands need `--confirm` in the CLI, and `check-environment` became `doctor --environment`. |
| v0.12.0 | The legacy per-checkout profile `.odoo19-agent.toml` is no longer read. |

### The odoo19 name

v0.17.0 removed the `odoo19` name with no transition: the `odoo19` entry point, the install directory
`~/.agents/skills/odoo19`, the `odoo19-*` skills, the `odoo19_*` Gentle Shell tools, `/odoo19`, the `ODOO19_*`
variables (`ODOO19_PROJECT_ROOT`, `ODOO19_ENTRYPOINT`, `ODOO19_TOOLS_DIR`, `ODOO19_COMPOSE_LOCK_TIMEOUT`; only the
`OASIS_*` ones are read) and the default log directory `dev/logs/odoo19/` (runs left there are not read). Run
`~/.agents/skills/oasis/oasis`, `/oasis` and the `oasis_*` tools. A project whose wrappers in `dev/scripts/` call
`~/.agents/skills/odoo19/tools` replaces `.agents/skills/odoo19/` with `.agents/skills/oasis/` in each wrapper, or
calls `oasis --project <checkout> <command>` instead. An overlay or allowlist that names an `odoo19_*` tool needs
the `oasis_*` name; `/oasis setup` updates an outdated overlay.

## Documentation

| Documentation | Purpose |
| --- | --- |
| [docs/README.md](docs/README.md) | Index of the documentation by reader |
| [Install or update](docs/install.md) | Which install does what: `install.sh` (skills and CLI) and the package (tools, `/oasis`, panel) |
| [Gentle Shell layer](docs/gentle-shell-layer.md) | The agent tools, prompt context and `/oasis` |
| [Agent contract](docs/agent-contract.md) | The policy table: each operation's tier (A, B, C) and why, as JSON for any agent |
| [Claude Code plugin](docs/claude-code.md) | The Claude Code adapter: install, update and turn off the plugin; what its guard denies, asks and leaves to Claude Code |
| [Bash guard](docs/bash-guard.md) | Which agent bash commands run, wait for the user's confirmation or are blocked; `agent_destructive` |
| [Subagents](docs/subagents.md) | The overlay that gives Gentle Shell subagents the `oasis_*` tools |
| [Setting up a new workspace](docs/new-workspace.md) | From a clone to `doctor` and a database with `oasis setup`; where each value lives, an example tree, the steps by hand |
| [Setting up a checkout with oasis setup](docs/setup.md) | `oasis setup`: the plan, then `--apply` creates only what is missing |
| [New project setup](docs/project-setup.md) | Workspace file and the entry point |
| [Checking the environment](docs/checking-environment.md) | `doctor` and `doctor --environment`: the environment and the dependencies it is missing, by name |
| [Workspace file](docs/workspace-file.md) | One `oasis-workspace.toml` for every checkout |
| [Path-free odoo.conf](docs/path-free-odoo-conf.md) | What oasis passes on the Odoo command line |
| [Checkouts and worktrees](docs/checkouts-and-worktrees.md) | Checkout identity, databases per checkout, `create-worktree` |
| [Servers and ports](docs/servers-and-ports.md) | `start`, `stop`, `status` and ports per checkout; `odoo-shell` and `--script` |
| [Debugging Odoo with an editor](docs/debugging.md) | `start --debug[=port]` runs Odoo under debugpy; attaching from VS Code and Zed |
| [Tests and test databases](docs/testing.md) | `test-module`, `verify-module`, `--only`, `--reuse` |
| [Disposable test databases](docs/disposable-test-databases.md) | Per-run databases and `prune-test-databases` |
| [Module translations](docs/translations.md) | `export-translations` and `load-translations`: a module's `.pot` and `.po` files and a database |
| [Database trash](docs/trash.md) | `drop-database` moves to the trash; `trash restore`, `trash empty` |
| [Development database](docs/dev-database.md) | `create-database` with role accounts and demo data; development users per series; `adopt-database` for a database made before oasis |
| [Static inspection](docs/static-inspection.md) | `find-module`, `model-info`, `view-info`, `xmlid-info`, `module-info` |
| [Lint one module](docs/lint-module.md) | `lint-module` with the project's Pylint rcfile |
| [Scaffold a module](docs/scaffold.md) | `scaffold <name> [--path <addons path>]` with Odoo's template |
| [Action menu](docs/action-menu.md) | `oasis menu` and the Gentle Shell panel |
| [Troubleshooting](docs/troubleshooting.md) | Tool-manager shims and known failures |
| [How oasis is built](docs/architecture.md) | Layers, commands by job, shared modules, the policy and the known growth problems |
| [Changelog](CHANGELOG.md) | Releases and contract changes |

## License

Apache-2.0 ([LICENSE](LICENSE)). The recipes link to the official Odoo documentation and cite Odoo source lines; they copy no Odoo text.
