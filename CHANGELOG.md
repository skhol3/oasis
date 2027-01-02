# Changelog

All notable changes to oasis are recorded here. The format follows Keep a Changelog
(`keepachangelog.com`) and versions follow Semantic Versioning (`semver.org`).

While the version is `0.x`, the contract (the `oasis` and `odoo19` command names and
options, the `.odoo19-agent.toml` `[tooling]` keys, the database prefix guards and the skill
names) may still change in a minor release; every such change is listed here under **Changed**.

## [Unreleased]

## [0.38.0] - 2027-01-01

### Removed

- **Contract:** the action panel of the Gentle Shell package: the `alt+o` shortcut, `/oasis menu` and the
  `OASIS_MENU_KEY` variable, which is not read any more. Use `oasis tui`, or `oasis menu`, in a terminal. `/oasis menu`
  gets the usage, like any unknown argument; `/oasis` and its other subcommands are unchanged, and the results the panel
  left in earlier sessions are still shown. The guard still denies `oasis menu` to an agent; its reason now says ``ask
  the user to run `oasis tui`, or `oasis --project <root> menu`, in a terminal.``

### Added

- `oasis tui`: every worktree of the project in one screen, with its server, its modules and its server log. It starts,
  restarts and stops a server, and installs, updates and tests the selected module, always showing the real odoo-bin command
  (the `kill` of a stop), ready to copy. It is for a person (Tier C, it refuses to run without a terminal); without its
  program every other command works the same. `install.sh` builds the program when Go is present; otherwise, or when the
  build fails, a warning says why and the install goes on. See [docs/tui.md](docs/tui.md).
- `oasis module-state --all <database>`: the state and the installed version of every module of the checkout, in one
  read. It never starts the database service (`database_state=stopped`). `module-state <module> <database>` is unchanged.
- `oasis menu --catalog` also tells the running server's dev mode (`checkout.server.dev`) and the version of each module
  in the code (`sources.modules.versions`), and what the names of databases in the trash match
  (`sources.databases.trash`).
- `install-module`, `update-module`, `test-module` and `stop` take `--print-command` as their first argument, as `start`
  and `restart` do: they print the odoo-bin command line, or the `kill` of `stop`, and run nothing. See
  [docs/servers-and-ports.md](docs/servers-and-ports.md#printing-the-native-command).
- `oasis restart --dev=` (an empty value) starts the server without a dev mode. `restart` without `--dev` still keeps the
  running one.

### Fixed

- Choosing "off" in the start / restart action of `oasis menu` turns the running server's dev mode off; it stayed on. The
  catalog tells what to pass (`empty` in the `dev` token of `server.run`). Enter keeps the running mode, which is now the
  default of that question; when it cannot be read there is no default.

### Changed

- The README and the install, architecture and guard pages say first that oasis needs no particular agent or harness: the
  Gentle Shell and Claude Code adapters are optional. `docs/architecture.md` no longer says that only Gentle Shell has
  a guard.
- The Gentle Shell tests no longer repeat the core guard's decisions: `pi/tests/bash-guard.test.ts` and the decision
  cases of `pi/tests/destructive.test.ts` and `pi/tests/policy.test.ts` are gone, and the cases only they covered are
  rows of `tests/test_guard_cases.py`. The adapter's tests keep how the layer applies a decision.

## [0.37.0] - 2026-12-29

### Removed

- **Contract:** the conversion of a `workspace_version` 1 or 2 file and the reading of the machine file
  (`$XDG_CONFIG_HOME/oasis/config.toml`, else `~/.config/oasis/config.toml`) that only the conversion used. Every
  command, `setup` included, refuses such a file with exit 2 and changes nothing: `<file> is workspace_version <v>;
  oasis reads only workspace_version 3: convert the file by running oasis setup of oasis v0.36.0.` `setup --plan
  --json` prints no plan for it. `doctor` still answers, its fix `convert the file by running oasis setup of oasis
  v0.36.0`; `status --json` still answers, its `next` `doctor` (was `setup --plan --json`); `policy` is unchanged. In
  the workspace directory of such a file the same refusal replaces the one that named a checkout below it. To
  convert a file, install v0.36.0, run its `oasis setup --plan` and `oasis setup --apply` in a checkout, then
  install this version again. `--answer workspace_version=3` on a version 3 file with no section to add is refused
  with `<file> is already workspace_version 3: nothing to convert.`
- The generated `## Changed from <series>` section at the end of each rendered recipe, with the renderer code
  that built it: it was about 50 KB of the 19.0 recipes and served no task on one series. The rest of each
  rendered recipe is unchanged but for the fixes below.

### Fixed

- Recipes: the `create` example of `compute-constraint` and `inheritance` (and the same `res_partner.py` copy in
  `view-inheritance`) builds new dicts with `dict(vals, ...)` instead of changing the caller's `vals` in place,
  as the recipe's own rule on copying the values asks.
- Recipes: the 19.0 widget recipe (`owl-component`) says that an unknown `widget` key only logs "Missing widget"
  and the field falls back to the widget of its type.

### Changed

- The README no longer keeps a table of contract changes nor a copy of the docs index: this changelog has the first,
  `docs/README.md` the second. The note on the removed `odoo19` names is in `docs/install.md`.
- AGENTS.md: a new command, option, setting or guard rule names the real project case that needs it, and the guard is
  frozen since v0.36.0.
- The guard's tests are a readable table of decisions (`tests/test_guard_cases.py`) instead of the frozen answers of the
  removed TypeScript guard. No guard decision changes.

## [0.36.0] - 2026-12-28

### Added

- The Claude Code plugin brings the `oasis` command: Claude Code puts the plugin's `bin/` on its Bash tool's PATH, so
  a user with only the plugin can follow the skills there. `./install.sh` is still needed for the terminal, Gentle
  Shell and other agents. claude.ai and Cowork do not install a plugin with a `bin/` directory.

### Changed

- The guard refuses a command it cannot read with certainty when the text names something it protects, with a reason
  that says what it could not read and how to rewrite the line. Such lines ran before.
- A program held in a variable is read when the same line assigns it (`O=/x/oasis; $O drop-database y` asks, `x=psql;
  $x -l` is judged as `psql -l`), or judged by its name when the last path part is spelled out. Any other command word
  with an expansion (`${P}ql`, `$(echo psql)`, `"${cmd[@]}"`, an untold `$PYTHON`) is refused. Over 2,825 commands
  agents ran in this repository 21 are newly refused and 11 newly asked (`stop --postgres`, `create-worktree`).
- A write to a target held in a variable asks when the line names a setting file.
- `oasis --project <relative path>` stays refused; when the directory exists, a `fix:` line gives the command with its
  absolute path.
- Recipes close the gaps of the 0.35.0 evals (testing a view and an action, `mail.blacklist`'s write, a loan's company,
  when creating a loan needs to read the book, a tour step on a widget's text, where a member model's rules are).

### Fixed

- The guard reads escaped quotes, `$'...'`, a quoted `)` inside `$(...)`, array assignments, every `case` clause and
  `builtin` as bash does, and no longer denies text inside a string or a here-document that only mentions a program.
- docs/release-gate.md: the 0.34.0 and 0.35.0 rows claimed a person's confirmation of `create-worktree` that the guard
  never asked for.

## [0.35.0] - 2026-12-28

### Added

- A Claude Code plugin: this repository is a plugin marketplace (`claude plugin marketplace add skhol3/oasis`, then
  `claude plugin install oasis@oasis`). Its PreToolUse hook asks `oasis guard check` before every Bash and Monitor
  call and `oasis guard check --edit` before every Edit, Write, MultiEdit and NotebookEdit call: a deny blocks the
  call, an ask becomes Claude Code's permission prompt, an allow leaves Claude Code's own permissions in charge.
  Any failure of the hook or the core blocks the call (`"onFailure": "block"`). It also ships the `odoo-*` skills.
  Use the plugin or `./install.sh --claude`, not both. See docs/claude-code.md.
- `oasis guard check --edit <absolute path>` classifies an agent's file edit or write with the rules of the edit
  and write gate (a setting file asks; `agent_destructive = "deny"` denies).

### Changed

- The guard judges `odoo-bin`, `psql`, `dropdb` and the other denied programs in the directory they run in: from a
  session outside an Odoo project, a literal `cd`, `pushd`, `env -C` or `sudo -D` into one denies them, and so does
  a directory the command does not reveal (`cd "$DIR"`, `eval`, `source`) and everything after a function
  definition on the line. `psql -l` with no directory change still runs there.
- The guard finds the command word after an assignment prefix with a substitution (`x=$(...) psql -l`), `+=` or a
  subscript; such lines ran before, also inside a project.
- The Gentle Shell layer's edit and write gate asks `oasis guard check --edit` and keeps only its dialog; it blocks
  the edit when the core fails.
- `docs/bash-guard.md` names three forms the guard's reading of bash still gets wrong (a subscript with a space, a
  quoted `)` inside `$(...)`, an escaped quote inside `$'...'`); tests pin them.
- Recipes close the gaps of the 0.34.0 evals (a superuser-created loan refusal, a create without a required value,
  the menu example's XML declaration, records created before a tour, finding skipped HttpCase tests, an add-on's
  access CSV prefixes, one menus naming rule, the plain count display, a tour step on a widget cell's text).

## [0.34.0] - 2026-12-24

### Added

- `oasis guard check [--cwd <dir>] [--scratch-dir <dir>] (<command> | -)` classifies a shell command an agent is about
  to run and prints one JSON decision (`allow`, `ask` or `deny`, with the reason, the operation, the programs and what
  a dialog asks), from the one policy table. It runs nothing (Tier A); a command it cannot read or classify is a
  `deny`. The classifier moved from the Gentle Shell layer's TypeScript to the core (`tools/guard_bash.py`), checked
  against the TypeScript decisions on 277,419 cases.

### Changed

- The Gentle Shell layer asks `oasis guard check` for every agent shell command and keeps only its dialog, its
  wording and the edit/write gate: the same blocks, dialogs and records as before. It blocks the command when the
  core fails, prints no valid decision, prints more than 1 MiB or takes more than 10 s.
- `docs/bash-guard.md` names the forms the guard does not catch (a program name split by a backslash-newline or
  written as `$'..'`, a program in a variable or `$(...)`, `coproc`, `env -S`, wrappers such as `strace` or
  `firejail`, `python3` on a tool's `.py` file); tests pin them.
- `test-module --compact` and `update-module --compact` no longer end the `result:` line with a space.
- `install.sh --target <dir>` keeps its staging and backups in `.oasis-state` beside the target's skills directory
  instead of `~/.local/state/oasis`.
- Recipes close the gaps of the 0.33.0 evals: an add-on's access CSV when its tests come first, a tour book that does
  not reuse library's name, 15.0 check-only tour steps, a test that the list hides inactive records, an add-on's
  menus file name, the creator-rule example's read and delete tests, and the widget-key search command.

## [0.33.0] - 2026-12-23

### Added

- `./install.sh --claude` also copies the six skills to `~/.claude/skills/odoo-*` for Claude Code (real copies,
  recorded in `.oasis-install.json`; `OASIS_CLAUDE_SKILLS_DIR` points it elsewhere).
- `test-module --compact` and `update-module --compact` end with the full report the Gentle Shell tools showed
  (`result:`, `stats:`, `problems:` with the failures and their traces, `warnings:`, `log:`, `skipped:`, the no-tests
  note, `logs:`), read by one Odoo-log reader (`tools/test_summary.py`), and take `--max-failures <n>` and
  `--trace-lines <n>` (0 to 999).
- The agent contract states three guarantee levels: any agent that runs `oasis`, a harness with an oasis adapter
  (today the Gentle Shell layer), and a harness without one.

### Changed

- **Contract:** the six `odoo-*` skills install beside the bundle, as `~/.agents/skills/odoo-*`, instead of inside
  `~/.agents/skills/oasis`, which keeps the entry point, `tools/` and `docs/`, so wrappers calling
  `~/.agents/skills/oasis/oasis` keep working. Every harness that reads `~/.agents/skills` now finds each skill once.
  `install.sh` moves the skills a previous install recorded and no longer ships to the backups, and rolls a failed
  install back to the previous one.
- **Contract:** `oasis worktree-init` and `/oasis worktree`, the v0.32.0 aliases of `create-worktree`, are gone
  (exit 2 like any unknown command). Every `--confirm` line reads "--confirm repeats what the operation changes".
- oasis is described as a toolkit for coding agents, not a harness; the Gentle Shell layer is an adapter. The core
  names no harness: help texts that named the Gentle Shell layer name an adapter (`menu`, `find-module`,
  `test-module`, `update-module`), and the Gentle Shell tools relay the core's report instead of reading the Odoo log.
- Docs say what holds at each guarantee level (the prefix guards and `--confirm` hold for an agent that runs `oasis`;
  only an adapter blocks raw `odoo-bin`, `psql` and `dropdb` and asks a person before Tier B).
- Recipes close the gaps of the 0.32.0 evals: a complete add-on example of a creator rule on `library.loan`; a
  many2one tour selector that skips the 'Create "X"' entry; books show as `[isbn] name`; a unique email is also
  required; an archived record keeps its unique value; a widget key unique across the checkout; an add-on's data
  files exist before its first test run.
- Tests take the supported series from the table, and the guard against naming a series covers every series of the
  table and the entry point. The old released plans without citations left main, and docs keep version history
  only in the README "Contract changes" table.

### Fixed

- `tools/recipe_module.py` finds the skills beside an installed bundle.
- Two tests no longer depend on port 8069 being free on the machine.

## [0.32.0] - 2026-12-22

### Added

- `oasis help` prints what `oasis --help` prints. `status`, `drop-database`, `list-databases` and `module-state`
  answer `--help`, and plain `status` ends with `next: <command>` (`next: none` when everything is ready), the next
  command `status --json` gives.
- Every command that takes `--confirm` says, in its help and in its refusal, what `--confirm` repeats ("--confirm
  repeats what is deleted or created"), with the value it asks for.

### Changed

- **Contract:** `worktree-init` is renamed `create-worktree` (`oasis create-worktree`, `/oasis create-worktree`, the
  menu entry). `oasis worktree-init` and `/oasis worktree` still work in this version and are removed in the next;
  README "Contract changes" says what to update. `status` refuses any argument but `--json`.
- The menu's environment check runs `doctor --environment`, and every menu entry names the command it runs
  (`docs/agent-contract.md` "Names": every surface names the command it runs).
- Recipes close the gaps the 0.30.0 and 0.31.0 evals found: the 15.0 lock needs no cache invalidation and why; what
  a client does on 19.0's `LockError`; `bounded_limit` falls back to the default on a non-numeric limit; a
  `post_init_hook` that hands earlier records to an owner; a creator-rule test user's read access and copies; a
  unique email stored in lower case; a `required=True` test; tour data and a one-row selector; an add-on's menus
  file and widget key; `active` hides archived records, not a domain. An add-on widget must change what the view
  shows: it reuses a registered widget only when the view does not use it yet.
- A `vX.Y.Z S#` (or `L#`) citation names the plan at tag `vX.Y.Z`; main keeps only the plan of the release in
  progress (AGENTS.md), so the released plans v0.25.0 to v0.31.0 left main. Docs and skill references drop version
  history beyond the README "Contract changes" table.

### Fixed

- Plain `status` no longer takes a warning the next-command read prints on stderr for the next command.

## [0.31.0] - 2026-12-22

### Fixed

- The 19.0 source citations of the recipes and of the oasis tools' series notes point at Odoo 19.0 commit
  892856083 (was 8a2481dfc, 783 commits older): 113 line numbers moved with the code, and 11 bare `:<line>`
  citations of `crons.md` and `qweb-reports.md` that meant another file than the recipe's default now name it.
  15.0 citations are unchanged.

## [0.30.0] - 2026-12-21

### Changed

- Recipes: the controllers example caps `/library/books` and the public catalog at 80 records, quotes CSV cells that
  start with `=`, `+`, `-`, `@`, tab or CR, and locks the book before the borrow check (`FOR UPDATE NOWAIT` on 15.0,
  `lock_for_update()` on 19.0), with Verify tests for the limit and the CSV; the wizards Verify adds a refused borrow
  that leaves the books unchanged.
- Recipes: owl-component puts a widget where the task's words point when it names no view; tours (and owl-component's
  tour check) find a read-only list cell by `.o_data_cell[name=<field>]`; record-rules says records created before a
  creator rule keep their creator and how to reassign them; model-tests and tours say `test-module --compact` prints
  `failed=<n>`, `failed=0` included.
- `test-module --compact` prints `failed=0` (after `tests=<n>`, before `skipped=`) when the log has Odoo's summary
  and no test failed; `failed_tests=` follows only when tests failed, and a run that stopped before any test still has
  no `failed=` line. Output only: names, options and exit codes are unchanged.

## [0.29.0] - 2026-12-21

### Fixed

- `doctor`'s pgvector fix line names the PostgreSQL major of the database service's image also when the compose
  file gives it through a YAML anchor, a merge key or a variable (read from `docker compose config`, read-only;
  `<major>` stays the fallback). `odoo_versions.checkout_skills` names nothing only for a configuration the loader
  refuses and no longer hides other errors. The Gentle Shell docs say the community path is read once per checkout and
  session.

### Changed

- Recipes: creator-rule tests create their records `with_user(user).create` (record-rules, model-tests); a
  unique value that must be present is also `required=True`, since `UNIQUE` lets several NULLs through
  (compute-constraint, model); owl-component says when an add-on reuses its base module's widget or registers its own
  key, and that its inherited view changes only the views the task names.

## [0.28.0] - 2026-12-18

### Added

- `doctor` reports whether the database service offers the PostgreSQL extension `vector` (pgvector) when the
  configured enterprise source has Odoo's `ai` module: `PASS pgvector`, `WARN pgvector=missing` with a fix naming the
  compose image `pgvector/pgvector:pg<major>` (the major of the database service's image) and `start-postgres`, or `WARN pgvector=unchecked`; never a FAIL and never
  a change to the compose file.
- A series without recipes (20.0) points to the Odoo source's own skills, read in place at `<community>/skills/`
  when that directory exists: the code skills say so, the Gentle Shell context names the directory, and the refusal
  of `recipe_module.py` and `recipe_evals.py` (still exit 2) adds `Read the Odoo source's own skills in place:
  <community>/skills/.` for a checkout configured for that series. oasis never copies or installs them.

### Changed

- Recipes: record-rules says to leave a creator rule's `perm_create` true; module says `tests/` needs no import;
  tours checks websocket-client with the environment's Python and confirms a run by its succeeded line; owl-component
  checks JS syntax from stdin and shows a model test that an inherited view sets the widget.

### Fixed

- `start` and `restart` treat every abbreviation Odoo reads as `--stop-after-init` (from `--st`, Odoo 20's `--stop`
  included) as a batch run: `start` runs it on free ports without a record and refuses it with `--detach`; `restart`
  refuses it.
- Recipe renderer: a `Changed from` entry whose block has no words shows its place alone (never `Example, :`);
  a fence is named by the words that start it, without blank lines or lines that only close (`}`, `</t>`).

## [0.27.0] - 2026-12-17

### Added

- Odoo 20.0 is a supported series of the CLI (setup, doctor, start, test-module, create-database and every command
  that reads the series), its row in `tools/odoo_versions.py` read from the 20.0 source: 19.0's options with Python
  3.12 to 3.14 (default 3.12) and PostgreSQL 16 (`oasis setup` writes `postgres:16`); the environment and module
  lifecycle skills have a 20.0 reference. 20.0 has no recipes yet: `render_recipes.py` renders none,
  `recipe_module.py` and `recipe_evals.py` exit 2 with `Odoo 20.0 has no recipe yet (recipes: 19.0, 15.0).`, and the
  Gentle Shell prompt context says so instead of naming a recipe directory. The order of the existing series is
  unchanged, and the error messages that list the supported series now end with 20.0.

### Changed

- Recipes, from the gaps the 0.26.0 evals named: record-rules names `create_uid` for the records a user created and
  says the manager rule must cover the user rule's operations; module shows a minimal add-on that depends on `library`
  and a rule to prefix other modules' XML ids; owl-component covers singular and plural as two `_t` terms and an add-on
  that switches an existing field to its own widget; tours cover a tour in an add-on module and a model without views; Conventions bullets cite only the rendered series.

### Fixed

- `test-module --compact`: `failed=` counts only the test runner's `FAIL:`/`ERROR:` lines (test module, class error
  holder and test result loggers) and documents the name it gives any other description; a new `tests=<n>` line, from
  Odoo's summary, says how many tests ran. The six Python tools share one usage helper; their output is unchanged.
- Recipes: entries with the same place in a rendered `Changed from` section name their block by its first
  words (an ordinal when the words match); `recipe_module.py` ignores `## ` lines inside fences; the hybrid recipe check
  requires `Source:` to be the last part of each rule.

## [0.26.0] - 2026-12-17

### Changed

- The twelve earlier recipes follow the hybrid format of the second set: each mistake is a rule (a `Rule:` line,
  `Why:`, `Exceptions:`, bad and good snippets, per-series `Source:` lines), one-line conventions go under
  `## Conventions`, and each skill's gate table has a "Read it when" column. Every rule was checked again in the 15.0
  and 19.0 sources: on 15.0 the action `view_mode` rule became a convention, since 15.0 accepts `list` there.

### Fixed

- The generated `Changed from <series>` section of each rendered recipe says where each change is (section, example
  or Mistakes rule) and which names it adds or drops, instead of a block id and a truncated first line.
- `tools/recipe_module.py` builds the tests of the recipes' Verify sections into `library/tests/` and imports them, so
  `test-module library` runs them; a Python Verify block with no `Test` class, or a test file `library/tests/__init__.py`
  does not import, fails the build (exit 1) instead of being skipped.
- The recipe tests' shared-copy check reads a `library/<path>` label that opens a wrapped paragraph, with the same
  label rule as `tools/recipe_module.py`, so a stale shared copy no longer gets past it.
- `oasis test-module --help` prints its help outside a workspace, and `test-module --compact` names each failing
  test (`failed=<n> failed_tests=<Class.method>...`) before the `skipped=` line.
- Every usage line names the command as the user types it, `Usage: <entry point> <command> ...`. Ten commands
  left the command out (`test-module`, `update-module`, `verify-module`, `odoo-shell`, `drop-database`,
  `list-databases`, `module-state`, `recreate-postgres-volume`, `start-postgres`, `stop`) and nine printed the bare
  command without the entry point (`install-module`, `create-database`, `model-info`, `module-info`, `lint-module`,
  `find-module`, `worktree-init`, `view-info`, `xmlid-info`); `doctor --environment` now names itself. A script that
  matched the exact old usage text sees the command after the entry point; names, options and exit codes are unchanged.

## [0.25.0] - 2026-12-17

### Added

- `odoo-backend` has a `controllers.md` recipe for 15.0 and 19.0 (`references/<series>/controllers.md`): HTTP and
  JSON-RPC routes of the `library` module, `auth` and `methods`, CSRF, JSON, file and QWeb responses, the access
  check before `sudo()`, what a public route publishes and the extension of another module's controller, with the
  series' differences cited from the Odoo sources (`type='json'` against `type='jsonrpc'`, `auth='bearer'`,
  `make_json_response`, the `context` parameter, an undecorated override, `web.controllers.main` against
  `web.controllers.home`). The backend skill's gates send controller work there instead of `module.md`.
- `odoo-backend` has a `wizards.md` recipe for 15.0 and 19.0 (`references/<series>/wizards.md`), in the hybrid
  format: a `TransientModel` of the `library` module that lends the selected books, its dialog form and the window
  action bound to the book list, `default_get` with `active_model` and `active_ids`, buttons that close the dialog
  or return an action, and the access row a wizard needs in both series, with the series' differences cited from
  the Odoo sources (`<tree>` against `<list>` in the embedded list, `tree` refused in a returned `view_mode` on
  19.0, `groups_id` against `group_ids`, the translation call, the Cancel hotkey). The `library` manifest, its
  `__init__.py` and its access CSV list the wizard; the backend skill has a gate for it.
- `odoo-backend` has a `crons.md` recipe for 15.0 and 19.0 (`references/<series>/crons.md`), in the hybrid format:
  an `ir.cron` record of the `library` module that calls one book method through `model_id` and `code`, its
  interval, `nextcall`, `priority` and `user_id`, batches committed as they go, what a failure or a timeout does,
  idempotency and a test that runs the job through its record, with the series' differences cited from the Odoo
  sources (`numbercall` and `doall` removed on 19.0, `_commit_progress` against a commit skipped under tests,
  failure counting and deactivation on 19.0, the interval constraint, "Run Manually" in a new cursor). The
  `library` manifest lists `data/ir_cron_data.xml`, and the backend skill's cron gate sends the agent there.
- `odoo-views-frontend` has a `qweb-reports.md` recipe for 15.0 and 19.0 (`references/<series>/qweb-reports.md`), in
  the hybrid format: a PDF card of a `library` book, its `ir.actions.report` record (`report_type`, `report_name`,
  `report_file`, `print_report_name`, the Print binding, the paper format), the template with `web.html_container`,
  `web.external_layout` and `t-foreach docs`, translation with `t-lang`, an optional report model and what it
  changes about `docs`, rendering from code, wkhtmltopdf and a test of the report, with the series' differences
  cited from the Odoo sources (`_render_qweb_pdf(res_ids)` on the report against `_render_qweb_pdf(report_ref,
  res_ids)` on the model, `t-lang` without `t-call` ignored against a `SyntaxError`, the `<report>` tag deprecated
  against refused, `groups_id` against `group_ids`, the report `domain`, wkhtmltopdf with patched Qt for several
  records). The `library` manifest lists `report/library_book_templates.xml` and `report/library_book_reports.xml`;
  the views and frontend skill's report gate sends the agent there.
- `oasis --help` prints one line per command after the `Commands:` list, with what the command does; `oasis policy
  --json` holds the same summaries in a new top-level `commands` object (`version` stays 1).
- `oasis find-module [--limit <n>] [--] <word>...` finds the modules of the checkout's addons paths from words of a
  functional or technical name, as the Gentle Shell tool `oasis_find_module` did, for an agent in any harness: the
  words of the technical name and of the manifest's `name`, `summary` and `category`, ranked by the words matched;
  it prints `matches: <shown>/<total>` and one `<technical> — <name>` line per module (`--limit` 1 to 30, default
  10), exits 0 also with no match (`matches: 0/0`) and 2 for a usage error. It reads manifests as text: no Odoo,
  environment or database. Tier A in `oasis policy --json` (`docs/static-inspection.md`). `oasis_find_module` now
  runs it and returns the same text as before.
- `create-database` accepts `-l <code>` as `--lang <code>`, and `export-translations` and `load-translations` accept
  `--lang <lang>` as `-l <lang>`, with the same meaning; their help names both.

### Fixed

- The policy reasons of `test-module` and `verify-module` say that an explicit or configured test database is reset
  and kept (only the default is a disposable database dropped afterwards), and `verify-module` no longer claims to
  lint.
- The Gentle Shell layer page lists every Tier B command (`adopt-database` and `recreate-postgres-volume` were
  missing).
- The Gentle Shell prompt context says that a Tier B command waits for the user only when
  `[tooling].agent_destructive` is `ask` (it said they always did).

### Removed

- `./install.sh` no longer copies the CI workflow (`.github/`) into the install target; nothing installed reads it.
- The plans of released versions under `odd/tasks/` (repository only; git keeps them) and the `odoo19` log
  directory history in the `odoo-environment` project contract reference.

### Changed

- Contract change: `oasis setup` refuses an existing path of the wrong kind for a new section: a directory or a
  dangling link where `config`, `env_file` or `compose` goes, a file or a dangling link where `logs`, `data_dir` or an
  `addons_paths` entry goes (a link is judged by what it points to). The recommended answer and an answer from
  `--answer` or `--answers` are refused by `--plan`, `--plan --json` and `--apply` (exit 2, nothing written) with
  `The <key> <path> is <what it is> where <a file | a directory> is expected: answer <a file | a directory>, or a
  path where nothing exists yet. Answer with --answer <key>=<path>.`; a terminal asks again. Before, setup kept it
  (`kept <path>`) and the failure came later, in another command. A path where nothing exists is accepted as
  before, and an existing configuration is not checked again.
- Contract change: the trash is emptied under `trash`, and `gc` handles only disposable test databases. `oasis
  trash empty [--older-than <days>]` lists the expired trash entries and changes nothing (was `oasis gc --trash
  [--older-than <days>]`); `oasis trash empty [--older-than <days>] --confirm <project root>` drops them with their
  filestores (was `oasis gc --apply --trash [--older-than <days>] --confirm <project root>`): the same lines, exit
  codes and Tier B confirmation. A `--confirm` without a value or with another value than the project root exits 2
  and names the exact `trash empty` command. `gc --trash` and `gc --apply --trash` are gone, with no alias: `gc`
  (now `prune-test-databases`, see below) refuses them like any unknown option (exit 2, its usage
  `prune-test-databases [--apply] [--all-checkouts]`). A script that ran
  `oasis --project <root> gc --apply --trash --confirm <root>` now runs `oasis --project <root> trash empty
  --confirm <root>`, and one that ran `gc --trash` runs `trash empty`. The policy rows `gc --trash` and `gc --apply
  --trash` are now `trash empty` (Tier A) and `trash empty --confirm` (Tier B, confirmed with the project root),
  the menu's *Empty trash* runs `trash empty --confirm <project root>`, and the Gentle Shell guard asks for `trash
  empty --confirm` instead of `gc --apply --trash`, also when trash's first argument is not a literal word (`trash
  e"$x" --confirm <root>` may be `trash empty --confirm`).
- The README's contract-change history (v0.12.0 to v0.23.0) is now a short `## Contract changes` index: one line
  per version, pointing to this changelog, and the v0.17.0 note about the `odoo19` name. What a project from an
  earlier version runs (the v0.21.0 and v0.22.0 upgrade steps) moved to `docs/install.md` (*From an earlier
  version*), and the README's agent contract names the commands of `CONFIRM` in `tools/policy.py` instead of the
  removed `migrate`. The facts only the README held are added to their version's section below.
- Contract change: four names change, with no transition. `oasis module-status` is `oasis module-state`, `oasis
  setup-postgres` is `oasis start-postgres`, `oasis gc` is `oasis prune-test-databases` and `oasis stop --database`
  is `oasis stop --postgres`; their arguments, other options, output, exit codes and tiers are unchanged. The old
  names have no alias, no warning and no pointer: `module-status`, `setup-postgres` and `gc` exit 2 with `ERROR:
  Unsupported oasis command: <name>` like any unknown command, and `stop --database` exits 2 with stop's usage
  (`[--postgres | --force]`) like any unknown option, stopping nothing. A script or a project wrapper that called
  an old name runs the new one with the same arguments: `oasis --project <root> module-state <module> <database>`,
  `oasis --project <root> start-postgres`, `oasis --project <root> prune-test-databases [--apply]
  [--all-checkouts]` and `oasis --project <root> stop --postgres`. The messages that named them (setup's next
  steps, the `next` of `status --json`, the `fix:` lines of doctor, the hints of `test-module`, `verify-module` and
  `recreate-postgres-volume`), the policy rows and command summaries, the menu (its action ids
  `server.stop_database`, `maintenance.gc` and `maintenance.gc_apply` stay), the Gentle Shell guard (it asks for
  `stop --postgres`), the docs and the skills use the new names. The Gentle Shell tool that runs `module-state` is
  renamed too (see the tool renames below).
- Contract change: the tiers are a classification a harness applies, and `stop --postgres` takes `--confirm`. The
  CLI's `--confirm` marks a deliberate step and is no guarantee (an agent can pass it); the Gentle Shell guard is what
  makes a person confirm a Tier B command, with `[tooling].agent_destructive` (`ask`, `deny`, `allow`) as its one
  switch (`allow`: no person confirms, in headless and subagent sessions too). `docs/agent-contract.md` says so in
  *What enforces a tier*, and `oasis policy --json` says it in `tiers` (`version` stays 1). `oasis stop --postgres`
  runs only with `--confirm <compose project>`, the top-level `name:` of the compose file, as
  `recreate-postgres-volume` takes it: a script that ran `oasis --project <root> stop --postgres` now runs `oasis
  --project <root> stop --postgres --confirm <compose project>`. Without it, or with another value, it exits 2,
  names the exact command and the service keeps running; a compose file without a top-level `name:`, or a
  `COMPOSE_PROJECT_NAME` that selects another compose project, is refused the same way; the refusal while another
  checkout's server runs comes first, as before. Its usage is `[--postgres --confirm <compose project> | --force]`,
  and the menu's *Stop the database service* passes `--confirm <compose project>` after the typed `yes`. The policy
  rows `create a branch` and `type a password` are gone (nothing enforced them); `edit a setting file` stays. The
  Tier B examples of the table carry their `--confirm`. The Gentle Shell guard asks for `stop --postgres` as before,
  with or without `--confirm`, like every Tier B command.
- Contract change: two Gentle Shell tools follow their commands, with no alias. `oasis_module_status` is
  `oasis_module_state` (it runs `module-state`) and `oasis_check_environment` is `oasis_doctor_environment` (it runs
  `doctor --environment`); their parameters, output and the command each runs are unchanged, and the old names are
  no longer registered. The subagent overlay template lists the new names, so an installed overlay that lists the
  old ones is outdated and `/oasis setup` updates it; an allowlist of your own that names an old tool needs the new
  name. The prompt context and the docs use the new names.
- Contract change: `oasis setup` without a terminal now takes the recommended answer of `config`, `env_file`,
  `compose`, `addons_paths`, `logs`, `data_dir` and `environment` (origin `recommended (no terminal)` in `--plan
  --json`), as it already did for `workspace` and `development`, so a new clone of one series has only `community`
  and `enterprise` open (and `series` when the manifests do not say it). The plan still shows each path, `--answer
  <id>=<value>` or `--environment` still changes it, and setup still never creates the environment. A script that
  passed those answers needs no change: an explicit answer still wins.
- Contract change: `create-database` is Tier A (it was Tier B since v0.20.0): an agent creates a database in its
  checkout's namespace by itself, and `drop-database` moves it to the trash. `--confirm <database>` is no longer
  required. It stays accepted, and when given it must still name the database (another value exits 2 and names the
  exact command), so scripts and the menu that pass it keep working. The policy row has no `confirm` value and its
  example has no `--confirm`. The Gentle Shell guard no longer asks for `create-database`; a direct call of its
  Python scripts (`dev_users.py`, `dev_users_runtime.py`) still asks. `create-database --plan` applies the
  recommended answers of unanswered questions with the origin `recommended`: demo data `no`, language `en_US`,
  country `none`, and the module when the checkout has exactly one. Only the name (`suffix`) and the kind stay open,
  and the module with several modules or none. An answer still wins. `country`'s `recommended` is `none` (was
  `null`), and `module`'s is the one module (else `null`). The plan prints each database's command without
  `--confirm` and ends with `nothing changed: run the command above to create the database` (or `run each command
  above to create its database`). `drop-database`, `copy-database` and `adopt-database` stay Tier B.

