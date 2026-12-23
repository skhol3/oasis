# Gentle Shell layer

A thin Pi package (`package.json`, `pi/`) layered over Gentle Shell: an adapter of the oasis toolkit into one harness (Pi with Gentle Shell runs the agent loop; oasis supplies the guarded commands, skills and agent contract). It changes nothing in Gentle Shell or Pi; its goal is fewer tokens in Odoo work by wrapping the guarded `oasis` core with compact output.

## Installing the package

Install it from a release tag (`<tag>`, for example `v0.14.0`; see the [changelog](../CHANGELOG.md)), so the sessions load a fixed copy that work in a local checkout cannot change, then `/reload` open sessions:

```bash
gentle-shell install git:github.com/skhol3/oasis@<tag>
```

To move to another release, remove the installed entry and install the new tag (`gentle-shell list` shows the installed entry), then `/reload` open sessions:

```bash
gentle-shell remove git:github.com/skhol3/oasis@<installed tag>
gentle-shell install git:github.com/skhol3/oasis@<new tag>
```

Installing a local checkout (`gentle-shell install /absolute/path/to/oasis`) loads whatever that directory holds, including a branch under development; use it only to try changes.

## What the layer adds

The package does not bring the skills: they come from `./install.sh` into `~/.agents/skills`, which Gentle Shell already scans (see [Install or update](install.md)). The layer adds:

- [Test runs](#test-runs): `oasis_test_module`, `oasis_test_summary`, `oasis_module_state`,
  `oasis_doctor_environment` and `oasis_lint_module`.
- [Module updates](#module-updates): `oasis_update_module`.
- [Translations export](#translations-export): `oasis_export_translations`.
- [Source inspection tools](#source-inspection-tools): `oasis_find_module`, `oasis_model_info`,
  `oasis_view_info`, `oasis_xmlid_info` and `oasis_module_info`.
- [Prompt context](#prompt-context).
- [Bash guard](bash-guard.md).
- [The /oasis command](#the-oasis-command).

### Test runs

Tools `oasis_test_module`, `oasis_module_state`, `oasis_doctor_environment` (it runs `doctor --environment --quick`, or `--full`) and `oasis_lint_module` with validated parameters. Test runs return the result line and failures with the end of each traceback; full logs stay under `<logs>/<main|slug>/`, the series section's `logs`. Other output is capped at 60 lines (head and tail kept).

Test summaries also carry up to five `stats:` lines (tests, time, queries per module) and one `warnings:` line grouping repeated warnings by logger and message. They always end with a control line, `log: <lines> lines, <errors> errors, <warnings> warnings`, counted over the full stdout and stderr logs and never capped: lines match `cat stdout.log stderr.log | wc -l`, errors are ERROR/CRITICAL lines except the result line's logger (`odoo.tests.result`, or `odoo.tests.runner` on Odoo 15), and warnings are WARNING lines except `odoo.tests.*`, so the summary can be checked against the logs.

While `oasis_test_module` runs it reports the elapsed time every 15 seconds.

For a suite that takes minutes, run `oasis --project <root> test-module --compact <module>` with the background shell tool and pass what it printed to `oasis_test_summary`, which returns the same summary and reads only the run logs that output names, and only inside this checkout's logs directory (`LOGS_DIR` from `tools/config.py`: the series section's `logs`): `<logs>/<main|slug>/run-<id>/` (since v0.21.0 not the `<logs>/odoo19/<main|slug>/run-<id>/` of runs before 0.8.0). A checkout's `dev/logs/odoo19/` is no log location, so its runs are refused. Symlinks are followed before reading: the real path of each named log must keep that shape inside the real logs directory, so a linked run directory or log file that leads elsewhere is refused. Any other path, a missing log, `..` or a relative path is refused.

`oasis_test_module`, `oasis_update_module` and the action panel relay the report the core prints after its key=value lines (`tools/test_summary.py`, [The compact report](testing.md#the-compact-report)); the layer adds only the `module=<m> database=<db> exit=<code>` header, passes `maxFailures`/`traceLines` as `--max-failures`/`--trace-lines`, and reports elapsed time while the run is silent. `oasis_test_summary` checks the named logs as above, then runs `tools/test_summary.py test-report` on their real paths. No TypeScript reads the Odoo log.

`oasis_test_module` takes `only` (`Class` or `Class.method`) to run one test class or one method of the module instead of all of them; when the filter matches nothing, Odoo still reports success, so the summary adds `no test matched only=<value>: check the class and method names`. Without `only`, a run in which no test ran (a module without tests) says so on its own line before `logs:`: `no tests ran: the run only installed <module>`, or `updated` for a reused database in update mode, so an install-only pass is not read as passing tests. With `reuse: true` it keeps the test database between runs (see [Reusing the test database while iterating](testing.md#reusing-the-test-database-while-iterating)); the first line then ends with `database_lifecycle=reused mode=<install|update>`.

### Module updates

Tool `oasis_update_module` (module, database): `oasis update-module --compact` on an existing managed database. It returns the exit code, the ERROR/CRITICAL entries with the end of each traceback, grouped warnings, the `log:` control line and the log paths; there is no test result line, since an update runs no tests.

### Translations export

Tool `oasis_export_translations` (module, database, optional languages): `oasis export-translations <module> <database> [-l <lang>]...` (see [Module translations](translations.md)). Without languages it writes the module's `i18n/<module>.pot`, else `i18n/<lang>.po` for each language, from a managed database where the module is installed, and returns the exit code with the `exported=<path>` lines or the refusal (capped at 60 lines). It is Tier A: it writes only the module's translation files, which git restores. Loading translations has no tool: the agent runs `oasis load-translations` like `update-module` through the CLI.

### Source inspection tools

- Tool `oasis_find_module` (query, optional limit): maps a functional name to technical module names by matching the query words against the technical name and the manifest `name`, `summary` and `category` in the workspace's addon roots, so the agent needs no `ls` or `grep`. It runs `oasis find-module --limit <limit> -- <query>` (see [Find a module by name without starting Odoo](static-inspection.md#find-a-module-by-name-without-starting-odoo)) and returns its output, the same text it built before.
- Tool `oasis_model_info`: wraps `oasis model-info` (model, optional field, module, methods, allFields) so the agent learns a model's fields, methods and inheritance without opening large Odoo source files; output is capped at 200 lines.
- Tools `oasis_view_info` (model, optional type, module) and `oasis_xmlid_info` (id): wrap `oasis view-info` and `oasis xmlid-info` (see [Views and XML ids without starting Odoo](static-inspection.md#views-and-xml-ids-without-starting-odoo)), so the agent finds a model's views, what extends them and where an XML id is defined or referenced without opening or searching XML files; output is capped at 200 lines.
- Tool `oasis_module_info` (module, optional section): wraps `oasis module-info` (see [Module overview without starting Odoo](static-inspection.md#module-overview-without-starting-odoo)), so the agent sees a module's models, views, menus, actions, security, data files and tests without opening its files; output is capped at 200 lines.

See [Static inspection without starting Odoo](static-inspection.md) for the commands they wrap.

### Prompt context

Prompt context naming the `oasis_*` tools the session has (a session with none, such as a subagent without the overlay, is pointed to the `oasis` CLI instead) and the commands that ask the user first when an `oasis-workspace.toml` is found at or above the working directory (see [Workspace file](workspace-file.md); the project root is the git top level of the working directory).

With the series of the project known, the context also names its recipe directories, such as `load the odoo-* skill for series 19.0 first (recipes: ~/.agents/skills/odoo-*/references/19.0/).`, so an agent sees where the recipes of its series are without opening a skill first. A series without recipes yet (20.0: the `recipes` key of `tools/odoo_versions.py`) gets `load the odoo-* skill for series 20.0 first (Odoo 20.0 has no recipe yet).` instead; when the configured community source (`ODOO_SOURCE` of `tools/config.py`, read with the series once per checkout and session: a community changed in the workspace file counts after `/reload` or in a new session) has a `skills/` directory, looked up for each prompt, it gets `(Odoo 20.0 has no recipe yet; read its own skills in place: <community>/skills/).`: the Odoo source's own skills, read where they are, never copied or installed. A series with recipes never names that directory.

### Bash guard

A bash guard blocks the agent from running some commands directly and asks the user, in a dialog, before the agent's Tier B commands (`drop-database`, `adopt-database`, `copy-database`, `recreate-postgres-volume`, `stop --postgres`, `trash empty --confirm`, `create-worktree`; see [Agent contract](agent-contract.md)) run, with or without their `--confirm`, and before the agent changes the workspace file that holds `[tooling].agent_destructive` (which can make them deny or allow); see [Bash guard](bash-guard.md). It is a Pi `tool_call` handler: it checks the command of every shell tool (`bash`, and Gentle Shell's `bash_background` and `monitor`) the same way, calls nested in `codemode` scripts included, and the `edit` and `write` calls on the setting files (see [Guarded tools](bash-guard.md#guarded-tools)). `OASIS_SCRATCH_ALLOW=1`, read when Gentle Shell starts and on `/reload`, lets Tier B commands on projects under the temporary directory run without the dialog (see [Scratch projects](bash-guard.md#scratch-projects)). The guard is what makes a person confirm a Tier B command; `[tooling].agent_destructive` is its one switch (`allow`: no person confirms, in headless and subagent sessions too), and outside it, or in a mode that skips permission prompts, an agent that passes `--confirm` runs the command (see [What enforces a tier](agent-contract.md#what-enforces-a-tier)).

### The /oasis command

Every surface names the command it runs (see [Names](agent-contract.md#names)): `/oasis <name>` runs `oasis <name>`,
the tool `oasis_<name with _>` runs `oasis <name>`, and an action panel entry's label ends with the command in
parentheses.

- `/oasis`: a quick status with the configuration (or its error), addon modules, configured databases, git worktree, checkout identity and this checkout's server (`server: running on port <port> (pid <pid>)` or `server: stopped`, read from the runtime record). It never starts services or queries databases.
- `/oasis setup` shows the workspace status (the facts of `oasis status --json`: what is ready, what is missing with its detail, the next command) and the plan of `oasis setup` for the session's checkout (`oasis setup --plan --json`: the changes it would make and its open questions, with their flag and recommended answer); it never applies setup and ends with the command that does (`oasis --project <checkout> setup --apply`). It runs for the checkout of the working directory too when it has no workspace file yet. Its last line says what it did with the subagent overlay, which is for Gentle Shell only: `installed at <file>` or `updated at <file>` (start a new session or `/reload` afterwards), `already installed, nothing to do`, `not installed (<reason>)`, or, outside Gentle Shell, that nothing was written (see [Subagents](subagents.md)).
- `/oasis doctor` shows the `oasis doctor` report (see [Checking the environment](checking-environment.md)); there is no agent tool for it.
- `/oasis create-worktree <feature> <branch>` runs `oasis create-worktree`: it creates a linked worktree below the workspace file after confirmation (see [Preparing a linked worktree](checkouts-and-worktrees.md#preparing-a-linked-worktree)). `/oasis worktree <feature> <branch>`, its old name, runs the same for one version; its completion says it is the old name.
- `/oasis menu` (or `alt+o`) opens the action panel (see [Gentle Shell panel](action-menu.md#gentle-shell-panel) under [Action menu](action-menu.md)).
- Typing `/oasis ` offers its subcommands (`setup`, `doctor`, `create-worktree`, `menu`, and `worktree`, the old name of `create-worktree`; the usage lists the four). Before the space, from two letters of the name (`/oa`, `/oas`, `/oasis`), the suggestions also list `/oasis <subcommand>` with the same descriptions, right after the command itself; Tab inserts `/oasis <subcommand> `, Enter runs it at once (`/oasis create-worktree` still needs its two arguments). The layer adds them with `ctx.ui.addAutocompleteProvider` on top of the existing provider, once per session; every other completion is that provider's, unchanged.

## Activation

The `oasis_*` tools are active only in sessions started inside an Odoo project (a directory with `oasis-workspace.toml` at or above it), so other projects pay no tokens for them; `/oasis` is available everywhere.

There are no aliases: `/odoo19` and the inactive `odoo19_*` tools of earlier versions are gone. An overlay or allowlist that still names an `odoo19_*` tool needs its `oasis_*` name; `/oasis setup` updates such an outdated overlay.

Other agents keep using the core (`oasis` CLI and skills) unchanged.

## Subagents

Subagents see the `oasis_*` tools only with the overlay; see [Subagents](subagents.md).
