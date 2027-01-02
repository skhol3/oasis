# Tests and test databases

`test-module` and `verify-module` run a module's tests on a test database. Which database a run
uses, and whether it is kept, depends on the arguments and on the series section's `test_database`:

```mermaid
flowchart TD
    A["test-module or verify-module"] --> R{"test-module --reuse?"}
    R -->|yes| RN["Name: the explicit argument, else test_database,<br/>else test_prefix + module"]
    RN --> RI{"Exists with the module installed?"}
    RI -->|yes| UP["Update the module (-u) and run the tests"]
    RI -->|no| RS["Reset, install the module, run the tests"]
    UP --> KEEP["Kept: move it to the trash with drop-database"]
    RS --> KEEP
    R -->|no| E{"Explicit database argument<br/>or configured test_database?"}
    E -->|yes| SH["Shared destination: reset, install, run the tests"]
    SH --> SEQ["Kept until the next reset; run it sequentially"]
    E -->|no| L["Disposable: take the run lock runs/name.json"]
    L --> CR["createdb test_prefix + module + _r + 6 hex"]
    CR --> T["Install the module, run the tests"]
    T --> DROP["Drop the database, its filestore and the lock<br/>(success, failure, SIGINT, SIGTERM)"]
    T -.->|"killed (SIGKILL, lost machine)"| GC["Left for oasis prune-test-databases --apply"]
```