## [0.24.0] - 2026-12-03

### Added

- `oasis export-translations <module> <database> [-l <lang>]...` writes a module's terms from an existing managed
  database where the module is installed into the module in this checkout: without `-l` the template
  `<module>/i18n/<module>.pot`, with `-l <lang>` (repeatable) `<module>/i18n/<lang>.po`, printing
  `exported=<path>` for each file. `oasis load-translations <module> <database> -l <lang>` loads
  `<module>/i18n/<lang>.po` into the database, overwriting the terms already there, and prints `loaded=<path>`; a
  missing file exits 2 with `Missing <path>; export it with: oasis --project <checkout> export-translations <module>
  <database> -l <lang>`. `<lang>` is the ISO code of a language active in the database (the `.po` file name); oasis
  passes Odoo its code. Refused with exit 2 before Odoo starts, as `odoo-shell`: a database that is not a managed name
  of this checkout or does not exist, a module that is not installed (`Module <module> is not installed in <database>
  (state: <state>); install it with: ...install-module <module> <database>`) and a language that is not active
  (`Language <lang> is not active in <database>; its active languages by ISO code (the .po file name): ...`, then
  `Activate it with: echo '<odoo-shell line>' | oasis --project <checkout> odoo-shell <database>`). 19.0
  runs Odoo's `i18n export`/`i18n import -w` subcommand, 15.0 its `--i18n-export`/`--i18n-import --i18n-overwrite`
  options (the new `translations_command` key of `tools/odoo_versions.py`). Both are Tier A rows of the policy table
  and have `--help`; [Module translations](docs/translations.md).
