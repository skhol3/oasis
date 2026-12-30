#!/usr/bin/env python3
"""The oasis agent policy: every operation, its tier and why (one table, for any agent or harness).

Tiers classify the operations; a harness applies them to its agent (HARNESS: allow, ask, deny):
  A  reversible or rebuildable: the agent runs it;
  B  data loss or hard to undo: a person confirms it before the agent runs it;
  C  only a person does it.

The CLI enforces no tier. The `--confirm <exact name>` of a Tier B command (CONFIRM) marks a deliberate step and
names exactly what changes; it is no guarantee, since an agent can pass it itself. A harness adapter's guard applies
the tiers and [tooling].agent_destructive (ask, deny, allow) is its one switch; a harness without an adapter, or a mode
that skips its permission prompts, applies them only as far as it is set up to (v0.25.0 S10).

The table is the contract. Docs (docs/agent-contract.md, docs/bash-guard.md), skills, messages and
any harness guard follow it; changing a tier is a contract change (README, CHANGELOG). An adapter's
guard may read it from the adapter's generated TypeScript module, which `--typescript` prints; tests
fail when either drifts from this table.

Usage (`oasis policy --json` through the entry point):
  policy.py --json         the table as JSON (version, tiers, harness, operations) and commands, the
                           one-line summary of each entry point command (SUMMARIES; also in `oasis --help`)
  policy.py --typescript   the adapter's generated TypeScript module (the table as POLICY)
  policy.py --markdown     the table of docs/agent-contract.md
  policy.py --guard        the tier table of docs/bash-guard.md
"""
import json
import os
import sys

