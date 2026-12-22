# Fresh development database with role accounts

Use the global `create-database` command for a **new, explicitly authorized development or test database**: it is the one oasis command that creates a database (v0.20.0; named `init-dev-database` until v0.20.0, a name that is gone with no alias), the way Odoo's database manager form does, through the same Odoo function (`exp_create_database` of `odoo/service/db.py`, on 20.0 the `create` steps of `odoo/modules/db.py`, as 20.0 has no `odoo/service/db.py`: name, demo data, language, administrator, country). By default it initializes Odoo without demo data, configures the administrator (Odoo's default password `admin`, or the env file's `ODOO_ADMIN_PASSWORD`), installs one project module, and creates the project-declared role accounts. Pass `--with-demo` explicitly to use Odoo's native demo loader. The Odoo options come from the series table (`tools/odoo_versions.py`): without demo data `--without-demo` on 19.0 and `--without-demo=all` on 15.0; with it `--with-demo` on 19.0 and nothing on 15.0, which loads demo data by default and has no `--with-demo` option. Role accounts get their groups through the series' `res.users` field (`group_ids` on 19.0, `groups_id` on 15.0). The part that runs inside Odoo uses the project environment's Python (3.7 or later, such as the 3.8 or 3.9 of an Odoo 15 environment) and only its standard library: the configuration is read by oasis's own Python, which passes it the values it needs. `install-module`, `update-module`, `start`, and test commands do not provision these users. `install-module`, `update-module`, `odoo-shell`, `start` and `restart` work on existing databases only: a missing one exits 2 with `Database <name> does not exist; create it with: oasis --project <checkout> create-database --plan`, before Odoo starts (`odoo-bin -d <name>` would create a missing database by itself). The disposable and kept test databases of `test-module` and `verify-module` are theirs, as before ([Disposable test databases](disposable-test-databases.md)).

The language (`--lang <code>`, or `-l <code>` since v0.25.0; `en_US` without it) is one of the codes the Odoo source lists (`odoo/addons/base/data/res.lang.csv`, what the form lists; `en_US` alone when that file cannot be read, as Odoo does): Odoo loads it into the new database and gives it to the administrator. The country (`--country <code>`, none without it) is one of the Odoo source's countries (`odoo/addons/base/data/res_country_data.xml`; its codes are lowercase, `AR` is taken as `ar`): Odoo sets the company's country and currency, and the users' time zone when the country has only one. Odoo 15.0, 19.0 and 20.0 take both the same way (`exp_create_database(..., lang, ..., country_code)`, on 20.0 `odoo.modules.db._initialize_db(..., lang=..., country_code=...)`), so both apply on every series. Another code is refused before anything runs, exit 2: `ERROR: Unknown language <code>: Odoo <series> lists its languages in <file>; create-database --plan --json shows them. No database was created.` (`Unknown country <code>: ... lists its countries in <file> ...` for a country; `ERROR: Cannot read the countries of Odoo <series>: <file>. No database was created.` when that file cannot be read).

Declare non-secret accounts in the project's `oasis-workspace.toml`. A workspace `oasis setup` creates already has the table, with the administrator alone (the question `development`, recommended `add`; [Setup](setup.md#what-it-infers-and-what-it-asks)): `[development]` and `administrator_login = 'admin'`, so `create-database` runs without editing the file; `--answer development=none` leaves it out, and setup's next steps then name those two lines. Edit it, for example:

```toml
[development]
administrator_login = 'local_admin'

[[development.users]]
login = 'planner'
name = 'Development Planner'
groups = ['your_module.group_planner']
```

Replace the example group with an actual installed `res.groups` XML ID. Additional `[[development.users]]` entries declare other roles; omit them when only the administrator is needed. Every role account receives `base.group_user` plus its declared groups, limited to the initial company. The module must define its roles outside demo data. Logins must be unique and names/groups nonempty; unknown keys, including credentials, are rejected.

### Development users per series

The groups of the accounts are XML IDs of the series' modules, so one table may not fit every series of the workspace: users with the groups of a 19.0 module make `create-database` fail on 15.0, where that module does not exist. Since v0.23.0 a `[series."<x.y>"]` section may hold its own table, `[series."<x.y>".development]`, with the same keys and rules as `[development]` (`administrator_login`, optional `[[series."<x.y>".development.users]]` and `demo_modules`). `create-database` (its `--dry-run` and its plan included) on a checkout of that series uses it instead of `[development]`; the series without one keep the top-level `[development]`, as before. The section's table replaces `[development]` whole: none of its keys (`demo_modules` included) comes from the top-level table, so a series table without `demo_modules` installs no optional demo module. `oasis setup` never writes it, also when it appends a series section: add it yourself, below the section of its series, for example:

```toml
[development]
administrator_login = 'local_admin'

[[development.users]]
login = 'seller'
name = 'Development Seller'
groups = ['your_19_module.group_seller']

[series."15.0".development]
administrator_login = 'admin'

[[series."15.0".development.users]]
login = 'clerk'
name = 'Development Clerk'
groups = ['your_15_module.group_clerk']
```

The workspace file checks it with the other keys of the section, whichever series the checkout uses, so a mistake in it stops every command (exit 2) with `Invalid series."<x.y>".development in <file>: <reason>.`, the reason one of: `use a table with administrator_login, and optional users and demo_modules`, `unknown key <key>; it may set administrator_login, users and demo_modules` (a password, say), `set administrator_login`, `demo_modules must be a list of distinct module names`, `users must be a list of [[series."<x.y>".development.users]] tables`, `each user sets login, name (one line of text) and groups (a non-empty list of XML ids <module>.<name>), nothing else` and `the logins (administrator_login and every user login) must be distinct, of letters, digits and . _ @ + -`. The top-level `[development]` keeps its own refusal, from `create-database` only: `ERROR: Invalid development user configuration.` The plan's `demo` question names the table it uses: `with Odoo's demo data and [series."15.0".development].demo_modules`.

Run the full executable path with the actual module and a fresh database name under the series section's `dev_prefix` (a development database) or `test_prefix` (a test database, created the same way; at most 56 bytes, as the section's `test_database`, so verify-module's `_update` sibling fits), from a terminal or not. Any other name exits 2 with `ERROR: Initialization requires a named development or test database.` Creating a database is Tier A in the [agent contract](agent-contract.md) since v0.25.0 (Tier B from v0.20.0): a new database in the checkout's own namespace overwrites nothing, and `drop-database` moves it to the trash. The command creates it after its checks, without `--confirm`:

```bash
~/.agents/skills/oasis/oasis --project /absolute/project create-database your_module project_dev_manual
```

`--confirm <database>` is no longer required and stays accepted, so scripts and the menu that pass it keep working. Given with another name, it checks the configuration, then changes nothing, exits 2 and names the exact command:

```text
ERROR: --confirm project_dev_other does not name the database project_dev_manual; nothing changed. Run: oasis --project /absolute/project create-database your_module project_dev_manual --confirm project_dev_manual
--confirm repeats what is deleted or created: project_dev_manual (the database it creates).
```

The command passes the confirmation to its Python scripts (v0.20.0): `tools/dev_users.py` creates a database only when its first two arguments are `--confirm <database>`, after the same name guards (prefix, checkout slug, letters, digits and underscores, 63 bytes, 56 for a test database, no trash or disposable run name), and refuses anything else with exit 2 naming the `create-database` command; `tools/dev_users_runtime.py` runs only with the payload `dev_users.py` sends it, which names the confirmed database (`ERROR: dev_users_runtime.py runs only under create-database (tools/dev_users.py), which confirms the database; nothing was created.`, exit 3). The Gentle Shell bash guard asks for a direct call of either script, as it asked for `create-database` before v0.25.0 ([Bash guard](bash-guard.md)).

`--dry-run` prints what it would create and changes nothing (exit 0):

```text
database: project_dev_manual
kind: dev
module: your_module
demo: no
language: en_US
country: none
dry run: nothing changed
```

## The plan of a new database

`create-database --plan` lists what Odoo's database manager form asks as questions: the name, the kind, the module, the demo data, the language and the country. `--json` prints them as one JSON object in the shape of [setup's plan](setup.md#questions-and-answers). Since v0.25.0 an unanswered question with a recommended answer takes it, with the origin `recommended` (setup's applied answers say `recommended (no terminal)`; this plan never asks on a terminal), so only the name and the kind stay open, and the module too when the checkout has several modules or none. An agent answers the name and the kind with the user's intent, and any other question to change it, with `--answer <id>=<value>` (repeatable) or `--answers <file.json>` (one JSON object of ids and text answers); an answer wins over the recommended one:

| Id | Answer | Recommended (applied when unanswered) |
| --- | --- | --- |
| `suffix` | the part of the name after the prefix (and the checkout slug): letters, digits and underscores | none |
| `kind` | `dev`, `test` or `both`: `<dev_prefix>[<slug>_]<suffix>`, `<test_prefix>[<slug>_]<suffix>` or both, each created the same way | none |
| `module` | one of the checkout's addon modules (the options it lists) | the module, when the checkout has exactly one; else none |
| `demo` | `no` (without demo data) or `yes` (`--with-demo`) | `no` |
| `language` | one of the Odoo source's languages (the options it lists, by name, as the form does) | `en_US` |
| `country` | `none` or one of the Odoo source's countries (the options it lists; either case) | `none` |

```bash
~/.agents/skills/oasis/oasis --project /absolute/project create-database --plan --json
~/.agents/skills/oasis/oasis --project /absolute/project create-database --plan --json --answer suffix=shop --answer kind=both
```

- The prefixes are the series section's `dev_prefix` and `test_prefix`, shown under `inferred` (with the checkout slug of a linked worktree): changing a prefix is a workspace setting ([Workspace file](workspace-file.md)), not an answer of the plan.
- The document holds `format` (`oasis-database-plan`), `version` (1), `command`, `checkout`, `complete`, `inferred` (`{"<key>": {"value", "origin"}}`), `questions` (each with `id`, `text`, `options` (`[{"value", "label"}]`), `recommended`, `flag`, `answer` and `origin`, as in setup's plan; `origin` is `from --answer`, `from --answers` or `recommended`, and the text plan prints each answered question as `<id>: <answer> (<origin>)`), `open` (the ids still unanswered), `databases` and `lines` (the text plan, which `--plan` without `--json` prints).
- With an open question the plan lists it (`open question <id>: <text>. Answer with <flag> (no recommended answer).`) and ends with `nothing changed: answer the open questions above (docs/dev-database.md#the-plan-of-a-new-database), then run the plan again` (exit 0).
- Once every question is answered, the plan runs `create-database --dry-run` for each database (dev first), so the database name guards decide (letters, digits and underscores, the checkout's namespace, at most 63 bytes, 56 for a test database, no trash or disposable-run suffix) and the development table of the series (its own, else `[development]`) is checked, prints it, then `run: <the exact command>` of each database (`--lang <code>` always, `--country <code>` unless `none`; no `--confirm` since v0.25.0), and ends with `nothing changed: run the command above to create the database` (`run each command above to create its database` for both); `databases` lists `{"database", "kind", "command", "module", "demo", "language", "country"}` (`country` null for none). The plan itself never creates anything; the agent runs each command.
- An unknown id, an answer outside a question's options (a question with more than 10 options says `answer one of the <n> options of the question (create-database --plan --json lists them)` instead of listing them), an answer given twice, or a name the guards refuse is refused (exit 2) with the reason, and nothing changes.
- `--plan` and its options go in any order (since v0.24.0): `create-database --answers answers.json --plan` is the plan of `create-database --plan --answers answers.json`. A line with `--plan` anywhere only plans: a word the plan does not take (a module, a database, `--dry-run`, `--confirm`, a second `--plan`) exits 2 with its usage, `Usage: <the oasis entry point> create-database --plan [--json] [--answer <id>=<value>]... [--answers <file.json>]`, and nothing changes. The usage of `create-database` itself names both forms (`... or create-database --plan [--json] [--answer <id>=<value>]... [--answers <file.json>]`).

## Listing this checkout's databases

```bash
~/.agents/skills/oasis/oasis --project /absolute/project list-databases
```

`list-databases` prints the databases of the current checkout, one name per line in name order, and nothing when there are none; it takes no arguments (exit 2 with its usage; `list-databases --help` prints the usage and what it lists, exit 0). It starts the database service like the other database commands. The menu's database choices (terminal and Gentle Shell panel) come from it. The namespace is the one `prune-test-databases` uses (see [Disposable test databases](disposable-test-databases.md#cleaning-up-after-interrupted-runs)): in a checkout with a slug (a linked worktree, or a configured `checkout_slug`) only `<dev_prefix><slug>_<name>` and `<test_prefix><slug>_<name>`; in the main checkout (or a project outside git) every name under both prefixes except the namespaces of its existing linked worktrees, from `git worktree list`. The databases of a removed worktree are listed again by the checkout whose namespace holds them, usually the main checkout. PostgreSQL is asked only for the names under the two prefixes (their `_` escaped in `LIKE`); the slugs are compared outside SQL. [Trash](trash.md) entries are listed like any other name of the namespace, as before; a bare prefix (`<dev_prefix>` alone) is not a managed name and is not listed.

## Adopting a database made before oasis

```bash
~/.agents/skills/oasis/oasis --project /absolute/project adopt-database <old> [<new name or suffix>] [--terminate] --confirm <old>
```

Since v0.23.0, `adopt-database` renames a database created before oasis knew this checkout (for example
`cc15_dev_facturacion`, made before the checkout got the slug `fact`) into the name oasis expects
(`cc15_dev_fact_facturacion`), and moves its filestore `<data_dir>/filestore/<old>` to `<data_dir>/filestore/<new>`
with it, the way `drop-database` moves one to the [trash](trash.md). It is Tier B in the
[agent contract](agent-contract.md): without `--confirm <old>` (the old name, exactly) it prints the plan, changes
nothing, exits 2 and names the exact command, with the new name written out:

```text
database=cc15_dev_facturacion
size=7.6MB
sessions=0
filestore=/srv/project/data/filestore/cc15_dev_facturacion
new=cc15_dev_fact_facturacion
ERROR: adopt-database renames cc15_dev_facturacion and its filestore to cc15_dev_fact_facturacion (Tier B: it needs explicit confirmation); nothing changed. Run: oasis --project /srv/project adopt-database cc15_dev_facturacion cc15_dev_fact_facturacion --confirm cc15_dev_facturacion
--confirm repeats what is deleted or created: cc15_dev_facturacion (the database it renames).
```

The new name is this checkout's dev or test namespace (`<prefix>[<slug>_]`) and a suffix:

- Without a second argument, the suffix is the old name's tail after its first `_dev_` or `_test_` part (or a
  leading `dev_` or `test_`), which also chooses the prefix: `cc15_test_x` becomes `cc15_test_fact_x`,
  `legacy_dev_shop` becomes `cc15_dev_fact_shop`. An old name with no such part followed by a name (`shop15`) is
  refused: `Cannot derive the new name of shop15: ...; give the new name or its suffix after it.`
- A second argument that starts with this checkout's dev or test namespace is the whole new name
  (`cc15_test_fact_kept`); any other is the suffix, under the prefix the old name's part chooses (dev when it has
  none): `adopt-database shop15 shop` gives `cc15_dev_fact_shop`.