- `oasis scaffold <name> [--path <addons path>]` creates a module with Odoo's own template: the environment's
  Python runs `odoo-bin scaffold <name> <addons path>` in one of the checkout's `addons_paths` (`--path` is required
  only when there are several and must be one of them; a relative one resolves from the checkout root), then the
  new `__manifest__.py` gets `version` `<series>.1.0.0` instead of the template's `'0.1'`; nothing else changes.
  It prints `Module created: <path> (version <series>.1.0.0)`. Refused with exit 2 before anything is written or
  run: `Invalid module name: <name>; use a lowercase letter, then lowercase letters, digits or underscores
  (^[a-z][a-z0-9_]*$).`, `Module path already exists: <path>`, `--path <given> is not an addons path of this
  checkout; use one of: <paths>`, `This checkout has several addons paths; pass --path with one of: <paths>` and
  `Addons path is not a directory: <path>`. A failed odoo-bin run removes the module directory it was writing
  (`odoo-bin scaffold failed (exit <code>); removed <path>.`) and exits with odoo-bin's code. Tier A in the policy
  table. No project rules (prefix, author, license) yet; see [Creating a module with Odoo's scaffold](docs/scaffold.md).
- `oasis copy-database <source> <target> [--terminate] --confirm <target>` (Tier B in `oasis policy --json`, the bash
  guard asks before it) copies a database of this checkout into a new database of this checkout's namespace (`CREATE
  DATABASE <target> TEMPLATE <source>`) and its filestore `<data_dir>/filestore/<source>` to
  `<data_dir>/filestore/<target>`; the source is only read. Without `--confirm <target>` it prints the plan (`source=`,
  `size=`, `sessions=`, `filestore=`, `target=`), names the exact command and changes nothing (exit 2). The source must
  be an existing managed name of this checkout (`Database does not exist: <source>`); the target must not exist
  (`Database already exists: <target>`) and passes the name guards of `create-database` (prefix, slug, 63 bytes, 56 for
  a test database, no `_r<6 hex>` or `_trash_` suffix, ASCII letters, digits and `_` only); a main checkout refuses its
  linked worktrees' namespaces (`Refusing to copy to <target>: it belongs to checkout <slug> (...).`). Open sessions on
  the source refuse it (exit 3) unless `--terminate`. A failed database copy leaves no target filestore (`Cannot copy
  <source> to <target>; nothing changed.`, exit 1); a failed filestore copy removes what it copied and drops the new
  database (`... the new database <target> was dropped and nothing changed.`, exit 1), and so does an interruption (INT,
  TERM, HUP) after the database copy (`Interrupted: <source> was not copied to <target>; ...`, exit 130, 143 or 129); a
  database copy that fails or is interrupted (even when the docker client stops with a failure before copy-database sees
  the signal) first cancels this run's `CREATE DATABASE` still running in PostgreSQL and waits for it to end, then drops
  the target when it was created anyway (`Cannot copy <source> to <target>; the new database <target> was dropped and
  nothing changed.`). A run cancels and drops only what it started: one copy into a target runs at a time (a lock in the
  checkout's private runtime directory; another run for it exits 2 with `Another copy to <target> is running; nothing
  changed.`), its `CREATE DATABASE` runs with its own `application_name` (`oasis-copy-<pid>-<8 hex>`), the only one it
  cancels, and a target PostgreSQL says exists already (SQLSTATE 42P04: something else created it after the plan) is
  left as it is (`Cannot copy <source> to <target>: <target> was created by something else; this run changed nothing.`,
  exit 1). When a partial filestore copy or the database cannot be removed, or whether the database was created cannot
  be told, the last line says what is left and names `drop-database` when it applies. The copy keeps the source's
  `database.uuid`, `database.secret` and `web.base.url`, which Odoo's own duplicate regenerates (a copy used with live
  IAP or online-sync accounts shares them), and has no database comment ([Copying a database with its
  filestore](docs/dev-database.md#copying-a-database-with-its-filestore)).
- Catalog actions for the new commands, shown by `oasis menu` and the Gentle Shell panel (new keys only,
  `catalog_version` stays 1; each comes last in its group, so the numbers of the other actions do not change):
  *Export translations* (`modules.export_translations`: module, database, optional language),
  *Load translations (overwrite)* (`modules.load_translations`: module, database, language), *Create a module
  (scaffold)* (`modules.scaffold`: name, then one of the checkout's addons paths) and *Copy a database and its
  filestore* (`maintenance.copy_database`: source, new database, `--terminate`; it runs with `--confirm <target>`
  after you type the new database's name). See [Action menu](docs/action-menu.md).
- Gentle Shell tool `oasis_export_translations` (module, database, optional languages): runs `oasis
  export-translations` and returns its exit code and output; Tier A, active in Odoo projects like the other
  `oasis_*` tools and named in the prompt context ([Gentle Shell layer](docs/gentle-shell-layer.md#translations-export)).
- Gentle Shell bash guard: `OASIS_SCRATCH_ALLOW=1`, read when Gentle Shell starts and on `/reload` (like
  `OASIS_MENU_KEY`; no tool or command argument sets it), lets an agent's Tier B command run without the dialog only
  when every project the guard resolves for it (the session's, when it is an Odoo project, and the command's target)
  has a real path under the real path of the temporary directory (`os.tmpdir()`), none of them says
  `agent_destructive = 'deny'` and the target is literal and known. A session outside an Odoo project (such as the
  oasis repository) no longer forces the dialog for such a target. Every other case still asks (a real project, a
  target that is not literal, not known or outside the temporary directory; a target or `cd` directory that does not
  exist as a directory when the guard decides; a line whose directory changes the guard may not follow: a `cd`,
  `pushd` or `popd` not followed directly by `&&`, or with a subshell, group, pipe, `||` or bare `&` on the line;
  a temporary directory that is relative, `/`, the home directory or contains it); the deny tier, `deny` and the
  setting files' dialog are unchanged, and each run is recorded as *Agent command approved* with
  `OASIS_SCRATCH_ALLOW = 1`. Scratch is decided by the project's path, not by what its configuration points at: for
  oasis development sessions only. Unset, empty or any value but `1` changes nothing
  ([Scratch projects](docs/bash-guard.md#scratch-projects)).

### Fixed

- The Gentle Shell bash guard no longer asks for a Tier A form of a Tier B command written with quoted variables (v0.24.0
  field run): `for x in lib libdemo; do oasis --project /p create-database --plan --answers "$f" library
  "openalliance_odoo_dev_$x"; done` runs without a dialog, as its literal form did. Such a command (`create-database
  --plan` or `--dry-run`, `worktree-init --dry-run`, `gc`, `gc --apply`, `gc --trash`, `stop`) runs when every word that
  is not literal is a `$name` or `${name}` inside double quotes, which bash passes as one word, and the command cannot
  read it as an option: the value of an option that takes one (`--answers "$f"`, `--answers="$f"`, `--lang`,
  `--country`, `--confirm`, `--answer`; `gc`'s `--older-than` and `--confirm`; `worktree-init`'s `--path` and
  `--confirm`), or a word that starts with a literal character other than `-` (`"cc_dev_$x"`). Anything else keeps
  the command's strictest row and asks as before: an unquoted variable (`$ARGS`, which bash may split into `--confirm
  <db>`), a glob, `$@`, `$1`, `${x:-y}`, an escape, a quoted variable where the command reads an option (`create-database
  --plan "$x"`), a Tier A selector where the tool's parser does not read one (after an option that takes a value,
  `create-database --answer --dry-run library "cc_$x"`, or a `--plan` that is not `create-database`'s first argument),
  the Tier B forms, and lines whose words bash reads again (`eval`, `bash -c`, a heredoc a shell reads, `watch`,
  `xargs`). Stricter than before: a substitution inside double quotes (`gc --apply "$(echo --trash)"`) is no
  longer a literal word, so such a command asks ([Tiers](docs/bash-guard.md#tiers)).
- The Gentle Shell bash guard reads a brace expansion in an oasis command as a word that is not literal (present
  before v0.24.0): an unquoted `{` or `}` inside a word was taken as a group and split the command, so `oasis --project
  /p gc --apply {--trash,--confirm,/p}`, `oasis --project /p gc --apply{,} --trash --confirm /p` (bash runs `gc
  --apply --trash --confirm /p`) and `oasis --project /p stop {--database,}` ran without a dialog, and `drop-database
  cc_dev_{a,b}` asked for `cc_dev_`. Now such a command gets its strictest row and asks (`drop-database` is blocked:
  its name is not literal), never relaxed to a Tier A form; only a standalone `{` and a `}` where a command starts
  are a group, so `{ oasis --project /p status; }` runs and `${name}` is unchanged
  ([Tiers](docs/bash-guard.md#tiers)).
- `oasis setup` no longer proposes a PostgreSQL port another workspace of this machine was given, running or not
  (v0.24.0 field run: two workspaces set up one after the other, before either database service existed, both got
  5434 and the second `setup-postgres` failed with `port is already allocated`). `setup --apply` records the port of
  each compose file it creates in `ports.json` (mode 0600) of the oasis state directory (`$OASIS_STATE_DIR`, else
  `$XDG_STATE_HOME/oasis`, else `~/.local/state/oasis`, as `install.sh`), and a later setup skips a recorded port
  while its compose file exists and still publishes it; other records are ignored, and an unreadable `ports.json` is
  replaced. When it cannot be written, `--apply` still succeeds with a `WARN: could not record port ...` line on
  stderr. The plan, its JSON and a port answered to `db_port` are unchanged. Compose files created before this
  version are not recorded ([One port for odoo.conf and the compose
  file](docs/setup.md#one-port-for-odooconf-and-the-compose-file)).
- `create-database --answers <file> --plan` (the answers before `--plan`) exited 2 with the command's usage, which
  did not name `--answer` or `--answers`. `--plan` and its options (`--json`, `--answer`, `--answers`) now go in any
  order, with the output of the same options after `--plan`; a line with `--plan` anywhere only plans (a word the
  plan does not take is its usage error, exit 2, as after `--plan`). The usage error of `create-database` names
  `[--answer <id>=<value>]... [--answers <file.json>]` and `--help` says the order does not matter. Accepted forms
  keep their output ([The plan of a new database](docs/dev-database.md#the-plan-of-a-new-database)).
- `test-module --compact` reported `exit=0` with no sign that Odoo skipped tests (a tour without websocket-client).
  When the run's logs have skipped tests it now prints, after its other lines (which keep their place), `skipped=<n>
  skip_reason=<reason>`: the number of Odoo's skip lines and the first reason the log gives (19.0's skip line, 15.0's
  warning of the test; `not logged` without one). The exit status is unchanged. The Gentle Shell test tools add
  `skipped: <n> (<reason>)` to their report ([Testing](docs/testing.md#ports-temporary-directory-and-browser-evidence)).

## [0.23.0] - 2026-12-01

### Added

- `oasis start --debug[=<port>]` runs this checkout's Odoo under debugpy, listening on `127.0.0.1:<port>` (5678
  without a port) and waiting for an editor to attach: the environment's Python runs `-m debugpy --listen
  127.0.0.1:<port> --wait-for-client <odoo-bin>` with the options and environment `start` uses without it (the
  database account still reaches Odoo through the environment, never on the command line). It goes before the Odoo
  options (anywhere else: `--debug must come before the Odoo options.`, exit 2); a foreground server prints `oasis
  start: debugpy listens on 127.0.0.1:<port>; Odoo starts once your editor attaches (docs/debugging.md).` on stderr,
  and `start --detach --debug` returns once debugpy listens, printing `pid=<pid> port=<port> log=<path>
  debug=127.0.0.1:<port>`. Refused with exit 2 before anything starts: `Invalid debug port: <value>; pass --debug or
  --debug=<port> (1-65535).`, `Debug port <port> is in use on 127.0.0.1; pass another --debug=<port> or stop what
  uses it.`, `Debug port <port> is also a port of the Odoo server; pass another --debug=<port>.`, `--debug starts
  Odoo; it cannot be combined with --help or --version.` and, when the environment's Python cannot import debugpy,
  `debugpy is not installed in the environment <environment>; --debug runs Odoo under it and oasis installs
  nothing: install it with your own tool, for example uv pip install --python <python> debugpy or <python> -m pip
  install debugpy.` `restart` keeps it as it keeps `--dev` (a server running under debugpy restarts under it on the
  same port, read from its command line), and `restart --debug[=<port>]` restarts the server under debugpy; every
  debug refusal, a debug port that is the new server's HTTP or second port included, comes before the running server
  is stopped. `start --help` and `restart --help` describe it; [Debugging Odoo with an editor](docs/debugging.md)
  gives the attach configuration for VS Code and Zed. `start --debug` (and `restart` keeping it) also passes
  `--workers=0 --limit-time-real=0 --limit-time-real-cron=0`, each unless you pass it
  yourself, and `--print-command` shows them: a request held at a breakpoint past Odoo's real-time limit (120 s by
  default) no longer makes the threaded server reload and lose the debugger. To keep a limit, pass it, for example
  `--limit-time-real=600`. A `--workers` other than 0 (prefork mode, where `0` would make Odoo kill every worker)
  gets none of the three and keeps its own limits, and start says so in one line on stderr (docs/debugging.md, "Time
  limits").
- `doctor --environment` has an optional `debugpy` line: `PASS debugpy=<version>` when the environment's Python
  imports debugpy, else `WARN debugpy=missing` and `  fix: optional, only oasis start --debug needs it: install
  debugpy into <environment> with your own tool, ...`. It never counts in `environment_failures` and oasis installs
  nothing; without a usable environment there is no line.
- `oasis odoo-shell <database> --script <file.py>` runs the file in Odoo's shell instead of reading stdin, with
  `env`, `self`, `odoo`, `__name__ == '__main__'` and `__file__` (the file's absolute path; a traceback names its
  lines), and the command's environment variables passed through. Its exit code is the script's: 0 when it ends, `n`
  for `sys.exit(n)`, 1 with the traceback on stderr when it raises. Nothing is committed unless the script calls
  `env.cr.commit()` (Odoo's shell rolls back the rest). A missing, directory or unreadable file exits 2 before
  anything starts (`Script <file> does not exist.`, `Script <file> is a directory.`, `Script <file> is not
  readable.`). Without `--script` the shell reads stdin as before, and `odoo-shell --help` describes both forms
  ([The Odoo shell](docs/servers-and-ports.md#the-odoo-shell)).
- Development users per series: a `[series."<x.y>"]` section may hold its own `[series."<x.y>".development]`
  (`administrator_login`, optional `[[series."<x.y>".development.users]]` and `demo_modules`, the rules of
  `[development]`). `create-database` (its `--dry-run` and `--plan` included) on a checkout of that series uses it
  whole instead of the top-level `[development]`, which stays the table of the series without their own. `oasis
  setup` never writes it. The workspace file checks it with the other keys, whichever series the checkout uses: a
  mistake stops every command (exit 2) with `Invalid series."<x.y>".development in <file>: <reason>.`
  ([Development users per series](docs/dev-database.md#development-users-per-series)).
- `oasis adopt-database <old> [<new name or suffix>] [--terminate] --confirm <old>` (Tier B in `oasis policy
  --json`; the Gentle Shell bash guard asks before it) renames a database created before oasis, outside every known
  checkout's namespace (for example `cc15_dev_facturacion`), into this checkout's namespace
  (`<prefix>[<slug>_]<suffix>`), and moves its filestore `<data_dir>/filestore/<old>` to the new name. Without a
  second argument the suffix and the dev or test prefix come from the old name's `_dev_` or `_test_` part. Without
  `--confirm <old>` it prints the plan (`database=`, `size=`, `sessions=`, `filestore=`, `new=`) and the exact
  command, changes nothing and exits 2. Refused with exit 2 and nothing changed: `Database does not exist: <old>`,
  `Database already exists: <new>`, `Cannot derive the new name of <old>: ...; give the new name or its suffix after
  it.`, a new name the database name guards refuse, and `Refusing to adopt <old>: <reason>` for a database of this
  or another checkout of the repository, a name under another series' prefix, a trash name, a PostgreSQL system
  or template database, or a new name in another checkout's namespace (`... the new name <new> belongs to checkout
  <slug> (...)`). A filestore left at the new path by an interrupted run is named with the `mv` that moves it back.
  Open sessions refuse it with exit 3 (`Refusing to adopt database with <n> active session(s): <old>`) unless
  `--terminate`, which closes the sessions open right before the move. When the rename fails the filestore moves back
  (`Cannot adopt <old>; its database name and filestore are unchanged.`, adding `; --terminate closed its <n> open
  session(s)` when it did; exit 1; `Cannot adopt <old>; its filestore stays at the path of <new>.` when it cannot); an
  interruption (INT, TERM, HUP) between the move and the rename moves it back too. On success: `Database adopted:
  <old> -> <new>`
  ([Adopting a database made before oasis](docs/dev-database.md#adopting-a-database-made-before-oasis)).

### Changed

- `odoo-shell`'s usage line is `Usage: <entry point> <database> [--script <file.py>]` (was `Usage: <entry point>
  <database>`), and its arguments are checked before the Odoo runtime: a wrong argument now prints that usage line
  (exit 2) also where the runtime would be refused. Contract change: see the README note of v0.23.0. A project
  needs no change; a script that compared the old usage line or the old key list below word for word compares the
  new one.
- The refusal of an unknown key in a series section ends its list with `development`: `Unknown key
  series."<v>".<key> in <file>; a workspace_version 3 series section may set: community, enterprise, environment,
  config, env_file, compose, requirements, addons_paths, db_service, dev_prefix, test_prefix, test_database, logs,
  data_dir, lint_rcfile, series_exceptions, development.` A `development` table in a section, refused before as an
  unknown key, is read. Contract change: see the README note of v0.23.0.
- `create-database --plan`'s `demo` option names the development table the series uses: `with Odoo's demo data and
  [series."<x.y>".development].demo_modules` for a series with its own, `[development].demo_modules` (as before)
  otherwise; `create-database --help` says the series' own table replaces `[development]` whole.
- Unchanged, verified against two field reports (tests now pin both): `doctor --environment` lists
  `suds-community` as missing only when the project's own requirement file names it (a requirement is a
  distribution name; a module manifest's `suds` is checked as Odoo checks it), so the fix is the project's: install
  `suds-community` or list `suds`. A worktree added with `git worktree add --detach` is a linked checkout with its
  own slug, as since v0.14.0.

## [0.22.2] - 2026-12-01

### Fixed

- `status --json` in the folder of a version 1 or 2 file with no checkout below it names
  `oasis --project /path/to/a/checkout setup --plan --json` as `next`, as doctor's fix does, instead of setup in the
  folder; `./install.sh` creates the default target's parent only after the checks that can refuse, so a refused
  install leaves nothing behind.
- The Gentle Shell bash guard judges a command by its arguments, not its redirections (v0.22.1 field run):
  `oasis create-database --plan --json > "$OUT"` (also `>>`, `2>`, `&>`, `2>&1`, `>&2`, `< file`, attached or quoted)
  runs as the Tier A `--plan` instead of asking. A Tier B command with a redirection still asks. Stricter than
  before: a redirection attached to an option (`gc --apply --trash>log`) asks, a program after a leading
  redirection (`2>/dev/null psql -l`) is blocked, and `echo x>oasis-workspace.toml` is a setting-file write
  (docs/bash-guard.md).
- In the folder that holds a `workspace_version` 1 or 2 `oasis-workspace.toml` and is no checkout of it (no module
  manifest, no `oasis-checkout.toml`, and several series, or one series with a checkout found below it and no git work
  tree of its own), `doctor`, `status --json` and the other commands said to run `oasis --project <folder> setup
  --plan`, which then refused the folder. They now give the refusal of the workspace directory, naming the checkout and
  the plan of the conversion there: `<folder> is the workspace directory of <file>, not a checkout of it, and <file> is
  workspace_version <v> (oasis reads only workspace_version 3): run setup from a checkout of that workspace to see its
  conversion (then setup --apply there): cd <checkout> && oasis setup --plan; checkouts found below it: ...`;
  `doctor` prints `fix: cd <checkout> && oasis setup --plan` and `status --json` gives `next` `oasis --project
  <checkout> setup --plan --json`. Run from a checkout, the version refusal is unchanged.
- `oasis setup --series <x.y>` in a checkout of a `workspace_version` 3 file that has no section for the checkout's
  series said `--series: <checkout> is already configured by <file>; setup only fills what is missing.` It now plans
  adding that section, as plain `setup --plan` does there. A `--series` other than the checkout's series, or in a
  checkout whose series already has a section, keeps that refusal.
- `./install.sh` with its default target creates `~/.agents/skills` when it is missing (a new machine) instead of
  stopping with `install.sh: target parent does not exist: <HOME>/.agents/skills`; `--target <dir>` still needs its
  parent. `docs/install.md` now says that the staging copy and the backups follow `OASIS_STATE_DIR`, else
  `$XDG_STATE_HOME/oasis`, else `~/.local/state/oasis` (not `HOME` when `XDG_STATE_HOME` is set).

## [0.22.1] - 2026-11-30

### Added

- `./install.sh` with its default target links `~/.local/bin/oasis` to `~/.agents/skills/oasis/oasis`, so
  `oasis` runs from the PATH (stdout `linked <link> -> <entry point>`). It creates the link only where nothing is: a
  link already pointing there is left; any other file or a link elsewhere is left and named in a stderr warning
  with the `ln -sfn` that would replace it. It warns when `~/.local/bin` is not on the PATH, with the line to add.
  `--target <dir>` with another directory never touches `~/.local/bin`; `--help` says so. Contract change of the
  installer: see the README note of v0.22.1.

### Fixed

- A command run in the folder that holds an `oasis-workspace.toml` (no module manifest, no `oasis-checkout.toml` of
  its own) said to set `odoo_version` in an `oasis-checkout.toml` there (several series), or read that folder as a
  checkout (one series, when it is not a git top level and a checkout is found below it; a clone that holds its
  workspace file, even with no module yet, or a folder with no checkout below it is read as before). It now says that
  folder is the workspace directory, not a checkout of it, names up to three checkouts found below it (a `.git`
  entry or a module manifest in the sections' `addons_paths` inside it, three levels deep at most) and, for `oasis
  setup` (plan and apply, the conversion of a version 1 or 2 file included), the command to run: `cd <checkout> &&
  oasis setup --plan`; `doctor` prints that refusal as `FAIL configuration=...` with `fix: cd <checkout> && oasis
  doctor`. A real checkout with no series keeps the refusal of v0.22.0.
- The setup and upgrade instructions can be copied as written: the README quick start, the v0.22.0 upgrade note,
  `docs/setup.md` and `docs/install.md` show `cd /path/to/a/checkout && oasis setup --plan`, then `oasis setup
  --apply`, say that `--project` takes an absolute path only, and name `~/.agents/skills/oasis/oasis` for when
  `oasis` is not on the PATH.

## [0.22.0] - 2026-11-29

### Added

- `workspace_version = 3`: one `[series."<x.y>"]` section per series with every key and path of that series in it
  (`community`, optional `enterprise`, `environment`, `config`, `env_file`, `compose`, `addons_paths`,
  `db_service`, `dev_prefix`, `test_prefix`, `logs`, `data_dir`; optional `requirements`, `test_database`,
  `lint_rcfile`, `series_exceptions`). No series lives at the top level, no path is derived from where a file is or
  defaulted, `{series}` is not replaced, and several sections without the checkout's series (no `odoo_version` in
  `oasis-checkout.toml`, no module manifest of a configured series) are refused, naming `odoo_version`. The top
  level keeps only `workspace_version`, `[tooling]` with only `agent_destructive`, `[development]`, named
  `[environments]` and the advisory tables.
- `setup` converts a `workspace_version` 1 or 2 file to version 3: the plan shows the whole new file (`convert
  <file> from workspace_version <v> to workspace_version 3 ...`, JSON change kind `convert`), and `--apply` rewrites
  that file only, after checking that every series and named environment resolves as before. Nothing is moved; the
  machine file's `community` and `enterprise`, the old `logs` default and the `data_dir` Odoo uses today are written
  out, and the dropped `python` keys are listed. It is the only plan setup offers for such a file.
- `setup` asks every path of a new section as a question whose id is its key: `config`, `env_file`, `compose`,
  `addons_paths`, `logs` and `data_dir` (`--answer <id>=<path>`, relative to the workspace or absolute),
  recommended at `config/<x.y>/odoo.conf`, `config/<x.y>/.env`, `config/<x.y>/compose.yml`, `logs/<x.y>`,
  `data/<x.y>` (under `.oasis/` in the clone), with `community` and `enterprise` (no recommended Enterprise) and
  `environment` (`venv/<x.y>`). New question `db_port` (`--answer db_port=<port>`), asked only when docker cannot
  tell which ports its containers publish.
- `doctor --environment` lists the dependencies the environment is missing, by distribution name, never installing
  them: Odoo's `requirements.txt` (markers evaluated for the environment's Python), the `runtime.in` and `dev.in` of
  a section's `requirements` directory, and each module's `external_dependencies` (`python` and `bin`), read the way
  the series' Odoo reads them (`manifest_names`, `manifest_python_markers` in `tools/odoo_versions.py`). New lines:
  `PASS dependencies`, `FAIL missing_dependencies=<n>` with `missing:`, `missing_bin:` and `fix:` lines (an example
  `uv pip install --python ...` and `python -m pip install ...` command), `FAIL dependencies=unchecked`, `SKIP
  dependencies=no_environment`; `tools/dependencies.py` runs with the environment's Python (3.7 and later).
- `doctor --environment` prints `PASS environment=<dir>` or `FAIL environment=missing|incomplete`, and `FAIL
  missing_file=<path>` for each missing runtime file (`odoo-bin`, `odoo.conf`, the compose file, the env file),
  each with its `fix:` line.

### Changed

- The Odoo runtime refusal now ends `Point community under [series."<x.y>"] at an Odoo <x.y> source, then
  check it with oasis doctor.`, and `setup-postgres` names the env file `series."<x.y>".env_file` (in its
  missing-file error and in the compose output it hides the path from) instead of `[tooling].env_file`.
- The help of test-module, verify-module, update-module and gc, and lint-module's rcfile refusal (`Declare a
  nonempty lint_rcfile in the series section without control characters.`), name the keys of the series section
  instead of `[tooling]` / `tooling.` keys.
- Contract change: every command but `setup` refuses a `workspace_version` 1 or 2 file (exit 2) with `<file> is
  workspace_version <v>; oasis reads only workspace_version 3: run oasis --project <checkout> setup --plan to see
  its conversion, then setup --apply.`; `doctor` reports it as `FAIL configuration` with `fix: oasis --project
  <checkout> setup --plan`, `status --json` names `setup --plan --json`, and `policy` still runs. The README says
  what a project configured before v0.22.0 runs.
- Contract change: `setup` writes only `workspace_version = 3` and neither reads nor writes the machine file; the
  answer `workspace_version=3` (opt-in during this release's development) is taken and changes nothing, and on a
  version 3 file with no section to add it is refused (`<file> is already workspace_version 3: setup converts only
  versions 1 and 2.`).
- Contract change: the machine file (`$XDG_CONFIG_HOME/oasis/config.toml`, else `~/.config/oasis/config.toml`) is
  read only by setup's conversion. `tools/config.py --origins` no longer prints `MACHINE_FILE` nor
  `MACHINE_ENVIRONMENTS_DIR` (the origins are `workspace`, `checkout` or `derived`), and doctor's `*_from` lines no
  longer show `machine:<file>`. The Gentle Shell guard still asks before an agent edits it, with the dialog note
  `(the machine file: setup copies its Odoo source paths into a converted workspace file)`; the policy row *edit a
  setting file* says why.
- Contract change: the environment is the user's. The question `environment` takes a path, relative to the
  workspace or absolute: an existing environment (a `pyvenv.cfg`, never run) or where the user will create one
  (`not created: the environment <dir> (setup never creates one): create it with your own tool (uv or pip), then
  run oasis --project <checkout> doctor`; after `--apply` the first next step says to create it with the user's own tool, then doctor says
  what it is missing); an answer that starts with `~` or holds
  `{series}` is refused. Named environments hold only `path`. `setup --apply` on an existing file no longer creates
  a missing environment. `--plan --json`: `inferred.python` is gone and `inferred.environment.origin` is `from
  --environment`, `from --answer environment`, `from --answers environment`, `answered` or `open` (`existing` or `missing` for an existing
  configuration).
- Contract change: any Python passes. `doctor`'s `python` check passes any version (`FAIL python=missing` and
  `FAIL python=unavailable` say to create or repair the environment with your own tool), `doctor --environment`
  prints `PASS python_version=<x.y>` for any version instead of stopping with exit 2 on another one than the
  declared one, `start` and the other Odoo commands no longer refuse it (`Python <x.y> is required; found <a.b>.`),
  and `lint-module` targets the environment's own Python (`--py-version`) instead of requiring the declared one.
- Contract change: `status --json` has no `locks` check, and a missing environment's `next` is `doctor` (it was
  `bootstrap --apply`).
- `setup` and `doctor` say who sets the database account: the plan's env file line ends with `unless <env file> is
  created first with ODOO_DB_USER and ODOO_DB_PASSWORD set (setup then keeps them)` or says the account is kept, and
  doctor's `env_file=missing` and `env_file=empty` fixes name the file and the variables to set, else `oasis setup
  --apply`; no value is asked or printed.
- `setup` no longer asks nor writes the `requirements` key (a section may set it: `doctor --environment` reads its
  `runtime.in` and `dev.in`), and an existing section is never edited: doctor's `module_series` fix no longer names
  `setup --answer series_exceptions=add --apply`.
- Disposable runs, `gc --apply` and the trash take a filestore only from the section's `data_dir`; the `data_dir`
  of `odoo.conf` is no longer read for it.
- The policy reasons of `setup --apply` (`creates only the missing configuration; rebuildable`) and `doctor
  --environment` (`checks the environment, the Odoo runtime and the database service; ...`).
- CI's Odoo 15 job runs the tests of `tools/dev_users_runtime.py` and `tools/dependencies.py` with Python 3.8 and 3.9.

### Removed

- Contract change: `oasis bootstrap` and `oasis audit-dependencies`, their tool scripts and their policy rows
  `bootstrap` and `audit-dependencies`: each exits 2 with `ERROR: Unsupported oasis command: <name>`. Create and sync
  the environment with your own tool; `doctor --environment` names what it is missing. Instead of `bootstrap
  --apply`, for example `uv venv --python <x.y> <environment>` and `uv pip install --python <environment>/bin/python
  -r <community>/requirements.txt`, or `uv pip sync` of locks you keep.
- Contract change: `setup --python`, `--config-dir` (a usage error) and the answer ids `python`, `python_ldap`,
  `requirement:<name>` and `requirements` (refused as unknown); `--answer environment=create` is refused (`Invalid
  answer create for environment: setup never creates an environment (v0.22.0); ...`). setup no longer creates an
  environment (`uv venv`, `uv pip sync`), compiles locks, writes `runtime.in`, `dev.in`, `overrides.txt`, the locks,
  `lock.sha256` or the `.oasis-created` mark, proposes python-ldap or module requirement overrides, warns about the
  code's Python, sets `UV_LEGACY_TAR_BACKEND`, nor adopts a series folder, adds a section to, fills or writes a
  version 1 or 2 file or the machine file. Files that exist are left alone. Its JSON `changes` never hold `compile`
  nor `environment`. A script that passed `--answer environment=create --python <x.y>` passes `--environment
  <path>`.
- Contract change: `doctor`'s `code_python` check (every `code_python` line) and `FAIL python=<found>
  expected=<version>`.
- Contract change: `doctor --environment`'s lines `file:<path>` and `missing_file:<path>` of the requirement files
  and locks, `dependency_locks`, `virtualenv`, `virtualenv_prefix_mismatch`, `uv`, `package_compatibility`,
  `locked_environment` (with `locked_packages`, `missing_package`, `version_mismatch`, `missing_packages`,
  `version_mismatches`), `dependency_audit`, and `SKIP locked_environment=use_--full` and `SKIP
  dependency_audit=use_--full`. A script that read those lines reads `environment_failures=<n>` and the new lines
  (see Added).
- `tools/locks.py`, `tools/known_problems.py`, `tools/code_python.py`, `tools/check_environment.py`,
  `tools/audit_dependencies.py`, `tools/environment_origin.py` and the `ldap_override` key of `tools/odoo_versions.py`.

### Fixed

- `doctor --environment`: when odoo-bin cannot report its version, `FAIL odoo_version=unavailable` is followed by
  `fix: <python> <odoo-bin> --version failed: <its last error line>; install what it names in the environment with
  your own tool (uv or pip), then run <doctor --environment>`.
- `create-database --plan --json`: the prefixes' origin names `series."<x.y>".dev_prefix` and `.test_prefix`
  instead of the `[tooling]` keys of version 1.
- The tours recipe says doctor does not report websocket-client (Odoo's tour runner needs it) and how to install it.
- `setup` no longer proposes a port that a stopped container, or one docker restarts later, publishes (`docker ps
  -aq` and `docker inspect` of their port bindings); it never starts docker, and when docker's socket would start
  it on demand, or docker does not answer, the plan says the port is unchecked and asks `db_port` (v0.21.0 field
  run).
- `doctor` proposes `recreate-postgres-volume` only when a running container of the checkout's compose project
  publishes the port `odoo.conf` connects to; when another container or process holds it, the fix names it and
  the port to change (v0.21.0 field run).
- `restart` dropped the running server's `--dev` features: without `--dev` it now keeps them (other options are
  passed only when given; v0.21.0 field run).
- `oasis start --help` (or `-h`) alone printed odoo-bin's help; it prints oasis's usage and help (with other
  options, such as `--version`, they still reach odoo-bin).

## [0.21.0] - 2026-11-28

### Removed

- Contract change: the `.odoo19-agent.toml` profile is no longer read nor refused, anywhere (the entry point's
  refusal and its exception for `migrate`, `doctor` and `policy`, `tools/config.py`, `gc`'s checkout slugs,
  `doctor`'s fix, `setup`'s project-folder markers, the Gentle Shell project root and prompt context, the
  setting files of the bash guard). A checkout with only that file gets the ordinary `Missing tooling
  configuration` message. The README says what a project that still has one runs.
- Contract change: `oasis migrate`, `/oasis migrate`, the menu's *Show the workspace migration plan* and
  *Migrate to the workspace file* and the policy rows `migrate`, `migrate --plan` and `migrate --apply`: migrate
  only converted that profile. `oasis migrate` exits 2 (`Unsupported oasis command: migrate`).
- Contract change: `install.sh` no longer moves an install before 0.17.0 out of `~/.agents/skills/odoo19`.
- Contract change: `doctor`'s `project_wrappers` check (a project wrapper that still calls
  `~/.agents/skills/odoo19`).
- Contract change: the bash guard no longer treats `odoo19`, `~/.agents/skills/odoo19/tools` or
  `ODOO19_PROJECT_ROOT` as oasis's.
- Contract change: a `lock.sha256` whose entries are relative to the project root (the format before v0.12.0)
  is no longer current (`doctor --environment`, `bootstrap`, `setup`, `status --json`); `tools/locks.py state`
  and `recorded` take the requirements directory only.
- `oasis_test_summary` no longer reads the runs before 0.8.0 under `<logs>/odoo19/`.
- `create-database` no longer prints a WARN line for a `<database>.logins` of a version before 0.20.0.
- Contract change: the deprecated aliases `start-database` (run `setup-postgres`), `recreate-database-volume` (run
  `recreate-postgres-volume`, with the same `--confirm <compose project>`) and `check-environment [--quick|--full]`
  (run `doctor --environment [--quick|--full]`): their tool scripts, the `dev/scripts/check-environment` project
  wrapper, the entry point's command list and its *Deprecated aliases* help line, and their rows of the policy
  table and of the bash guard. Each old name exits 2 (`Unsupported oasis command: <name>`), like any unknown
  command. `bootstrap --apply` runs its trailing `doctor --environment --full` through `tools/doctor`. The
  `oasis_check_environment` tool keeps its name and runs `doctor --environment`.
- Contract change: the project wrapper templates (`project-wrappers/`: 13 commands plus `common.sh`,
  `check_environment.py` and `audit_dependencies.py`), which ran `~/.agents/skills/oasis/tools/<command>` without the
  entry point; the bundle no longer ships them. A project's existing copies in `dev/scripts/` keep working while the
  tool names exist: call `oasis --project <checkout> <command>` instead and delete the copies when convenient.
  Each copy runs its tool (or the one in `OASIS_TOOLS_DIR`) for the project two levels above it, the bash guard
  treats the copies as plain programs, as before, and `oasis --project <checkout> <command>` runs the same tool with
  the same lines and exit codes, its usage line naming the entry point instead of the copy.
- `install.sh` no longer installs the plans of released versions (`odd/`) nor the test suites (`tests/`,
  `pi/tests/`): nothing installed reads them. Run the suites from this repository; the bundle's
  `<install>/tests` (the removed `docs/verification.md`) is gone.
- `docs/verification.md` and the 19.0 headless Chromium incident note: its cause and diagnosis are in
  `docs/troubleshooting.md`.

## [0.20.0] - 2026-11-27

### Added

- `doctor` checks that the environment's Python can load the checkout's code (`code_python`). The
  environment's own interpreter compiles every `.py` file once, with a time limit that scales with the number
  of files. It reports the first file it cannot load, the lowest Python the code needs (best-effort) and the
  fix; a syntax error in the code is a WARN that does not blame the environment. Every doctor report gains a
  `code_python` line: `PASS code_python=<x.y> files=<n>`, `FAIL code_python=<x.y> <file>:<line>: <message>; needs
  Python <a.b> or newer (best-effort)`, `WARN code_python=syntax_error` for a file oasis's own Python rejects too,
  or a `WARN` for a timeout or no answer; no `.pyc` is written.
- `setup` warns in its plan when the code does not parse with the grammar of the Python of an environment it
  adopts or plans (best-effort; the adopted Python is not run). It also reports syntax errors in the code;
  neither blocks `--apply`.

### Changed

- Contract change: `start-database` is renamed `setup-postgres` and `recreate-database-volume` is renamed
  `recreate-postgres-volume`; the old names are deprecated aliases that print one stderr line naming the new
  name. Next steps, doctor fixes, `status --json`, the menu, the policy and the docs use the new names. The
  aliases keep the output, exit codes, tier and `--confirm` of the new names after the stderr line `WARNING: <old>
  is a deprecated alias of <new>: run <new> instead.`
- Contract change: `start` and `restart` check that each database Odoo would open exists (`-d`, else `odoo.conf`'s
  `db_name` list) and refuse a missing one with exit 2, naming `create-database --plan`, before Odoo starts or
  the running server is stopped. Odoo's database manager (`/web/database/manager`) and its selector stay
  available when `start` runs without a database, by choice: a database created there is outside oasis.
- Contract change: `init-dev-database` no longer writes `<database>.logins` and never asks the administrator's
  password: the administrator keeps Odoo's default password (`admin`), or `ODOO_ADMIN_PASSWORD` of the env file
  when it sets a non-empty one (read as `ODOO_DB_PASSWORD` is; a value with compose interpolation or a
  double-quoted escape is refused, exit 2, before anything runs). `[[development.users]]` passwords are still
  asked on a terminal (Enter generates one) and generated otherwise, but are no longer stored. The output names
  what each account uses, never a value (`Account <login> (administrator), password: Odoo's default`, or `from
  <env file> ODOO_ADMIN_PASSWORD`, `typed on the terminal`, `generated, not stored or shown`). An existing
  `<database>.logins` from an earlier version is left as it is, with a WARN line.
- Contract change: creating a database needs the user, and one command does it. `create-database` (named
  `init-dev-database` until this version; that name is removed, no alias; Odoo's own database creation) is Tier B (`--confirm <database>`; `--dry-run` and `--plan` are Tier A); its plan
  (`--plan [--json]`, setup's question shape, `--answer`/`--answers`) asks the suffix, dev, test or both, the
  module, demo data (recommended off, still asked), the language and the country, then prints each dry run and
  `--confirm` command; it creates test databases too and takes `--lang` and `--country`. `install-module`
  refuses a missing database (exit 2, naming the plan) and has no `--confirm` or `--dry-run`; `update-module`
  and `odoo-shell` name the same plan. The bash guard asks for `init-dev-database`; the menu passes `--confirm`;
  `status --json` `next` and `setup`'s next steps name the plan instead of a `<dev_prefix>manual` name. The plan
  recommends the language `en_US` and takes `none` or a code for the country, a test database is named
  `<test_prefix>[<slug>_]<suffix>`, `oasis init-dev-database` exits 2 (`Unsupported oasis command`), `install-module`
  refuses with `Database <name> does not exist; create it with: oasis --project <checkout> create-database --plan`,
  and `test-module` and `verify-module` (`--reuse`, `[tooling].test_database`) are unchanged.
- Contract change: `bootstrap --apply` exits with the result of its own work, the locks and the sync: 0 once
  they succeeded, also when its trailing `doctor --environment --full` fails outside the sync (before, exit 1, for
  example with PostgreSQL not running yet). The doctor's lines are printed as they are, then `sync=succeeded`,
  `doctor=failed exit=<n>: the checks above are the results of the trailing doctor --environment --full; the sync
  succeeded` and `  next: fix what they report (their fix: lines), then run oasis --project <checkout> doctor
  --environment --full`. These keep the exit non-zero, as before: a refusal or a failed compile (exit 2), a failed
  `uv venv` or `uv pip sync` (their code), and the doctor's `FAIL locked_environment=drifted` for the environment
  bootstrap just synced (exit 1, nothing added: the sync did not produce the locked environment). A passing
  doctor leaves the output as before.
- Contract change: without a terminal, `setup` no longer chooses the Python environment it would create (a new
  workspace or a new series section) nor its Python (the v0.17.0 field run saw an agent's plan pick both silently).
  They are open questions, `environment` (`create` at the path the question shows, recommended, or an existing
  environment) and `python` (recommended: the configuration's), with `open question environment: ...` and `open
  question python: ...` lines in the plan, `"open": ["environment", "python"]` and `ready_to_apply: false` in
  `--plan --json`, and `setup --apply` refuses them (exit 2, nothing changed) until answered with `--answer
  environment=create`, `--environment <dir>` or `--python <x.y>`, which answers both. The JSON question
  `environment` has the flag `--answer environment=create | --environment <dir>`, and an answer by `--python` or
  `--answer python=<x.y>` has the origin `from --python` or `from --answer python` (before: `recommended (no
  terminal)`). On a terminal the questions are asked as before. A script or agent that ran `setup --apply`
  without a terminal adds `--answer environment=create --python <x.y>`, the recommended answers its plan lists.
- `setup`: a new series section whose `[tooling]` environment is an adopted one (no `.oasis-created` mark) gets an
  environment named after the project, `<name><major>` like its prefixes, in that environment's folder when it is
  in the workspace directory, else in the workspace's; before, `<that environment>-<x.y>`, named after what may be
  another project's environment.

### Fixed

- Security: `tools/dev_users.py`, called directly, created a database without `--confirm` and skipped the name
  guards. It now requires `--confirm <database>` and runs the guards itself; `tools/dev_users_runtime.py` runs only
  with the payload `dev_users.py` sends; the Gentle Shell bash guard asks for a direct call of either script like
  for `create-database`.

### Removed

- `init-dev-database`, renamed `create-database` (no alias).
- The `create-database` command, its project wrapper template, the menu action *Create a database*, and the
  policy rows for `create-database`: `init-dev-database` creates databases (see Changed).

## [0.19.0] - 2026-11-27

### Added

- `LICENSE`: the Apache-2.0 license the skills already declare in their frontmatter.
- `recipes/`: one source per recipe; `tools/render_recipes.py` renders the recipes of every supported series
  into `<skill>/references/<series>/` (`--check` fails when a rendered file is stale), each ending with what
  changed from the previous series. The suite fails when a supported series lacks its recipes.
- `tools/recipe_module.py <series> <dir>`: builds the recipes' `library` module of a series and checks it is
  complete, ready for `oasis test-module --compact library`.
- `tools/recipe_evals.py <series> <module>` and [docs/recipe-evals.md](docs/recipe-evals.md): flags the forms
  that are wrong on a series (each with its Odoo source line); the release gate runs agent tasks with it.

### Changed

- Contract change: the recipes of `odoo-backend`, `odoo-views-frontend`, `odoo-security` and `odoo-testing`
  are written per series: `references/<recipe>.md` (0.18.0) became `references/<series>/<recipe>.md`, with an
  example that works as written on that series, usual mistakes as rules (why, exceptions, bad and good
  code), and no *Changed in* table. The SKILL.md files name no series. The `library` example now has
  `author_id` on `res.partner` and no loan relations on books and partners, so each recipe stands alone.
- Contract change: when the project's series is known, the Gentle Shell project context also names the
  recipe directories of that series in the install directory: the line `load the odoo-* skill for series
  19.0 first.` becomes `load the odoo-* skill for series 19.0 first (recipes:
  ~/.agents/skills/oasis/odoo-*/references/19.0/).`. With the series unknown the line is unchanged.

## [0.18.0] - 2026-11-27

### Added

- Task recipes in the code skills: `odoo-backend` (module, model, computes and constraints,
  inheritance), `odoo-views-frontend` (views, actions and menus, view inheritance, Owl component),
  `odoo-security` (access rights and groups, record rules) and `odoo-testing` (model tests, tours).
  Each recipe gives the files in order, one working example, a *Changed in* table of what differs per
  series with its source line, the usual mistakes, the oasis command that verifies it, a
  `Checked against:` line and the official Odoo page of each series. The suite fails when
  `tools/odoo_versions.py` supports a series a recipe is not checked against.

### Changed

- `oasis setup` writes `websocket-client` into a new `requirements/dev.in`: Odoo's HttpCase tests (tours)
  need it, and without it Odoo skips them while the run still passes. An existing workspace adds the line
  `websocket-client` to its `dev.in` and runs `oasis bootstrap --apply`.
- The `references/15.0.md` and `references/19.0.md` of `odoo-backend`, `odoo-views-frontend`,
  `odoo-security` and `odoo-testing` are removed: their content is in the recipes' *Changed in* tables.
  `odoo-environment` and `odoo-module-lifecycle` keep theirs.
- The Gentle Shell project context says "load the odoo-* skill for series 19.0 first." instead of naming
  `references/19.0.md`.

## [0.17.0] - 2026-11-26

### Changed

- Contract change: only the `OASIS_*` variables are read; `ODOO19_PROJECT_ROOT`, `ODOO19_ENTRYPOINT`,
  `ODOO19_TOOLS_DIR` and `ODOO19_COMPOSE_LOCK_TIMEOUT` are ignored and nothing sets them.
- Contract change: a workspace without `[tooling].logs` keeps its logs in `logs` next to
  `oasis-workspace.toml` (`logs/<x.y>` with `workspace_version = 2`), as `oasis setup` writes the key;
  the `dev/logs/odoo19/` fallback is gone (runs already there are left in place and no longer read).
- `tools/check_environment.py` (and `dev/scripts/check_environment.py`) exits 3 for a drift, no longer 1,
  so a crash is told apart from a drift.
- Contract change: one name. `./install.sh` installs into `~/.agents/skills/oasis` and moves a previous
  `~/.agents/skills/odoo19` install to the backups; the `odoo19` entry point, the inactive `odoo19_*` Gentle
  Shell tools and `/odoo19` are removed (only `oasis`, `oasis_*` and `/oasis` remain). The project wrapper
  templates call `~/.agents/skills/oasis/tools`; `doctor` FAILs `project_wrappers=old_install_dir` for a
  project wrapper that still calls the old directory and names the edit. Update a project: replace
  `.agents/skills/odoo19/` with `.agents/skills/oasis/` in its `dev/scripts` wrappers. `./install.sh` moves the
  `~/.agents/skills/odoo19` install only when it holds `.oasis-install.json`; anything else there is left and
  named in a warning.
- Skills per series (contract change): the six skills are named `odoo-<topic>` (`odoo-backend`,
  `odoo-environment`, `odoo-module-lifecycle`, `odoo-security`, `odoo-testing`, `odoo-views-frontend`). Each
  SKILL.md is common to every series and points to `references/15.0.md` and `references/19.0.md` for what
  differs (view types and modifiers, Owl and legacy widgets, group fields, access checks, ORM APIs, test
  classes, demo data and server options), chosen by the series `oasis doctor` prints.
- `doctor --environment --full` (and `check-environment --full`, and the end of `bootstrap --apply`) reports an
  adopted environment (`setup --environment`, or any environment oasis did not create) whose packages do not
  match the locks as `WARN locked_environment=drifted` with a fix naming `bootstrap --apply`, not counted as a
  failure. An environment oasis creates is marked `<environment>/.oasis-created` and its drift stays a `FAIL`.
  No oasis command but an explicit `bootstrap --apply` changes an adopted environment. Environments created
  before 0.17.0 carry no mark: `touch <environment>/.oasis-created` restores the `FAIL`.

### Removed

- The `odoo19-*` skills, without stubs; `./install.sh` replaces the whole install directory.

### Fixed

- A crash of the lock comparison in an adopted environment is a `FAIL`, no longer a `WARN` with exit 0.
- The lock comparison leaves out a dist-info or egg-info without usable metadata instead of crashing.
- `setup --apply` and `bootstrap --apply` warn and go on when `<environment>/.oasis-created` cannot be
  written after `uv venv`.
- CI: the `odoo15-python` job installs Python 3.8 and 3.9 together, also runs the lock comparison tests,
  and fails when one of its tests skips; both jobs have `timeout-minutes`.
- The lock comparison normalizes distribution names on both sides (PEP 503), so `zope.event-5.0.dist-info`
  satisfies `zope-event==5.0` on Python 3.8 and 3.9 too; it was reported as `missing_package=zope-event==5.0`.

## [0.16.0] - 2026-11-26

### Added

- `oasis start-database` (Tier A): starts the checkout's database service the way every database command
  does and prints one line; nothing it prints names the env file. Setup's next steps, `status --json`
  `next`, doctor's fixes for a stopped service and the recovery step of `recreate-database-volume` name it
  instead of `docker compose --env-file ... up -d --wait`.
- setup asks the question `development` for a new workspace (`add`, recommended and applied without a
  terminal; or `none`): `add` writes `[development]` with `administrator_login = 'admin'`, so
  `init-dev-database` works without editing the file; a workspace without the table gets a next step that
  names the exact lines.
- `oasis setup --workspace <dir>` moves a workspace that setup created in the clone to a directory above
  it: the workspace file (relative paths rewritten), `.oasis/` and the clone's exclude entries; verified
  once moved, every change undone on failure.
- `oasis setup` in a linked worktree whose directory name gives a checkout slug over 20 characters writes
  its `oasis-checkout.toml` with `checkout_slug` cut to 20 (`_<n>` when another checkout uses it).
- `oasis setup --plan --json` (also `setup --json`): the plan as one JSON object (inferred values and their
  origin, changes, questions with options, the recommended answer and the flag; never a password); `--json`
  with `--apply` is a usage error (docs/setup.md#the-plan-as-json).
- `oasis setup --answer <id>=<value>` (repeatable) and `--answers <file.json>`: answer every question by id
  (series, community, enterprise, environment, python, python_ldap, requirement:<name>); no command needs a
  terminal (docs/setup.md#questions-and-answers).
- Anticipated problems in the setup plan (a new runtime.in only): Odoo 15.0's python-ldap==3.4.0 on
  OpenLDAP 2.6 without libldap_r (python_ldap: pin python-ldap==3.4.4 in a new overrides.txt), and the
  modules' external_dependencies that the requirements do not list (added to runtime.in) or that an Odoo pin
  does not satisfy (the lowest version they accept, pinned in a new overrides.txt).
- uv 0.13 and later run with UV_LEGACY_TAR_BACKEND=1 (locks compile, setup, bootstrap --apply) unless it is
  set; a compile failing with "invalid tar identity" names that remedy (docs/setup.md#old-source-archives).
- `oasis status --json`: workspace, environment, locks, database service, databases and server, what is
  missing and the next command (an oasis command, or the `docker compose ... up -d --wait` that starts the
  database service); read only, also without a workspace file
  (docs/servers-and-ports.md#status-as-json).
- Credentials generated by oasis (S2): `oasis setup` writes the database account to a new environment file
  (mode 0600): `ODOO_DB_USER=oasis_<name>` and a random `ODOO_DB_PASSWORD`, or the `db_user` and
  `db_password` a kept `odoo.conf` sets. The compose service and Odoo both read that one file; `odoo.conf`
  stays password-free. Every command that starts Odoo passes the account as `PGUSER`/`PGPASSWORD` in the
  environment, never on its command line, and only what `odoo.conf` leaves unset. No password is printed,
  and no oasis workflow requires reading, copying or typing one.
- `doctor` and `check-environment --full` check `postgres_connection` with the account Odoo uses, over the
  `db_host`/`db_port` of `odoo.conf`, using the environment's Python and psycopg2. A refused account FAILs
  with its fix: either `odoo.conf` values that differ from the environment file, or the volume recreate below.
- New Tier B command `recreate-database-volume --confirm <compose project>`: deletes the PostgreSQL volume of
  the compose project (every database in it, the trash included) and starts the service again with the
  account of the environment file. It replaces a raw `docker compose down -v`. Without the exact compose
  project it prints the plan, changes nothing and names the exact command.
- Agent contract (S1): one policy table in the core (`tools/policy.py`) lists every operation, its tier
  (A: the agent alone; B: the agent proposes, a person confirms; C: a person only), why, and what
  `--confirm` takes. `oasis policy --json` (and `odoo19 policy --json`) prints it from any directory,
  also without a workspace file or in a checkout with a legacy profile. docs/agent-contract.md and the
  bash guard's tier table are generated from it.

### Changed

- When setup would propose the exception, the series guard refusal and doctor's `module_series` fix first
  name `oasis --project <checkout> setup --answer series_exceptions=add --apply`.
- `check-environment [--quick|--full]` is now `doctor --environment [--quick|--full]`; `check-environment`
  stays as a deprecated alias with the same lines, exit codes and usage line through `oasis`, `odoo19`,
  the project wrappers and the tool script (S5). `doctor`'s usage line names `--environment`. setup,
  bootstrap and migrate stay three commands (no alias would behave identically): docs/setup.md says which
  one to run when. The help of `oasis`, `doctor --help` and the policy table (both Tier A) say so, and the
  `oasis_check_environment` tool runs `doctor --environment`.
- `oasis setup` in a clone at `<project>/code/<repo>` or `<project>/codigo/<repo>` puts a new workspace in
  `<project>` (the new question `workspace`; its recommended answer applies without a terminal);
  `--workspace <clone>` keeps the old default.
- Modules whose manifest declares another series are the setup question `series_exceptions` (`add` writes
  a `[series."<x.y>"]` section and makes the file `workspace_version = 2`; `no` refuses as before), in a
  new workspace, an existing one or a new series section.
- `/oasis setup` (Gentle Shell) shows the workspace status (`oasis status --json`) and the `oasis setup`
  plan of the checkout (changes and open questions; never applied), installs the subagent overlay without
  asking and says what it did.
- The checkout slug errors name the 20-character limit, the slug the directory name gives and the
  oasis-checkout.toml to edit.
- Without a terminal, `oasis setup` without `--apply` no longer exits 2 when it needs the series or the
  source: it prints the plan so far, `open question <id>: <message naming the flag>` and exits 0.
  `--apply` refuses as before (exit 2, same message).
- `oasis setup` respects an existing env file: it fills only account variables present with an empty
  value (files from older setups), in place, every other byte kept, mode 0600; a file that sets
  neither `ODOO_DB_USER` nor `ODOO_DB_PASSWORD` is left unchanged with a WARN saying how to opt in. It
  moves `db_user`/`db_password` out of a kept `odoo.conf` (those lines only) only when the env file
  holds the same values; otherwise it warns and changes nothing.
- `oasis doctor`: `WARN odoo_conf_password` (fix: `oasis setup --apply`), `WARN env_file=unassigned`,
  `env_file=empty` names `oasis setup --apply`, and `FAIL env_file=unsupported_value <names>` for values
  using compose interpolation (`$`) or double-quoted escapes (`\`), which oasis refuses instead of passing
  Odoo another credential (`check-environment` fails the same way). The authentication-failure fix names
  `recreate-database-volume` only when `odoo.conf` points at the port the compose service publishes.
- `init-dev-database` no longer needs a terminal: passwords are generated into `<database>.logins` next
  to the env file (mode 0600, never printed); on a terminal Enter generates one and typing your own
  still works.
- `recreate-database-volume` always runs with `-p <compose project>`, refuses a `COMPOSE_PROJECT_NAME`
  that selects another project, and on a failure after `down -v` names the command that starts the
  service again (exit 1).
- `oasis setup` no longer asks you to fill in the database account; its next steps start with starting the
  database service. `doctor` makes one connection: the `postgres_connection` login check (WARN when the
  service does not answer).
- Contract change: Tier B in the CLI. `drop-database <name>`, `gc --apply --trash`, `migrate --apply`
  and `worktree-init` run only with `--confirm <exact name>` (the database name, the project root, the
  workspace file the plan writes, the worktree path the plan names). Without it, or with another value,
  they change nothing, exit 2 and name the exact command to run. `worktree-init --dry-run`,
  `migrate --plan` and resuming an existing worktree need no confirmation. The menu (Move a database to
  the trash, Empty trash, Migrate, Create a linked worktree, which now asks for the absolute folder),
  `/oasis worktree` and `/oasis migrate` pass it after the user's confirmation.
- Contract change: the Gentle Shell bash guard takes its tiers from the policy table
  (`pi/lib/policy.generated.ts`, checked against it by the tests). Agents may now run `setup --apply`,
  `migrate` without `--apply` and `worktree-init --dry-run` (Tier A). `worktree-init` and
  `migrate --apply` (Tier B) now wait for the user's confirmation in a dialog, honoring
  `[tooling].agent_destructive`, like `drop-database`; before, they were blocked in every session. An
  oasis command whose arguments are not literal gets its strictest tier. `stop --database` stays Tier B
  (it ends the sessions of a running server on the shared database). The skills treat `gc --apply` as
  Tier A.
- The refusal of a legacy `.odoo19-agent.toml` and `doctor`'s fix name runnable commands:
  `oasis --project <checkout> migrate --plan`, then the exact
  `oasis --project <checkout> migrate --apply --confirm <workspace file>` (the file the plan writes),
  or only the plan when migrate cannot plan.
- Bash guard: an abbreviated or `=` form of a Tier B option (`migrate --ap`, `stop --datab`,
  `gc --apply --tr`) asks like the full option; an entry point whose command word is not known from
  the text gets the strictest row of any oasis command word on the line. `oasis policy` has its own
  row (Tier A).
- The Gentle Shell prompt context points to `oasis policy --json` for the Tier B commands.

### Removed

- The unenforced statement that agents may not read environment files; replaced by the guarantee that no
  oasis workflow requires reading, copying or typing a password.

### Fixed

- Moving a workspace with `setup --workspace` rewrites relative paths such as `.oasis/../x`.
- The apply hint of `/oasis setup` shell-quotes the checkout path and is left out when no checkout is known.
- `init-dev-database` works with an Odoo 15 environment's Python (3.7 to 3.10): the part that runs in
  Odoo no longer imports tomllib; oasis passes it the values it needs.
- The database account check reads a compose `ports:` key with a YAML tag or anchor (`ports: !override`).
- A failed relay of uv's output (broken pipe, Ctrl-C) while compiling the locks kills and waits for uv.
- `oasis setup` no longer proposes an `external_dependencies` import name as a distribution name: a name
  it does not know (e.g. `cv2`) gets its `requirement:<name>` question with no recommended answer.
- Requirement clauses with a wildcard (`!=3.6.*`) are compared; they were read as `3.6.` and never reported.
- `locks.py compile` (setup, bootstrap) passes uv's messages to stderr while uv runs.
- `init-dev-database` reads the runner's exit code: 4 means created, then a later step failed; any other
  failure is an unknown outcome and keeps the passwords staged.
- The authentication fix judges only entries under `ports:`.
- `setup` fills an account variable whose value is only a comment (`ODOO_DB_USER= # fill in`), which
  `doctor` already reported as empty; `~` and `null` stay values for both.
- When the compose file's port mapping cannot be read (long syntax, a variable, a range, several ports,
  an unreadable file), the `postgres_connection` fix says the port could not be read and names both the
  Tier B `recreate-database-volume` and correcting the account on that server.