VERSION = 1
TIERS = {
    'A': 'Reversible or rebuildable: a harness lets the agent run it.',
    'B': 'Data loss or hard to undo: a harness asks a person before the agent runs it.',
    'C': 'Only a person does it: a harness denies it to the agent.',
}
# What a harness does with each tier for its agent: run it, confirm it with the person, refuse it.
HARNESS = {'A': 'allow', 'B': 'ask', 'C': 'deny'}
# kind: `oasis` an oasis command (through the entry points or their tool scripts); `program` a
# program outside oasis; `action` something that is not one command, which a harness guard enforces (the adapter's
# guard asks for the setting files; v0.25.0 S10 removed the rows nothing enforced). example: a command line a harness
# guard classifies as this operation (the adapter's guard tests run every one); a Tier B oasis example carries its
# --confirm, the form that changes something.
OPERATIONS = (
    ('setup', 'A', 'oasis', 'prints the plan of the configuration; changes nothing',
     'oasis --project /p setup'),
    ('setup --apply', 'A', 'oasis', 'creates only the missing configuration; rebuildable',
     'oasis --project /p setup --apply'),
    ('create-database --plan', 'A', 'oasis',
     'prints the questions of a new database (its name, dev, test or both, module, demo data, language and country) '
     'and, once answered, the dry run and the command of each database; changes nothing',
     'oasis --project /p create-database --plan --json'),
    ('create-database --dry-run', 'A', 'oasis',
     'prints the database it would create, its kind, module, demo data, language and country; changes nothing',
     'oasis --project /p create-database coffee cc_dev_x --dry-run'),
    # v0.25.0 S17: Tier A (Tier B from v0.20.0 S5): a new database of the checkout's own namespace overwrites nothing.
    ('create-database', 'A', 'oasis',
     "creates a dev or test database of this checkout's namespace with role accounts through Odoo, the one oasis "
     'command that creates a database; drop-database moves it to the trash',
     'oasis --project /p create-database coffee cc_dev_x'),
    ('start', 'A', 'oasis', "starts this checkout's Odoo server", 'oasis --project /p start'),
    ('restart', 'A', 'oasis', "restarts this checkout's Odoo server", 'oasis --project /p restart'),
    ('stop', 'A', 'oasis', "stops this checkout's Odoo server; start runs it again", 'oasis --project /p stop'),
    ('status', 'A', 'oasis', 'reads and reports; changes nothing', 'oasis --project /p status'),
    ('start-postgres', 'A', 'oasis',
     'starts the database service (PostgreSQL) every checkout shares, as every database command does; names no env '
     'file', 'oasis --project /p start-postgres'),
    ('stop --postgres', 'B', 'oasis',
     'stops the database service every checkout shares, ending the sessions of a server on it',
     'oasis --project /p stop --postgres --confirm odoo'),
    ('install-module', 'A', 'oasis',
     'installs a module in an existing managed database; it never creates one (create-database does)',
     'oasis --project /p install-module coffee cc_dev_x'),
    ('update-module', 'A', 'oasis', 'updates a module in a managed database',
     'oasis --project /p update-module coffee cc_dev_x'),
    ('export-translations', 'A', 'oasis',
     "writes a module's .pot or .po files from a managed database where it is installed; git restores them",
     'oasis --project /p export-translations coffee cc_dev_x -l es'),
    ('load-translations', 'A', 'oasis',
     "loads a module's .po file into a managed database, overwriting its terms, as update-module changes it",
     'oasis --project /p load-translations coffee cc_dev_x -l es'),
    ('test-module', 'A', 'oasis',
     'runs tests on a disposable database dropped afterwards, or on an explicit or configured test database it '
     'resets and keeps', 'oasis --project /p test-module coffee'),
    ('verify-module', 'A', 'oasis',
     'tests a module, then installs and updates it on a second database: disposable databases dropped afterwards, '
     'or explicit or configured test databases it resets and keeps', 'oasis --project /p verify-module coffee'),
    ('lint-module', 'A', 'oasis', 'reads and reports; changes nothing', 'oasis --project /p lint-module coffee'),
    ('scaffold', 'A', 'oasis',
     "creates a new module with Odoo's own template in an addons path of this checkout; refused when its "
     'directory exists', 'oasis --project /p scaffold coffee_shop'),
    ('odoo-shell', 'A', 'oasis', 'an Odoo shell on a managed database', 'oasis --project /p odoo-shell cc_dev_x'),
    ('list-databases', 'A', 'oasis', 'reads and reports; changes nothing', 'oasis --project /p list-databases'),
    ('module-state', 'A', 'oasis', 'reads and reports; changes nothing',
     'oasis --project /p module-state coffee cc_dev_x'),
    ('find-module', 'A', 'oasis', 'reads source; changes nothing', 'oasis --project /p find-module coffee shop'),
    ('model-info', 'A', 'oasis', 'reads source; changes nothing', 'oasis --project /p model-info sale.order'),
    ('module-info', 'A', 'oasis', 'reads source; changes nothing', 'oasis --project /p module-info coffee'),
    ('view-info', 'A', 'oasis', 'reads source; changes nothing', 'oasis --project /p view-info sale.order'),
    ('xmlid-info', 'A', 'oasis', 'reads source; changes nothing', 'oasis --project /p xmlid-info sale.view_order_form'),
    ('doctor', 'A', 'oasis', 'reads and reports; changes nothing', 'oasis --project /p doctor'),
    ('doctor --environment', 'A', 'oasis',
     'checks the environment, the Odoo runtime and the database service; reads and reports, changes nothing',
     'oasis --project /p doctor --environment --quick'),
    ('policy', 'A', 'oasis', 'prints this policy table; changes nothing', 'oasis --project /p policy --json'),
    ('prune-test-databases', 'A', 'oasis', 'lists leftover disposable test databases; changes nothing',
     'oasis --project /p prune-test-databases'),
    ('prune-test-databases --apply', 'A', 'oasis', 'drops disposable test databases no live run holds; rebuildable',
     'oasis --project /p prune-test-databases --apply'),
    ('drop-database', 'B', 'oasis', 'takes a database (and its filestore) out of use; only trash restore brings it back',
     'oasis --project /p drop-database cc_dev_x --confirm cc_dev_x'),
    ('adopt-database', 'B', 'oasis',
     "renames a database made before oasis, outside every known checkout's namespace, and its filestore into this "
     "checkout's namespace (without --confirm it prints the plan); whatever used the old name no longer finds it",
     'oasis --project /p adopt-database cc15_dev_x --confirm cc15_dev_x'),
    ('copy-database', 'B', 'oasis',
     "copies a database of this checkout and its filestore into a new database of this checkout's namespace (without "
     '--confirm it prints the plan); writes a database and a filestore (drop-database moves the copy to the trash)',
     'oasis --project /p copy-database cc_dev_x cc_dev_y --confirm cc_dev_y'),
    ('recreate-postgres-volume', 'B', 'oasis',
     'runs docker compose down -v for the compose project (-p), which removes its containers and networks, '
     'every named volume of its compose file and every anonymous volume of its containers (every database of its '
     'PostgreSQL), then starts the service again', 'oasis --project /p recreate-postgres-volume --confirm odoo'),
    ('trash', 'A', 'oasis', 'lists the trash; trash restore brings an entry back', 'oasis --project /p trash'),
    ('trash empty', 'A', 'oasis', 'lists the expired trash entries; changes nothing',
     'oasis --project /p trash empty'),
    ('trash empty --confirm', 'B', 'oasis', 'drops the expired trash entries for good',
     'oasis --project /p trash empty --confirm /p'),
    ('create-worktree --dry-run', 'A', 'oasis', 'prints the worktree plan; changes nothing',
     'oasis --project /p create-worktree feat feature/x --dry-run'),
    ('create-worktree', 'B', 'oasis', 'adds a git worktree and, when it does not exist, a new branch',
     'oasis --project /p create-worktree feat feature/x --confirm /p-feat'),
    # v0.34.0 S1: the decision a harness guard applies to a shell command; it runs nothing.
    ('guard check', 'A', 'oasis',
     'classifies a shell command for a harness guard and prints its decision (allow, ask or deny); runs nothing, '
     'changes nothing', "oasis guard check --cwd /p 'oasis drop-database cc_dev_x'"),
    ('menu', 'C', 'oasis', 'the interactive menu for a person at a terminal; agents run the commands it lists',
     'oasis --project /p menu'),
    ('tui', 'C', 'oasis', 'the terminal interface for a person; agents run the commands it runs',
     'oasis --project /p tui'),
    ('odoo-bin', 'C', 'program', 'in an Odoo project it bypasses the database prefix guards: use the oasis commands',
     'odoo-bin -d x'),
    ('dropdb', 'C', 'program', 'in an Odoo project it bypasses the database prefix guards: use drop-database',
     'dropdb x'),
    ('psql', 'C', 'program', 'in an Odoo project it bypasses the database prefix guards: use the oasis commands',
     'psql -l'),
    ('edit a setting file', 'B', 'action',
     'the files that hold [tooling].agent_destructive, a checkout\'s oasis-checkout.toml and the machine file '
     '(setup copies its Odoo source paths into a converted workspace file) '
     "change the agent's own permission, a database namespace or the Odoo source",
     None),
)
KEYS = ('operation', 'tier', 'kind', 'reason', 'example')
# What each command of the entry point does, in one line (`oasis --help` prints them after its command list): the
# words of the native action where there is one. tests/test_policy.py checks that every command has one.
SUMMARIES = {
    'adopt-database': "rename a database made before oasis into this checkout's namespace",
    'copy-database': 'copy a database of this checkout and its filestore into a new one',
    'create-database': "create a dev or test database with a module (Odoo's database manager)",
    'create-worktree': 'add a linked git worktree with its branch for a feature',
    'doctor': 'check the configuration (--environment: the runtime too); read-only',
    'drop-database': 'move a database and its filestore to the trash',
    'export-translations': "write a module's .pot or .po files from a database (Odoo i18n export)",
    'find-module': "find modules by words of their name, read from the addons paths' manifests",
    'guard': 'check: the guard decision (allow, ask, deny) on a shell command, as JSON',
    'install-module': 'install a module in an existing database (odoo-bin -i)',
    'lint-module': "lint a module with Pylint and pylint-odoo (the series' lint_rcfile)",
    'list-databases': "list this checkout's databases",
    'load-translations': "load a module's .po file into a database (Odoo i18n import)",
    'menu': 'an interactive menu of these commands, for a person at a terminal',
    'model-info': "a model's definition, extensions, fields and methods, read from source",
    'module-info': "a module's models, views and data, read from source",
    'module-state': "a module's state in a database",
    'odoo-shell': 'an Odoo shell on an existing database (odoo-bin shell)',
    'policy': 'the agent policy as JSON: each operation, its tier and why',
    'prune-test-databases': 'list or drop leftover disposable test databases',
    'recreate-postgres-volume': 'erase every database: docker compose down -v, then start the service',
    'restart': "restart this checkout's Odoo server",
    'scaffold': "create a new module from Odoo's template (odoo-bin scaffold)",
    'setup': "print the plan of a checkout's configuration; --apply creates it",
    'start': "start this checkout's Odoo server (odoo-bin)",
    'start-postgres': 'start the shared database service (docker compose up -d --wait)',
    'status': "the state of this checkout's Odoo server and the database service",
    'stop': "stop this checkout's Odoo server; --postgres stops the database service",
    'test-module': "run a module's tests on a test database (odoo-bin --test-tags)",
    'trash': 'list the dropped databases; restore brings one back, empty drops the expired',
    'tui': "every worktree of the project in one screen, for a person at a terminal",
    'update-module': 'update a module in an existing database (odoo-bin -u)',
    'verify-module': "run a module's tests, then install and update it on a second database",
    'view-info': "a model's views and the views that extend them, read from source",
    'xmlid-info': 'where an XML id is defined, extended and referenced, read from source',
}
# What `--confirm` takes for a Tier B oasis command (its refusal names the exact command): every one has an entry
# (v0.25.0 S10 added stop --postgres). Without it the command changes nothing; with it, it runs whoever passed it.
CONFIRM = {'drop-database': 'database name', 'trash empty --confirm': 'project root',
           'create-worktree': 'worktree path',
           'recreate-postgres-volume': 'compose project',
           'stop --postgres': 'compose project',
           'adopt-database': 'old database name',
           'copy-database': 'target database name'}


