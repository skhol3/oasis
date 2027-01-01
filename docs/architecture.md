# How oasis is built

oasis is a deterministic toolkit for a person at a terminal and for any coding agent. It owns the guarded commands, the
skills and the [agent contract](agent-contract.md). The harness that runs an agent (Gentle Shell, Claude Code, Codex)
owns the agent loop: model calls, tool execution, context, permissions, sessions and UI. The Gentle Shell layer (`pi/`)
and the Claude Code plugin (`claude/`) are optional adapters that call the core.

oasis has one door: `oasis <command>`. The skills tell the agent to run it, the Gentle Shell package
(`pi/`: the `oasis_*` tools, `/oasis` and the action panel) runs it, and a person types it. The entry point
checks the command and the project, then runs `tools/<command>`. The bash guard decides in the core
(`oasis guard check`) and acts only in an adapter, which asks it before each agent command: the Gentle Shell layer or the
[Claude Code plugin](claude-code.md). An agent in a harness without an adapter
and a person at a terminal have no guard; for them the database prefix guards hold and each Tier B script refuses to
run without `--confirm <exact name>`: a deliberate step, no guarantee, since an agent can pass it ([Guarantee
levels](agent-contract.md#guarantee-levels)).

The diagram shows the Gentle Shell adapter; the Claude Code one is `hooks/hooks.json`, which runs `claude/hook.py`,
which runs `oasis guard check`. The [Known growth problems](#known-growth-problems) are
follow-ups, not plans.

## Layers and call direction

```text
 person (terminal)        agent (skills odoo-*/SKILL.md)        Gentle Shell package (pi/)
        |                          |                       pi/extensions/oasis.ts
        |                          |                       ├─ oasis_* tools (11; Tier A commands only)
        |                          |                       ├─ /oasis [setup|doctor|create-worktree|menu]
        |                          |                       ├─ panel alt+o: pi/lib/panel.ts, menu.ts,
        |                          |                       │  ui/menu-panel.ts (catalog = `oasis menu --catalog`)
        |                          | agent bash  ────────► └─ guard on tool_call: destructive.ts
        |                          | (in Gentle Shell)           → bash-guard.ts → `oasis guard check`
        |                          |                             (edit/write: policy.generated.ts)
        v                          v                                    |
 ┌──────────────────────────────────────────────────────────────────────▼──────┐
 │ oasis (entry point, Python, the repository's root file)                     │
 │ 1. command in COMMANDS, else exit 2 `Unsupported oasis command`             │
 │ 2. project root: --project, else the git top level of the cwd               │
 │ 3. workspace file required, except setup, policy, status --json and doctor  │
 │    (not doctor --environment); guard reads no project (its --cwd)           │
 │ 4. exec bash tools/<command> with OASIS_PROJECT_ROOT, OASIS_ENTRYPOINT      │
 └──────────────────────────────────────┬──────────────────────────────────────┘
                                        v
 tools/<command>  (28 bash files, found by file name)
   ├─ thin, 3-4 lines: exec python3 -I -B tools/<module>.py      (10 commands)
   └─ bash logic: source common.sh (→ oasis_env.sh, config.py),
      server_args.sh, compact.sh; then Python helpers         (18 commands)
                                        v
 tools/*.py helpers: config.py, runtime_state.py, db_account.py, ... (32 files)
                                        | read
                                        v
 configuration (table below)
                                        | run
                                        v
 runtime: docker compose (the PostgreSQL service; psql runs inside it),
          the project's Python environment (the user's: oasis never creates it), odoo-bin

 off to the side
   install.sh: git archive of HEAD → ~/.agents/skills/oasis, without AGENTS.md, .gitignore,
               install.sh, odd/, tests/, pi/tests; writes .oasis-install.json (version, commit)
   recipes/<skill>/<recipe>.md → tools/render_recipes.py → odoo-*/references/<series>/<recipe>.md
               (rendered files are committed; the suite runs render_recipes.py --check)
```

| File | Where | Read by |
| --- | --- | --- |
| `oasis-workspace.toml` | At or above the checkout (a linked worktree may use its main checkout's) | `config.py`; `pi/lib/project.ts` only finds it |
| `oasis-checkout.toml` | The checkout | `config.py` |
| Project `.env` | the series section's `env_file` | `db_account.py`, docker compose |
| `odoo.conf` | the series section's `config` | `odoo_addons_path.py`, `db_account.py`, Odoo |

`config.py` reads the two TOML files (`workspace_version = 3` only; since v0.37.0 a version 1 or 2 file is refused,
`setup` included) and resolves the paths of the others. It prints shell assignments,
which `common.sh` evaluates; Python tools load it as a module. See [Workspace file](workspace-file.md).

## Commands by job

From `COMMANDS` in the entry point. Every file is under `tools/`.

| Job | Command | Files |
| --- | --- | --- |
| Setup and environment | `setup` | `setup`, `setup.py` |
| | `doctor` | `doctor`, `doctor.py`; `--environment`: `environment_checks.sh`, `dependencies.py` (run by the environment's Python), `db_account.py` |
| | `create-worktree` | `create-worktree`, `worktree_init.py` |
| Database | `start-postgres` | `start-postgres` (`compose up` of the service) |
| | `recreate-postgres-volume` | `recreate-postgres-volume`, `db_account.py` |
| | `create-database` | `create-database`; `--plan`: `database_plan.py`; creation: `dev_users.py`, `dev_users_runtime.py` (inside Odoo's Python) |
| | `drop-database` | `drop-database`, `trash.py` |
| | `adopt-database` | `adopt-database`, `adopt_database.py` (the new name; loads `trash.py`, `gc.py`, `config.py`), `trash.py` (the filestore move) |
| | `copy-database` | `copy-database`, `copy_database.py` (the ownership check and the filestore copy; loads `adopt_database.py`, `trash.py`), `common.sh` (`CREATE DATABASE ... TEMPLATE`) |
| | `list-databases` | `list-databases` (`common.sh` queries) |
| Server | `start` | `start`, `server_args.sh`, `compact.sh`, `runtime_state.py` |
| | `restart` | `restart`, `server_args.sh`, `runtime_state.py`, then `start --detach` |
| | `stop` | `stop`, `runtime_state.py` |
| | `status` | `status`, `runtime_state.py`; `--json`: `status_json.py` |
| | `odoo-shell` | `odoo-shell` (odoo-bin shell) |
| Modules and tests | `install-module` | `install-module`, `odoo_versions.py` |
| | `update-module` | `update-module`, `compact.sh` |
| | `module-state` | `module-state` |
| | `export-translations`, `load-translations` | `export-translations`, `load-translations`, `translations.sh` (the series' form: `odoo_versions.py`) |
| | `test-module` | `test-module`, `test_temp.py`, `compact.sh`, `odoo_versions.py` |
| | `verify-module` | `verify-module`, `test_temp.py`; runs `test-module`, `install-module`, `update-module`, `module-state` |
| | `lint-module` | `lint-module`, `lint_module.py` |
| | `scaffold` | `scaffold` (odoo-bin scaffold), `scaffold.py` (the checks and the manifest version) |
| Inspection (no Odoo started) | `find-module` | `find-module`, `find_module.py` (loads `xml_info.py` for the configuration) |
| | `model-info` | `model-info`, `model_info.py` |
| | `module-info` | `module-info`, `module_info.py` (loads `model_info.py`, `xml_info.py`) |
| | `view-info`, `xmlid-info` | `view-info`, `xmlid-info`, `xml_info.py` |
| Maintenance and interface | `prune-test-databases` | `prune-test-databases`, `gc.py`, `test_temp.py` |
| | `trash` (`trash empty`) | `trash`, `trash.py` |
| | `policy` | `policy`, `policy.py` |
| | `guard` (`guard check`) | `guard`, `guard.py` (the decision and the project facts), `guard_bash.py` (the classifier; loads `policy.py`), `guard_scan.py` (what the guard cannot read with certainty), `config.py` (`agent_destructive`, loaded only for a Tier B line) |
| | `menu` | `menu`, `actions.py` |
| | `tui` | `tui`, which runs `tui/oasis-tui`, built from the Go program of `tui/` |

`recipe_evals.py`, `recipe_module.py` and `render_recipes.py` sit in `tools/` but no command runs them.
They are repository tools for the [release gate](release-gate.md) and the recipes.

## Shared modules

The users are the files that load, import, source or run the module. Comments don't count. Counted with
grep on the v0.21.0 tree, then corrected for the files v0.22.0 removed and added.

| Module | Owns | Users |
| --- | --- | --- |
| `config.py` | The configuration: TOML files, series, checkout identity, git reading, missing-configuration messages | 16: the entry point, `common.sh`, `pi/extensions/oasis.ts` and 13 Python tools |
| `common.sh` | The shell runtime: config assignments, runtime checks, database name guards, psql in the service, disposable databases, `confirm_command` | 24: 22 command scripts, `environment_checks.sh`, `test_temp.py` |
| `runtime_state.py` | Server records, port probes, run locks, the compose lock, the menu's last action | 10: `common.sh`, `start`, `restart`, `stop`, `actions.py`, `doctor.py`, `gc.py`, `status_json.py`, `test_temp.py`, `pi/extensions/oasis.ts` |
| `odoo_addons_path.py` | The Odoo command-line options (`-c`, `--addons-path`, `--data-dir`) and odoo.conf reading | 6: `common.sh`, `server_args.sh`, `actions.py`, `dev_users.py`, `doctor.py`, `setup.py` |
| `db_account.py` | The database account in `.env` and odoo.conf, the probe, the compose project | 6: `common.sh`, `environment_checks.sh`, `recreate-postgres-volume`, `dev_users.py`, `doctor.py`, `setup.py` |
| `trash.py` | Moving databases and filestores to the trash and back (and an adopted database's filestore) | 7: `drop-database`, `adopt-database`, `adopt_database.py`, `copy-database`, `trash`, `common.sh`, `status_json.py` |
| `test_temp.py` | Disposable test databases and their cleanup | 4: `test-module`, `verify-module`, `gc.py`, `trash.py` |
| `odoo_versions.py` | What each Odoo series supports (options, Python, capabilities) | 8 direct: `config.py`, `install-module`, `test-module`, `server_args.sh`, `translations.sh`, `environment_checks.sh`, `recipe_evals.py`, `render_recipes.py` (the rest through `config.versions()`) |
| `siblings.py` | Loading a helper next to it by path (for `python3 -I`) | 14 Python tools (`find_module.py`) |
| `server_args.sh` | Server arguments, ports, the databases a server may open | 2: `start`, `restart` |
| `compact.sh` | Run log directories and `server.log` (through `log_dirs.py`) | 5: `start`, `test-module`, `update-module`, `verify-module`, `test_temp.py` |
| `oasis_env.sh` | `OASIS_*` variables, `usage_name`, `program_name` | 14: `common.sh` and 13 command scripts (every bash tool through `common.sh`; `start` sources it first for its `--help`) |
| `environment_checks.sh` | The `doctor --environment` checks | 1: `doctor.py` |

## Core and adapter

The core (`oasis` and `tools/`) names no harness: its comments, help and messages say "a harness", "an adapter" or
"the panel", and `tests/test_bundle.py` fails when they name the Gentle Shell layer, its sources or its tools. A rule
an adapter needs lives in the core: the adapter runs the command (`oasis_find_module` runs `oasis find-module`, the
tools and the panel relay the compact report of `tools/test_summary.py`), or keeps a mirror its own tests pin to the
core's answer (`pi/lib/modules.ts`, which no adapter code calls, against `oasis find-module` in
`pi/tests/modules.test.ts`). Core tests read the adapter's TypeScript only to check the generated policy module
(`tests/test_policy.py`) and that the recipe route of `pi/lib/project.ts` resolves in the installed layout
(`tests/test_install_layout.py`); `tests/test_pi_layer.py` is the adapter's test wrapper (it runs `node --test pi/tests`), and
the bundle-wide name checks (`tests/test_bundle.py`, `tests/test_oasis_names.py`) read `pi/` as text like every other
shipped file.

## Policy: one table, three enforcers

| Piece | Role |
| --- | --- |
| `tools/policy.py` | `OPERATIONS`: each operation, its tier (a classification an adapter applies: A allow, B ask, C deny) and why; `CONFIRM`: what `--confirm` takes |
| `oasis policy --json` | The table for any agent or harness ([Agent contract](agent-contract.md)) |
| `oasis guard check` | The guard's decision on one shell command, from the table and the project facts (`tools/guard.py`, `tools/guard_bash.py`, v0.34.0); `tests/test_guard_cases.py` writes its decisions case by case, grouped by rule |
| `pi/lib/policy.generated.ts` | Generated by `python3 -B tools/policy.py --typescript`; `tests/test_policy.py` fails when it drifts, when a `COMMANDS` entry has no row, and when the tables in [agent-contract.md](agent-contract.md) and [bash-guard.md](bash-guard.md) differ |

Who enforces it:

1. **The guard (an adapter, level 2).** Both adapters apply the decision of `oasis guard check`; Claude Code's is
   described in [Claude Code plugin](claude-code.md). In Gentle Shell, `pi/extensions/oasis.ts` routes every `tool_call` to
   `destructive.ts` (`toolCallRouter`). For a shell command `bash-guard.ts` runs `oasis guard check` (since v0.34.0:
   the core finds the programs and oasis commands in command position and maps each one to its row) and the gate
   applies its decision; a core that cannot answer blocks the command. Tier C is
   blocked (`odoo-bin`, `dropdb` and `psql` only in Odoo projects). Tier B, with or without its `--confirm`, and
   an edit of a setting file, opens a dialog: the user types the database name (`drop-database`) or `yes` within 2
   minutes.
   `[tooling].agent_destructive` = `deny` or `allow` replaces the dialog, but `allow` never covers a
   setting file. Details: [Bash guard](bash-guard.md).
2. **The scripts (every caller of `oasis`, level 1).** The database commands take only their checkout's prefixed
   names (`common.sh` `require_managed_database_name`; `adopt-database` renames one from outside into them). A Tier B script refuses without `--confirm <exact name>`, changes
   nothing and prints the exact command to run. `common.sh` `confirm_command` builds that line. The
   check is in `drop-database`, `adopt-database`, `copy-database`, `recreate-postgres-volume`,
   `stop` (`--postgres`, v0.25.0; `common.sh` `confirmed_compose_project` reads the compose project for both),
   `trash` (`empty --confirm`) and `worktree_init.py`. `create-database` (Tier A) takes it optionally and
   checks it when given; `dev_users.py` requires it for direct calls. It marks a
   deliberate step; it does not tell who passed it.
3. **The menu.** `tools/actions.py` asks the person to type the name or `yes` and then adds `--confirm`.
   `menu` is Tier C: agents run the commands it lists ([Action menu](action-menu.md)).

## How to add a command

Every surface names the command it runs ([Names](agent-contract.md#names)): `oasis <name>`, `/oasis <name>`, the tool
`oasis_<name with _>` and a menu label ending in `(<name>)`.

On the current tree, one new command touches these places.

The suite fails until you change these 7:

- [ ] `tools/<command>`: a bash file. Add `tools/<module>.py` when the logic is Python.
- [ ] `COMMANDS` in `oasis`. Also `UNCONFIGURED_COMMANDS` when it runs without a workspace file.
- [ ] `PUBLIC` in `tests/test_global_cli.py`.
- [ ] A row in `OPERATIONS` in `tools/policy.py`. A Tier B row also needs a `CONFIRM` entry and the
      refusal in the script.
- [ ] `pi/lib/policy.generated.ts`: `python3 -B tools/policy.py --typescript`.
- [ ] The table in `docs/agent-contract.md`: `--markdown`.
- [ ] The table in `docs/bash-guard.md`: `--guard`.

By convention, 4 more:

- [ ] `tests/test_<command>.py`, with synthetic fixtures.
- [ ] A docs page and its row in [docs/README.md](README.md).
- [ ] The README.
- [ ] `CHANGELOG.md`.

Only when the command is in the menu or is an agent tool, up to 6 more:

- [ ] A menu action in `tools/actions.py`.
- [ ] An agent tool: `registerTool` in `pi/extensions/oasis.ts` (and an argument builder in
      `pi/lib/tools.ts`).
- [ ] The tool name in `OASIS_TOOLS` in `pi/lib/activation.ts`.
- [ ] The tool name in both lists of `pi/agent-overlays/oasis.json`.
- [ ] The tool name in `tests/test_pi_layer.py`.
- [ ] A special case in `tools/guard_bash.py`, when a Tier B helper can be run by its own file name (like
      `worktree_init.py`).

## Known growth problems

Follow-ups, one line each:

- **Loop:** `oasis menu` → `tools/actions.py` runs `oasis --project <root> <command>` again (`actions.py:403`, `:639`, `:658`).
- **Loop:** `common.sh` `list_checkout_databases` imports `trash.py` → `test_temp.py`, which runs `bash common.sh <function>` (`common.sh:356-377`, `test_temp.py:45-57`).
- **Round trip, not a cycle:** `doctor.py` → `environment_checks.sh` → `common.sh` → `config.py` again (`doctor.py:537`).
- **Tools call tools past the entry point:** `verify-module:137-156` → 4 tools, `restart:144` → `start`, `database_plan.py:227` → `create-database` (v0.22.0 removed `bootstrap` → `tools/doctor` and `environment_checks.sh` → `audit-dependencies`).
- **Side doors:** `pi/extensions/oasis.ts` runs `tools/config.py` and `tools/runtime_state.py` directly (`CONFIG_PY`, `RUNTIME_STATE_PY`) for the status, the test summary, `agent_destructive` and the panel.
- **Too many jobs:** `tools/setup.py` (about 2200 lines), `tools/runtime_state.py` (1123), `tools/config.py` (1125), `tools/guard_bash.py` (1214), `pi/lib/menu.ts` (838), `tools/actions.py` (705), `pi/extensions/oasis.ts` (664), `tools/doctor.py` (about 600), `tools/common.sh` (520).
- **No rule for shell or Python:** 18 commands keep their logic in bash and 10 in Python. Some rules exist in both, like the database name guards in `common.sh` and their copy in `dev_users.py:135`.
- **Three ways to load a helper:** `siblings.load` (13 tools), plain `import config` under `python3 -B` (`gc.py`, `trash.py`, `test_temp.py`, `dev_users.py`) and `sys.path.insert` under `-I` (`status_json.py:32`, `database_plan.py:39`, `common.sh:365`). `siblings.py:3-5` says a tool never imports a helper.
- **`-I` or `-B` without a rule:** most helpers run as `python3 -I -B`, but `config.py` (`common.sh:12`), `trash.py`, `gc.py`, `test_temp.py` and `dev_users.py` run as `python3 -B`.
- **`oasis_*` tools written by hand:** 11 names in `pi/extensions/oasis.ts`, `pi/lib/activation.ts`, `pi/agent-overlays/oasis.json` (twice) and `tests/test_pi_layer.py`. None comes from `COMMANDS` or the policy table.
- **Command list copied:** `COMMANDS` in `oasis` and `PUBLIC` in `tests/test_global_cli.py`.
- **Usage lines (fixed in v0.26.0):** every usage line is `Usage: <usage_name()> <command> …`: the entry point that ran the tool (`usage_name()`, `tools/oasis_env.sh:13` and `tools/config.py`), then the command as the user types it (`environment_checks.sh` names `doctor --environment`). Before v0.26.0, `verify-module`, `drop-database`, `stop` and 7 more bash tools left the command out, and `install-module`, `create-database` and the Python tools printed the bare command name without the entry point. `tests/test_cli_usage.py` checks every command.