- `init-dev-database` keeps the generated passwords when the outcome is unknown (an unexpected exit, a
  traceback, Ctrl-C once it started, a failed rename): the 0600 temporary file stays and is named; a file
  that cannot be written is removed.
- `oasis status --json` names the `docker compose ... up -d --wait <service>` that starts a stopped or
  starting database service instead of `list-databases`; a starting or unhealthy container is no longer
  `stopped`; `next` is shell-quoted; a step it cannot read is `unknown (<reason>)` with `doctor` next, and
  the output stays one JSON object.
- The generated database user name strips `_dev_` only when it is there.
- `worktree-init` names `git worktree prune` when a prunable worktree entry (its folder gone) holds
  the target branch, instead of saying the branch is checked out there (S4.9).
- `check-environment --full` and `bootstrap` no longer report `FAIL dependency_audit=failed` on an
  environment whose Python is older than 3.10 (Odoo 15: 3.7 to 3.9): the dependency audit works out
  which distribution provides each module from the installed distributions and the standard-library
  names from the interpreter itself. On 3.10 and later its output is unchanged.
- `oasis_test_module` and `oasis_test_summary` read the Odoo 15 result line (logger
  `odoo.tests.runner`): Odoo 15 runs no longer report `result: not reported`, and a failing run's
  result line is no longer counted as a problem. A run in which no test ran adds
  `no tests ran: the run only installed <module>` (`updated` in reuse update mode).