- [Reusable test destinations and compact evidence](#reusable-test-destinations-and-compact-evidence): a configured or explicit test database.
- [Reusing the test database while iterating](#reusing-the-test-database-while-iterating): `test-module --reuse`.
- [Disposable test databases](disposable-test-databases.md): the default, and `prune-test-databases` for what interrupted runs leave.

## Reusable test destinations and compact evidence

Keep manual development data in a persistent development database. For sequential automated checks, optionally declare one reusable destination in the series section (`[series."<x.y>"]`) of the workspace file:

```toml
# Example only: use the project's actual test namespace.
test_database = 'sample_test_suite'
```

The name must be longer than `test_prefix`, contain only letters/digits/underscores, not end in the reserved run suffix `_r<6 hex>` (optionally `_update`; `test-module` and `verify-module` refuse it), and be at most 56 bytes (reserving `_update` within PostgreSQL's 63-byte identifier limit). Without this setting, each run uses its own disposable database (see [Disposable test databases](disposable-test-databases.md)). In a checkout with a slug the slug is inserted after `test_prefix` (see [Databases per checkout](checkouts-and-worktrees.md#databases-per-checkout)) and the 56 bytes include it. An explicit database argument overrides the test destination; it must still be an approved disposable test database.

After obtaining authorization to reset the exact destinations:

```bash
~/.agents/skills/oasis/oasis --project /absolute/project test-module --compact your_module
~/.agents/skills/oasis/oasis --project /absolute/project verify-module --compact your_module
~/.agents/skills/oasis/oasis --project /absolute/project test-module --compact --only TestOrder.test_total your_module
```

### Running one test class or method

`test-module --only <Class[.method]>` runs the tests of one class of the module, or one method of it, by passing `--test-tags /<module>:<Class>[.<method>]`. The module is still installed in the test database first, so it shortens the test phase, not the install; use it while fixing one test and run the whole module before finishing. Any other value exits 2 with `--only takes a test class or Class.method.` before any effect. A class or method that does not exist is not an error for Odoo: the run ends with exit 0 and `0 failed, 0 error(s) of 0 tests`. Whether the series takes a class filter comes from the capability table (`test_class_filter`); a series without it refuses with `--only is not available for Odoo <series>.`

### Printing the test command

`test-module --print-command [options] <module> [test_database]` [prints the odoo-bin command line](servers-and-ports.md#printing-the-native-command) instead of running it, with `--only` when given; `--compact` and its caps change nothing. Each run takes free ports and, without a named test database, a new disposable database, so the line is an example: the next run has other values, and run by hand the line creates its database and leaves it. With `--reuse` it is refused (exit 2), because whether that run installs or updates the module depends on the database.

### Destinations and evidence

| Command | Destinations and evidence |
| --- | --- |
| `test-module` | Resets the configured destination (or the explicit one), installs the module and runs its tests. Without either, it runs on a new disposable database. |
| `verify-module` | Uses that test destination and a separate `<destination>_update` for a fresh install followed by current-code update. With an explicit test destination and a configured one, its `_update` sibling is used; with only an explicit one, `<test_prefix><module>_update`; an explicit third argument overrides it. Without either, both are disposable: the run's database and its `_update` sibling. This does not prove historical migration. |
| `--compact` | Opt-in summaries preserve phase status and stdout/stderr log paths and, for `test-module` and `update-module`, end with [the compact report](#the-compact-report). Full streams remain in unique private directories under `<logs>/<main|slug>/`: the series section's `logs` (before 0.17.0, each checkout's `dev/logs/odoo19/`; see [Preparing a linked worktree](checkouts-and-worktrees.md#preparing-a-linked-worktree)); without it, output remains unchanged. Inspect relevant failing log excerpts, not all successful logs. |

### Ports, temporary directory and browser evidence

The Odoo test process also gets `--http-port=<free port>` and the Odoo series' second port option (`--gevent-port=<free port>` on 19.0, `--longpolling-port=<free port>` on 15.0, the port HttpCase tests use) right after the configuration options: two distinct ports the system hands out as free on 127.0.0.1 just before the run, so `test-module` and the tests phase of `verify-module` (with or without `--compact`) never collide with a running development server, even one with workers. The install and update phases and the rest of the command line are unchanged.

The test command line always ends with `--stop-after-init`: 19.0's `--test-tags` implies it, 15.0's does not (`test_tags_implies_stop` in the capability table), so without it a 15.0 test run would keep serving after its tests. Installing without demo data passes the series' option: `--without-demo` on 19.0, `--without-demo=all` on 15.0 (its option takes a value; alone it would take the next word of the command line).

The Odoo **test process only** receives a fresh private (0700) short `/tmp/oasis-test-*` directory as `TMPDIR`, independent of inherited nesting. The caller's environment, runtime probes, database guards, install and update invocations are unchanged. After the child exits, browser `chrome_logs` files and screenshots/videos remaining under its `odoo_tests` tree are copied privately (directories 0700, files 0600) into a unique directory under the checkout's `<logs>/<main|slug>/` (the same logs directory), then only that invocation's scratch is removed. Browser profiles/cookies and evidence symlinks are not collected. No extra normal output is emitted; child stdout/stderr and exit status (including signal-derived status) are preserved, including through `--compact`. Retention or cleanup failure reports the owned scratch path for inspection and returns failure rather than claiming success; failed retention leaves scratch intact. SIGINT/SIGTERM are forwarded to the child before collection; uncatchable termination cannot guarantee collection or cleanup.

This does not change Odoo's skip classification: a successful exit can still include skipped browser tests. Inspect test results and retained diagnostics; the wrapper does not reinterpret skips or change the exit status. `test-module --compact` says when tests were skipped: after its other lines, which keep their place, it prints `skipped=<n> skip_reason=<reason>` when the run's logs have Odoo skip lines (`skipped <test>`), for example `skipped=1 skip_reason=websocket-client module is not installed` for a tour without websocket-client ([tours](../recipes/odoo-testing/tours.md)). `<n>` counts the skip lines; `<reason>` is the first one the log gives: 19.0 writes it in the skip line (`skipped <test> : <reason>`), 15.0 does not, so it is the last warning that the test's logger (or the test class's below it) wrote since that test started; `not logged` when no skip has one, at most 200 characters. Without skipped tests the line is left out. The [report](#the-compact-report) repeats it as `skipped: <n> (<reason>)`. A run whose tests failed also prints `failed=<n> failed_tests=<Class.method>...` before that line: each failing test once, in the order of the log (a subtest is named as its test, an error in setUpClass as `Class.setUpClass`), from Odoo's `FAIL: <test>` and `ERROR: <test>` log lines; a run that failed before any test ran has no such line. The line is always there when the log has Odoo's summary: `failed=0` (without `failed_tests=`) when no test failed, so a pass reads `tests=<n>`, `failed=0`; a log without the summary nor a failure line (a module that does not load) still has no `failed=` line, and neither has a summary that counts failures no `FAIL:`/`ERROR:` line names, so `failed=0` never claims a result oasis did not read. Only the test runner's lines count: those of a test module's logger (`odoo.addons.<module>.tests...`), of the error holder's for a class error (`odoo.tests.suite` on 19.0, `unittest.suite` on 15.0) or of the test result's (`odoo.tests.result` on 19.0, `odoo.tests.runner` on 15.0); an ERROR line of another logger that starts with `FAIL:` or `ERROR:` is not a failing test. A description that is not `Class.method`, a subtest or a class error is named as written, its whitespace runs replaced by `_`. A run whose log has Odoo's summary (`<f> failed, <e> error(s) of <n> tests when loading database ...`) also prints `tests=<n>`, the number of tests that ran, before the `failed=` and `skipped=` lines; a log without it (a module that does not load) has no such line. It never changes the exit status. `verify-module --compact` does not print these lines: read its tests phase log. Retained diagnostics can contain application data and require deliberate owner-managed retention; no previous temporary directories or evidence are cleaned automatically.

### The compact report

After those lines, `test-module --compact` and `update-module --compact` print a report of the run's two logs, read by the one reader of the Odoo log, `tools/test_summary.py` (`test-report` and `update-report`; v0.33.0). It is what the Gentle Shell tools `oasis_test_module`, `oasis_test_summary` and `oasis_update_module` show under their `module=<module> database=<database> exit=<code>` line, so an agent without that layer reads the same lines:

```text
result: 1 failed, 0 error(s) of 14 tests when loading database 'cc_test_coffee'
stats: coffee: 14 tests 0.52s 300 queries
problems: 2 (showing 2)
- FAIL: TestRoast.test_temperature [odoo.addons.coffee.tests.test_roast]
    Traceback (most recent call last):
    AssertionError: 200 != 210
- Couldn't load module coffee_extra [odoo.modules.module]
warnings: 13 (odoo.tools.translate ×13: no translation language detected, skipping translation…)
log: 240 lines, 2 errors, 13 warnings
skipped: 1 (websocket-client module is not installed)
logs: /absolute/logs/main/run-x/stdout.log /absolute/logs/main/run-x/stderr.log
```

- `result:` is the message of Odoo's last summary line (`odoo.tests.result`, `odoo.tests.runner` in older series), else `not reported`; up to 5 `stats:` lines follow (`odoo.tests.stats`, trimmed).
- `problems:` counts every ERROR or CRITICAL entry except the summary line, `problems: 0` without any; at most `--max-failures <n>` (default 10) are shown as `- <message> [<logger>]`, each with its last `--trace-lines <n>` (default 6) non-log lines indented by four spaces. Both options take 0 to 999 and need `--compact`; any other value exits 2 before any effect.
- `warnings:` groups the WARNING entries (not `odoo.tests.*`) by logger and message, the message without hex addresses and cut before its first ` <` or `(` and at 80 characters (`…` marks a cut); the 3 largest groups are shown, then `+<g> more groups`. Without warnings the line is left out.
- `log: <lines> lines, <errors> errors, <warnings> warnings` is never capped: `<lines>` is `cat stdout.log stderr.log | wc -l`, `<errors>` the ERROR and CRITICAL lines but the summary's, `<warnings>` the WARNING lines but `odoo.tests.*`'s, so the lines above can be checked against the logs.
- `test-module` only: `skipped: <n> (<reason>)` when tests were skipped, and after a summary of 0 tests `no tests ran: the run only installed <module>` (`updated` for a reused database it updated) or, with `--only`, `no test matched only=<only>: check the class and method names`. `update-module` has no `result:`, `stats:` or these lines.
- `logs: <stdout_log> <stderr_log>` ends it.

`oasis_test_summary` asks `tools/test_summary.py test-report` for the report of a background run's logs once it has checked that they are this checkout's run logs. A log that cannot be read counts as empty; the report never changes the exit status.

### Sequential runs and consent

Both commands support `--help`. Ensure the logs directory (the section's `logs`) is ignored by project version control when it is inside a checkout. Logs can contain application data; do not publish them or collect credentials. Run shared destinations (an explicit or configured database) **sequentially**: there is no execution scheduler or lock for them. Existing active sessions block reset, but that check is not a concurrency lock. Disposable databases are private to their run, so default runs may run in parallel. Use explicitly approved separate targets for retained baseline scenarios; do not invent explicit database names for every edit. Preserve failed-run evidence until investigation is complete: a disposable database is dropped at the end of its run, and a later reset overwrites a shared destination, even though prior logs remain.

The setting is **not reset consent** and does not create a database when read. Never reset the manual development database, infer approval from the namespace, or terminate sessions of a shared destination automatically; only a run's own disposable databases and `prune-test-databases --apply` close sessions and drop databases. Existing databases are left untouched by installing this change. Template or workspace file changes require the normal authorization.

## Reusing the test database while iterating

```bash
~/.agents/skills/oasis/oasis --project /absolute/project test-module --compact --reuse --only TestOrder.test_total your_module
```

Installing a module in a new database usually takes far longer than its tests. `test-module --reuse` keeps a working test database between runs:

- Name: the explicit `test_database` argument, else the section's `test_database`, else `<test_prefix><module>` (`<test_prefix><slug>_<module>` in a checkout with a slug). The same name rules apply as for any explicit test database.
- When the database exists and the module is installed in it, the run updates the module (`-u <module>`) and runs the tests. Otherwise the database is reset and the module installed, exactly as without `--reuse`.
- Nothing is dropped at the end, and `prune-test-databases` does not touch it: move it to the [trash](trash.md) with `drop-database` when you are done. Run reuse targets sequentially.
- With `--compact`, the line after `phase=tests ...` is `database_lifecycle=reused mode=<install|update>`.
- A reused database carries whatever earlier runs left in it and only the tested module is updated. Use it while fixing a test, and run once without `--reuse` (a fresh database) before reporting a result.