def operations() -> list[dict]:
    return [{**dict(zip(KEYS, row)), 'confirm': CONFIRM.get(row[0])} for row in OPERATIONS]


def tier(operation: str) -> str:
    """The tier of an operation of the table; KeyError for any other."""
    return {row[0]: row[1] for row in OPERATIONS}[operation]


def as_json() -> str:
    return json.dumps({'version': VERSION, 'tiers': TIERS, 'harness': HARNESS, 'operations': operations(),
                       'commands': SUMMARIES}, indent=2) + '\n'


def as_typescript() -> str:
    data = ''.join(f'  {json.dumps(row)},\n' for row in operations())
    return ('// Generated by `python3 -B tools/policy.py --typescript` from tools/policy.py: do not edit.\n'
            '// tests/test_policy.py fails when it drifts from the table.\n'
            'export type Tier = "A" | "B" | "C";\n'
            'export interface PolicyEntry {\n'
            '  operation: string;\n'
            '  tier: Tier;\n'
            '  kind: "oasis" | "program" | "action";\n'
            '  reason: string;\n'
            '  example: string | null;\n'
            '  confirm: string | null;\n'
            '}\n'
            f'export const POLICY: readonly PolicyEntry[] = [\n{data}];\n')


def as_markdown() -> str:
    lines = ['| Operation | Tier | Why | `--confirm` |', '| --- | --- | --- | --- |']
    for row in operations():
        name = f'`{row["operation"]}`' if row['kind'] != 'action' else row['operation']
        lines.append(f'| {name} | {row["tier"]} | {row["reason"]} | {row["confirm"] or ""} |')
    return '\n'.join(lines) + '\n'