## [0.15.1] - 2026-11-26

### Fixed

- The bash guard now checks every Gentle Shell tool that runs shell text: `bash_background` and
  `monitor` get the same decision as `bash` for the same command (deny, the ask dialog with
  `[tooling].agent_destructive`, or allow), also when a `codemode` script calls them. Before, a
  denied command such as `oasis setup --apply` ran unchecked through `bash_background`.

## [0.15.0] - 2026-11-25

### Added

- `oasis setup --environment <dir>` adopts an existing Python environment (a `pyvenv.cfg` whose
  `version` is a Python the series supports, read and never run) for a new workspace or a new
  `[series."x.y"]` section; setup never creates, syncs or deletes it, and the next steps say that
  `bootstrap --apply` syncs it to the locks. `[series."x.y"]` sections accept `python`
  (`'3.<minor>'`, within the series' range) for the environment the section or `[tooling]` gives.
- `overrides.txt` in a requirements directory is an optional lock input: `uv pip compile` gets
  `--override overrides.txt`, `lock.sha256` records it, and adding, changing or removing it makes
  the locks stale. Without it, the locks, the compile commands and the messages are unchanged.
  When setup adopts a series folder with `requirements-extra.txt` or `requirements-overrides.txt`,
  a new `runtime.in` includes the first and a new `overrides.txt` the second; those files are never
  copied or edited.
- `oasis setup` in a checkout of an Odoo series the workspace file has no section for (a 15.0
  branch of a 19.0 project) adds a `[series."x.y"]` section to that file (a `workspace_version = 1`
  file becomes version 2, that line only) and the machine file entry of the series, and creates
  only that series' missing files: `config/<x.y>/` by default, `logs/<x.y>` and `data/<x.y>`,
  prefixes `<name><major>_dev_` and `<name><major>_test_`, PostgreSQL of the series on a port no
  other series uses, the series' Python. A folder that already holds the series' files
  (`config/odoo-15/`, or `--config-dir <dir>`) is adopted; `--exception <module>` (repeatable)
  writes `series_exceptions`. A file that cannot be extended without changing another series is
  refused (docs/setup.md#another-odoo-series).
  A kept `odoo.conf` or compose file whose PostgreSQL port another series uses is refused, naming
  both series, the port and the fix. A failed verification, `uv pip compile` or `uv venv` undoes
  every change, including the workspace file edit, the machine entry and rewritten locks.
  The adopted folder keeps that series' data and logs where they are: the `data_dir` of its kept
  `odoo.conf` (only that option is read) becomes the section's `data_dir`, and an existing
  `logs/<folder name>` inside the workspace (`logs/odoo-15` for `config/odoo-15`) becomes its `logs`.
- Odoo 15.0 in the series table (`tools/odoo_versions.py`), read from the 15.0 source: Python
  3.7-3.12 (default 3.10), PostgreSQL 12 minimum and 14 by default, `--longpolling-port` as the
  second port (after the odoo.conf `longpolling_port` in a linked worktree), no demo data with
  `--without-demo=all` (the 15.0 option takes a value), demo data by default (no `--with-demo`),
  the `--test-tags` class filter, and the `--dev` features ipdb, pdb, pudb, wdb, qweb, reload,
  werkzeug and xml (`all` = pdb, reload, qweb, werkzeug, xml).
- Series keys `demo_on_args`, `user_groups_field` and `second_port_conf_option`:
  `install-module --with-demo`, `init-dev-database` (demo options, the `res.users` groups field:
  `group_ids` on 19.0, `groups_id` on 15.0) and a linked worktree's second port take them from the
  table. `view-info` ranks `tree` views (15.0) with list views.
- `workspace_version = 2`: one `oasis-workspace.toml` for several Odoo series. `[tooling]` holds the
  shared keys and its paths may use `{series}`; `[series."<x.y>"]` sections override what differs
  (source, environment, odoo.conf, env file, compose file, requirements, db service, prefixes,
  test database, logs, data). A checkout's series comes from `odoo_version` in its
  `oasis-checkout.toml`, else its module manifests, else the workspace `odoo_version`; a series
  without a section is refused, naming `oasis setup`. Every value `tools/config.py` emits follows
  the checkout's series, so all tools do too.
- `series_exceptions` in a series section: modules the series guard and series detection ignore
  (e.g. `report_xlsx` declaring 16.0 in a 15.0 branch).
- `doctor` (version 2): `PASS series=<x.y> from=<checkout|manifests|workspace>`,
  `PASS series_exceptions=<modules>`, and `PASS|FAIL series_isolation` when two series share a
  database port, compose project, prefixes or env file, each with a fix.

- `oasis setup` asks for the Python environment it would create (a new workspace, or a new
  `[series."x.y"]` section) on a terminal, in the plan and with `--apply`: Enter creates it, or the
  absolute path of an existing environment adopts that one exactly as `--environment` does. For a
  new one it asks its Python among those the series supports, the default marked (`[Enter: 3.10]`).
  Without a terminal nothing is asked and the plan is unchanged. End of input at a question refuses
  (exit 2), Ctrl-C stops with `ERROR: Interrupted at a question: nothing changed.` (exit 130).
- `oasis setup --python <x.y>`: the Python of the environment setup creates, without asking.
  Refused when the series does not support it, with `--environment`, when the environment already
  exists, and in an already configured checkout.

### Changed

- Odoo 15.0's default Python is 3.9, the Python of Odoo's official 15.0 Debian package
  (`setup/package.dfdebian`: `debian:bullseye`; 19.0 stays 3.12, `ubuntu:noble`). A 15.0 workspace
  that declares no `python` now expects 3.9; declare `python` to keep another one.
- The `runtime.in` that `oasis setup` writes for 15.0 also requires `setuptools<81`: Odoo 15 imports
  `pkg_resources` without listing setuptools, so a uv environment could not start it and `uv pip
  sync` removed setuptools from an adopted one. docs/setup.md "Odoo 15.0 requirements" also covers
  `python-ldap==3.4.4` for OpenLDAP 2.6.
- An `oasis-checkout.toml` with a key it may not set is refused with `oasis-checkout.toml may only
  set odoo_version, [tooling].checkout_slug and [tooling].environment: <key>`.
- The menu's start / restart flow takes the dev mode option and choices from the series table.
- Unsupported-series messages list every supported series (`supported: 19.0, 15.0`); the series
  guard's fix for a module of a supported series points to the series model (`run oasis setup to
  add a [series."<x.y>"] section to <workspace file>`, or `odoo_version` in oasis-checkout.toml
  when the section exists). `oasis-checkout.toml` accepts a top-level `odoo_version`.
- The agent's changes to a checkout's `oasis-checkout.toml` ask the user in the same dialog as the
  workspace file, whatever `[tooling].agent_destructive` says; its dialog says it sets
  `checkout_slug`, the database namespace, and the environment.
- 19.0 command lines, the 19.0 menu catalog and version 1 workspace output are unchanged.

## [0.14.0] - 2026-11-25

### Added

- `oasis doctor` prints `  fix: <command or action>` after every FAIL line (for example `oasis
  setup --apply`, `oasis bootstrap --apply`, `fill ODOO_DB_PASSWORD in <env file>`); existing lines
  and `doctor_failures` are unchanged.
- `oasis doctor` shows where the layered values came from (`odoo_source_from=`,
  `enterprise_source_from=`, `project_environment_from=`, `checkout_slug_from=`, with
  `machine:<file>`, `workspace:<file>`, `checkout:<file>` or `derived`), and fails
  `env_file=empty <names>` when `ODOO_DB_USER` or `ODOO_DB_PASSWORD` is empty (names only, never
  values) or `env_file=unreadable`.
- Series guard: a checkout whose module manifests declare a series-style version
  (`<series>.x.y.z`) of another series than `odoo_version` is refused by every command (exit 2,
  naming the module, both series and the fix); `doctor` reports it as `FAIL module_series=...`.
  Manifests without such a version are ignored.
- `postgres_default` in `tools/odoo_versions.py` (17 on 19.0); `oasis setup` writes that image.
- `oasis setup` configures a checkout in one command (docs/setup.md). Without `--apply` it prints
  the plan and changes nothing (`--plan` asks for it explicitly); `--apply` creates only what is
  missing and keeps every existing file: the machine file's `[series."<x.y>"]` entry with the
  Odoo source (never edited once it exists), `oasis-workspace.toml` without source keys, a
  path-free `odoo.conf`, a compose file with PostgreSQL on a free port, the environment file with
  the variable names only (empty, 0600, never printed), `runtime.in` and `dev.in`, the locks and
  the uv environment, then prints the next steps. It infers the series from the module manifests
  and the source from the machine file, asks only on a terminal, and every answer has a flag
  (`--series`, `--community`, `--enterprise`/`--no-enterprise`, `--workspace`, `--name`). Without
  a workspace file, the workspace is the checkout itself (`oasis-workspace.toml` and `.oasis/`,
  listed in `.git/info/exclude`, never `.gitignore`); an existing workspace file is adopted. It
  rolls back if the result does not load. It runs without a workspace file, like `doctor`, which then reports `FAIL configuration=...`
  with `fix: oasis setup --apply`.
- Gentle Shell: agents may run `oasis setup` (the plan); the bash guard blocks `setup --apply` and
  any `setup` whose arguments it cannot read literally, like `migrate --apply`.
- A linked worktree with no `oasis-workspace.toml` at or above it reads the workspace file its
  main checkout reads, found through git (`git rev-parse --git-common-dir`), so worktrees can live
  anywhere; the slug still comes from the worktree's directory name, the upward search still
  comes first, and the file is trusted like any other. Gentle Shell's project detection resolves
  the same root and workspace.
- `worktree-init --path <dir>` creates the worktree at any absolute path (default unchanged:
  `<main>-<feature>` next to the main checkout); it refuses a path inside the Odoo source or
  another checkout, an existing directory that is not empty, and a folder below another
  workspace file.
- Optional machine file `$XDG_CONFIG_HOME/oasis/config.toml` (else `~/.config/oasis/config.toml`),
  the default place for each series' Odoo source: `[series."19.0"]` with `community`,
  `enterprise` and `environments`. A workspace's `[tooling].community` or `[tooling].enterprise`
  overrides it, and `enterprise = false` turns a machine Enterprise off. Checked like the
  workspace file (owner and mode, invalid TOML, unknown keys); without it everything works as
  before.
- `tools/config.py --origins <checkout>` prints where the layered values came from
  (`MACHINE_FILE`, `MACHINE_ENVIRONMENTS_DIR`, `ODOO_SOURCE_FROM`, `ENTERPRISE_SOURCE_FROM`,
  `PROJECT_ENVIRONMENT_FROM`, `CHECKOUT_SLUG_FROM`).
- `--project` is optional for `oasis` and `odoo19`: without it, the project is the git top level
  of the current directory (the current directory outside git).
- `bootstrap --apply` compiles the dependency locks when they are missing or stale against
  `runtime.in` and `dev.in` (`uv pip compile --python-version <declared Python>`, then
  `lock.sha256` as `sha256sum` writes it), then creates or syncs the environment as before.
  `bootstrap --preview` names the step (`locks=missing|stale`,
  `planned_action=compile_locks_then_...`) and changes nothing. Current locks stay
  byte-identical; the `.in` files are never written.

### Changed

- Documentation: docs/new-workspace.md starts from a clone with `oasis setup` (plan, `--apply`,
  fill the account, start the database, `doctor`, `init-dev-database`), explains the machine,
  workspace and checkout files, worktrees through git and the environment rule, and keeps the
  series-folder tree as one possible layout plus the steps by hand; the README five-minute start
  uses setup; docs/workspace-file.md describes the series guard fast path.
- `oasis setup` gives a new `odoo.conf` or compose file the port of the one it keeps, reports
  kept files whose ports disagree, and refuses `--no-enterprise` only when the machine entry has
  Enterprise.
- `bootstrap --apply` compiles the locks through `tools/locks.py compile`, the code `oasis setup
  --apply` uses; its output and messages are unchanged.
- The Python environment may be any directory that is an environment (has `pyvenv.cfg`) or does
  not exist yet; it no longer has to be inside the checkout or under a directory named
  `*environments`. It still may not be or contain the checkout or the Odoo source. `Unsafe tooling
  environment target.` now names the directory and the reason.
- An existing environment directory without `pyvenv.cfg` (an empty `mkdir`, a conda environment)
  is now refused, where the old rule accepted it under an `*environments` parent; `bootstrap` or
  `uv venv` creates the environment.
- `worktree-init` no longer requires the new folder to be below the workspace directory. It
  refuses an `oasis-workspace.toml` the main checkout tracks in git: each worktree would check out
  and read its own copy; untrack it or keep the workspace file above the checkouts.
- Bash guard: after `builtin cd`, `command cd`, `time cd` (also with `--` or `time -p`), `eval`,
  `source`/`.` or a non-literal command word, an entry point run without `--project` targets an
  unknown directory (ask). Only `command`'s own `-v`/`-V` count as a lookup, not a later `-v`.
- Bash guard: the agent's changes to the workspace file a linked worktree reads through git, and
  to the machine file (`$XDG_CONFIG_HOME/oasis/config.toml`, `~/.config/oasis/config.toml`), go
  through the same always-ask dialog as a workspace file above the session, whatever
  `agent_destructive` says.
- A workspace without `[tooling].community` whose machine file gives no source for its series
  stops with `No Odoo source for <series>: create the machine file <path> with community under
  [series."<series>"], or set [tooling].community in <workspace>.` instead of `Invalid tooling
  path: community.`
- `bootstrap` no longer refuses a stale `lock.sha256` with `Regenerate the locks and fingerprint
  before preview or apply.`; it compiles instead. A lock changed by hand while the inputs still
  match is still refused (exit 2), now with how to fix it. Without uv, `bootstrap` says how to
  install it.
- The Gentle Shell bash guard judges an entry point run without `--project` against the
  directory it runs in (the session's, a literal `cd`/`pushd`, `env -C`, `sudo -D`); an unknown
  directory counts as ask. `sudo --chdir <dir>` is parsed as taking a value.

### Fixed

- A configuration file that is not valid UTF-8 gives `Invalid TOML in <file>.` instead of a
  traceback.

## [0.13.0] - 2026-11-24

### Added

- `start --print-command [odoo options]` and `restart --print-command [odoo options]` print the
  odoo-bin command line the command would exec (python, odoo-bin, `-c`, addons path, data dir,
  the chosen ports and the given options) as one shell-quoted line on stdout and exit 0, without
  side effects: no database service, no Odoo run (not even `odoo-bin --version`), no record, no
  log. `restart --print-command` includes the port and database it would keep and counts the
  running server's ports as free. `odoo.conf` is never printed and password option values show
  as `***`. `--print-command` must be the first argument: elsewhere before `--` both commands
  exit 2 with `--print-command must be the first argument.` instead of passing it to Odoo (and,
  for restart, stopping the server).
- Gentle Shell: typing `/oa` or `/odoo` (before the space) suggests `/oasis <subcommand>` and
  `/odoo19 <subcommand>` with their descriptions; no new command names.
- Gentle Shell panel: typing in a list of the start / restart form filters it (substring,
  case-insensitive; `filter: <text>` shown, backspace edits it, Esc clears it before cancelling);
  `(none)` and `(type a name)` stay listed; with no match nothing is highlighted, so Enter does
  nothing until you move to one of them.
- Gentle Shell panel: the start / restart form shows the native `odoo-bin` line (from
  `--print-command`), abbreviated (home as `~`, values over 40 characters shortened with `…`),
  falling back to the oasis command with a note while it loads or when it cannot be read; the
  full line is added to the run's result entry (`native: …`), never sent to the model.

### Changed

- README and Install or update: oasis is described as an Odoo development harness, with 19.0 the
  supported series today; the `odoo19` names (install directory, skills, CLI alias) stay until a
  second series is supported. A table says which install does what: `./install.sh` installs the
  skills and the `oasis` CLI into `~/.agents/skills/odoo19` for any agent and the terminal; the
  Gentle Shell package (`gentle-shell install git:github.com/skhol3/oasis@<tag>`) adds the
  `oasis_*` tools, `/oasis` and the panel. Install examples use `<tag>` instead of the stale
  `v0.11.0` and show how to move between tags.

### Fixed

- Gentle Shell panel: the start / restart form's list scrolls: it shows a window around the
  selected row with `↑ n more` / `↓ n more` markers, keeping the header and the command visible
  (with many databases the selector was out of view).
- `/oasis setup` in a session Gentle Shell did not start no longer writes the subagent overlay:
  it reports `oasis setup: the subagent overlay applies only to Gentle Shell, and this session is
  not running in it; nothing written.`, and the session-start overlay reminder is not shown
  there. Gentle Shell is recognised by `PI_PROGRAM_STATUS_APP=gentle-shell`, which its launcher
  sets, or an absolute `GENTLE_PI_CONFIG_HOME`.

## [0.12.0] - 2026-11-24

### Added

- Action menu (`oasis menu` and the Gentle Shell panel): a header with the checkout (`main` or
  the worktree slug), its server state and the default database.
- *Start / restart the server*: one action that asks the database (default: the last one it used
  in this checkout, else the development database of the checkout's only module), the dev mode (a
  closed list from the series table: off, all, each feature, reload,xml) and the HTTP port, then
  shows the exact command (`start --detach`, or `restart` when the server runs) and asks to
  confirm. It warns when no database is chosen and when reload cannot work because the
  environment has neither inotify nor watchdog.
- Repeat last action: the last action run from either menu in this checkout is offered first (`r`
  in the terminal, the first row in the panel), with the same preview and confirmation; it is
  kept in `menu.json` in the checkout's private runtime directory and survives `stop`.
- `start` without a database prints `WARNING: no database given (-d); Odoo will use odoo.conf's
  db_name (<name>).` to stderr when odoo.conf names one; the exit status is unchanged.
- Catalog: `checkout`, `last`, and per-action `superseded_by` and per-input `choices` keys;
  `catalog_version` stays 1.
- `tools/odoo_versions.py` declares the dev features per Odoo series (`dev_option`,
  `dev_features`, `dev_all`, `dev_reload_packages`). 19.0: `--dev` takes access, qweb, reload,
  replica and xml; `all` turns on access, qweb, reload and xml; reload needs inotify or watchdog.

### Changed

- `oasis migrate` on a checkout that is already migrated says what configures it: `nothing to
  migrate: <checkout> has no .odoo19-agent.toml; it is already configured by <workspace file>`
  (still exit 0). A legacy profile it cannot read is refused naming the file: `Cannot read
  <profile>: <reason>.`, `Invalid TOML in <profile>.` or `Invalid tooling configuration:
  <profile> has no [tooling] table.` (exit 2).
- In Gentle Shell without git (or when git's top level is outside the workspace directory), the
  project root is the nearest directory holding `.git` below the workspace file, else the
  session directory; a leftover `.odoo19-agent.toml` between the workspace and the checkout no
  longer becomes the root.
- Gentle Shell: a profile above the checkout no longer stops the search for
  `oasis-workspace.toml`, as in `tools/config.py`. A checkout with its own `.odoo19-agent.toml`
  is still found, and its prompt context says the file is no longer read and that the user runs
  `/oasis migrate`. "Not an Odoo project" now reads `no oasis-workspace.toml at or above <cwd>`.
- `/oasis` status: `configuration: <error>` instead of `profile: <error>`, and `slug <slug>
  (oasis-checkout.toml)` instead of `(profile)`.
- The bash guard's reason for `worktree-init` says it adds a git worktree and branch for the user
  (it no longer links environment files).
- `doctor` prints `PASS configuration=workspace` and warns about `addons_path` or `data_dir` in
  every checkout's `odoo.conf`.
- On the main checkout, `list-databases`, `gc` and `trash` still stop (exit 2) when a linked
  worktree's slug cannot be read; the message now ends with `Fix <worktree>/oasis-checkout.toml,
  then run the command again.`, and a worktree that still has a legacy profile stops them with
  the refusal above.
- The Python of a workspace with `[tooling].environment` is the series' `python_default` in
  `tools/odoo_versions.py` (3.12 on 19.0, unchanged).
- The Gentle Shell panel's start / restart is one form whose last lines are the filled command,
  drawn again after every answer and wrapped; every other panel action shows its filled command
  in a Yes/No confirmation before running (destructive ones keep their typed confirmation).
- The terminal menu asks `Run this command? [y/N]` before start / restart, and lists *Start /
  restart the server* instead of the separate start and restart actions, so the Server group's
  numbers move (for example, stopping the database service is now 6). The separate actions stay
  in the catalog for older panels.
- `list-databases`, and so the menu's database choices, lists only the current checkout's
  databases. A linked worktree (or a checkout with a `checkout_slug`) lists `<prefix><slug>_...`;
  the main checkout lists its prefixed databases except those of its existing linked worktrees.
  This is the namespace rule of `gc` and the trash. A bare prefix name is no longer listed.
- Documentation: `docs/new-workspace.md` (new) sets up a project from an empty folder with one
  `oasis-workspace.toml`: folders, Odoo source, Python environment, compose and environment
  files, a path-free `odoo.conf`, `doctor`, a development database, a first test run and a linked
  worktree, with an annotated example tree, accepted and refused paths and both environment
  forms. `docs/workspace-file.md` states that absolute paths are accepted and spells out the
  environment rule; `docs/project-setup.md` leads with the workspace file and keeps the
  `.odoo19-agent.toml` profile as the alternative; the README's five-minute start and the
  documentation index link to the guide. Tests pin the paths, the environment rule and the
  guide's examples.

### Removed

- The legacy per-checkout profile `.odoo19-agent.toml` is no longer read (contract change). A
  checkout that still has one, even next to an `oasis-workspace.toml`, is refused before any
  command runs (exit 2): `<checkout>/.odoo19-agent.toml is the old profile format, no longer
  read: run oasis migrate --plan to see its conversion to oasis-workspace.toml, then oasis
  migrate --apply.` `oasis migrate` (and `--plan`) still read and convert it; `doctor` reports it
  as one `FAIL configuration`. A profile above a checkout no longer ends the search for the
  workspace file. Without a workspace file the error is `Missing tooling configuration: no
  oasis-workspace.toml at or above <checkout>.`
- `worktree-init`'s profile layouts (copying the profile, linking `dev/` entries and the
  environment file, rewriting a copied `odoo.conf`): it only runs `git worktree add` below the
  workspace file, and refuses a main checkout that finds none.
- The example profile `odoo19-environment/assets/odoo19-agent.example.toml`; the workspace
  example `assets/oasis-workspace.example.toml` replaces it, and the documentation describes only
  the workspace file (the old format appears only in docs/migrating.md).

### Fixed

- `worktree-init` refuses a workspace file above the main checkout that the new worktree could
  not read (invalid TOML, unreadable, or writable by group or others), with the error every
  command gives for it (exit 2), instead of creating the worktree.
- `bootstrap` creates the environment with the Python the configuration declares (3.12 for a
  profile and `[tooling].environment`, else the selected named environment's `python`), and
  `--preview` names it in `planned_action=create_python_<version>_and_sync_lock`. It works in a
  workspace checkout: `bootstrap-before.txt` now goes to the checkout's log directory
  (`<logs>/<slug or main>/`, else `dev/logs/odoo19/`) instead of `dev/runtime/`, also for profiles.
- `check-environment` checks the declared Python instead of a fixed 3.12, so a named 3.13
  environment passes; a mismatch exits 2 with the expected and found versions and how to
  recreate the environment.
- docs/new-workspace.md uses the declared Python instead of a hardcoded 3.12, says what
  `check-environment --quick` skips, and checks the locks with `--full` once the database
  service runs.

## [0.11.0] - 2026-11-24

Safer destructive operations and server control: dropped databases go to a trash, agents are asked
before destructive commands under a setting the user owns, and the server can be restarted,
force-stopped and followed from the menu.

### Added

- `trash` (new command): lists the checkout's trash, one `trash <name> original=<name>
  dropped=<UTC time> age=<d>d<hh>h size=<size>` line per entry, then `trashed=<n>`; `trash restore
  <trash name>` renames the database and its filestore back, refused when the original name or
  its filestore path exists, with open sessions (exit 3), or when the name is not a trash entry
  of this checkout. See `docs/trash.md`.
- `gc --trash [--older-than <days>]` lists the trash entries dropped at least `<days>` days ago
  (0 to 36500, default 7; other values print the usage, exit 2, before any query); with `--apply`
  it drops them and their filestores (`dropped=<n>`, `failed=<m>`). A database dropped whose
  filestore cannot be removed counts as failed, and stderr names the filestore path to remove by
  hand. Plain `gc` and `gc --apply` are unchanged and never touch the trash.
- Action menu and panel: *List trash*, *Restore from trash* and *Empty trash* (`gc --apply
  --trash`, typed `yes`).
- Gentle Shell ask tier: before the agent's `drop-database <name>`, `stop --database` or `gc
  --apply --trash` (through `oasis`, `odoo19` or oasis's tool scripts) runs, a dialog shows the
  exact command and asks the user to type the database name or `yes`. A wrong answer, Esc, no
  answer within 2 minutes or a session without a dialog (subagent, headless) blocks it with a
  reason that tells the agent to ask the user; `drop-database` needs a literal database name.
  Each decision is recorded as an *Agent command approved/refused* session entry that is never
  sent to the model. The deny tier is unchanged. See `docs/bash-guard.md`.
- The ask tier also covers the files that hold `[tooling].agent_destructive`: Pi `edit` and
  `write` tool calls and bash writes (redirection, `tee`, `sed -i`, `mv` or `cp` onto it) to an
  `oasis-workspace.toml` or `.odoo19-agent.toml` in the session's directory or above it show a
  dialog that names the file (type `yes`); no dialog blocks them. The prompt context names the
  commands that ask the user. The workspace and profile examples document `agent_destructive`.
- `[tooling].agent_destructive` (`ask`, the default, `deny` or `allow`) in the workspace file or
  the profile decides that tier: `deny` blocks those commands, `allow` runs them without a dialog.
  `oasis-checkout.toml` refuses it; an invalid value fails with `Invalid tooling
  agent_destructive: use ask, deny or allow.` `tools/config.py` prints it last as
  `AGENT_DESTRUCTIVE=<value>`.
- `restart [odoo options]` (new command): stops this checkout's server as `stop` does, then starts
  it as `start --detach [odoo options]`, keeping the port the stopped server had unless the options
  name one (`-p`, `--http-port`), and the database its record names unless they name one (`-d`,
  `--database`); a server started without a database restarts without one. What `start` would refuse (database guards, an invalid or busy
  explicit port, `--stop-after-init`; `--detach` and informational options print the usage) is
  refused before the server is stopped (exit 2); a server that does not stop is left running and
  `restart` exits 1 after `stop`'s message with `Nothing was restarted: Odoo is still running for
  this checkout.`; any other failure of `stop` (an unreadable runtime state, exit 2) prints its
  message and `Nothing was restarted.` with `stop`'s exit code. See `docs/servers-and-ports.md`.
- `stop --force`: after the graceful 20 s, SIGKILL to the server and every process of it still
  running (the members of its session and of the process group it leads, and their descendants;
  never the caller or its parents), then the record is removed: `Killed Odoo for this checkout
  after 20 s (SIGKILL to its session): pid <pid>, port <port>.`, or `Stopped ...; killed <n>
  process(es) of its session that outlived it.` when only those were left. The server gets SIGKILL
  first, so a prefork master cannot replace a worker it sees die, and its processes are scanned
  again until no new one appears. When the server's process list cannot be read, only the server
  is killed (`Killed Odoo ... (SIGKILL; its other processes could not be read): ...`). A server
  still running 5 s after SIGKILL exits 1 with `Odoo is still running after SIGKILL: pid <pid>,
  port <port>.` and keeps its record.
- `status` in a git checkout lists the live servers of every checkout of the repository after its
  own line: `repository servers: <n>` and one `  <checkout>: pid <pid>, port <port>[, database
  <database>][ (this checkout)]` line each. A project outside git prints only its own line, as
  before. `start` records the database it is given with `-d`/`--database` for that list. When git
  cannot list the worktrees (missing, failing), it prints `repository servers: unknown (<reason>)`
  instead of a count; warnings of the read go to stderr and are never counted as servers.
- Action menu and panel: *Restart the server* (optional database) and *Follow the server log*
  (`tail -n 200 -f` until Ctrl+C in the terminal menu; in the Gentle Shell panel a live overlay
  that reads the end of `server.log` again every second while open; a last line longer than the
  64 KiB it reads shows its end, starting with `…`). The panel header shows the
  checkout's server: `server: running on port <port> (pid <pid>)`, `server: stopped` or `server:
  unknown (<reason>)`. The catalog's actions carry a `follow` key (true only for the live log).
- Gentle Shell: `restart`, `stop --force` and `status` stay in the allow tier (they act on the
  checkout's own server).

### Changed

- `drop-database` moves the database to the trash instead of dropping it: it prints the plan
  (`database=`, `size=`, `sessions=`, `filestore=` or `none`, `trash=`), then renames the
  database to `<name>_trash_<YYYYMMDD>_<HHMMSS>` (UTC; a name over 63 bytes keeps its first 34
  bytes plus `_<6 hex of its SHA-256>`) with the comment `oasis-trash original=<name>`, and its
  filestore directory under the data dir with it. It prints `Database moved to trash: <name> ->
  <trash name>` instead of `Database dropped: <name>`. A missing database, the usage, the
  session refusal (exit 3) and `--terminate` are unchanged. The menu action is now *Move a
  database to the trash*.
- `doctor` prints `PASS agent_destructive=<value>` after `odoo_version` when the configuration
  loads.
- `stop`: when Odoo does not stop within 20 s the message names the remedy: `Odoo did not stop
  within 20 s: pid <pid>, port <port>; run oasis stop --force.` (`odoo19` through the alias). The
  exit status stays 1.
- Contract: names ending in `_trash_<8 digits>_<6 digits>` are reserved for the trash; every
  command that takes a database refuses them (exit 2), `drop-database` and `module-status`
  included. The `gc` usage line names `--trash`.
- `start --detach` waits for the server on its HTTP interface (`--http-interface`, else the
  `http_interface` of `odoo.conf`; `127.0.0.1` for none, empty, `0.0.0.0` or `::`) instead of
  always `127.0.0.1`, for up to 30 s instead of 10 s. A server that does not listen in time no
  longer counts as started: it is stopped (SIGTERM to its session, SIGKILL 5 s later), its record
  is removed and `start` exits 1 with `Odoo did not listen on <address>:<port> within 30 s and was
  stopped; the end of <log>:` and the last lines of its log. An explicit `--http-interface` is
  also the address the port check probes.
- Messages name the remedy (exit codes unchanged): `Odoo is already running for this checkout:
  pid <pid>, port <port>; run oasis stop first.`; a busy port says `Port <port> is in use by
  checkout <path> (pid <pid>); pass [another] --http-port or run oasis stop in that checkout.` when
  another checkout's live server record names it, else `Port <port> is in use by another process;
  pass [another] --http-port or stop that process.`; a wrong Odoo runtime prints `Odoo runtime
  <series> is required; <odoo-bin> reports: <its version>.` and `Point [tooling].community at an
  Odoo <series> source, then check it with oasis doctor.`; an existing disposable name prints
  `Disposable test database already exists: <name>; it was left as it is.` and `Run the command
  again for a new name; oasis gc --apply drops what interrupted runs left.` (`odoo19` through the
  alias).
- Gentle Shell ask tier: the mode is the stricter (`deny` over `ask` over `allow`) of the session
  project's `[tooling].agent_destructive` and that of the project the command targets (the entry
  point's `--project <dir>`, or `OASIS_PROJECT_ROOT`/`ODOO19_PROJECT_ROOT` assigned before a tool
  script). A target that is not literal, not an Odoo project, unreadable or set elsewhere on the
  line counts as `ask`; a refusal by the target names it. Before, `oasis --project <other>
  drop-database <name>` from an `allow` project skipped the other project's `ask` or `deny`.
- Prompt context: the `oasis_test_module` line says that full logs stay on disk and the
  `oasis_test_summary` line to pass what `test-module --compact` printed (lost when the section
  was shortened); other lines were shortened to stay under 1200 characters.

### Fixed

- Bash guard: a line is judged on every command it holds. Outside an Odoo project, `psql -l;
  oasis --project <root> migrate --apply` (any line where `worktree-init`, `migrate` or `menu`
  follows another denied program) ran, because only the first denied program counted; it is now
  blocked with the reason of the user-run tool. Single commands and the reasons in Odoo projects
  are unchanged.
- Bash guard: an abbreviated `--project` of the entry points (`oasis --proj <dir> ...`, which
  argparse accepts) hid the command from both tiers, so `oasis --proj /p migrate --apply` ran and
  `oasis --proj /p drop-database <name>` ran without the dialog. Every unambiguous prefix of
  `--project` now takes its value like `--project`.
- `odoo-shell` refuses extra arguments with its usage (exit 2) instead of ignoring them.
- `start --detach` read only `--http-interface` itself as the address to probe: an abbreviation
  Odoo accepts (`--http-int=127.0.0.2`, `--http-i 127.0.0.2`) made it wait on the conf's address
  and stop a healthy server. Every unambiguous prefix down to `--http-i`, with `=` or a separate
  value, now counts, for the probe and the port check.
- `start --detach`: a server that did not listen in time was stopped with SIGTERM to its session
  and SIGKILL only when the server itself survived, so members of its session that ignore SIGTERM
  or outlive it were left running. After the 5 s grace every process of the server still running
  now gets SIGKILL, the server first, and processes it started meanwhile are killed too.

## [0.10.1] - 2026-11-24

Documentation only: the README is a landing page and the detail lives in docs/.

### Changed

- Documentation: the README is a landing page (what oasis is, install or update, a five-minute
  start, one paragraph per feature with a "Docs →" link and a documentation table), and the
  detail moved, unchanged, to one topic per file under `docs/`, indexed by reader in
  `docs/README.md`. Mermaid diagrams show what the bash guard blocks, how checkouts and
  worktrees get their databases, ports and logs, and the life of a test database. The README
  "Contract change in …" notes moved to the 0.3.0, 0.4.0 and 0.8.0 sections of this changelog.

## [0.10.0] - 2026-11-24

A one-screen map of a module from source: `module-info`.

### Added

- `module-info <module> [--section <name>]`: a one-screen map of one module from its source,
  without starting Odoo: manifest header (version, summary or name, depends, addons root),
  models defined and extended with their field counts and `file:line`, base views per model and
  type and extensions per inherited view, the menu tree, actions, security (groups, access
  lines with their flags, record rules), data and demo files in manifest order with crons, files
  on disk the manifest does not list and listed files that are missing, and the test files with
  their classes. Python is parsed with `ast`, XML with expat and CSV with `csv`; nothing is
  imported or executed. Long lists end with `+<n> more`; `--section` prints one section
  uncapped. An unknown module exits 1 with `module not found: <module>`. The manifest is the
  first dict literal of `__manifest__.py` (a leading docstring is fine); one that cannot be
  parsed or holds no literal dict is named in the header as `manifest: unreadable (<reason>)`.
  An XML id written more than once is shown once with the fields of its writes merged in load
  order (manifest `data` and `demo` order), and actions and crons end with `(written <n> times)`.
  Writes from files the manifest does not list, which Odoo never loads, are ignored; an id
  written only in such files is shown marked `(not loaded: file not in manifest)`. With an
  unreadable manifest all writes merge in path order and `--section data` names the reason on
  its first line. New command: nothing existing changes.
- Agent tool `oasis_module_info` (module, optional section; any given section, even an empty
  one, reaches the CLI, which reports an invalid one), active in Odoo projects and in the
  overlay of both subagents (read-only). Some lines of the prompt section were shortened to
  keep it under 1200 characters.
- Action menu: **Modules** › "Show a module's overview from source" runs `module-info`.

## [0.9.0] - 2026-11-23

An action menu to run Odoo operations by hand: `oasis menu` in a terminal and a pop-up panel in
Gentle Shell (`alt+o`), both from one catalog; `start --detach` runs the server in the background.

### Added

- `oasis menu`: numbered menus of the everyday actions of a checkout (server, modules, tests,
  databases and maintenance) that ask the inputs, show the exact command before running it and
  ask you to type the database name or `yes` before a destructive action. It needs a terminal
  (exit 2 without one). `oasis menu --catalog` prints the same actions as JSON for the Gentle
  Shell panel; `tools/actions.py` is the only list of actions.
- `start --detach [odoo options]`: starts the checkout's server in the background with its
  output appended to `server.log` in the compact log directory (`dev/logs/odoo19/`, or
  `<logs>/<slug or main>/` with `[tooling].logs`), prints `pid=<pid> port=<port> log=<path>`
  and returns; a server that exits at once is reported with the end of its log (exit 1). The
  record and `stop` are the same. Without `--detach`, `start` is unchanged.
- Gentle Shell action panel: `alt+o` (`OASIS_MENU_KEY` changes it; empty or `off` disables it)
  and `/oasis menu` open an overlay with the actions of `oasis menu --catalog`. It asks the inputs
  with Pi's dialogs, confirms destructive and user-run actions as the catalog says, runs the exact
  command in the project root and shows it with its output (compact for `test-module` and
  `update-module`) as a session entry that is never sent to the model. No agent tool opens it.
- The bash guard of the Gentle Shell layer blocks agents from running `oasis menu` or `odoo19
  menu`, `--catalog` included, and the menu's scripts `tools/menu` and `tools/actions.py` when
  they are oasis's: each is resolved against the session's directory and literal `cd`/`pushd`
  targets in the same command, and blocked when its `tools` directory sits next to the `oasis`
  entry point and `tools/actions.py` (the installed bundle, an oasis checkout), also when run
  relatively. A `tools/menu` of another project is not blocked; asking only for help is allowed.
- In the terminal menu a number picks from the list and is never taken as a new name; a listed
  value made of digits (a database named `2024`) is taken as written.

## [0.8.0] - 2026-11-23

The harness names itself oasis in what it sets and prints. Everything existing keeps working;
see the contract note under Changed.

### Added

- `OASIS_PROJECT_ROOT`, `OASIS_ENTRYPOINT`, `OASIS_TOOLS_DIR` and `OASIS_COMPOSE_LOCK_TIMEOUT`:
  the tools read each one first and its `ODOO19_*` name when it is unset or empty, so the
  `ODOO19_*` names keep working. The entry point and the project wrappers set both names with
  the same value.

### Changed

- With `[tooling].logs`, compact runs and browser evidence go to `<logs>/<slug or main>/run-*`,
  without the `odoo19/` level. Existing `<logs>/odoo19/` directories are never moved or deleted,
  and `oasis_test_summary` accepts the run logs of both layouts. Without `[tooling].logs` runs
  stay under `dev/logs/odoo19/`.
- Messages, help and usage no longer say "Odoo 19": `Unsupported oasis command: <name>` and
  `oasis tools are not installed: <path>` (also in the project wrappers). Help and messages that
  tell you to run `gc`, and the `start` banner, name the invoked entry point (`oasis`, or
  `odoo19` through the alias) instead of a fixed `odoo19`. Errors about the project root name
  `OASIS_PROJECT_ROOT`.
- The variables that pass only between `test-module --compact` and the run it starts are
  `OASIS_RUN_RESULT` and `OASIS_REUSE_RESULT` (internal, no legacy name).
- The Gentle Shell extension is `pi/extensions/oasis.ts`; its prompt section and tag are
  `oasis` and its status message type `oasis-status`.
- `oasis_test_summary` reads run logs only inside the checkout's log locations: `<logs>/` with
  `[tooling].logs`, otherwise `dev/logs/odoo19/` of the checkout (and of the main checkout in a
  linked worktree). A path elsewhere is refused even when it looks like a run log, and so is a
  run directory or log file that is a symlink leading outside those locations.
- Contract change in 0.8.0: the harness names itself `oasis` in what it sets and prints.
  - Environment variables: the tools read `OASIS_PROJECT_ROOT`, `OASIS_ENTRYPOINT`,
    `OASIS_TOOLS_DIR` (project wrappers) and `OASIS_COMPOSE_LOCK_TIMEOUT` (tests) first, and
    the legacy `ODOO19_*` name when the `OASIS_*` one is unset or empty. The entry point and
    the project wrappers set both names with the same value. Errors name `OASIS_PROJECT_ROOT`.
    The variables that pass only between `test-module --compact` and the run it starts are now
    `OASIS_RUN_RESULT` and `OASIS_REUSE_RESULT`, without a legacy name.
  - Logs: with `[tooling].logs`, compact runs go to `<logs>/<main|slug>/run-*` instead of
    `<logs>/odoo19/<main|slug>/run-*`; existing directories are never moved or deleted, and
    `oasis_test_summary` accepts the run logs of both layouts. Without `[tooling].logs` nothing
    changes (`dev/logs/odoo19/`).
  - Texts: no message, help or usage says "Odoo 19" (`Unsupported oasis command: <name>`,
    `oasis tools are not installed: <path>`), and help or messages that tell you to run a
    command name the invoked entry point (`oasis gc --apply`, or `odoo19 gc --apply` through
    the alias), as does the `start` banner.
  - Gentle Shell: the extension is `pi/extensions/oasis.ts`; the prompt section and its tag are
    `oasis` and the status message type is `oasis-status`.
  - Unchanged: the install directory `~/.agents/skills/odoo19`, the `odoo19-*` skill names, the
    `odoo19` alias, the `odoo19_*` tool aliases, `/odoo19`, the legacy profile name
    `.odoo19-agent.toml`, and every option and exit code.

### Fixed

- `test_shared_conf` (and the port tests of `test_runtime_state`) no longer fail when another
  process's loopback connection takes the port after the configured one: the tests choose their
  configured ports outside the kernel's ephemeral port range.

## [0.7.1] - 2026-11-21

### Fixed

- `xmlid-info` left a whole line out of `referenced by` when it contained `inherit_id`. Only the
  inherit_id reference of a data file is left out now: a `groups` or other reference on the same
  line, and Python that assigns `inherit_id`, are listed.

## [0.7.0] - 2026-11-20

Query tools for views and XML ids, read from source like `model-info`.

### Added

- `view-info <model> [--type <tag>] [--module <technical>]`: the views of a model with the
  views that extend them, their type, XML id, file and line.
- `xmlid-info <module>.<name>`: where an XML id is defined, its fields, the views that extend
  it and the files that reference it.
- Agent tools `oasis_view_info` and `oasis_xmlid_info`, in the overlay of both subagents: run
  `/oasis setup` to refresh an installed overlay.

### Fixed

- A database existence probe that fails now ends the command with `Cannot check whether
  database <name> exists.` instead of looking like a missing database (`module-status` reported
  `database_state=missing`, `update-module` "does not exist", and `test-module --reuse` reset
  the working database).

### Changed

- Prompt section: three tool lines are shorter so the section stays compact with two more tools.

## [0.6.0] - 2026-11-20

Faster test iteration, and a harness that takes the Odoo series from the configuration. Odoo
19.0 remains the only supported series.

### Added

- `test-module --reuse`: keeps a working test database between runs (the explicit database,
  else `tooling.test_database`, else `<test_prefix>[<slug>_]<module>`). When it exists with the
  module installed, the run updates the module and runs the tests instead of installing it in a
  new database; `--compact` adds `database_lifecycle=reused mode=<install|update>`.
  `oasis_test_module` takes `reuse`. Without `--reuse` nothing changes. A run that cannot read
  the module state stops without touching the database.
- Capability `test_class_filter`, and `python3 -I -B tools/odoo_versions.py <version> <key>` to
  read one capability from a shell tool. `test-module --only` asks it.

### Changed

- The Gentle Shell layer names the project's Odoo series from its configuration: the prompt
  section and `/oasis` status start with `Odoo <series> project` (`Odoo project` when the
  configuration cannot be read) instead of a fixed `Odoo 19` / `odoo19 project:`; the prompt
  names the matching `odoo<major>-*` skills; tool labels, descriptions and messages say `Odoo`.
- Internal: the tools no longer write the series. The release and runtime checks,
  `check-environment` and `lint-module` take it from the configuration (`ODOO_VERSION`); their
  output for 19.0 is unchanged. A test fails when a tool names the series outside the
  capability table.

## [0.5.0] - 2026-11-20

Day-to-day operation: narrower test runs, compact updates and the migration plan for agents.
Additions only; no existing command, option, output or guard changes meaning.

### Added

- `test-module --only <Class[.method]>`: runs one test class of the module, or one method of it
  (`--test-tags /<module>:<Class>[.<method>]`). The module is still installed first.
  `oasis_test_module` takes `only` and says so when it matched no test.
- `update-module --compact`: keeps the log on disk and prints the exit code and the log paths.
- `oasis_update_module` (agent tool): updates a module in an existing managed database and
  returns errors and grouped warnings only. The subagent overlay gives it to the worker, not to
  the read-only verify agent: run `/oasis setup` to refresh an installed overlay.
- `migrate --plan`: prints the plan and can never apply (`--plan` with `--apply` is a usage
  error). The bash guard lets an agent run exactly that form, optionally with `--workspace` and
  a literal absolute path; every other form of `migrate` stays user-run.

### Fixed

- Bash guard: `setsid`, `stdbuf`, `ionice` and `doas` are wrappers, so a blocked program or a
  heredoc reader behind them is detected.

## [0.4.2] - 2026-11-20

Follow-ups of the Gentle Shell audit and of the v0.4.1 reviews. No contract changes.

### Fixed

- Bash guard, false blocks: a heredoc body is checked only when a command on its opening line
  runs what it reads, so `git add . && git commit -F - <<'EOF'` or a quoted word such as
  `"fix ssh"` no longer makes a message that mentions `psql` or `dropdb` a command.
- Bash guard, coverage restored: comments after `;`, `&&`, `|` or `(` no longer hide a later
  substitution, `#` after an escaped space is not a comment, and heredocs are checked when their
  reader is on a continued line, after a trailing pipe, behind `docker exec`, or is `ksh`,
  `mksh`, `ash`, `fish`, `csh` or `tcsh`.
- The prompt section names only the `oasis_*` tools the session has; a session with none (a
  subagent without the overlay) is pointed to the `oasis` CLI.

### Changed

- The agent may ask the user-run commands for their help: `migrate` and `worktree-init` with
  `--help` or `-h` as the single argument are no longer blocked. Every other form stays user-run.
- README and release steps: install the Gentle Shell package from the release tag instead of a
  local checkout.
- Internal: the `/oasis` subcommands have one table for completion, usage, description and
  dispatch; the test heartbeat is a tested helper.

## [0.4.1] - 2026-11-19

Operational fixes from an audit of the Gentle Shell layer.

### Added

- `oasis_test_summary` (agent tool): the summary of a compact test run started in the
  background, from the text `test-module --compact` printed; it reads only the run logs that
  output names. The subagent overlay lists it: run `/oasis setup` to refresh an installed one.
- `oasis_test_module` reports the elapsed time every 15 seconds while the suite runs.
- `/oasis` completes its subcommands (`setup`, `doctor`, `migrate`, `worktree`).

### Fixed

- The bash guard no longer blocks text bash would not run: substitutions inside single
  quotes and heredoc bodies written to a file (commit messages, pull request bodies and
  generated scripts that mention `psql`, `dropdb`, `odoo-bin` or the user-run commands). A
  heredoc fed to a shell and substitutions in double quotes stay blocked.

### Changed

- The six `odoo19-*` skills follow the Gentle Shell skill style guide more closely: decision
  gates are tables, each skill says when not to use it and which sibling applies, and long
  rules moved to local references (`test-targets.md`, `checkout-resources.md`,
  `operation-selection.md`) without losing content. Skill names and triggers are unchanged.

## [0.4.0] - 2026-11-19

Location and version independence: one `oasis-workspace.toml` per project instead of a
profile per checkout, a path-free `odoo.conf`, a per-version capability table, the neutral
`oasis` name (with `odoo19` aliases), `oasis doctor` and `oasis migrate`.

### Fixed

- `oasis migrate --apply` undoes its changes on SIGTERM or SIGHUP, and rewrites `odoo.conf`
  last, so a process killed earlier leaves a conf that still names its paths.
- A batch `start --stop-after-init` excludes an explicit `--http-port` from the second free
  port only when it is a valid port (1-65535); any other value still reaches Odoo as given.
- `gc` stops (exit 2) when a linked worktree's `oasis-checkout.toml` is untrusted or
  invalid, instead of guessing that worktree's slug from its folder.

### Added

- Test summary control line `log: <lines> lines, <errors> errors, <warnings> warnings`, with
  uncapped counts for checking the summary against the full logs.
- `oasis-workspace.toml`, one per project at its root: a checkout without
  `.odoo19-agent.toml` (`--project`, or the git top level of the Gentle Shell session
  directory) reads the nearest one above it, at any depth; a directory with a profile on the
  way ends the search. It requires `workspace_version = 1` and `odoo_version = '19.0'`, and its
  `[tooling]` table takes the profile's keys and guards except the derived `version` and
  `python_version`. Paths resolve from the workspace file's directory, `addons_paths` from each
  checkout. A checkout with its own profile is read exactly as before.
- Optional `oasis-checkout.toml` in a workspace checkout: it may set only
  `[tooling].checkout_slug` and `[tooling].environment`; any other key is refused.
- `tools/config.py` appends `WORKSPACE_ROOT` (empty for a profile) after `LOGS_DIR`.
- `worktree-init` in a workspace (main checkout without a profile) only runs
  `git worktree add` and prints `workspace: <dir>`.
- The `odoo19` entry point, the `odoo19_*` tools, the prompt context and `/odoo19` accept a
  checkout without a profile below a workspace file.
- Example `odoo19-environment/assets/oasis-workspace.example.toml`.
- `tools/odoo_versions.py`: one capability table per Odoo series (only `19.0`: Python 3.10 to
  3.14, PostgreSQL 13, `--gevent-port`, demo-off `--without-demo`, `--test-tags` implies
  `--stop-after-init`); the supported `odoo_version` values come from it.
- `tools/config.py` appends `ODOO_VERSION`, `ODOO_SECOND_PORT_OPTION`, `ODOO_DEMO_OFF_ARGS`,
  `ENVIRONMENT_NAME` and `PYTHON_VERSION` after `WORKSPACE_ROOT`, for a profile too; the
  previous assignments are unchanged.
- Named environments in a workspace: `[environments.<name>]` with `path` and `python` (within
  the series' range) instead of `[tooling].environment`; a checkout uses `default` unless its
  `oasis-checkout.toml` sets `[tooling].environment` to another name.
- Workspace trust: `oasis-workspace.toml` and `oasis-checkout.toml` are read only when the
  file and its directory are owned by the current user or root and are not group- or
  other-writable; otherwise `Refusing untrusted workspace file <file>: <reason>.`
- In workspace mode, `init-dev-database` reads `[development]` and `lint-module` reads
  `lint_rcfile` (resolved from the workspace file's directory) from the workspace file, and
  `gc` takes another worktree's slug from its `oasis-checkout.toml`.
- Gentle Shell project detection compares real paths (a symlinked session directory resolves
  to the checkout root) and retries a failed git top-level lookup instead of caching it.
- Optional `[tooling].data_dir` (profile and workspace): every Odoo launch gets
  `--data-dir=<path>`, and disposable runs and `gc --apply` remove filestores under it instead
  of the `odoo.conf` `data_dir`. `tools/config.py` appends `DATA_DIR` (empty when absent) after
  `PYTHON_VERSION`.
- Path-free `odoo.conf`: without an `addons_path`, every Odoo launch of the main checkout and
  linked worktrees gets `--addons-path=<enterprise>,<addon roots>,<community>/addons`;
  `Cannot compose --addons-path: <path> contains a comma.` stops a root with a comma.
- `runtime_state.py ephemeral-port` accepts ports to exclude.
- New public command `oasis doctor` (also `odoo19 doctor`, and `/oasis doctor` or `/odoo19
  doctor` in Gentle Shell, with no agent tool): a read-only check of the environment contract
  (configuration, git 2.31 or newer, docker and `docker compose version`, flock, `/proc`, the
  environment's Python, the Odoo source release, odoo.conf, the compose file's top-level `name:`,
  the env file, the logs and data directories, the HTTP port). It prints one
  `PASS|WARN|FAIL <check>[=<value>]` line per check and `doctor_failures=<n>`, exits 1 when
  `n > 0`, never starts services, connects to a database or prints file contents.
- New public command `oasis migrate [--workspace <dir>] [--apply]` (also `odoo19 migrate`), user-run:
  converts the agreeing `.odoo19-agent.toml` of every checkout of the repository into one
  `oasis-workspace.toml` (0600; paths relative to it, `addons_paths` per checkout) and an
  `oasis-checkout.toml` for each `checkout_slug`, removes `addons_path` and `data_dir` from
  `odoo.conf` (`data_dir` moves to `[tooling].data_dir`; the original is kept as
  `odoo.conf.bak-<stamp>`, 0600), rewrites `lock.sha256` relative to its directory with the same
  hashes, and renames each profile to `.odoo19-agent.toml.bak-<stamp>`. Without `--apply` it only
  prints the plan. With it, every checkout must load the same configuration and Odoo addons path
  and data directory as before; otherwise every change is undone (exit 1). Disagreeing profiles,
  a `--workspace` that is not above every checkout and an existing workspace file are refused
  (exit 2). A second run prints `nothing to migrate: <checkout> has no .odoo19-agent.toml`.
- `/oasis migrate` (and `/odoo19 migrate`) in Gentle Shell: shows the plan and runs
  `migrate --apply` after confirmation. The bash guard blocks agents from running `migrate`
  through `oasis` or `odoo19` or its tool script, the dry run included.

### Changed

- `check-environment` (`dependency_locks`) and `bootstrap` check `lock.sha256` from its own
  directory first, then from the project root as before, so a lock whose entries are relative to
  its directory passes; a legacy lock keeps passing.
- Test runs (`test-module`, the tests phase of `verify-module`) and `start --stop-after-init`
  also get a free second port (`--gevent-port=<port>` on 19.0, distinct from the free
  `--http-port`), so HttpCase tests never collide with a running server's second port; an
  explicit one is passed to `start` as given.
- An `odoo.conf` without `addons_path` used to give `-c <odoo.conf>` alone (Odoo's default
  addons path); it now gets the composed `--addons-path`. With an `addons_path` and without
  `[tooling].data_dir`, command lines are unchanged.

- The demo-off option of `test-module`, `install-module` (and so `verify-module`) and
  `init-dev-database` now comes from the capability table (`ODOO_DEMO_OFF_ARGS`); it is
  unchanged on 19.0 (`--without-demo`).
- `start` passes and recognizes the second server port through `ODOO_SECOND_PORT_OPTION`
  (`--gevent-port` on 19.0); its command lines are unchanged.
- `require_runtime` compares the interpreter with `PYTHON_VERSION` (3.12 for a profile).
- Renamed to oasis: the entry point is `oasis` (installed next to `odoo19`), the Gentle Shell
  tools are `oasis_test_module`, `oasis_find_module`, `oasis_model_info`,
  `oasis_module_status`, `oasis_check_environment` and `oasis_lint_module`, and the command
  is `/oasis` (`setup`, `worktree <feature> <branch>`). Aliases are kept: `odoo19` runs the
  same dispatcher (identical commands, options, exit codes and output; help and usage name
  the program invoked), `/odoo19` runs the same handler, and the `odoo19_*` tools stay
  registered with the same implementation but are never activated by the layer. The overlay
  template names the `oasis_*` tools, so an installed overlay is reported as outdated until
  `/oasis setup` runs again. The prompt context and the bash guard's messages name `oasis`;
  the guard also blocks `oasis ... worktree-init`. The install directory and the `odoo19-*`
  skill names are unchanged.
- Contract change in 0.4.0: the entry point is `oasis`, the Gentle Shell tools are `oasis_*`
  and the command is `/oasis`. `odoo19` (identical commands, options, exit codes and output),
  `/odoo19` and the inactive `odoo19_*` tools stay as aliases; the install directory
  `~/.agents/skills/odoo19` and the `odoo19-*` skill names are unchanged. Run `/oasis setup` to
  move the subagent overlay to the `oasis_*` names.

## [0.3.0] - 2026-11-18

Several checkouts of one project side by side: shared configuration, a server and port per
checkout, disposable test databases and `/odoo19 worktree` to create a worktree.

### Added

- `odoo19 --project <checkout> worktree-init <feature> <branch> [--dry-run]`: creates the
  linked worktree `<main folder>-<feature>` next to the main checkout (existing local branch,
  tracked `origin/<branch>`, or a new branch from the main checkout's `HEAD`) and prepares it:
  copies the untracked profile, links the untracked and ignored entries of `dev/`, copies
  `dev/odoo.conf` (0600) with the worktree root in `addons_path` and without `db_name`, creates
  an own `dev/runtime`, and links the profile's `env_file`. User-run only.
- `/odoo19 worktree <feature> <branch>` in Gentle Shell: shows the dry-run plan and runs
  `worktree-init` after confirmation. The bash guard blocks agents from running
  `worktree-init` in every session.
- Shared `odoo.conf` for every checkout: in a linked worktree, the commands that start Odoo
  (`test-module`, `verify-module`, `install-module`, `update-module`, `odoo-shell`, `start`,
  `init-dev-database`) pass `--addons-path=<value>` after `-c`. The value is the conf's
  `addons_path` (read with `tools/odoo_addons_path.py`; no other option is read or printed),
  with each item at or under the main checkout's root moved to the worktree's root. The main
  checkout and projects outside git keep the same command line. In a linked worktree, an
  `odoo.conf` that cannot be parsed stops those commands with exit 2 before Odoo starts.
- `worktree-init --resume`: an existing folder that is a worktree of this repository on the
  requested branch gets only its missing items (`kept existing <path>` for the others).
- Optional `[tooling].logs` (a path relative to the checkout): `--compact` runs of
  `test-module` and `verify-module` and the browser evidence of test runs go to
  `<logs>/odoo19/<checkout>/run-*` (`main` for the main checkout, the slug for a linked
  worktree), so checkouts need no `dev/` directory. A run directory that resolves outside
  `<logs>` is refused with `Compact logs must remain inside the configured logs directory.`
  `tools/config.py` reports it as a new last line `LOGS_DIR` (empty without the key), and
  `worktree-init` checks that a shared layout's copied profile resolves it to the same
  directory. Without the key, logs stay under `dev/logs/odoo19` as before.
- Per-checkout Odoo server: `start` records its pid and HTTP port in
  `${XDG_RUNTIME_DIR:-/tmp}/oasis-<uid>/<sha256(checkout)[:16]>/server.json` (0700, outside
  the repository; `tools/runtime_state.py`) and refuses a second server for the same checkout.
  The main checkout uses the `http_port` of `odoo.conf` (8069 when absent) and refuses a busy
  one; a linked worktree takes the first free port from `http_port + 1` (up to `+ 50`) and a
  free `--gevent-port` after `gevent_port`; an explicit `-p`/`--http-port` wins. `start`
  passes `--http-port=<port>` after the configuration options and prints
  `odoo19 start: http://localhost:<port> (pid <pid>)` to stderr. A port that cannot be bound
  for another reason than being in use stops `start` with `Cannot bind port <port>: <reason>.`
  (exit 2). A record stays live for 10 s after `started_at` while its pid exists (the window
  before Odoo is exec'd), then only while the process is the Odoo launch
  (`<python> <odoo-bin> ...`, where `<python>` starts with `python` or is the profile's python
  that `start` records in `server.json`, realpaths compared); a stale record is removed only
  if the file is unchanged.
- `start ... --stop-after-init` is a batch run: it skips the server and port checks, writes no
  record and passes a free `--http-port=<port>` (an explicit port is passed as given), so it
  runs while this checkout's server serves. Database guards still apply.
- `status` starts with `server: running pid <pid> port <port>` or `server: stopped`
  (`server: unknown (<reason>)` when the runtime state cannot be read, the reason taken from
  its stderr; warnings of a successful read go to stderr unchanged; `compose ps` still runs);
  `/odoo19` shows `server: running on port <port> (pid <pid>)` or `server: stopped`
  (`runtime_state.py show <checkout>`, no service or database access).
- `test-module` and the tests phase of `verify-module` (also with `--compact`) pass
  `--http-port=<free port>` to the Odoo test process, so test runs never collide with a
  running server ("Port ... is in use by another program").
- `odoo19 --project <checkout> gc [--apply] [--all-checkouts]` (new public command): lists
  the disposable test databases of this checkout's namespace that no live run holds
  (`orphan <name>` lines and `orphans=<n>`) and changes nothing; `--apply` closes their
  sessions, drops them and removes their filestores and stale run locks (`dropped <name>`).
  A failed drop prints `failed <name>` on stderr and the next orphan is still dropped; the run
  ends with `dropped=<n>` and `failed=<m>` and exits 1 when `m` is not 0. The main checkout's
  namespace excludes its existing linked worktrees';
  `--all-checkouts` lists every slug of the test prefix (dropping other namespaces is refused
  in a checkout with a slug). Development databases, test databases without the run suffix
  and the configured `test_database` are never touched. No agent tool runs it.
- `odoo19_test_module` reports `database_lifecycle=disposable dropped=<yes|no>` on its result
  line for disposable runs.

### Changed

- `stop` (contract change) stops only this checkout's Odoo server (SIGTERM, up to 20 s);
  without one it prints `No Odoo server running for this checkout.` and exits 0. It used to
  stop every Compose service. `stop --database` stops the database service, and only when no
  other checkout has a live server; otherwise it exits 2 and lists those checkouts and ports.
- `test-module` and `verify-module` (contract change) without an explicit database and
  without `[tooling].test_database` run on a new disposable database
  `<test_prefix>[<slug>_]<module>_r<6 hex>` (shortened with a hash of the module to fit 56
  bytes; `verify-module` adds its `_update` sibling) instead of resetting and reusing
  `<test_prefix>[<slug>_]<module>`. Each run creates its run lock in the checkout's runtime
  state directory exclusively (`O_EXCL`, 0600, fsynced) before creating the database: an
  existing lock of that name, live or stale, exits 2 with
  `Disposable test database is locked: <name>` and touches neither the lock nor the
  database. It refuses a name that already exists, treats the database as its own once
  `createdb` succeeded (after a failed `createdb`, a database of that name that exists now
  and that no other live run of the user holds a lock of is the run's own and is dropped,
  `Cannot create disposable test database <name>; it was created anyway and is dropped.`;
  otherwise it drops nothing, removes only the run's lock and reports
  `Cannot create disposable test database <name>; it was not dropped.`; both exit non-zero),
  and always drops the database, its `<data_dir>/filestore/<name>` directory and the lock at
  the end: on success, failure, SIGINT and SIGTERM. With `--compact` only, both commands print
  `database_lifecycle=disposable dropped=<yes|no>` (`test-module` after `phase=tests ...`,
  from the result the run itself writes to `database_lifecycle` in its log directory;
  `verify-module` as its last line). An explicit or configured database keeps the
  reset-and-reuse behaviour; pass `<test_prefix><module>` explicitly to keep the previous
  default.
- Names ending in `_r<6 hex>` (optionally `_update`) are reserved for disposable runs
  (contract change): `test-module`, `verify-module` (explicit or configured `test_database`),
  `create-database`, `install-module`, `update-module`, `odoo-shell`, `start -d`/`--database`
  and `init-dev-database` refuse them with exit 2 and
  `Database names ending in _r<6 hex> are reserved for disposable runs: <name>` before
  anything runs. `drop-database`, `module-status` and `gc` still accept them.
- Checkout identity fails closed when git fails inside a repository (git missing, a 5 s
  timeout, a non-zero exit or unexpected output): with a `.git` file at or above the project
  root (a linked worktree) every command exits 2 with
  `Cannot determine the checkout identity: git failed in a linked worktree; check git or set [tooling].checkout_slug.`
  unless `checkout_slug` is set (then kind `linked` with that slug and an empty
  `CHECKOUT_MAIN_ROOT`; commands that start Odoo refuse a shared `odoo.conf` they cannot move
  to the worktree); with a `.git` directory every command exits 2 with
  `Cannot determine the checkout identity: git failed (<reason>).` Before, both were treated
  as a project outside git (kind `none`), which dropped a linked worktree's slug and
  namespace guard. Without any `.git` (searched like git, honouring
  `GIT_CEILING_DIRECTORIES`) the kind is still `none`.
- `start` in the main checkout refuses a busy `http_port` with
  `Port <port> is in use; pass --http-port or stop the other server.` before anything runs,
  and reads `http_port`, `gevent_port` and `http_interface` (only those) from `odoo.conf`.

- `worktree-init` with a shared configuration directory (the profile's `config`, `env_file`,
  `compose` and `requirements` all outside the checkouts) copies only the profile, after
  checking that its paths resolve to the same files from the new folder. It links nothing and
  writes no `odoo.conf` or `dev/`. Other layouts keep the previous behaviour. The README
  recommends the shared layout (`<project>/codigo/<checkouts>`, `<project>/config/`,
  `<project>/data/`).
- Contract change in 0.3.0: `stop` used to stop every Compose service; use `stop --database`
  for PostgreSQL.
- Contract change in 0.3.0: `test-module` and `verify-module` without an explicit or configured
  test database used to reset and reuse `<test_prefix>[<slug>_]<module>` (and `..._update`);
  they now run on disposable databases dropped at the end of each run. Pass that name
  explicitly, or set `test_database`, to keep a reusable destination. Names ending in
  `_r<6 hex>` (optionally `_update`) are now reserved for disposable runs and refused by the
  commands that create or reuse a database. New public command: `gc`.

### Fixed

- Two checkouts that share a compose file no longer race when they start the database
  service at the same moment (the second `compose up` failed with Docker's container name
  conflict): `compose up` now runs under an exclusive `flock` of a per-compose-file lock in
  the user's runtime directory, waiting at most 120 s (`Timed out waiting for another
  checkout to start the database service.`, exit 1). Without `flock` it warns and runs
  unlocked.
- A disposable run never drops a database when `createdb` reports that the name already
  exists (created by something without a run lock); `verify-module` no longer loses a signal
  that arrives right after its locks are taken.
- `status` no longer stops before the server line and `compose ps` when `TMPDIR` is missing
  or not writable: it captures the runtime state read without a temporary file.
- `verify-module` no longer leaks a run lock when SIGINT or SIGTERM arrives between writing a
  lock and recording it: the signal is deferred until the lock is recorded, then the run
  removes its locks and exits 130 or 143.
- `worktree-init` from a linked worktree, when the main checkout's profile (the one that
  gets copied) lacks `config`, `env_file`, `compose` or `requirements` or is not valid TOML,
  refuses with `<profile> does not set [tooling].<key>; prepare the worktree by hand.` or
  `Invalid tooling configuration: <profile>` instead of a message that did not name the file.
- `init-dev-database` in a linked worktree checks the `odoo.conf` it would pass to Odoo before
  any password prompt or database service call: an `odoo.conf` that cannot be parsed exits 2
  with `Cannot read addons_path from <path>: invalid configuration file.` (and a shared one
  that cannot be moved without git with `Cannot move the addons_path of <path> ...`), like
  the other commands that start Odoo. Before, it asked for every password, started the
  database service and then failed with exit 1 and a generic message.

### Known limitations

- Server liveness reads `/proc`: per-checkout servers work on Linux only.
- Simultaneous `start` runs may probe and pick the same free port; start them one at a time.
- Disposable runs and `gc` read `/proc` for run-lock liveness (Linux only). SIGKILL leaves a
  disposable database behind for `gc`. A SIGTERM sent only to `verify-module` (not to its
  process group) takes effect when the phase in progress ends. A run killed after taking its
  lock but before its database existed leaves a lock that `gc` does not remove (it acts on
  existing databases); that random name stays locked. Without an absolute
  `data_dir` in `odoo.conf` filestores are not removed. With `--compact`, a SIGTERM sent only
  to the outer `test-module` process ends it without the summary; the run it started still
  finishes and drops its database.
- Only `-p`, `--http-port <port>` and `--http-port=<port>` are recognized as explicit ports;
  abbreviations such as `--http-p` reach Odoo but are not checked or recorded.

## [0.2.0] - 2026-11-17

Linked git worktrees get their own databases: one checkout no longer steps on another.

### Added

- Checkout identity: `tools/config.py` also emits `CHECKOUT_KIND` (`main`, `linked`, `none`)
  and `CHECKOUT_SLUG`, derived read-only from git; a linked worktree's slug comes from its
  directory name (`corpus-cafe-07.1` -> `07_1`). Optional `[tooling].checkout_slug` overrides
  it. `/odoo19` shows a `checkout:` line.
- `update-module --help` and `odoo-shell --help` describe their database guards.
- `/odoo19 setup`: after confirmation, installs or updates the subagent overlay
  `pi/agent-overlays/oasis.json` as `agent-overlays.d/oasis.json` in the Gentle AI config
  home (`GENTLE_PI_CONFIG_HOME` or `~/.gentle-shell/gentle-ai`), adding the six `odoo19_*`
  tools to the `gentle-ai-worker` and `gentle-ai-verify` subagents; it does nothing when the
  overlay is up to date (see the README, Subagents).
- Session notice: in an Odoo project, oasis reminds the user once per session to run
  `/odoo19 setup` when the overlay is missing or outdated.

### Changed

- Per-checkout database names: in a checkout with a slug (a linked worktree, or any checkout
  with `[tooling].checkout_slug`) the slug goes right after the managed prefix in every
  default: `install-module` uses `<dev_prefix><slug>_<module>`, `test-module` and
  `verify-module` use `<test_prefix><slug>_<module>` and its `_update` sibling, and a
  configured `test_database` becomes `<test_prefix><slug>_<rest>` (still at most 56 bytes).
  Database arguments must use that checkout namespace. The main checkout keeps its names.
- `install-module` (with or without `--with-demo`), `update-module`, `odoo-shell` and `start`
  with `-d`/`--database` now require a managed `<dev_prefix>`/`<test_prefix>` database name;
  every database name is limited to 63 bytes, and a `verify-module` test database with an
  `_update` sibling to 56 bytes.
- `update-module` and `odoo-shell` no longer create a missing database: they exit 2 with
  `Database <name> does not exist; create it with install-module or create-database.`
- The six `odoo19_*` tools are only active in Odoo projects: they are registered inactive and
  activated at session start when `.odoo19-agent.toml` is found at or above the working
  directory, so other projects pay no tokens for them. `/odoo19` stays available everywhere.

### Fixed

- `test-module --compact` in a linked worktree whose `dev/logs` links to the main checkout:
  `tools/config.py` also emits `CHECKOUT_MAIN_ROOT`, and compact runs in a linked worktree
  accept a log directory inside the main checkout's `dev/logs/odoo19`. Every other location outside the project
  is still refused.
- Browser evidence (`chrome_logs`, screenshots, videos) of `test-module` in a linked worktree
  whose `dev/logs` links to the main checkout is now copied there instead of being refused:
  `tools/common.sh` exports `CHECKOUT_KIND` and `CHECKOUT_MAIN_ROOT` to the evidence helper.

### Known limitations

- A linked worktree needs a link to the main checkout's environment file at the profile's
  `env_file` path, created by the user (agents may not create or read environment files);
  `worktree-init` is planned for 0.3.0.
- `start` without `-d`/`--database` uses the `db_name` and `--db-filter` of the project's
  `odoo.conf`; keep `db_name` out of a linked worktree's `odoo.conf`.
- Slugs are matched as prefixes: a slug that is the start of another (`wt`, `wt_1`) can reach
  the other checkout's databases.
- Checkout detection needs git 2.31 or newer; without it a worktree is treated as outside
  git and keeps the main checkout's names.
- Linked worktrees still share the HTTP port and the Compose stack (planned for 0.3.0).

## [0.1.0] - 2026-11-16

First tagged release: one project checkout per Odoo project.

### Added

- Agent-agnostic core: the `odoo19` entry point, guarded `tools/`, the six `odoo19-*` skills,
  project wrapper templates and docs.
- `install.sh` installs the committed HEAD into `~/.agents/skills/odoo19`, keeps the previous
  install as a backup and records the installed commit and version in `.oasis-install.json`.
- `odoo19 model-info <model>`: static summary of an Odoo model (definition, extensions,
  fields, overrides, methods) from the Odoo source and the project addons, without starting
  Odoo or touching a database.
- Gentle Shell layer (Pi package): project detection with a compact prompt section, the tools
  `odoo19_test_module`, `odoo19_module_status`, `odoo19_check_environment`,
  `odoo19_lint_module`, `odoo19_find_module` and `odoo19_model_info`, and the `/odoo19`
  status command.
- `odoo19_test_module` returns the result line, stats, failures with traceback tails and
  grouped warnings instead of the full log; full logs stay under `dev/logs/odoo19`.
- In Odoo projects the layer blocks agent bash commands that run `odoo-bin`, `dropdb` or
  `psql` directly and points to the guarded commands.

### Known limitations

- One checkout per project: linked git worktrees share the test database, HTTP port and
  Compose stack of the main checkout. Do not run them at the same time.
- `update-module`, `odoo-shell`, `install-module` without demo and `start -d` accept database
  names outside the managed prefixes.
- The bash guard is a guard rail, not a sandbox: piping into a shell, scripts and `ssh` are
  not detected.

[Unreleased]: https://github.com/skhol3/oasis/compare/v0.38.0...HEAD
[0.38.0]: https://github.com/skhol3/oasis/releases/tag/v0.38.0
[0.37.0]: https://github.com/skhol3/oasis/releases/tag/v0.37.0
[0.36.0]: https://github.com/skhol3/oasis/releases/tag/v0.36.0
[0.35.0]: https://github.com/skhol3/oasis/releases/tag/v0.35.0
[0.34.0]: https://github.com/skhol3/oasis/releases/tag/v0.34.0
[0.33.0]: https://github.com/skhol3/oasis/releases/tag/v0.33.0
[0.32.0]: https://github.com/skhol3/oasis/releases/tag/v0.32.0
[0.31.0]: https://github.com/skhol3/oasis/releases/tag/v0.31.0
[0.30.0]: https://github.com/skhol3/oasis/releases/tag/v0.30.0
[0.29.0]: https://github.com/skhol3/oasis/releases/tag/v0.29.0
[0.28.0]: https://github.com/skhol3/oasis/releases/tag/v0.28.0
[0.27.0]: https://github.com/skhol3/oasis/releases/tag/v0.27.0
[0.26.0]: https://github.com/skhol3/oasis/releases/tag/v0.26.0
[0.25.0]: https://github.com/skhol3/oasis/releases/tag/v0.25.0
[0.24.0]: https://github.com/skhol3/oasis/releases/tag/v0.24.0
[0.23.0]: https://github.com/skhol3/oasis/releases/tag/v0.23.0
[0.22.2]: https://github.com/skhol3/oasis/releases/tag/v0.22.2
[0.22.1]: https://github.com/skhol3/oasis/releases/tag/v0.22.1
[0.22.0]: https://github.com/skhol3/oasis/releases/tag/v0.22.0
[0.21.0]: https://github.com/skhol3/oasis/releases/tag/v0.21.0
[0.20.0]: https://github.com/skhol3/oasis/releases/tag/v0.20.0
[0.19.0]: https://github.com/skhol3/oasis/releases/tag/v0.19.0
[0.18.0]: https://github.com/skhol3/oasis/releases/tag/v0.18.0
[0.17.0]: https://github.com/skhol3/oasis/releases/tag/v0.17.0
[0.16.0]: https://github.com/skhol3/oasis/releases/tag/v0.16.0
[0.15.1]: https://github.com/skhol3/oasis/releases/tag/v0.15.1
[0.15.0]: https://github.com/skhol3/oasis/releases/tag/v0.15.0
[0.14.0]: https://github.com/skhol3/oasis/releases/tag/v0.14.0
[0.13.0]: https://github.com/skhol3/oasis/releases/tag/v0.13.0
[0.12.0]: https://github.com/skhol3/oasis/releases/tag/v0.12.0
[0.11.0]: https://github.com/skhol3/oasis/releases/tag/v0.11.0
[0.10.1]: https://github.com/skhol3/oasis/releases/tag/v0.10.1
[0.10.0]: https://github.com/skhol3/oasis/releases/tag/v0.10.0
[0.9.0]: https://github.com/skhol3/oasis/releases/tag/v0.9.0
[0.8.0]: https://github.com/skhol3/oasis/releases/tag/v0.8.0
[0.7.1]: https://github.com/skhol3/oasis/releases/tag/v0.7.1
[0.7.0]: https://github.com/skhol3/oasis/releases/tag/v0.7.0
[0.6.0]: https://github.com/skhol3/oasis/releases/tag/v0.6.0
[0.5.0]: https://github.com/skhol3/oasis/releases/tag/v0.5.0
[0.4.2]: https://github.com/skhol3/oasis/releases/tag/v0.4.2
[0.4.1]: https://github.com/skhol3/oasis/releases/tag/v0.4.1
[0.4.0]: https://github.com/skhol3/oasis/releases/tag/v0.4.0
[0.3.0]: https://github.com/skhol3/oasis/releases/tag/v0.3.0
[0.2.0]: https://github.com/skhol3/oasis/releases/tag/v0.2.0
[0.1.0]: https://github.com/skhol3/oasis/releases/tag/v0.1.0
