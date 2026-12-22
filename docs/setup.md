# Setting up a checkout with oasis setup

`oasis setup` configures a checkout for oasis in one command: clone the repository, read the plan,
apply it, then run `doctor`. It infers what it can, asks only what it cannot, keeps everything that
already exists and creates only the missing pieces. The whole flow, from a clone to a development
database, where each value lives and what setup does for you by hand are in
[Setting up a new workspace](new-workspace.md).

```bash
cd /path/to/a/checkout && oasis setup --plan   # the plan; nothing changes
oasis setup --apply                            # in the same checkout: creates the missing pieces
oasis doctor
```

`oasis` is on the PATH through the `~/.local/bin/oasis` link of `./install.sh` (since v0.22.1,
[Install or update](install.md#the-oasis-link-on-the-path)); without it, run `~/.agents/skills/oasis/oasis`.
`--project`, instead of `cd`, takes an absolute path only.

```text
oasis [--project <checkout>] setup [--series <x.y>] [--community <dir>] [--enterprise <dir> | --no-enterprise]
                                   [--workspace <dir>] [--name <name>] [--exception <module>]... [--environment <path>]
                                   [--answer <id>=<value>]... [--answers <file.json>] [--apply | --plan [--json]]
```

- [Plan and apply](#plan-and-apply): what is printed, what changes, exit status.
- [What it infers and what it asks](#what-it-infers-and-what-it-asks): the checkout, the series, the source.
- [Questions and answers](#questions-and-answers): flags, `--answer`, `--answers <file.json>`, open questions.
- [The plan as JSON](#the-plan-as-json): `--plan --json` for an agent.
- [What it creates and what it keeps](#what-it-creates-and-what-it-keeps): every file and directory.
- [Another Odoo series](#another-odoo-series): a checkout of a series the workspace file has no section for.
- [Converting to workspace_version 3](#converting-to-workspace_version-3): a version 1 or 2 file rewritten, nothing
  moved: the only plan setup offers for one (v0.22.0).
- [Writing workspace_version 3](#writing-workspace_version-3): a new workspace or series with every path asked, the
  only format setup writes (v0.22.0).
- [The database account](#the-database-account): the generated account, one file, read by the service and Odoo.
- [Next steps](#next-steps): what is left for you, the environment included (setup never creates it).
- [oasis setup and /oasis setup](#oasis-setup-and-oasis-setup): two different commands.

## Plan and apply

- Without `--apply` it prints the plan and changes nothing; the plan ends with
  `dry run: nothing changed; run with --apply to set up`. `--plan` asks for the plan explicitly and
  can never apply: with `--apply` it is a usage error (exit 2), like `--enterprise` with
  `--no-enterprise`. Options are never abbreviated.
- The plan names the checkout, the series, the source and the workspace with where each came from
  (`from the module manifests`, `from --community`, `from --answer community`, `answered`), then one
  line per piece: `create <path>` for a missing one, `kept <path>` for an existing one. The new
  workspace file, the section added to one, or the converted file is shown in full, indented; the other files
  by a summary line. Since v0.22.0 setup writes no machine file (`~/.config/oasis/config.toml`) and reads one only to
  [convert](#converting-to-workspace_version-3) a version 1 or 2 file: the Odoo source is a path of the section. No password is ever printed: the plan names the generated account by its user name
  (`ODOO_DB_USER oasis_<name> and a generated ODOO_DB_PASSWORD, unless <env file> is created first with
  ODOO_DB_USER and ODOO_DB_PASSWORD set (setup then keeps them)`; [The database account](#the-database-account)).
- With `--apply` it prints the same plan, creates the files (each one exclusively, so an existing
  file is never replaced), checks that the checkout loads its configuration
  (`verified: <checkout> loads its configuration from <workspace file>`) and prints the
  [next steps](#next-steps). When the configuration does not load, every file it wrote is removed again
  and it exits 1 with `ERROR: Verification failed (...); every change was undone.`
- It never creates, syncs or changes the Python environment, never chooses a Python and compiles no lock
  (v0.22.0): the environment is the user's ([The environment](#an-existing-environment)).
- When nothing is missing it prints the `kept` lines and `nothing to set up: run oasis --project
  <checkout> doctor` (exit 0). Refusals exit 2 with `ERROR: <reason>` and change nothing.
- `setup` and `setup --apply` are Tier A in the [agent contract](agent-contract.md): an agent runs
  them alone, since `--apply` creates only what is missing.

## What it infers and what it asks

- The checkout: `--project`, else the git top level of the current directory (the current
  directory outside git). A linked worktree without a workspace file is refused
  (`<worktree> is a linked worktree of <main>: run oasis setup in the main checkout.`): set up the
  main checkout, and its worktrees then find the workspace file through git.
- The series: `--series`, else the version prefix of the module manifests directly in the checkout
  or one directory below it (`19.0.1.0.0` gives `19.0`), else a question (the machine file no longer
  gives one, v0.22.0). Manifests of several series, or of one oasis does not support, are refused.
  Versions are read as the series guard reads them: only `<series>.x.y.z` of a supported series or one
  that looks like an Odoo release (`<major>.0`, major 8 to 99) counts, so `1.0` or `1.2.3.4.5` says
  nothing. A configuration whose modules declare another series than its own, an existing one or one
  `--series` asks for, is refused before anything is written (a new one before any question; see
  [Workspace file](workspace-file.md#discovery-precedence-and-versions)).
- The Odoo source of a new section: `--community <dir>` (an absolute directory whose `odoo/release.py`
  declares the series) and `--enterprise <dir>` or `--no-enterprise`, else the questions `community`
  (recommended: a source found near the checkout, never chosen without an answer) and `enterprise` (no
  recommended answer: `none` or a path). Both are written in the section
  ([Writing workspace_version 3](#writing-workspace_version-3)).
- The project name, which gives the database prefixes `<name>_dev_` and `<name>_test_` and the compose
  project: the checkout's directory name, lower-cased, or `--name` (2 to 20 lowercase letters,
  digits or underscores, starting with a letter).
- The Python environment of a new workspace or a new [series section](#another-odoo-series): the question
  `environment` (`--environment <path>`), a path recommended at its place in the layout
  ([The environment](#an-existing-environment)). Without a terminal and without an answer the recommended
  path is written, as for `workspace` and `development` (v0.25.0; from v0.20.0 to v0.24.0 it stayed an open
  question); setup never creates the environment.
- The `[development]` table of a new workspace (v0.16.0), which `create-database` needs: the question
  `development`, `create-database needs a [development] table in <workspace file>: add one with
  administrator_login = 'admin' (its password: Odoo's default, or ODOO_ADMIN_PASSWORD of the env file)?`,
  answered `add` (recommended) or `none` with `--answer development=<add|none>` or on a terminal (Enter:
  `add`). Without a terminal and without an answer, `add` applies. `add` writes the table before the
  series section, below a comment; `none` leaves it out and the [next steps](#next-steps) name the lines to
  add. An existing workspace is never asked (an answer is refused as one setup does not use).
- Questions are asked only when standard input and standard error are a terminal (never with `--json`).
  Otherwise a missing answer is an [open question](#questions-and-answers) that names its flag, for
  example `Odoo Community source for 19.0 (absolute path). Answer with --community <dir> (no recommended
  answer).` or `Odoo Enterprise source for 19.0 (absolute path, or none). Answer with --enterprise <dir> |
  --no-enterprise (no recommended answer).`: the plan lists it and `--apply` refuses with it (exit 2).
- Every question comes before any change, with or without `--apply`. End of input (Ctrl-D) at a question
  refuses like a missing answer (exit 2); Ctrl-C stops with `ERROR: Interrupted at a question: nothing
  changed.` (exit 130). Either way nothing is written.

## Questions and answers

No command needs a terminal (v0.16.0): every question setup asks on one has a flag, and every
question has an id that `--answer <id>=<value>` (repeatable) or `--answers <file.json>` answers:

| Id | Answer | Same as |
| --- | --- | --- |
| `series` | `<x.y>` | `--series <x.y>` |
| `community` | an absolute directory | `--community <dir>` |
| `enterprise` | an absolute directory, or `none` | `--enterprise <dir>`, `--no-enterprise` |
| `environment` | a path, relative to the workspace directory or absolute: an existing environment, or where you will create one | `--environment <path>` ([The environment](#an-existing-environment)); without a terminal, the recommended path (v0.25.0) |
| `workspace` | the project folder or the clone (the options it lists) | `--workspace <dir>` ([Where the files go](#where-the-files-go)) |
| `series_exceptions` | `add` or `no` | [Modules of another series](#modules-of-another-series) |
| `development` | `add` or `none` | [What it infers and what it asks](#what-it-infers-and-what-it-asks) (a new workspace) |
| `workspace_version` | `3` | Taken and changes nothing since v0.22.0 for a new workspace, a new section or a version 1 or 2 file: version 3 is the only format setup writes ([Writing workspace_version 3](#writing-workspace_version-3)) and the conversion the only plan of a version 1 or 2 file ([Converting to workspace_version 3](#converting-to-workspace_version-3)); on a version 3 file with no section to add, the answer is refused: `<file> is already workspace_version 3: setup converts only versions 1 and 2.`; any other answer is refused |
| `config`, `env_file`, `compose`, `logs`, `data_dir` | a path, relative to the workspace directory or absolute | [Writing workspace_version 3](#writing-workspace_version-3); without a terminal, the recommended path (v0.25.0) |
| `addons_paths` | paths relative to each checkout, separated by commas | [Writing workspace_version 3](#writing-workspace_version-3); without a terminal, the checkout's addon roots (v0.25.0) |
| `db_port` | a port number (1 to 65535) no other series of the workspace uses | Asked only when docker could not be checked ([One port for odoo.conf and the compose file](#one-port-for-odooconf-and-the-compose-file)); answered otherwise, it is refused as not asked |

```json
{"community": "/srv/odoo/19.0/community", "enterprise": "none", "environment": "/srv/envs/shop-19"}
```

- The file is one JSON object of ids and text answers; anything else, an unknown id, or an answer given
  twice (by a flag and by an answer) is refused (exit 2) and changes nothing. An answer to a question that
  does not arise is not used.
- Without a terminal and without an answer, each question is one of three kinds:
  - Applied: setup takes the recommended answer, and it never blocks `--apply`. These are `workspace`,
    `development` (a new workspace gets its `[development]` table, v0.16.0) and, since v0.25.0, the paths of a
    new section (`config`, `env_file`, `compose`, `addons_paths`, `logs`, `data_dir`) and `environment` (from
    v0.20.0 to v0.24.0 those seven stayed open). The plan shows each value (the section it writes) and
    `--plan --json` gives the origin `recommended (no terminal)`; `--answer <id>=<value>`, `--answers` or the
    flag changes one.
  - Open: the plan goes on (it shows what the recommended answer would create, or no Enterprise source for
    `enterprise`) and `--apply` refuses. These are `community` when setup found a source near the checkout (its
    recommended answer, never taken alone), `enterprise` (no recommended answer), `series_exceptions` (asked only
    when modules declare another series) and `db_port` (asked only when docker could not be checked).
  - Ending the plan: the plan stops there, after listing every question met, and `--apply` refuses with its
    message. These are `community` when no source was found near the checkout, and `series` when the module
    manifests do not declare one.

  A new clone of one series therefore blocks `--apply` only on `community` and `enterprise` (and `series` when
  the manifests do not say it). With open questions the plan prints the lines it has, then `open question <id>:
  <what it needs and the flag that answers it>` and `nothing changed: answer the open questions above
  (docs/setup.md#questions-and-answers), then run with --apply to set up` (exit 0); `--apply` refuses with one
  `ERROR: open question <id>: ...` line per open question, then `ERROR: nothing changed: answer the open
  questions, then run oasis setup --apply again.` (exit 2).
- v0.22.0 removed the answers `environment=create`, `python` and its flag `--python`, `python_ldap`,
  `requirement:<name>` and `requirements` (setup neither asks nor writes the requirements key), and the flag
  `--config-dir` (it adopted a series folder of a version 1 or 2 file, which setup now converts first): an unknown
  question, `--python` or `--config-dir` is refused (exit 2), and `environment=create`
  gets `Invalid answer create for environment: setup never creates an environment (v0.22.0); answer the path
  of an existing environment, or of the one you will create with your own tool.`
- `create-database` needs no terminal either: on one it asks each password with the echo off (Enter
  generates one), otherwise it generates them ([Development database](dev-database.md)).

## The plan as JSON

`oasis setup --plan --json` (or `setup --json`) prints the plan as one JSON object on one line and
changes nothing; it never asks, and `--json` with `--apply` is a usage error. The human plan without
`--json` is unchanged. A refusal is still `ERROR: <reason>` on stderr with nothing on stdout (exit 2).
An example, formatted:

```json
{"format": "oasis-setup-plan", "version": 1, "checkout": "/w/shop", "complete": true, "ready_to_apply": true,
 "inferred": {"checkout": {"value": "/w/shop", "origin": "main"},
              "workspace": {"value": "/w/shop", "origin": "new"},
              "series": {"value": "15.0", "origin": "from the module manifests"},
              "community": {"value": "/srv/odoo/15.0", "origin": "from --community"},
              "enterprise": {"value": null, "origin": "from --no-enterprise"},
              "name": {"value": "shop", "origin": "from the checkout name"},
              "db_port": {"value": 5433, "origin": "a free port"},
              "environment": {"value": "/w/shop/.oasis/venv/15.0", "origin": "recommended (no terminal)"}},
 "changes": [{"kind": "mkdir", "path": "/w/shop/.oasis", "summary": "create the directory /w/shop/.oasis/"},
             {"kind": "create", "path": "/w/shop/.oasis/config/15.0/odoo.conf",
              "summary": "create /w/shop/.oasis/config/15.0/odoo.conf (mode 0600): path-free; db_port 5433; db_user and db_password empty"}],
 "questions": [{"id": "config", "text": "The odoo.conf of Odoo 15.0: a path relative to /w/shop, or absolute",
                "options": [{"value": ".oasis/config/15.0/odoo.conf", "label": "the recommended layout"}],
                "recommended": ".oasis/config/15.0/odoo.conf", "flag": "--answer config=<path>",
                "answer": ".oasis/config/15.0/odoo.conf", "origin": "from --answer"},
               {"id": "environment",
                "text": "The Python environment of Odoo 15.0: an existing one (a directory with pyvenv.cfg) or where you will create it; a path relative to /w/shop, or absolute",
                "options": [{"value": ".oasis/venv/15.0", "label": "the recommended layout"}], "recommended": ".oasis/venv/15.0",
                "flag": "--environment <path>", "answer": ".oasis/venv/15.0", "origin": "recommended (no terminal)"}],
 "open": [],
 "lines": ["checkout: /w/shop (main)", "series: 15.0 (from the module manifests)", "..."]}
```

| Key | Value |
| --- | --- |
| `format`, `version` | `oasis-setup-plan` and `1`; keys are only ever added within a version. |
| `checkout` | The checkout setup plans for. |
| `complete` | `false` when the plan stopped at a question it cannot go on without; `changes` is then empty. |
| `ready_to_apply` | `complete` and no open question: `--apply` with the same flags and answers would run. |
| `inferred` | Each value setup found, with its `origin`: `checkout` (`main`, `linked`, `outside git`), `workspace` (its directory; `new` or `existing`), `series`, `community`, `enterprise` (`null`: none), `name` (a new workspace), `db_port` (`a free port`, `from <odoo.conf>`, `from <compose file>`; when docker could not be checked, the question `db_port`: `from --answer db_port`, `answered`, `open`) and `environment` (a new workspace or series section: `from --environment`, `from --answer environment`, `from --answers environment`, `answered`, `recommended (no terminal)` (`open` before v0.25.0); an existing configuration: `existing` or `missing`); `python` is no longer listed (v0.22.0). A plan that stopped lists what it found before. |
| `changes` | Every change `--apply` would make, in order: `kind` (`mkdir`, `create`, `extend` (appended), `fill` (account variables filled in), `edit` (lines removed), `convert` (the workspace file rewritten as version 3); since v0.22.0 never `compile` nor `environment`), `path`, and `summary` (its plan line). Never a value of the account. |
| `questions` | Every question the plan met: `id`, `text`, `options` (`value`, `label`), `recommended` (or `null`), `flag` (what answers it), and `answer` with its `origin` (`from --answer`, `from --answers`, `from --environment` or `from --answer environment` for the environment, `answered` on a terminal, `recommended (no terminal)` for `workspace`, `development`, the paths of a new section and `environment`), both `null` while it is open. |
| `open` | The ids of the open questions. |
| `lines` | The human plan, line by line (without the open questions, which are in `questions`). |

## What it creates and what it keeps

| Piece | When it is missing, setup creates |
| --- | --- |
| `oasis-workspace.toml` | `workspace_version = 3`, then `[development]` with `administrator_login = 'admin'` (unless the question `development` is answered `none`), then one `[series."<x.y>"]` section with every path answered ([Writing workspace_version 3](#writing-workspace_version-3)): `community` (and `enterprise`), the environment, `config`, `env_file`, `compose`, `addons_paths`, `db_service = 'db'`, the prefixes, `logs` and `data_dir`. Mode 0600. No machine file is written (v0.22.0). |
| `odoo.conf` | Path-free (no `addons_path`, no `data_dir`; see [Path-free odoo.conf](path-free-odoo-conf.md)): `db_host = 127.0.0.1`, the `db_port` of the compose file, `db_user` and `db_password` empty: Odoo gets the [database account](#the-database-account) of the environment file. Mode 0600. |
| Compose file | `name: oasis-<name>-<6 hex of the workspace directory>` and the PostgreSQL service (`postgres:<postgres_default>` of the series in `tools/odoo_versions.py`: `postgres:17` on 19.0, `postgres:16` on 20.0) with the variables oasis uses, published on `127.0.0.1` on the [port](#one-port-for-odooconf-and-the-compose-file) `odoo.conf` connects to. |
| Environment file | The [database account](#the-database-account): `ODOO_DB_USER=oasis_<name>` and a random `ODOO_DB_PASSWORD`, or the `db_user` and `db_password` a kept `odoo.conf` sets; mode 0600. The password is never printed. A kept environment file gets the account in the variables it leaves empty, every other byte kept; a kept `odoo.conf` whose account it holds loses those two lines ([The database account](#the-database-account)). |
| Requirements directory | Nothing (v0.22.0): setup neither asks nor writes the `requirements` key and creates no directory nor file for it; the ones that exist are left as they are, with no plan line. A section may set `requirements` yourself: `doctor --environment` then reads its `runtime.in` and `dev.in` ([Workspace file](workspace-file.md#one-section-per-series-workspace_version-3)). |
| Locks | Nothing (v0.22.0): setup compiles no lock. |
| Environment | Nothing (v0.22.0): the configuration names the [environment you give](#an-existing-environment), which you create with your own tool when it does not exist; setup never creates, syncs or changes it. |
| `logs`, `data_dir` | The directories (mode 0700). |

### One port for odoo.conf and the compose file

`odoo.conf`'s `db_port` and the port the compose file publishes to PostgreSQL's 5432 must be the same:

- Both missing: the first port from 5432 that is free on `127.0.0.1` and that no container docker knows
  publishes, running or not (v0.22.0: a stopped container, or one docker restarts later, keeps its port;
  `docker ps -aq` and `docker inspect` of their port bindings only). setup never starts docker: when its
  systemd socket would start it on demand while `docker.service` is down, or docker does not answer (or is
  not on PATH), the plan says `unchecked: PostgreSQL port <port> is free on 127.0.0.1, but <why>: a stopped
  container, or one docker starts later, may publish it; setup does not start docker: start it and run oasis
  --project <checkout> setup --plan again, or answer --answer db_port=<port>` and the port is the question
  `db_port`, recommended at that free port: open without a terminal (`--apply` refuses until it is
  answered), asked on one.

  Nor a port another workspace of this machine was given before its database service exists (v0.24.0: two
  workspaces set up one after the other, before either `setup-postgres` (now `start-postgres`), both got 5434 and
  the second service failed with `port is already allocated`). `setup --apply` records the port of each compose file it creates in
  `ports.json` of the machine's oasis state directory (the one of [install.sh](install.md): `$OASIS_STATE_DIR`,
  else `$XDG_STATE_HOME/oasis`, else `~/.local/state/oasis`; mode 0600), and a later setup skips a recorded port.
  A record counts only while its compose file exists and still publishes that port to 5432; otherwise it is
  ignored, and dropped when setup records the next one. A `ports.json` that cannot be read is ignored and
  replaced; when it cannot be written, `--apply` still succeeds and says so on stderr (`WARN: could not record
  port <port> of <compose file> in <ports.json> (<reason>): a later setup of another workspace may propose it`).
  The plan and its JSON are unchanged (`db_port` keeps the origin `a free port`), and a port you answer to the
  question `db_port` is written as given. Compose files created before v0.24.0 are not recorded: a workspace
  set up earlier whose database service never started can still share its port.
- Only `odoo.conf` exists: the new compose file publishes its `db_port` (5432, PostgreSQL's default, when it
  has none).
- Only the compose file exists: the new `odoo.conf` gets the port it publishes to 5432, read from a
  short-syntax entry such as `- '127.0.0.1:6001:5432'`, `- "6001:5432"` or `- 6001:5432/tcp` (no YAML
  parser: the long syntax, ranges and variables are not read). When no single such port is found, it gets
  a free port and the plan says `check <odoo.conf>: no port published to 5432 found in <compose file>; set
  db_port <port> to the port it publishes`.
- Both exist: both are kept; when they disagree the plan says `mismatch: <odoo.conf> connects to port <a>
  but <compose file> publishes <b>: make them the same`.

### Where the files go

- Without a workspace file, the workspace is the checkout itself: `oasis-workspace.toml` at its root
  and the recommended `config/<x.y>/`, `data/<x.y>/`, `logs/<x.y>/` and the environment `venv/<x.y>` under
  `<checkout>/.oasis/`. Both are added to the clone's `.git/info/exclude` (never to the tracked `.gitignore`),
  unless git already ignores them, so nothing new shows in `git status`. Every path is a question
  ([Writing workspace_version 3](#writing-workspace_version-3)): no directory layout is imposed.
- A clone at `<project>/code/<repo>` or `<project>/codigo/<repo>`, whose `<project>` holds none of
  `.git`, `oasis-checkout.toml`, `__manifest__.py` or `odoo-bin` (and is yours), is
  different: the question `workspace` recommends `<project>` and offers the clone. Without a terminal the
  recommended answer applies, so the workspace file goes to `<project>` and the recommended paths are
  `config/<x.y>/`, `data/<x.y>/`, `logs/<x.y>/` and `venv/<x.y>` there, and nothing is excluded in the clone; the plan says so
  (`workspace: <project> (new; the project folder above code/; --workspace <clone> keeps it in the
  clone)`). On a terminal Enter takes `<project>`, and typing the clone's path keeps the default.
  `--workspace <clone>` (or `--answer workspace=<clone>`) keeps the workspace in the clone.
- A workspace that setup created in the clone (`oasis-workspace.toml` at the checkout's root) moves with
  `--workspace <dir>` above the checkout (a version 1 or 2 file is [converted](#converting-to-workspace_version-3)
  first): the plan moves the file to `<dir>` (its relative paths outside
  `.oasis/` rewritten so they still resolve, listed in the plan line), `.oasis/` to `<dir>/.oasis/`
  whole (one rename, on the same file system), and removes `/oasis-workspace.toml` and `/.oasis/` from
  the clone's `.git/info/exclude`. `--apply` verifies that the checkout loads its configuration from
  the moved file; any failure undoes every change (`ERROR: Could not set up: <reason>; every change was
  undone.`). It is refused when `<dir>` already holds `oasis-workspace.toml` or `.oasis`, or when git
  tracks the workspace file (`Refusing to move <file>: git tracks it; move it yourself.`). Nothing else is
  created: run `setup` again to fill what is missing. The environment keeps working through its
  `bin/python`; its console scripts still name the old path, so recreate it if you use them.
- `--workspace <dir>` puts the workspace file in `<dir>` instead, an absolute existing directory at
  or above the checkout (`Refusing --workspace <dir>: it is not at or above the checkout <checkout>.`),
  with the recommended `config/<x.y>/`, `data/<x.y>/`, `logs/<x.y>/` and `venv/<x.y>` directly under it, as in the
  [example tree](new-workspace.md#the-example-tree), one possible layout. The directory must be yours and not writable by
  group or others ([Trust](workspace-file.md#trust)).
- With a workspace_version 3 file at or above the checkout (or found through git), that file is adopted: its
  paths decide where everything goes and only the missing pieces are created. The options that
  answer a new configuration (`--series`, `--name`, `--workspace` but for the move above, the source options,
  `--environment`, `--exception`) are then refused (`<option>: <checkout> is already configured
  by <file>; setup only fills what is missing.`). A checkout of another series than the file configures gets a
  section instead ([Another Odoo series](#another-odoo-series)), where `--series` may name that series;
  `--exception` applies only to a new section, and
  without a workspace file it is refused (`--exception: <checkout> has no workspace file; it only applies when
  setup adds a [series."<x.y>"] section to one.`). A version 1 or 2 file gets its
  [conversion](#converting-to-workspace_version-3), the only plan setup offers for it (v0.22.0).

## Modules of another series

In a new workspace or a new series section, modules whose manifest declares another series than the
checkout's are the question `series_exceptions` (v0.16.0): `The modules <module> (Odoo <x.y>), ... of
<checkout> declare another Odoo series than <series>: list them in series_exceptions under
[series."<series>"] in <workspace file>?`, answered `add` (recommended) or `no` with `--answer
series_exceptions=<add|no>` or on a terminal. Without an answer it is an open question: the plan shows what
`add` writes and `--apply` refuses. `add` writes `series_exceptions = [...]` in the new section; `no` refuses
with the series guard's message.

An existing section is never edited (v0.22.0): in a configured checkout such a module is refused by the
configuration, whose message names the `series_exceptions` to extend yourself. Since v0.22.0 neither that
refusal nor doctor's `module_series` fix names `setup --answer series_exceptions=add --apply` any more.

## The checkout slug of a long worktree name

A linked worktree whose directory name gives a slug over 20 characters (`Cannot derive a checkout slug
from the worktree directory name <name>: it gives <slug> (<n> characters), and a slug is 1 to 20
lowercase letters, digits or underscores, starting with a letter or digit; ...`) gets one from setup,
when it has no `checkout_slug`: the plan creates its `oasis-checkout.toml` with `[tooling]` and
`checkout_slug` cut to 20 characters (`create <worktree>/oasis-checkout.toml: checkout_slug <slug> (the
worktree directory name <name> gives <slug>, <n> characters; a slug has at most 20)`), with `_2`, `_3`,
... when another checkout of the repository already uses it. A checkout file without `[tooling]`
(only `odoo_version`) gets the table appended; one with `[tooling]` is never edited: refused, naming the
line to add.

## Another Odoo series

One workspace file holds [one section per series](workspace-file.md#one-section-per-series-workspace_version-3).
Run `setup` in a checkout of a series the file has no section for, and the plan appends that section and creates
that series' files, next to the other series and without touching them. A version 1 or 2 file is
[converted](#converting-to-workspace_version-3) first; since v0.22.0 setup no longer adopts a series folder, and
`--config-dir` is gone (a usage error):

- The checkout's series: `odoo_version` in its `oasis-checkout.toml`, else the series its module
  manifests declare, the modules of `--exception <module>` (repeatable) and of every section's
  `series_exceptions` left out. Manifests of several supported series are refused as before.
- The section is asked as a new workspace's is ([Writing workspace_version 3](#writing-workspace_version-3)): the
  sources and every path are questions recommended at the series' place in the layout (`config/15.0/odoo.conf`,
  `logs/15.0`, ...; under `.oasis/` when the workspace is the clone), the environment recommended at `venv/<x.y>`.
  The prefixes are `<name><major>_dev_` and `<name><major>_test_`, `<name>` from the first section's `dev_prefix`
  without its own major (`cc_dev_` gives `cc15_dev_`), `db_service` is `db`, and `series_exceptions` comes from
  `--exception` or the question below.
- A module of another series that is not an exception gets the question `series_exceptions`
  ([Modules of another series](#modules-of-another-series)); answered `no`, it is refused: `The module
  <module> declares Odoo 16.0 (version 16.0.2.0.2 in <manifest>), but <checkout> is an Odoo 15.0
  checkout: pass --exception <module> to list it in series_exceptions under [series."15.0"], or set its
  version to 15.0.x.y.z if it is an Odoo 15.0 module.`
- `--name` and `--workspace` are refused, and so is a `--series` other than the checkout's series. Since v0.22.2
  `--series <x.y>` naming the checkout's own series is taken: the plan is the one plain `setup --plan` gives (it
  said `--series: <checkout> is already configured by <file>; setup only fills what is missing.` before). In a
  checkout of a series that already has a section, `--series` keeps that refusal.
- The workspace file: `add [series."<x.y>"] to <file>:` shows the section, appended after a one-line
  comment; nothing else in the file changes. The result is checked before anything is written: it must parse to
  the same document plus the section, pass the workspace checks, and give every series it configured the same
  configuration. Otherwise it is refused (exit 2), for example `Cannot add [series."15.0"] to <file>: the result
  is not the same file with that section added; edit the file yourself.`
- The files that exist at the answered paths are kept (an earlier setup's `config/odoo-15/odoo.conf`, for
  example: answer `--answer config=config/odoo-15/odoo.conf`); setup creates only the missing ones
  ([What it creates](#what-it-creates-and-what-it-keeps)), with the series' values: the compose file with its
  `postgres_default` (`postgres:14` on 15.0) on a free port that no other series of the workspace uses, its own
  compose project (`oasis-<name><major>-...`).
- A kept `odoo.conf` or compose file of the series that uses a port another series of the workspace
  uses (its `odoo.conf`'s `db_port`, 5432 without one, or the port its compose file publishes) is
  refused before anything is written, since setup never edits a kept file and `doctor` fails two
  series on one port: `Port 5432 of Odoo 15.0 (<odoo.conf> connects to it) is already used by Odoo
  19.0 (<its odoo.conf>); two series of a workspace cannot share a PostgreSQL port: set db_port in
  <odoo.conf> to a port no other series uses, then run oasis setup again.` (with a kept compose file,
  `... and publish the same port to 5432 in <compose file>`; with only a compose file, `(<compose file>
  publishes it) ... publish a port no other series uses to 5432 in <compose file>`).
- The workspace file is edited first. A failed verification gives it back its bytes (its mode is kept) and
  removes every file and directory setup created.

After `--apply` the next run in that checkout finds the section and only prints `kept` lines; the
checkouts of the other series read the file as before.

For example, corpus-cafe has a 19.0 workspace file and a 15.0 worktree, `codigo/facturacion`, whose
`report_xlsx` declares `16.0.2.0.2`:

```toml
# corpus-cafe/oasis-workspace.toml before, example only.
workspace_version = 3

[series."19.0"]
community = '<19.0 source>'
environment = 'environments/corpus-cafe'
config = 'config/odoo.conf'
env_file = 'config/.env'
compose = 'config/compose.yml'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'cc_dev_'
test_prefix = 'cc_test_'
logs = 'logs'
data_dir = 'data'
```

The agent relays the sources (yours); without a terminal the paths and the environment take their recommended
answers (v0.25.0; `--answer <id>=<path>` or `--environment <path>` changes one), and the plan shows the section:

```bash
cd corpus-cafe/codigo/facturacion
~/.agents/skills/oasis/oasis setup --community <15.0 source> --no-enterprise --exception report_xlsx
```

```text
series: 15.0 (from the module manifests; <corpus-cafe>/oasis-workspace.toml has no [series."15.0"] section)
...
add [series."15.0"] to <corpus-cafe>/oasis-workspace.toml:
  # Added by oasis setup: the Odoo 15.0 checkouts, every path written in their section (docs/setup.md#writing-workspace_version-3).
  [series."15.0"]
  community = '<15.0 source>'
  environment = 'venv/15.0'
  config = 'config/15.0/odoo.conf'
  env_file = 'config/15.0/.env'
  compose = 'config/15.0/compose.yml'
  addons_paths = ['.']
  db_service = 'db'
  dev_prefix = 'cc15_dev_'
  test_prefix = 'cc15_test_'
  logs = 'logs/15.0'
  data_dir = 'data/15.0'
  series_exceptions = ['report_xlsx']
...
not created: the environment <corpus-cafe>/venv/15.0 (setup never creates one): create it with your own tool (uv or pip), then run oasis --project <checkout> doctor
```

The 19.0 checkouts keep `config/odoo.conf`, `cc_dev_` and their environment; `doctor` in either shows
`PASS series_isolation=19.0,15.0` once the two compose files publish different ports.

### Odoo 15.0 requirements

- Odoo 15.0 runs on Python 3.7 to 3.12; 3.9 is the one Odoo builds its official 15.0 Debian package on
  (`setup/package.dfdebian` of the 15.0 source: `FROM debian:bullseye`; 19.0's is `ubuntu:noble`, Python
  3.12), and the series' `python_default` in `tools/odoo_versions.py`. Older Odoo 15 pins, such as `reportlab`
  3.5.59 and `gevent` 21.8.0, have no wheels for later Pythons and their sources may not build with a current
  compiler. You choose the Python when you create the environment; oasis never does (v0.22.0).
- uv 0.13 and later refuse some old source archives (V7 tar headers, such as `PyPDF2==1.26.0` of Odoo 15.0)
  with `invalid tar identity`. Set `UV_LEGACY_TAR_BACKEND=1` for the uv command that installs them, or install a
  version of that package that has a wheel. Since v0.22.0 oasis runs no uv command, so it no longer sets the
  variable itself.
- Odoo 15 imports `pkg_resources` without listing `setuptools`, which provides it: an environment uv
  creates has no `setuptools`, so Odoo stops with `No module named 'pkg_resources'`. Install
  `setuptools<81` in the environment yourself (setuptools advises `<81` to keep `pkg_resources`); setup
  writes no `runtime.in` for it since v0.22.0.
- On a machine with OpenLDAP 2.6, the `python-ldap==3.4.0` that Odoo 15 pins does not build from source:
  it links `-lldap_r`, a library OpenLDAP 2.6 no longer has. Install `python-ldap==3.4.4` in the
  environment instead (setup asks nothing about it since v0.22.0).

### Odoo 20.0 requirements

- Odoo 20.0 (since oasis 0.27.0) runs on Python 3.12 to 3.14 (`odoo/release.py:39-40` of the 20.0 source); its
  `python_default` is 3.12, the minimum the 20.0 documentation names ("Odoo requires Python 3.12 or later to run").
- PostgreSQL 16 or newer (`MIN_PG_VERSION`, `odoo/release.py:41`; "Changed in version 20: Minimum requirement
  updated from PostgreSQL 13 to PostgreSQL 16"): the compose file setup writes runs `postgres:16`.
- Every other option the tools pass is 19.0's (`--gevent-port`, `--without-demo`, `--with-demo`, `--dev`,
  `res.users.group_ids`, the `i18n` subcommand). The code skills have no 20.0 recipes yet.

### The project's requirement files

The project's own requirement files (`requirements-extra.txt` with the packages its modules need besides Odoo's,
`requirements-overrides.txt` with pins that replace Odoo's, ...) are yours: setup neither names, copies, edits nor
reads them, and since v0.22.0 it writes no `requirements` key. Install what they list in the environment with your
own tool. A `runtime.in` and a `dev.in` in the directory a section's `requirements` names (a key you set
yourself) are what `doctor --environment` compares with the environment, besides Odoo's `requirements.txt` and the
modules' `external_dependencies` ([Checking the environment](checking-environment.md)).

### An existing environment

The environment of a new workspace or a new [series section](#another-odoo-series) is the question
`environment` (v0.22.0): setup only asks which one the series uses. You create and manage it with your own
tool (uv or pip); oasis never creates, syncs, changes or runs it and never chooses its Python.
`--environment <path>` or `--answer environment=<path>` answers it (an existing configuration refuses the
flag, like the other options: `--environment: <checkout> is already configured by <file>; setup only fills
what is missing.`):

- The path is relative to the workspace directory, or absolute (written relative when it is below it). It is
  recommended at its place in the layout: `venv/<x.y>`, under `.oasis/` when the workspace is the clone
  (`.oasis/venv/19.0`), for a new workspace and a new series section alike
  ([workspace_version 3](#writing-workspace_version-3)).
- The path is written as given and nothing expands `~` or replaces `{series}` in it (TOML values are taken
  literally), so an answer that starts with `~` or holds `{series}` is refused, naming the path to answer:
  `Invalid answer ~/venv for environment: setup writes the path as given and nothing expands ~: answer
  /home/you/venv, or a path relative to <workspace directory>.` and `Invalid answer envs/{series} for
  environment: setup writes the path as given and nothing replaces {series}: answer envs/19.0.`
- An existing path must be a Python environment, a directory with a `pyvenv.cfg` (`The environment <dir> is
  not a Python environment (no pyvenv.cfg): answer an existing environment, or a path where none exists
  yet.`); whatever its Python, it is written as a path only (no `python` key, no named environment). The plan
  says `kept the environment <dir>`.
- A path where nothing exists yet is written as given, and the plan says `not created: the environment <dir>
  (setup never creates one): create it with your own tool (uv or pip), then run oasis --project <checkout>
  doctor`; after `--apply` the first [next step](#next-steps) says to create it with your own tool (uv or pip), after which doctor says what it is missing.
- Without a terminal (`--plan --json` included) and without an answer the recommended path is written (v0.25.0,
  as for [`workspace` and `development`](#questions-and-answers); from v0.20.0 to v0.24.0 it was an open question
  and `--apply` refused): `--plan --json` lists the question with that answer and the origin `recommended (no
  terminal)`, the plan shows it in the section and still says `not created: the environment ...`. When
  something that is not an environment is already at the recommended path, `--plan`, `--plan --json` and
  `--apply` refuse (exit 2) and change nothing: `The recommended answer .oasis/venv/19.0 of the question
  environment cannot be taken without a terminal: The environment <dir> is not a Python environment (no
  pyvenv.cfg): answer an existing environment, or a path where none exists yet. Answer with --environment
  <path>.` On a terminal Enter takes the recommended path; a path that is refused is asked again.

### A new environment and its Python

Removed in v0.22.0: setup no longer creates an environment nor asks its Python (`--python`, the question
`python` and the answer `environment=create` are refused). Create the environment with your own tool at the
path you answer ([above](#an-existing-environment)).

### The Python of the environment and the code

Removed in v0.22.0: setup reads no Python, and `doctor` no longer compiles the code with the environment's Python
(its `code_python` check is gone: [Removed in v0.22.0](checking-environment.md#removed-in-v0220)). Odoo itself
refuses a Python it does not support when it starts.

## Converting to workspace_version 3

`oasis setup` (v0.22.0) plans the conversion of a `workspace_version` 1 or 2 file to
[version 3](workspace-file.md#one-section-per-series-workspace_version-3), one section per series, and
`setup --apply` writes it: it is the only plan setup offers for such a file, from any of its checkouts
(`--answer workspace_version=3`, which asked for it before, is taken and changes nothing there; on a version 3
file with no section to add it is refused as already version 3). It is the only change of
that plan, and it moves nothing: the environments, the PostgreSQL volumes and compose projects, the logs and the
filestore stay where they are, and every checkout resolves to the same paths as before. Run `setup` again
afterwards to fill what is missing.

Run it in a checkout of the workspace (`cd /path/to/a/checkout && oasis setup --plan`, then `oasis setup --apply`),
not in the folder that holds the workspace file. There (several series, or one series with a checkout found below
the folder and no git work tree of its own) setup stops (exit 2, nothing changed) since v0.22.1 with `<dir> is the
workspace directory of <file>, not a checkout of it: run setup from a checkout of that workspace: cd <checkout> &&
oasis setup --plan; checkouts found below it: <up to three> [and more].` (or
`... cd /path/to/a/checkout && oasis setup --plan; no checkout found below it.`); see
[The checkout's series](workspace-file.md#the-checkouts-series). Since v0.22.2 every other command run there
(`doctor`, `status --json`, the tools) names that checkout too, instead of the folder: `<dir> is the workspace
directory of <file>, not a checkout of it, and <file> is workspace_version <v> (oasis reads only
workspace_version 3): run setup from a checkout of that workspace to see its conversion (then setup --apply
there): cd <checkout> && oasis setup --plan; checkouts found below it: ...`, with doctor's `fix: cd <checkout> &&
oasis setup --plan` and the `next` of `status --json` `oasis --project <checkout> setup --plan --json`. Run from a
checkout, the refusal still names that checkout: `run oasis --project <checkout> setup --plan to see its
conversion, then setup --apply.`

- The file is rewritten whole, its mode kept and its comments not kept: `workspace_version = 3`, `[tooling]`
  with only `agent_destructive` (when set), `[development]`, named `[environments]` (only their `path`) and
  every other table as it was, then one `[series."<x.y>"]` per series the file configures (version 1: its
  `odoo_version`; version 2: its default series and each section) with the keys that series reads today:
  `[tooling]` with the section over it and `{series}` replaced (version 3 does not replace it).
- Every path is written with its current value: `community` and `enterprise` from the
  [machine file](workspace-file.md#machine-file) when the file sets none (`enterprise = false` is kept), `logs`
  at its default without one (`logs`; `logs/<x.y>` with version 2), and `data_dir`, without one, where Odoo
  keeps the data today: the `data_dir` of the series' `odoo.conf` (read as Odoo reads it), else Odoo's default
  data directory resolved now (`$XDG_DATA_HOME/Odoo`, else `~/.local/share/Odoo`; `/var/lib/odoo` without a
  home directory), written absolute. The plan names where each came from.
- Dropped, and listed once each: the `python` of `[tooling]`, of a section or of a named environment (version 3
  reads no Python: the checkouts that used it get the series' default `PYTHON_VERSION`), any other key version 3
  does not read, and the `[series]` tables of a version 1 file, which it never read.
- The plan shows `convert <file> from workspace_version <v> to workspace_version 3 (the file is rewritten whole
  and its comments are not kept; no file or folder is moved):` with the whole new file, then where the
  implicit values came from and what is dropped. It is checked before anything is written: the new file must
  read back as written, pass the version 3 checks, give every series (with each named environment) the same
  values, and load for the checkout; otherwise it is refused (exit 2), for example `Cannot convert <file> to
  workspace_version 3: the path environments/acme-{series} of environments."default" uses {series}, which
  workspace_version 3 does not replace (its named environments are shared by every section); edit the file
  yourself.` A version 2 checkout that relied on the default series (no `odoo_version` in its
  `oasis-checkout.toml`, no module manifest of a configured series) is refused the same way: set its
  `odoo_version` first. setup checks only its own checkout; when the new file has several sections, the plan
  ends with `other checkouts of <file>: after the conversion a checkout with no series of its own (no
  odoo_version in its oasis-checkout.toml, no module manifest of a configured series) is refused; set
  odoo_version in its oasis-checkout.toml`.
- From a checkout of a series the file has no section for (a 15.0 worktree of a 19.0 file), the conversion is
  planned without that checkout's series, and the plan ends with `<checkout> is an Odoo 15.0 checkout (from the
  module manifests) and <file> has no [series."15.0"] section: once converted, run oasis --project <checkout> setup
  --plan to add it`; `--apply` verifies that the new file reads (`verified: <file> reads as workspace_version 3; it
  has no [series."15.0"] section for <checkout> yet`) and names that plan as the next step
  ([Another Odoo series](#another-odoo-series)).
- Otherwise `--apply` verifies that the checkout loads the new file (a failure gives the file back its bytes) and
  names `doctor` as the next step. Other options are refused, `Invalid answer <v> for workspace_version: answer 3.`
  and, with that answer on a version 3 file, `<file> is already workspace_version 3: setup converts only versions 1
  and 2.` too. `setup` and `setup --apply` stay Tier A.

## Writing workspace_version 3

Version 3 is the only format setup writes (v0.22.0): a checkout without a workspace file gets a new
[version 3](workspace-file.md#one-section-per-series-workspace_version-3) file, and a checkout of a series a version
3 file has no section for gets that section appended, every other section unchanged
([Another Odoo series](#another-odoo-series)). `--answer workspace_version=3`, which asked for it before, is taken
and changes nothing in both; on a version 3 file with no section to add, the answer is refused: `<file> is already workspace_version 3: setup converts only versions 1 and 2.`. Nothing is tied to where a file is: every path of the section is a question whose id is its
key, recommended at its place in the layout, a folder that holds `oasis-workspace.toml` and one subfolder per
series in `config/`, `logs/` and `data/`:

| Id | Recommended answer |
| --- | --- |
| `config` | `config/<x.y>/odoo.conf` |
| `env_file` | `config/<x.y>/.env` |
| `compose` | `config/<x.y>/compose.yml` |
| `addons_paths` | the checkout's addon roots (`.`) |
| `logs` | `logs/<x.y>` |
| `data_dir` | `data/<x.y>` |
| `community` | the Odoo source found near the checkout, else none |
| `enterprise` | none recommended (`none` or a path) |

- Paths are relative to the workspace directory (or absolute) and written as answered; when the workspace is the
  clone itself, the recommended ones are under the git-excluded `.oasis/` (`.oasis/config/19.0/odoo.conf`).
- Without a terminal and without an answer each path takes its recommended answer (v0.25.0, as `workspace` and
  `development` do; from v0.22.0 to v0.24.0 each stayed open and `--apply` refused): the plan shows it in the
  section and `--plan --json` lists it with the origin `recommended (no terminal)`. `--answer
  config=config/19.0/odoo.conf` (or `--answers <file.json>`) writes another path. `community` (whose recommended
  answer is never taken alone) and `enterprise` stay open; a community without a recommended answer ends the plan
  once every question is listed. On a terminal each path is asked and Enter takes the recommended answer; an
  invalid one (`Invalid answer ., for addons_paths: answer paths relative to each checkout, separated by
  commas.`) is asked again, and refused from `--answer`.
- A path that already exists must be of its kind (v0.25.0; a symbolic link is judged by what it points to): a file
  for `config`, `env_file` and `compose`, a directory for `logs`, `data_dir` and each `addons_paths` entry
  (resolved from the checkout; an entry need not exist). Otherwise the recommended answer, `--answer`/`--answers`,
  `--plan`, `--plan --json` and `--apply` are refused (exit 2, nothing changed), and a terminal asks again: `The
  config <path> is a directory where a file is expected: answer a file, or a path where nothing exists yet. Answer
  with --answer config=<path>.` (a recommended answer: after `The recommended answer <value> of the question
  <key> cannot be taken without a terminal: `). A dangling link is refused too. A path where nothing exists is
  accepted, and setup does not check again the paths of an existing configuration.
- No machine file is read or written. The environment is the question
  [above](#an-existing-environment), recommended at `venv/<x.y>` (`.oasis/venv/<x.y>`).
- No `requirements` key is asked or written (v0.22.0): a section may set one yourself, and `doctor --environment`
  then reads the `runtime.in` and `dev.in` in that directory ([The project's requirement
  files](#the-projects-requirement-files)).
- Every file is created as [below](#what-it-creates-and-what-it-keeps) at the answered paths; an env file that
  exists there keeps its values (the user's database account), and none is printed.
- The new section's prefixes are `<name>_dev_` and `<name>_test_` (a new series: `<name><major>`, as
  [Another Odoo series](#another-odoo-series) names them), `db_service` is `db`, and a new workspace gets
  `[development]` as above.

## The database account

The PostgreSQL account of a workspace (one per series) is kept in one file, the environment file
(the section's `env_file`, recommended at `config/<x.y>/.env`; mode 0600). The user sets it by editing that file, or else
oasis generates it (v0.22.0). No oasis workflow requires reading, copying or typing a password: setup never
asks for one, and no command takes one as an argument or prints one (output, logs, errors).

The plan says which, without a value and without a question:

| The environment file | The plan line |
| --- | --- |
| does not exist | `create <env file> (mode 0600): ODOO_DB_USER oasis_<name> and a generated ODOO_DB_PASSWORD, unless <env file> is created first with ODOO_DB_USER and ODOO_DB_PASSWORD set (setup then keeps them)`; a value a kept `odoo.conf` gives reads `<name> from <option> of <odoo.conf>`, and with both from there the `unless` part is left out |
| sets both | `kept <env file>`, then `kept ODOO_DB_USER and ODOO_DB_PASSWORD of <env file> as they are` |
| assigns one or both an empty value | `fill <names> in <env file> (mode 0600; every other line kept): <what each gets>, unless <the generated names> is (are) set in <env file> first (setup then keeps it (them))` |

The same lines are the `lines` and the `summary` of the change in [the plan as JSON](#the-plan-as-json). To
choose the account, create or edit the file before `oasis setup --apply`; doctor names the file and the variables
to set (`FAIL env_file=missing`, `FAIL env_file=empty <names>`, [The doctor
report](checking-environment.md#the-doctor-report)).

- A new environment file gets `ODOO_DB_USER=oasis_<name>` (`<name>` is the `dev_prefix` without `_dev_`:
  `oasis_shop`, `oasis_shop15` for a second series) and `ODOO_DB_PASSWORD=<32 random characters>`
  (`secrets.token_urlsafe(24)`: letters, digits, `-` and `_`). When a kept `odoo.conf` already sets
  `db_user` or `db_password`, the file gets that value instead, so Odoo and the service keep the account
  they used (quoted when docker compose would otherwise read it differently; a value it cannot hold either
  way is refused: `Cannot copy db_password of <odoo.conf> to <env file>: docker compose would not read its
  value as written; ...`). The user name is `oasis_` and the `dev_prefix` without its `_dev_` suffix (and
  any trailing `_`), so another prefix is never cut short.
- An existing environment file is kept, with one exception: the account variables it assigns an empty
  value (`NAME=`, `NAME=""`, also after `export` or before a ` # comment`, and `NAME= # comment` with only
  a comment; files written by older setups) get the same values a new file would (the kept `odoo.conf`'s, else generated), in place. Every other byte
  is kept and the file ends with mode 0600. The plan says `fill <names> in <env file> (mode 0600; every
  other line kept): <what each gets>`, never a value. A variable the file does not assign is never added:
  a file that assigns neither (another account's naming) is left unchanged, and the plan says `WARN: <env
  file> sets neither ODOO_DB_USER nor ODOO_DB_PASSWORD: setup leaves <env file> unchanged (an existing file
  is respected); to use the account oasis generates, add the empty lines ODOO_DB_USER= and
  ODOO_DB_PASSWORD= to it, then run oasis setup --apply` (doctor: `WARN env_file=unassigned` with the same
  fix). A file that assigns one of them and leaves the other out is kept as it is.
- An existing project's account moves to the environment file ("respects it and offers the move"): when
  a kept `odoo.conf` sets `db_user` or `db_password` (a value other than empty, `False` or `None`) and the
  environment file holds the same values, or gets them from `odoo.conf` in this run, the plan says
  `remove <options> from <odoo.conf> (those lines only): <env file> holds the same account, which oasis
  passes to Odoo`, and `--apply` removes those lines only, every other byte and the mode of `odoo.conf`
  kept: Odoo then gets the same account from the environment file, and the database is untouched. When
  the environment file holds another value or does not set one, the plan says
  `WARN: <env file> does not hold the account <odoo.conf> sets: <options> (another value|not set): both
  files kept, ...` and changes neither file; `doctor` reports it too (`WARN odoo_conf_password`). An option
  repeated, or continued on an indented line, is never edited (a `WARN` line says so).
- The compose service reads it: `docker compose --env-file <env file>` gives `POSTGRES_USER` and
  `POSTGRES_PASSWORD`, which PostgreSQL uses when it initializes a new volume, and the database commands
  run `psql`, `createdb` and `dropdb` in the service with it. Docker compose also reads a file named
  `.env` in the compose file's directory on its own, for `${...}` interpolation only; oasis still passes
  `--env-file` because the section's `env_file` may name another file or another directory, so the account
  never depends on where the file sits. With the default layout (`config/.env` next to
  `config/compose.yml`) both name the same file and the result is the same.
- Odoo reads the same file: `odoo.conf` stays path-free and password-free, and every command that starts
  Odoo (`start`, `restart`, `install-module`, `update-module`, `odoo-shell`, `test-module`,
  `verify-module`, `create-database`) exports `ODOO_DB_USER` and `ODOO_DB_PASSWORD` as `PGUSER` and
  `PGPASSWORD`, which libpq reads when Odoo passes no user or password of its own; they never appear on
  Odoo's command line (`start --print-command` shows none). A `db_user` or `db_password` that `odoo.conf`
  sets (other than empty, `False` or `None`, which Odoo reads as unset) is kept, and that one is not
  exported, since Odoo 19 ranks `PGUSER` and `PGPASSWORD` above `odoo.conf`: an existing project keeps
  working unchanged. When either file cannot be read, nothing is exported and the command runs as before
  (`doctor` reports the file). oasis reads the environment file as docker compose does for literal values:
  unquoted (up to a ` # comment`), in single quotes, or in double quotes; `~` and `null` are those words
  (YAML does not apply to an environment file), and a value that is only a ` # comment` is empty, as
  `doctor` reports it and setup fills it (docker compose alone would read the comment as the value). A value
  Odoo would get that uses
  compose interpolation (`$VAR`, `${VAR}`, any `$` outside single quotes) or a double-quoted escape (`\`)
  is never passed on as written: the command exits 2 with `ERROR: <env file> sets <names> with compose
  interpolation ($) or a double-quoted escape (\), which oasis does not read: write the value literally in
  single quotes.`, and `doctor` and `doctor --environment` fail `env_file=unsupported_value <names>`, naming
  the variables, never the value.
- pgvector (v0.28.0): the compose file setup writes uses `postgres:<major>`, which lacks the PostgreSQL
  extension `vector` that Odoo's enterprise `ai` module needs. When the enterprise source has `ai`, `doctor`
  reports it (`WARN pgvector=missing`) with the fix: set the database service's `image:` to
  `pgvector/pgvector:pg<major>` yourself, then run `oasis --project <checkout> start-postgres`. setup never
  changes a compose file it keeps, nor this image ([pgvector and Odoo's ai
  module](checking-environment.md#pgvector-and-odoos-ai-module)).
- `doctor` and `doctor --environment --full` log in with that account (`postgres_connection`, see
  [The doctor report](checking-environment.md#the-doctor-report)). When the compose service refuses it,
  its volume was initialized with other credentials (the environment file changed after the service first
  started, or a volume from an older setup), and the fix is the Tier B
  `oasis --project <checkout> recreate-postgres-volume --confirm <compose project>`. That fix is named
  only when `odoo.conf` points at the compose service: `db_host` `127.0.0.1` or `localhost` and the
  `db_port` the compose file publishes to 5432 (5432 without a `db_port`). Another server refusing the
  account gets `correct that account on that server, or set db_host = 127.0.0.1 and the db_port <compose
  file> publishes in <odoo.conf>` instead: recreating the local volume would not change it. Since v0.22.0 the
  recreate also needs a running container of the compose file's project (`COMPOSE_PROJECT_NAME` of the env
  file, else its top-level `name`) to publish that port, as docker reports it: when another container
  publishes it (the service itself then cannot start), or none does (another process listens there), the fix
  names it and the port to change (`... it is not the service of <compose file>: port <port> is published by
  the container <name> (compose project <project>): stop it, or publish another free port to 5432 in
  <compose file> and set the same db_port in <odoo.conf>; then run oasis --project <checkout> start-postgres
  and oasis doctor again`); when docker does not answer, it names both fixes. oasis reads the
  published port only from short entries such as `- '127.0.0.1:6001:5432'`; when the compose file cannot
  be read, publishes several ports to 5432, or has another entry for it under `ports:` (the long syntax
  `target: 5432`, a variable such as `${DB_PORT:-6001}:5432`, a range, no host port; `expose:`,
  `environment:` and other keys are not port entries), the fix says that oasis could not read
  the port (`it cannot be read`, `several ports` or `an entry other than - [<address>:]<port>:5432`) and
  names both: the recreate if that server is the compose service, correcting the account if it is not.
- `recreate-postgres-volume` prints the plan, then runs `docker compose -p <compose project> down -v`:
  it removes the compose project's containers and networks, every named volume of its compose file and
  every anonymous volume of its containers, so every database of its PostgreSQL, the trash included
  (filestores under `data_dir` are not touched). Then it starts the service again with the same `-p`,
  which initializes a new volume with the account of the environment file. The compose project is always
  passed with `-p`; a `COMPOSE_PROJECT_NAME` in the environment or in the environment file that selects
  another project is refused before anything runs (`ERROR: COMPOSE_PROJECT_NAME ... makes docker compose
  use the compose project <other>, not <name> ...`), since the other oasis commands would keep using that
  one. Without `--confirm` and the compose project (the top-level `name:` of the compose file) it changes
  nothing and names the exact command, then `--confirm repeats what is deleted or created: <compose project> (the
  compose project whose volume it deletes).` (its `--help` says the same line). When `down -v` fails, or the service does not start again after
  it, the command exits 1, says the volume may already be gone (or is), and names the command that starts
  the service again: `oasis --project <checkout> start-postgres` (v0.16.0; it runs the same compose project,
  since a `COMPOSE_PROJECT_NAME` that selects another one was refused first, and names no environment file).
- Names (v0.20.0): `setup-postgres` was `start-database` and `recreate-postgres-volume` was
  `recreate-database-volume`, since "database" names an Odoo database (`create-database`, `drop-database`,
  `list-databases`). The old names were deprecated aliases until v0.21.0, which removed them: each exits 2 with
  `ERROR: Unsupported oasis command: <old>`, like any unknown command. Run the new names (`recreate-postgres-volume`
  takes the same `--confirm <compose project>`). v0.25.0 renamed `setup-postgres` to `start-postgres`, with no
  alias: `setup-postgres` exits 2 the same way.

## Next steps

After `--apply`, setup prints what is left, numbered, for example:

```text
next steps:
  1. create the environment <environment> with your own tool (uv or pip); doctor then says what it is missing
  2. oasis --project <checkout> start-postgres
  3. oasis --project <checkout> doctor
  4. oasis --project <checkout> create-database --plan
```

The first step is there only when the environment does not exist ([The environment](#an-existing-environment)).

Nothing asks for an account: setup generated it, unless you set it in the environment file first
([The database account](#the-database-account)).
`start-postgres` starts the service as every database command does and names no environment file, so an
agent harness that refuses a command naming one runs it. A workspace without a `[development]` table (an
existing one, or the answer `none`) gets a step before `create-database` that names the exact lines. The
last step is the plan of a new development database, never a name chosen for you: creating a database is
Tier B (v0.20.0), and the plan asks its name, module and demo data, then prints the exact `--confirm`
command ([The plan of a new database](dev-database.md#the-plan-of-a-new-database)):

```text
  3. add these lines to <workspace file> (docs/dev-database.md):
       [development]
       administrator_login = 'admin'
```

Then follow
[Development database](dev-database.md) and [Tests and test databases](testing.md).

## oasis setup and /oasis setup

They are different commands. `oasis setup` (this page) is the command-line tool that configures a
checkout. `/oasis setup` in Gentle Shell shows the workspace status (`oasis status --json`) and this
plan (`oasis setup --plan --json`) for the session's checkout, never applies it, and installs the
subagent overlay (see [The /oasis command](gentle-shell-layer.md#the-oasis-command) and
[Subagents](subagents.md)); it writes nothing in the project.