def as_guard() -> str:
    lines = ['| Tier | Agent bash command | What happens |', '| --- | --- | --- |']
    happens = {'A': 'Runs',
               'B': 'Runs after the user confirms it in a dialog, with or without its `--confirm` (see [The '
                    'dialog](#the-dialog)), unless `[tooling].agent_destructive` says `deny` or `allow`; so do changes '
                    'to the setting files (see [The setting files](#the-setting-files)), which `allow` never skips',
               'C': 'Blocked; only the user runs it (`odoo-bin`, `dropdb` and `psql` only in Odoo projects)'}
    for key in TIERS:
        names = ', '.join(f'`{row["operation"]}`' for row in operations()
                          if row['tier'] == key and row['kind'] != 'action')
        lines.append(f'| {key} ({HARNESS[key]}) | {names} | {happens[key]} |')
    return '\n'.join(lines) + '\n'


def main(argv: list[str]) -> int:
    outputs = {'--json': as_json, '--typescript': as_typescript, '--markdown': as_markdown, '--guard': as_guard}
    # Through the entry point (`oasis policy`) the agent contract is its JSON; the other outputs are
    # this repository's generators.
    entrypoint = os.environ.get('OASIS_ENTRYPOINT')
    usage = f'Usage: {entrypoint} policy --json' if entrypoint else \
        'Usage: policy.py --json | --typescript | --markdown | --guard'
    if argv in (['--help'], ['-h']):
        print(usage)
        print('Prints the oasis agent policy as JSON: every operation, its tier (a classification a harness '
              'applies; A: the agent runs it; B: a person confirms it first; C: a person only), its kind, reason and '
              'an example; '
              'and commands, what each command does in one line.')
        return 0
    if len(argv) != 1 or argv[0] not in outputs:
        print(usage, file=sys.stderr)
        return 2
    sys.stdout.write(outputs[argv[0]]())
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
