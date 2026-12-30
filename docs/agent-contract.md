# Agent contract

oasis is a deterministic toolkit for any coding agent, not a harness: a harness is the agent loop (model calls, tool
execution, context, permissions, sessions, UI), such as Pi with Gentle Shell, Claude Code or Codex. oasis gives the
agent guarded commands, skills and this contract; an adapter (the Gentle Shell layer, `pi/`, and since v0.35.0 the
[Claude Code plugin](claude-code.md), `claude/`) brings oasis into one harness. What oasis guarantees depends on the harness ([Guarantee levels](#guarantee-levels)). One policy table in the core, `tools/policy.py`, lists every operation, its
tier and the reason; docs, skills, messages and any harness guard follow it. Read it as JSON:

```bash
~/.agents/skills/oasis/oasis policy --json
```

It runs anywhere, also before a workspace file exists. The output holds `version`, `tiers` (what
each tier means), `harness` (what a harness does with each tier for its agent: `allow`, `ask`,
`deny`) and `operations`, one object per row with `operation`, `tier`, `kind` (`oasis` command,
`program` outside oasis, or `action`), `reason`, `example` (a command line of that operation, `null`
for an action) and `confirm` (what `--confirm` takes, `null` when the command takes none), and
`commands`, an object from each command of the entry point to what it does in one line (the summary
`oasis --help`, and `oasis help`, print after their command list).

## Names

Every surface names the command it runs, with the name of the CLI command (`oasis <name>`):

| Surface | Name | Example |
| --- | --- | --- |
| CLI | `oasis <name>` | `oasis create-worktree` |
| Gentle Shell command | `/oasis <name>` | `/oasis create-worktree` |
| Gentle Shell tool | `oasis_<name with _>`, with its option when it runs one form | `oasis_doctor_environment` (`doctor --environment`) |
| Menu entry | its label ends with the command in parentheses | *Check the environment (doctor --environment)* |

A new surface (the TUI, another harness adapter) follows the same rule. A renamed command keeps its old name for one
version as an alias with the same behaviour and exit codes, its help saying it is the old name, and a README contract
note (`worktree-init` and `/oasis worktree` for `create-worktree` in v0.32.0, gone in v0.33.0).

## Guarantee levels

1. **Any agent that runs `oasis`**: the database prefix guards (a command uses only its checkout's
   `<prefix><slug>_` databases, `tools/common.sh` `require_managed_database_name`; `adopt-database`, Tier B, renames
   one from outside into it), `--confirm <exact name>` on every
   Tier B command, and no workflow needs a secret. The agent can pass `--confirm` by itself, and nothing stops it from
   running `odoo-bin`, `psql` or `dropdb` around oasis.
2. **A harness with an oasis adapter** (the Gentle Shell layer, `pi/`; Claude Code with the oasis plugin, `claude/`,
   since v0.35.0): level 1, and in an Odoo project raw `odoo-bin`, `psql` and `dropdb` are blocked and a Tier B
   command or a setting-file edit asks a person (`pi/lib/destructive.ts`; in Claude Code its permission prompt, in
   every permission mode), unless `[tooling].agent_destructive` says `deny` or `allow`; a session with no dialog
   refuses it. Both adapters take the decision from `oasis guard check` and have no rules of their own. A guard rail,
   not a sandbox (see below). Install the Claude Code plugin with `claude plugin marketplace add skhol3/oasis#<tag>`
   and `claude plugin install oasis@oasis`, update it at a new tag, and turn it off with
   `claude plugin disable oasis@oasis` ([Claude Code plugin](claude-code.md)).
3. **A harness without one** (Claude Code without the plugin, Codex, ...): level 1 only. A Tier B command runs with
   `--confirm` alone; nothing asks a person.

## What enforces a tier

A tier classifies an operation; an adapter applies it to its agent. The CLI enforces `--confirm` and the prefix guards,
which an agent can satisfy by itself; only an adapter asks a person or denies an operation to the agent:

| Tier | What the CLI does | What an adapter does (`harness`) |
| --- | --- | --- |
| A | runs it | lets the agent run it (`allow`) |
| B | runs it only with `--confirm <exact name>`; without it, prints the plan or the refusal and changes nothing | asks a person before the agent runs it, with or without its `--confirm` (`ask`) |
| C | `menu` and `tui` need a terminal; `odoo-bin`, `dropdb` and `psql` are not oasis commands | denies it to the agent (`deny`) |

- `--confirm` marks a deliberate step and names exactly what changes. It is no guarantee: an agent that passes it
  runs the command.
- The Gentle Shell guard applies the tiers ([Bash guard](bash-guard.md)), and `[tooling].agent_destructive` is its one
  switch: `ask` (the default) shows the person a dialog before every Tier B oasis command, whether or not the line
  has its `--confirm`, `deny` refuses it to the agent, `allow`
  runs it with no person confirming it, in headless and subagent sessions too (a change to a setting file still asks).
- In a harness without an adapter (level 3), or in a mode that skips permission prompts, nothing asks: an agent that passes `--confirm` runs
  a Tier B command. A project that needs a person in the loop sets that up in its harness.
- The guard is a guard rail, not a sandbox: a command piped into a shell (`... | sh`), an alias, and a tool's Python
  file called directly (`python3 tools/trash.py ...`) are not classified ([What it does not
  catch](bash-guard.md#what-it-does-not-catch)).

## Tiers

- **A**: reversible or rebuildable: a harness lets the agent run it.
- **B**: data loss or hard to undo: a harness asks a person before the agent runs it.
- **C**: only a person does it: a harness denies it to the agent.

Changing a tier is a contract change: a decision, a note in the README and in the changelog.

## Tier B in the CLI: `--confirm <exact name>`

Every Tier B oasis command runs only with `--confirm` naming exactly what it changes (`confirm` in the JSON):

| Command | `--confirm` |
| --- | --- |
| `drop-database <name> [--terminate]` | the database name |
| `trash empty [--older-than <days>]` (since v0.25.0; before, `gc --apply --trash`) | the project root (`--project`); without `--confirm` it only lists the expired entries |
| `create-worktree <feature> <branch> [--path <dir>]` | the worktree path the plan names (`worktree: <path>`) |
| `recreate-postgres-volume` | the compose project (the top-level `name:` of the compose file, `compose_project=<name>` in the plan); see [The database account](setup.md#the-database-account) |
| `stop --postgres` | the compose project, as `recreate-postgres-volume` takes it |
| `adopt-database <old> [<new name or suffix>] [--terminate]` | the old database name |
| `copy-database <source> <target> [--terminate]` | the target database name (the new copy) |

The rule: `--confirm` repeats what the operation changes. Each `--help` of a command that takes `--confirm`
(the commands above and `create-database`) says which value with its placeholder, and each refusal with the exact
value, on the line `--confirm repeats what the operation changes: <value> (<what it names>).`

Without it, or with another value, the command changes nothing, exits 2 and names the exact
command to run, then says what `--confirm` repeats, for example:

```text
ERROR: drop-database moves shop_dev_old and its filestore to the trash (Tier B: it needs explicit confirmation); nothing changed. Run: oasis --project /work/shop drop-database shop_dev_old --confirm shop_dev_old
--confirm repeats what the operation changes: shop_dev_old (the database it moves to the trash).
```

What each line names: `drop-database` the database it moves to the trash, `adopt-database` the database it renames,
`copy-database` the new database it creates, `create-database` the database it creates, `trash empty` the project
whose expired trash entries empty drops, `stop --postgres` the compose project whose database service --postgres
stops, `recreate-postgres-volume` the compose project whose volume it deletes, `create-worktree` the worktree it
creates.

`--confirm` records explicit intent: the agent relays the plan, the person agrees, then the command runs with
`--confirm`. It is no guarantee against an agent that adds it by itself (see [What enforces a
tier](#what-enforces-a-tier)). `create-worktree --dry-run` and resuming an existing worktree need none.

Decision (v0.25.0): `create-database` is Tier A, reversing the Tier B of v0.20.0: the agent creates a database by
itself, with the name and kind of the user's intent, because a new database in the checkout's own namespace
overwrites nothing and `drop-database` moves it to the trash. `--confirm <database>` is no longer required (given,
it must still name the database); `drop-database`, `copy-database` and `adopt-database` stay Tier B.
`create-database` is the one command that creates a database, through Odoo's own database creation ([The plan of a
new database](dev-database.md#the-plan-of-a-new-database)). `install-module` installs into an
existing database only (Tier A): a missing one exits 2 naming `create-database --plan` before Odoo starts,
which would create it, and so do `start` and `restart` for the database they would open (`-d`, else
`odoo.conf`'s `db_name`). `create-database` was named `init-dev-database` before v0.20.0 (that name is gone, no
alias); the `create-database <name>` of earlier versions, which created an empty PostgreSQL database, is gone
(README). The
disposable databases of `test-module` and `verify-module`, and their kept test database (`--reuse`,
the section's `test_database`), stay Tier A: they are part of testing.

Decision (v0.16.0): `stop --postgres` stays Tier B. It stops the database service every checkout
shares, which ends the sessions of a running server on that database (the command already refuses
while another checkout's server runs). (It was `stop --database` until v0.25.0, which refuses that option like any
unknown one.)

Decision (v0.25.0): `stop --postgres` takes `--confirm <compose project>`, like `recreate-postgres-volume`: before,
it took none and only the Gentle Shell dialog confirmed it. Without it, or with another value, it exits 2, names the
exact command and the service keeps running; a compose file without a top-level `name:`, or a
`COMPOSE_PROJECT_NAME` that selects another compose project, is refused the same way. The refusal while another
checkout's server runs comes first. The rows `create a branch` and `type a password` left the table: no command or
guard enforced them.

## The table

<!-- Generated by `python3 -B tools/policy.py --markdown`; tests/test_policy.py checks it. -->
| Operation | Tier | Why | `--confirm` |
| --- | --- | --- | --- |
| `setup` | A | prints the plan of the configuration; changes nothing |  |
| `setup --apply` | A | creates only the missing configuration; rebuildable |  |
| `create-database --plan` | A | prints the questions of a new database (its name, dev, test or both, module, demo data, language and country) and, once answered, the dry run and the command of each database; changes nothing |  |
| `create-database --dry-run` | A | prints the database it would create, its kind, module, demo data, language and country; changes nothing |  |
| `create-database` | A | creates a dev or test database of this checkout's namespace with role accounts through Odoo, the one oasis command that creates a database; drop-database moves it to the trash |  |
| `start` | A | starts this checkout's Odoo server |  |
| `restart` | A | restarts this checkout's Odoo server |  |
| `stop` | A | stops this checkout's Odoo server; start runs it again |  |
| `status` | A | reads and reports; changes nothing |  |
| `start-postgres` | A | starts the database service (PostgreSQL) every checkout shares, as every database command does; names no env file |  |
| `stop --postgres` | B | stops the database service every checkout shares, ending the sessions of a server on it | compose project |
| `install-module` | A | installs a module in an existing managed database; it never creates one (create-database does) |  |
| `update-module` | A | updates a module in a managed database |  |
| `export-translations` | A | writes a module's .pot or .po files from a managed database where it is installed; git restores them |  |
| `load-translations` | A | loads a module's .po file into a managed database, overwriting its terms, as update-module changes it |  |
| `test-module` | A | runs tests on a disposable database dropped afterwards, or on an explicit or configured test database it resets and keeps |  |
| `verify-module` | A | tests a module, then installs and updates it on a second database: disposable databases dropped afterwards, or explicit or configured test databases it resets and keeps |  |
| `lint-module` | A | reads and reports; changes nothing |  |
| `scaffold` | A | creates a new module with Odoo's own template in an addons path of this checkout; refused when its directory exists |  |
| `odoo-shell` | A | an Odoo shell on a managed database |  |
| `list-databases` | A | reads and reports; changes nothing |  |
| `module-state` | A | reads and reports; changes nothing |  |
| `find-module` | A | reads source; changes nothing |  |
| `model-info` | A | reads source; changes nothing |  |
| `module-info` | A | reads source; changes nothing |  |
| `view-info` | A | reads source; changes nothing |  |
| `xmlid-info` | A | reads source; changes nothing |  |
| `doctor` | A | reads and reports; changes nothing |  |
| `doctor --environment` | A | checks the environment, the Odoo runtime and the database service; reads and reports, changes nothing |  |
| `policy` | A | prints this policy table; changes nothing |  |
| `prune-test-databases` | A | lists leftover disposable test databases; changes nothing |  |
| `prune-test-databases --apply` | A | drops disposable test databases no live run holds; rebuildable |  |
| `drop-database` | B | takes a database (and its filestore) out of use; only trash restore brings it back | database name |
| `adopt-database` | B | renames a database made before oasis, outside every known checkout's namespace, and its filestore into this checkout's namespace (without --confirm it prints the plan); whatever used the old name no longer finds it | old database name |
| `copy-database` | B | copies a database of this checkout and its filestore into a new database of this checkout's namespace (without --confirm it prints the plan); writes a database and a filestore (drop-database moves the copy to the trash) | target database name |
| `recreate-postgres-volume` | B | runs docker compose down -v for the compose project (-p), which removes its containers and networks, every named volume of its compose file and every anonymous volume of its containers (every database of its PostgreSQL), then starts the service again | compose project |
| `trash` | A | lists the trash; trash restore brings an entry back |  |
| `trash empty` | A | lists the expired trash entries; changes nothing |  |
| `trash empty --confirm` | B | drops the expired trash entries for good | project root |
| `create-worktree --dry-run` | A | prints the worktree plan; changes nothing |  |
| `create-worktree` | B | adds a git worktree and, when it does not exist, a new branch | worktree path |
| `guard check` | A | classifies a shell command for a harness guard and prints its decision (allow, ask or deny); runs nothing, changes nothing |  |
| `menu` | C | the interactive menu for a person at a terminal; agents run the commands it lists |  |
| `tui` | C | the terminal interface for a person; agents run the commands it runs |  |
| `odoo-bin` | C | in an Odoo project it bypasses the database prefix guards: use the oasis commands |  |
| `dropdb` | C | in an Odoo project it bypasses the database prefix guards: use drop-database |  |
| `psql` | C | in an Odoo project it bypasses the database prefix guards: use the oasis commands |  |
| edit a setting file | B | the files that hold [tooling].agent_destructive, a checkout's oasis-checkout.toml and the machine file (setup copies its Odoo source paths into a converted workspace file) change the agent's own permission, a database namespace or the Odoo source |  |

## Harnesses

An adapter takes its tiers from this table. The Gentle Shell layer reads it from
`pi/lib/policy.generated.ts`, generated by `python3 -B tools/policy.py --typescript`; a test fails when
that module drifts from the table, and another runs every `example` through the guard. Tier A runs,
Tier B waits for the user's confirmation in a dialog (`[tooling].agent_destructive` can make it
`deny` or `allow`), Tier C is blocked; see [Bash guard](bash-guard.md). It asks for a Tier B command whether or not
the line has its `--confirm`: one without it that the user approves only prints its plan or its refusal.

The Claude Code plugin (since v0.35.0, [Claude Code plugin](claude-code.md)) is a PreToolUse hook,
`claude/hook.py`, that takes every decision from `oasis guard check` (`--edit` for the Edit, Write, MultiEdit and
NotebookEdit tools): a `deny` is Claude Code's `deny` with the core's reason, an `ask` is Claude Code's `ask` in every
permission mode, and an `allow` prints nothing, so Claude Code's own permission flow applies (the guard never grants
what Claude Code would not). Any failure blocks the call (exit 2, and `"onFailure": "block"` on its hook entries).

## oasis guard check

`oasis guard check` (since v0.34.0, Tier A) is the decision an adapter's guard applies to a shell command its agent is
about to run, from the core: the policy table, the classifier (`tools/guard_bash.py`, with its strict scanner
`tools/guard_scan.py`) and the project facts
(`tools/guard.py`), with the rules of [Bash guard](bash-guard.md). It runs nothing, changes nothing, needs no database
and works from any directory, also outside an Odoo project.

```bash
oasis guard check [--cwd <absolute directory>] [--scratch-dir <absolute directory>] (<command> | -)
```

Input:

- `<command>`: the command text as the agent wrote it, one argument (a text that starts with `-` comes after `--`), or
  `-` to read it from standard input as it is (nothing stripped: a trailing line break is part of it).
- `--cwd`: the directory the command runs in, absolute (default: the current directory). The project is the one of
  that directory, found as the guard always did: the checkout at or below the nearest `oasis-workspace.toml` (its git
  top level), or a linked worktree whose main checkout has one; none outside them. Its `[tooling].agent_destructive`
  is read through `tools/config.py`, and so is the setting of every project the command targets (`--project`, a
  literal `cd`, `OASIS_PROJECT_ROOT=`). The entry point's own `--project` is not read by `guard`: it is checked like
  for any command and changes nothing.
- `--scratch-dir`: the harness's temporary directory, given only when its user started it with
  `OASIS_SCRATCH_ALLOW=1` ([Scratch projects](bash-guard.md#scratch-projects)); never from the agent.
- The home directory (`HOME`), `XDG_CONFIG_HOME` (the machine file) and `CDPATH` come from the environment.

Output: one JSON object on one line on stdout, exit 0 whatever the decision; a usage error prints the usage line on
stderr and exits 2, with nothing on stdout. A command it cannot read (not UTF-8 text) or classify (an internal error) is a `deny` naming `oasis guard check`, never an allow or a crash; an adapter that gets no JSON line denies too. Since v0.36.0 a line it cannot read with certainty is a `deny` too, with `note` and `operation` null and a reason that names `oasis guard check`, what it could not read and how to rewrite the line: a command word with an expansion (`$CMD`, `p?ql`, `$(...)`) the line does not tell, in any case (one that expands only before its last `/` is judged by its literal last part: `$S/skills/oasis/oasis drop-database x` asks; a variable assigned once on the line is read as its value, both ways when the assignment may not have run; the reason says how to rewrite the word: written out, or assigned literally on the line), and a shell or `source` that runs commands the text does not show, or a construct its reader does not read, when the line names something the guard protects ([What it cannot read](bash-guard.md#what-it-cannot-read)). A line already denied for another reason keeps that reason.

| Key | Value |
| --- | --- |
| `decision` | `allow` (the agent runs it), `ask` (a person confirms each of `asks` first, in order) or `deny` (the agent may not run it) |
| `reason` | Why, in one sentence; for `deny`, the message to give the agent |
| `operation` | The policy row that decided (`drop-database`, `psql`, `edit a setting file`, ...), `null` for a plain `allow` |
| `program`, `programs` | The first denied program or Tier C command on the line (`null` when none) and all of them, in order; outside an Odoo project `odoo-bin`, `dropdb` and `psql` are listed but allowed |
| `asks` | The Tier B operations of the line, in order: `command` (the operation, `edit` for a setting file), `database` (drop-database's literal name, else `null`), `project` (the target: absent for the session's own, `null` when the text does not tell it), `file` (a setting file), and what a confirmation shows: `label`, `answer` (what the person types: the database name or `yes`), `why` (a setting file's note), `nothing` and `user` (how a refusal ends: `nothing ran`/`run it`, `nothing changed`/`make the change`) |
| `note` | What decided an `allow` or `deny` of a Tier B line, as the guard records it: `agent_destructive = allow`, `agent_destructive = deny`, `database name not literal`, `OASIS_SCRATCH_ALLOW = 1`; else `null` |

A harness that cannot ask a person (a subagent, a headless run) treats `ask` as a refusal. Example:

```bash
oasis guard check --cwd /work/shop 'oasis --project /work/shop drop-database shop_dev_old'
```

```json
{"decision": "ask", "reason": "drop-database shop_dev_old is Tier B in the oasis policy: a person confirms it first", "operation": "drop-database", "program": null, "programs": [], "asks": [{"command": "drop-database", "database": "shop_dev_old", "project": "/work/shop", "operation": "drop-database", "label": "drop-database shop_dev_old", "answer": "shop_dev_old", "why": "", "nothing": "nothing ran", "user": "run it"}], "note": null}
```

It runs on every agent shell call: about 65 ms through the entry point (v0.34.0, measured on a laptop).

### An edit or write: `--edit`

```bash
oasis guard check [--cwd <absolute directory>] [--scratch-dir <absolute directory>] --edit <absolute path>
```

`--edit <absolute path>` (since v0.35.0, Tier A) is the decision on an agent's file edit or write of that path (an
editor tool, not a shell command) from a session in `--cwd`, with the same output: the rules of a bash write to it
([The setting files](bash-guard.md#the-setting-files)). A path that reaches a setting file (an `oasis-workspace.toml`
in the session's directory or above it, the workspace file a linked worktree reads, a checkout's `oasis-checkout.toml`
at its root, the machine file; as written, normalized, or as its real path through a link) is an `ask` with one
`asks` entry (`command` `edit`, its `file`, `operation` `edit a setting file`); the session project's
`[tooling].agent_destructive = "deny"` makes it a `deny` (note `agent_destructive = deny`), and `allow` never covers
it. Any other path is a plain `allow`. `--scratch-dir` changes no edit. The path must be absolute: an adapter
resolves a relative one (from the session's directory, `~`, a harness's own prefix) first; a relative or missing path
is a usage error (the usage line above on stderr, exit 2). A path that is not UTF-8 text, or one the guard cannot
judge (an internal error), is a `deny` naming `oasis guard check`.

```bash
oasis guard check --cwd /work/shop/addons --edit /work/shop/oasis-workspace.toml
```

```json
{"decision": "ask", "reason": "editing /work/shop/oasis-workspace.toml is Tier B in the oasis policy: a person confirms it first", "operation": "edit a setting file", "program": null, "programs": [], "asks": [{"command": "edit", "file": "/work/shop/oasis-workspace.toml", "operation": "edit a setting file", "label": "editing /work/shop/oasis-workspace.toml", "answer": "yes", "why": " (it holds [tooling].agent_destructive)", "nothing": "nothing changed", "user": "make the change"}], "note": null}
```
