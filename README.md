# oasis — Odoo development toolkit for coding agents

oasis is a set of guarded commands and task recipes for developing Odoo modules: it runs tests, databases and servers
per checkout, and each command uses only its checkout's databases. **It needs no particular tool:** a person runs
`oasis` in a terminal, and any coding agent that can run a command and read files uses the same CLI and skills.

| Part | What it is | Needs |
| --- | --- | --- |
| The `oasis` CLI (`tools/`) | The commands, with the database prefix guards and the policy | A terminal, with git, Python 3 and Docker ([requirements](docs/new-workspace.md)) |
| Six skills (`odoo-<topic>/`) | Instructions and recipes, in Markdown | Any agent that reads them |
| Adapters (`pi/`, `claude/`), optional | A guard that stops the agent from running `odoo-bin`, `psql` or `dropdb` around `oasis`, and asks you before a destructive command; in Gentle Shell also tools and a panel | [Gentle Shell](docs/gentle-shell-layer.md) or [Claude Code](docs/claude-code.md) |

The adapters call the CLI, never the reverse. Without one, everything works except that guard: the database prefix
guards and `--confirm` still hold, but nobody asks you before an agent passes `--confirm` itself
([Guarantee levels](docs/agent-contract.md#guarantee-levels)).

Odoo 19.0, 15.0 and 20.0 are supported; [`tools/odoo_versions.py`](tools/odoo_versions.py) is the one
table of what differs between them for the tools. 20.0 has the CLI and the environment and
module lifecycle skills only: it has no recipes yet, and `recipe_module.py` and `recipe_evals.py` say
`Odoo 20.0 has no recipe yet` (exit 2). The skills are named `odoo-<topic>` and each SKILL.md
is common to every series. The code skills (backend, views and frontend, security, testing) send the agent
to task recipes, such as a new model, a view, an access rule or a tour, written for each series in
`references/<series>/`: on a 15.0 checkout the agent follows the 15.0 recipe, whose example
works as written there. Each recipe links the official Odoo page of its series. The recipes are rendered from one source per recipe in `recipes/`
([format](recipes/README.md)). The environment and module lifecycle skills keep a `references/<series>.md`.

*Odoo Agent Skills & Infrastructure Scripts.* This repository is the source of the reusable global package installed at `~/.agents/skills/oasis`, **not a seventh skill** and not a project staging directory. Contributor rules are in `AGENTS.md` in the source repository (not installed).

## Install or update

One install is enough: `./install.sh`, for the terminal and any agent. The other two are optional adapters, each for its
own harness. If you only use Claude Code, its plugin is enough by itself.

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

# Optional, Gentle Shell package: <tag> is a release from the changelog, for example v0.14.0
gentle-shell install git:github.com/skhol3/oasis@<tag>

# Optional, Claude Code plugin (from v0.35.0): the marketplace oasis pinned at <tag>, then its plugin oasis
claude plugin marketplace add skhol3/oasis#<tag>
claude plugin install oasis@oasis
```

Then reload open sessions (`/reload` in Gentle Shell). To move the package to another release, remove the installed tag
and install the new one ([Install or update](docs/install.md#moving-the-package-to-another-release)).
Releases are listed in the [changelog](CHANGELOG.md).

CI: `.github/workflows/tests.yml` runs `node --test pi/tests/*.test.ts` and `python3 -B -m unittest discover -s tests` on Python 3.12 for every pull request and push to `main`, plus a job for the Go program of `oasis tui` (gofmt, vet and its tests) and a short job that runs the tests of what executes inside Odoo 15 environments (`tools/dev_users_runtime.py`, `tools/dependencies.py`) with Python 3.8 and 3.9, both installed in that job, which fails when one of those tests skips.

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

4. Optional, with the Gentle Shell package: run `/oasis` for the checkout's status and `alt+o` for the action menu; in
   Gentle Shell, `/oasis setup` shows the status and the `oasis setup` plan and installs the subagent
   overlay.

## Features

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

### Terminal interface

`oasis tui` shows every checkout of a project in one screen, with its server, modules and log, and runs the daily
actions. It needs Go when installing; everything else works without it. [Docs →](docs/tui.md)

### Action menu

`oasis menu` in a terminal, or the Gentle Shell panel (`alt+o`), lists the everyday operations
of a checkout and runs them by hand. [Docs →](docs/action-menu.md)

### Environment and workspace file

[`oasis setup`](docs/setup.md) configures a clone; one [`oasis-workspace.toml`](docs/workspace-file.md)
configures every checkout, with one `[series."<x.y>"]` section per series that holds every path of it, its Odoo
source and environment included. The Python environment is yours (create and repair it with uv or pip): `doctor`
and `doctor --environment` check it and list, by name, the dependencies it is missing, never installing them.
[Docs →](docs/checking-environment.md)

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

### Optional adapters

Each brings the guard into one harness; both ask the same core (`oasis guard check`).

- **Gentle Shell** (`pi/`): the guard, agent tools (`oasis_test_module`, `oasis_model_info`, ...) with compact output, the
  `/oasis` command and the `alt+o` panel. [Docs →](docs/gentle-shell-layer.md)
- **Claude Code** (`claude/`): the guard as a PreToolUse hook, the skills and `oasis` in one plugin.
  [Docs →](docs/claude-code.md)

## Contract changes

The [changelog](CHANGELOG.md) lists every change of a command, option, exit code, output, workspace key or name under
its release, and [From an earlier version](docs/install.md#from-an-earlier-version) has what a project set up with an
older release runs once.

## Documentation

[docs/README.md](docs/README.md) lists every page by reader: new user, daily user, agent and skill author, contributor.

## Credits

Built with Gentle Shell (`github.com/Gentleman-Programming/gentle-shell`), which oasis does not need to run.

## License

Apache-2.0 ([LICENSE](LICENSE)). The recipes link to the official Odoo documentation and cite Odoo source lines; they copy no Odoo text.
