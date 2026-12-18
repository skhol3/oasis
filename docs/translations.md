# Module translations

Since v0.24.0 two commands move a module's translations between a database and the module in your checkout:
`export-translations` writes the `.pot` template or the `.po` files from a database, `load-translations` loads a
`.po` file into a database. Both are Tier A ([Agent contract](agent-contract.md)): the files they write are in your
repository, where git restores them, and loading terms changes a database the way `update-module` does.

```bash
oasis export-translations <module> <database> [-l <lang>]...
oasis load-translations <module> <database> -l <lang>
```

## Export

`oasis export-translations coffee cc_dev_coffee` writes the template, `coffee/i18n/coffee.pot`. With `-l <lang>`
(repeatable; `--lang <lang>` is the same option since v0.25.0) it writes `coffee/i18n/<lang>.po` for each language instead: `-l es -l es_AR` writes `es.po` and
`es_AR.po`. The files go into the module in this checkout (the first of the checkout's addon roots that holds it),
replacing the files that are there; the command prints `exported=<path>` for each one.

The terms come from the database, so the module must be installed there: Odoo exports only what the installed
module defines. Install it or update it first (`install-module`, `update-module`) when you changed its terms.

## Load

`oasis load-translations coffee cc_dev_coffee -l es` (or `--lang es`, since v0.25.0) loads `coffee/i18n/es.po` into the database, overwriting the
terms already there, and prints `loaded=<path>`. A missing file exits 2 and names the command that writes it:

```text
Missing /work/shop/coffee/i18n/es.po; export it with: oasis --project /work/shop export-translations coffee cc_dev_coffee -l es
```

## The language

`<lang>` is the ISO code of a language that is active in the database (`es`, `es_AR`, `sr@latin`): the name Odoo gives
the language's `.po` file. oasis reads the database's active languages and passes Odoo the language's code (`es` is
`es_ES`), which every series needs. A language that is not active is refused before Odoo starts, with the list of the
active ones:

```text
Language fr is not active in cc_dev_coffee; its active languages by ISO code (the .po file name): en, es, es_AR
Activate it with: echo 'env['"'"'res.lang'"'"']._activate_lang(...); env.cr.commit()' | oasis --project <checkout> odoo-shell cc_dev_coffee
```

The second line is the exact command that activates it through `odoo-shell` (Odoo's own activation, committed); you
can also activate it in Odoo (Settings, Languages). Then export or load it again.

## Refusals

Every refusal exits 2 before Odoo starts, and nothing changes:

- the database must be a managed name of this checkout (`dev_prefix` or `test_prefix`, with the checkout slug in a
  checkout that has one), not a trash name or a disposable run's `_r<6 hex>` name, as for `odoo-shell`;
- it must exist: `Database <name> does not exist; create it with: oasis --project <checkout> create-database --plan`
  (Odoo would create a missing database);
- the module must be in this checkout and installed in the database: `Module <module> is not installed in
  <database> (state: <state>); install it with: oasis --project <checkout> install-module <module> <database>`;
- the language must be a code such as `es`, `es_AR` or `sr@latin`, and active in the database.

## From the menu and Gentle Shell

`oasis menu` and the Gentle Shell panel list *Export translations* and *Load translations (overwrite)* under
Modules ([Action menu](action-menu.md)). In a Gentle Shell session the agent exports with the
`oasis_export_translations` tool (module, database, optional languages), which runs `export-translations` and returns
its output ([Gentle Shell layer](gentle-shell-layer.md#translations-export)).

## What runs on each series

The series' form is the `translations_command` key of `tools/odoo_versions.py`; Odoo gets the checkout's `odoo.conf`,
addons path, data directory and database account as for every other command.

| | 19.0 | 15.0 |
| --- | --- | --- |
| Export | `odoo-bin i18n export -c <conf> -d <database> <module> [-l <code>...]`, one run | `odoo-bin -c <conf> --i18n-export=<file> [-l <code>] --modules=<module> -d <database> --stop-after-init`, one run per file |
| Load | `odoo-bin i18n import -c <conf> -d <database> -w -l <code> <file>` | `odoo-bin -c <conf> --i18n-import=<file> -l <code> --i18n-overwrite -d <database> --stop-after-init` |

19.0's `i18n` subcommand takes only `-c` and `-d`: a composed `--addons-path` goes before `i18n`, where Odoo reads
it, and the data directory reaches Odoo as `ODOO_DATA_DIR`. Its `-l` takes every code that follows, so the module
comes before it. 15.0 writes one file per run and opens it itself, so oasis creates `<module>/i18n` first.