The new name passes the database name guards of every command (prefix and slug, 63 bytes, no trash or disposable-run
suffix) and must not exist (`Database already exists: <new>`). The ownership rule below applies to it too: a main
checkout without a slug cannot adopt into a worktree's namespace, given whole or derived (`Refusing to adopt
legacy_dev_wt_shop: the new name cc_dev_wt_shop belongs to checkout wt (cc_dev_wt_<name>).`). The old name must exist (`Database does not exist:
<old>`) and is refused (`Refusing to adopt <old>: <reason>`) when it is:

- a database of this checkout already, or of another checkout oasis knows: the checkouts of this repository
  (`git worktree list`, the namespaces `prune-test-databases` and the trash use), the main checkout without a slug included (it owns
  every `<prefix><name>` outside its worktrees' namespaces). Checkouts of other repositories of the workspace are not
  known: the plan names the old database before anything changes;
- under the dev or test prefix of another series of the workspace (`cc_dev_<name> is the database prefix of series
  19.0.`);
- a trash name (`_trash_<YYYYMMDD>_<HHMMSS>`; `trash restore` brings one back);
- `postgres`, `template0`, `template1`, a template database or the database the service's `psql` connects to.

Every refusal exits 2 and changes nothing, and so does a filestore that cannot move (as for `drop-database`: not a
directory, or the new path taken). When the new path is taken and the old database has no filestore, the refusal
adds what to move back, in case an interrupted `adopt-database` left it there:

```text
Filestore path already exists: /srv/project/data/filestore/cc15_dev_fact_facturacion
cc15_dev_facturacion has no filestore at /srv/project/data/filestore/cc15_dev_facturacion: when /srv/project/data/filestore/cc15_dev_fact_facturacion is its filestore, left there by an interrupted adopt-database, move it back (mv /srv/project/data/filestore/cc15_dev_fact_facturacion /srv/project/data/filestore/cc15_dev_facturacion), then run adopt-database again.
```

Open sessions refuse it after the plan (`Refusing to adopt database with <n> active session(s): <old>`, exit 3)
unless `--terminate` is given: after the confirmation it closes the sessions open right before the filestore move and
the rename, also those a client opened after the plan counted none. The filestore moves first; when the rename fails
it moves back (`Cannot adopt <old>; its database name and filestore are unchanged.`, exit 1, with `; --terminate
closed its <n> open session(s)` when it closed some, or, when it cannot move back, `Cannot adopt <old>; its filestore
stays at the path of <new>.`). An interruption (Ctrl-C, `TERM` or `HUP`) between the move and the rename exits
130, 143 or 129 once the running step returns: when the old database keeps its name, the filestore moves back
(`Interrupted: <old> is not adopted; its database name and filestore are unchanged.`, or, when it cannot, the `mv`
that moves it back); when the rename happened, `Interrupted after the rename: <old> is adopted as <new>, with its
filestore.` The rename keeps the database's comment. On success it prints `Database adopted: <old> -> <new>`;
`list-databases` lists it from then on.

## Copying a database with its filestore

```bash
~/.agents/skills/oasis/oasis --project /absolute/project copy-database <source> <target> [--terminate] --confirm <target>
```

Since v0.24.0, `copy-database` copies a database of this checkout into a new database of this checkout, with its
filestore: PostgreSQL copies the database (`CREATE DATABASE <target> TEMPLATE <source>`), then oasis copies
`<data_dir>/filestore/<source>` to `<data_dir>/filestore/<target>`. The source is only read. It is Tier B in the
[agent contract](agent-contract.md): without `--confirm <target>` (the new name, exactly) it prints the plan, changes
nothing, exits 2 and names the exact command:

```text
source=cc_dev_shop
size=7.6MB
sessions=0
filestore=/srv/project/data/filestore/cc_dev_shop
target=cc_dev_shop_before_upgrade
ERROR: copy-database copies cc_dev_shop and its filestore into the new database cc_dev_shop_before_upgrade (Tier B: it needs explicit confirmation); nothing changed. Run: oasis --project /srv/project copy-database cc_dev_shop cc_dev_shop_before_upgrade --confirm cc_dev_shop_before_upgrade
--confirm repeats what is deleted or created: cc_dev_shop_before_upgrade (the new database it creates).
```

`filestore=none` means the source has no filestore (or the series sets no `data_dir`): only the database is copied.
Every refusal below exits 2 and changes nothing:

- The source must be an existing managed name of this checkout's namespace (`<prefix>[<slug>_]<name>`, no trash
  name): `Database does not exist: <source>`.
- The target must not exist (`Database already exists: <target>`) and passes the name guards of `create-database`:
  the dev or test prefix and the checkout slug, at most 63 bytes (56 for a test database, which leaves room for
  `verify-module`'s `_update` sibling), no `_r<6 hex>` (disposable runs) or `_trash_<YYYYMMDD>_<HHMMSS>` suffix.
- Both names use only ASCII letters, digits and `_` (`Database name must use only letters, numbers, and
  underscores.`): a letter such as `é` is refused too.
- A main checkout without a slug neither copies from nor into the namespace of one of its linked worktrees (`Refusing
  to copy to cc_dev_wt_x: it belongs to checkout wt (cc_dev_wt_<name>).`), the ownership rule of `adopt-database`.
- The source's filestore must be a directory (`Filestore of <source> is not a directory; not copied: <path>`) and the
  target's filestore path must be free (`Filestore path already exists: <path>`).

Open sessions on the source refuse the copy after the plan (`Refusing to copy database with <n> active session(s):
<source>`, exit 3), since PostgreSQL copies a database only while nobody else is connected to it, unless
`--terminate` is given: after the confirmation it closes the sessions open right before the copy. Stop the server
that uses the source (`stop`) rather than closing its sessions under it.

A run cancels and drops only what it started. One copy into a target runs at a time: the run holds an exclusive lock of
the target (`copy-<target>.lock` in the checkout's private runtime directory, the one of the server record) from before
the plan's checks to its end, and another run for the same target is refused before it reads anything (`Another copy
to <target> is running; nothing changed.`, exit 2). Its `CREATE DATABASE` runs in a session with its own
`application_name` (`oasis-copy-<pid>-<8 hex digits>`), so it cancels only that statement. When PostgreSQL refuses the
copy because the target exists (SQLSTATE `42P04`: something else, such as `create-database`, created it after the
plan's check), the target is not this run's and is left as it is with its filestore (`Cannot copy <source> to <target>:
<target> was created by something else; this run changed nothing.`, exit 1).
One case is left: when the docker client itself fails or is interrupted, PostgreSQL's answer does not reach the run, so
if another tool (one that does not take this lock, such as `create-database`) created the same target in that moment,
the run cannot tell it from its own copy and drops it as its own. Do not create a target that a copy is writing.

The database is copied first. When that fails (psql shows its error with the SQLSTATE), no target filestore was written.
A failed `CREATE DATABASE` may still run in PostgreSQL (the docker client failed, not the statement): before it decides,
it cancels this run's `CREATE DATABASE` still running (`pg_cancel_backend`, matched on the run's `application_name`) and
waits up to 10 seconds for it to end, then looks for the target: absent, it says `Cannot copy <source> to <target>;
nothing changed.` (exit 1); present anyway, it drops it (`Cannot copy <source> to <target>; the new database <target>
was dropped and nothing changed.`); when the statement does not end or the database service cannot be asked, it says
`Cannot copy <source> to <target>: cannot tell whether <target> was created (list-databases shows it); if it was, move
it to the trash with: <drop-database command>`. When the filestore copy fails, what it copied is removed and the new
database is dropped (`Cannot copy <source> to <target>; the new database <target> was dropped and nothing changed.`,
exit 1); when the partial filestore copy cannot be removed (`Cannot remove the partial filestore copy: <path>`), the
last line says so (`... the new database <target> was dropped, but its filestore is left: remove it by hand.`); when the
drop fails too, the message names the `drop-database` command that moves the copy (and what is left of its filestore) to
the [trash](trash.md). An interruption (Ctrl-C, `TERM` or `HUP`) after the database copy starts waits for the running
step, then removes the target filestore and drops the new database the same way (`Interrupted: <source> was not copied
to <target>; the new database <target> was dropped and nothing changed.`, exit 130, 143 or 129). Ctrl-C stops the docker
client, not PostgreSQL, and the client may stop with a failure before copy-database sees the signal: an interruption
during the database copy is checked like a failed one (this run's running `CREATE DATABASE` is cancelled first), keeping
the `Interrupted:` wording and exit code; when the statement does not end, or the database service cannot be asked, it
says `Interrupted: cannot tell whether <target> was created (list-databases shows it); if it was, move it to the trash
with: <drop-database command>`. A signal the caller ignores on entry (a background job of a script) cannot be trapped by
the shell: when it stops the docker client, the copy ends as a failed one (exit 1), with the same cancel and check. On
success it prints `Database copied: <source> -> <target>`; `list-databases` lists the copy, and `drop-database` moves it
to the trash like any other database of the checkout.

The copy is the source's data as it is: same users, same passwords, and the same `ir.config_parameter` values,
including `database.uuid`, `database.secret` (which signs sessions and tokens, so they are valid on both databases)
and `web.base.url`. Odoo's own duplicate (the database manager, `exp_duplicate_database` in `odoo/service/db.py`)
regenerates them; `copy-database` does not. A copy used with live IAP or online bank synchronization accounts shares
them with the source, so keep such a copy away from those services. The copy has no database comment.

## Optional native demo loading

```bash
~/.agents/skills/oasis/oasis --project /absolute/project create-database --with-demo your_module project_dev_training
```

This opts in to native Odoo demo loading for base, installed dependencies, and the selected module's manifest `demo` files. It does not generate product records or import custom scenario scripts. Demo data is module-owned; the global tool contains no customer catalog. Without the flag, no demo is loaded and optional demo environment modules are not installed.

When a project's native demo XML needs optional modules not declared as addon dependencies, declare them explicitly in the same `[development]` table (or the series' own, [above](#development-users-per-series)):

```toml
[development]
administrator_login = 'local_admin'
demo_modules = ['purchase_stock']
```

`demo_modules` is optional and defaults to an empty list. Entries must be unique Odoo technical module names (letters, digits and underscores). Only with `--with-demo`, the tool installs them sequentially in declared order, using the native loader, before installing the selected module. This does not change any addon's `depends`, and does not broaden the selected project module roots. Odoo itself resolves the optional modules through its configured addon paths; a missing module or installation failure retains the new database and reports failure. The declaration is not permission to install modules or operate services. Choose native demo user logins that do not collide with configured manual accounts: account collisions are refused without overwriting them.

`--with-demo` remains restricted to the fresh databases this command creates. It cannot load demo into an existing database, enable it for tests, reset credentials, or modify previously created project data. No project configuration is automatically edited by this command.

## Passwords: Odoo's default for the administrator, no password file

No password needs to be typed (v0.16.0: no oasis workflow requires reading, copying or typing one), and none is written to a file or printed (v0.20.0):

- The administrator (`administrator_login`) keeps Odoo's default password, `admin`, on every database the command creates. To use another one, set `ODOO_ADMIN_PASSWORD` in the env file (the section's `env_file`, the file of `ODOO_DB_USER` and `ODOO_DB_PASSWORD`), read as `ODOO_DB_PASSWORD` is: the last assignment wins, a value in single quotes is literal, and an empty value keeps the default. A value written with compose interpolation (`$`) or a double-quoted escape (`\`) is refused before anything runs, exit 2: `ERROR: <env file> sets ODOO_ADMIN_PASSWORD with compose interpolation ($) or a double-quoted escape (\), which oasis does not read: write the value literally in single quotes.`; an env file oasis cannot read stops with `ERROR: Cannot read <env file>.` The administrator's password is never asked, also on a terminal.
- Each `[[development.users]]` account: on a terminal, the command first says `Enter at a password prompt generates one, which is not stored or shown.`, then asks `Password for <login>: ` with the echo off. Enter generates that password; a typed one is asked again (`Confirm password for <login>: `) and must match (`ERROR: Passwords must match; no database was created.`). Without a terminal (an agent, a script, CI) it is generated (`secrets.token_urlsafe(24)`). A generated password is not stored or shown anywhere, so nobody can log in with it: the administrator sets one in Odoo (Settings, Users) when that account is needed for a login. With the administrator alone, nothing is asked.

The output says what each account's password is, never its value:

```text
Development database initialized: acme_dev_manual
Accounts ready: 2
Account local_admin (administrator), password: Odoo's default
Account planner, password: generated, not stored or shown (local_admin can set one in Odoo)
```

With `ODOO_ADMIN_PASSWORD` set, the administrator's line is `Account local_admin (administrator), password: from /home/you/src/acme/.oasis/config/.env ODOO_ADMIN_PASSWORD`; a typed password is `password: typed on the terminal`.

An existing database is refused (`ERROR: Could not create a fresh development database; existing data was not modified.`, exit 1). When the database was created and a later step failed (`ERROR: Development setup failed; the new database was retained.`), or the outcome is unknown (`ERROR: Development setup stopped unexpectedly (exit <n>); <database> may exist: oasis list-databases shows it.`, an exit the initialization does not use, such as 1 for an error it did not catch: it says `4` when it created the database and a later step failed; or `ERROR: Interrupted while creating <database>; it may exist: oasis list-databases shows it.`, Ctrl-C once it started, exit 130), the output still prints the administrator's line, since its password is already set in a database that exists. If the env file's directory does not exist, the command stops before any prompt or service with `ERROR: <directory> does not exist: run oasis setup --apply; no database was created.`

Versions before 0.20.0 wrote the generated passwords to `<database>.logins` next to the env file. oasis no longer writes or reads that file, and since v0.21.0 says nothing of it: delete it yourself once you no longer need it.

## Credential handling and recovery

The command refuses unmanaged databases and existing databases; it never resets existing credentials. Passwords are not passed in arguments or environment variables, printed, written to a file or relayed in logs; the administrator's is Odoo's default or the env file's `ODOO_ADMIN_PASSWORD`. Do not put them in the workspace file, shell commands, or chat. A failed setup retains the new database for inspection and reports a sanitized error; no automatic deletion or retry occurs. Base initialization, module installation, and account creation are separate phases; role accounts are created in one transaction. Tests continue to create their own actors independently.

Before modifying an installed bundle without a source checkout, make and validate a complete backup. Recover only affected files after preserving unrelated later edits; a reinstall may overwrite local changes. Fresh database initialization is not permission to modify an existing database.
