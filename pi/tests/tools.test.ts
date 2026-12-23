import { test } from "node:test";
import assert from "node:assert/strict";
import {
  exportTranslationsArgs, findModuleArgs, findModuleResult, formatPlain, formatTestReport, formatTestRun,
  formatUpdateReport, formatUpdateRun, moduleInfoArgs, testModuleArgs, updateModuleArgs, viewInfoArgs,
} from "../lib/tools.ts";
import { compactRun } from "./core-report.ts";

const STAMP = "2026-11-16 18:00:00,123 4242";

test("testModuleArgs always asks the core for compact output", () => {
  assert.deepEqual(testModuleArgs({ module: "coffee" }), ["test-module", "--compact", "coffee"]);
  assert.deepEqual(testModuleArgs({ module: "coffee", database: "cc_test_x" }), [
    "test-module", "--compact", "coffee", "cc_test_x",
  ]);
});

test("formatTestReport puts a header above the report the core printed, unchanged (v0.33.0 S4)", () => {
  // The same report as when this layer read the logs itself: the core reads them now.
  const run = compactRun({ stdout: `${STAMP} INFO db odoo.tests.result: 0 failed, 0 error(s) of 3 tests`, database: "cc_test_coffee" });
  assert.equal(
    formatTestReport("coffee", { code: 0, stdout: run.stdout, stderr: "" }),
    [
      "module=coffee database=cc_test_coffee exit=0",
      "result: 0 failed, 0 error(s) of 3 tests",
      "problems: 0",
      "log: 0 lines, 0 errors, 0 warnings",
      `logs: ${run.out} ${run.err}`,
    ].join("\n"),
  );
});

test("formatTestReport relays the report as printed and reads values only before it", () => {
  // A report line quotes Odoo: `database=` or `stdout_log=` in it is not the run's.
  const stdout = "phase=tests database=cc_test_coffee exit=1\nstdout_log=/l/out\nstderr_log=/l/err\n" +
    "tests=1\nfailed=1 failed_tests=T.test_a\nresult: 1 failed, 0 error(s) of 1 tests\nproblems: 1 (showing 1)\n" +
    "- FAIL: T.test_a database=other [odoo.addons.m.tests.t]\n    stdout_log=/etc/passwd\n" +
    "log: 3 lines, 1 errors, 0 warnings\nlogs: /l/out /l/err\n";
  assert.equal(formatTestReport("coffee", { code: 1, stdout, stderr: "" }), [
    "module=coffee database=cc_test_coffee exit=1",
    "result: 1 failed, 0 error(s) of 1 tests",
    "problems: 1 (showing 1)",
    "- FAIL: T.test_a database=other [odoo.addons.m.tests.t]",
    "    stdout_log=/etc/passwd",
    "log: 3 lines, 1 errors, 0 warnings",
    "logs: /l/out /l/err",
  ].join("\n"));
  // A core that printed no report still gives the log locations.
  assert.equal(formatTestReport("coffee", { code: 0, stdout: "phase=tests database=db exit=0\nstdout_log=/l/out\nstderr_log=/l/err\n", stderr: "" }),
    "module=coffee database=db exit=0\nlogs: /l/out /l/err");
});

test("formatTestRun keeps the arguments lib/menu.ts passes and relays the core's report", () => {
  const run = compactRun({ stdout: `${STAMP} INFO db odoo.tests.result: 0 failed, 0 error(s) of 3 tests` });
  const result = { code: 0, stdout: run.stdout, stderr: "" };
  assert.equal(formatTestRun("coffee", result, () => { throw new Error("no log is read"); },
    { maxFailures: 0, traceLines: 0 }, 60, "TestNope"), formatTestReport("coffee", result));
  const update = compactRun({ phase: "update", stdout: `${STAMP} WARNING db odoo.models: slow\n` });
  const updated = { code: 0, stdout: update.stdout, stderr: "" };
  assert.equal(formatUpdateRun("coffee", updated, () => { throw new Error("no log is read"); },
    { maxFailures: 0, traceLines: 0 }), formatUpdateReport("coffee", updated));
});

test("formatTestReport carries the disposable database lifecycle line", () => {
  const run = compactRun({
    stdout: `${STAMP} INFO db odoo.tests.result: 1 failed, 0 error(s) of 3 tests`, database: "cc_test_coffee_r1a2b3c",
    exit: 1, lifecycle: "database_lifecycle=disposable dropped=yes\n",
  });
  const report = formatTestReport("coffee", { code: 1, stdout: run.stdout, stderr: "" });
  assert.equal(
    report.split("\n")[0],
    "module=coffee database=cc_test_coffee_r1a2b3c exit=1 database_lifecycle=disposable dropped=yes",
  );
  assert.equal(report.split("\n").at(-1), `logs: ${run.out} ${run.err}`);
});

test("formatTestReport relays a core refusal unchanged when no logs were produced", () => {
  const core = { code: 2, stdout: "", stderr: "Test databases must use the cc_test_ prefix.\n" };
  assert.equal(formatTestReport("coffee", core), "exit=2\nTest databases must use the cc_test_ prefix.");
});

test("formatPlain joins stdout and stderr and bounds the length", () => {
  const stdout = Array.from({ length: 100 }, (_, i) => `PASS check_${i}`).join("\n");
  const text = formatPlain({ code: 1, stdout, stderr: "FAIL missing_file:dev/requirements/lock.sha256\n" }, 6);
  assert.equal(
    text,
    "exit=1\nPASS check_0\nPASS check_1\nPASS check_2\n... 95 lines omitted ...\nPASS check_98\nPASS check_99\nFAIL missing_file:dev/requirements/lock.sha256",
  );
});

test("keyValues keeps log paths that contain spaces", async () => {
  const { keyValues } = await import("../lib/tools.ts");
  assert.deepEqual(keyValues("phase=tests database=cc_test_a exit=1\nstdout_log=/my project/run 1/stdout.log\n"), {
    phase: "tests", database: "cc_test_a", exit: "1", stdout_log: "/my project/run 1/stdout.log",
  });
});

test("keyValues reads the skipped line's reason whole, spaces and equal signs included", async () => {
  const { keyValues } = await import("../lib/tools.ts");
  assert.deepEqual(
    keyValues(
      "phase=tests database=cc_test_a exit=0\nstdout_log=/l/out\nstderr_log=/l/err\n" +
        "skipped=2 skip_reason=websocket-client module is not installed (database=other)\n",
    ),
    {
      phase: "tests", database: "cc_test_a", exit: "0", stdout_log: "/l/out", stderr_log: "/l/err", skipped: "2",
      skip_reason: "websocket-client module is not installed (database=other)",
    },
  );
});

test("formatTestReport relays the core's skipped line, and why", () => {
  // v0.24.0 S8 F5: a run with a skipped tour passes (exit 0); the core's report says it was skipped.
  const skip = `${STAMP} INFO db odoo.addons.coffee.tests.test_ui: skipped TestUi.test_tour : websocket-client module is not installed\n`;
  const result = `${STAMP} INFO db odoo.tests.result: 0 failed, 0 error(s) of 3 tests`;
  const run = compactRun({ stdout: skip + result, database: "cc_test_coffee",
    lines: "tests=3\nfailed=0\nskipped=1 skip_reason=websocket-client module is not installed\n" });
  assert.equal(formatTestReport("coffee", { code: 0, stdout: run.stdout, stderr: "" }), [
    "module=coffee database=cc_test_coffee exit=0",
    "result: 0 failed, 0 error(s) of 3 tests",
    "problems: 0",
    "log: 1 lines, 0 errors, 0 warnings",
    "skipped: 1 (websocket-client module is not installed)",
    `logs: ${run.out} ${run.err}`,
  ].join("\n"));
  // Without skipped tests the report has no such line.
  const passed = compactRun({ stdout: result });
  assert.ok(!formatTestReport("coffee", { code: 0, stdout: passed.stdout, stderr: "" }).includes("skipped"));
});

test("testModuleArgs and updateModuleArgs pass the report's caps only when given (v0.33.0 S4)", () => {
  assert.deepEqual(testModuleArgs({ module: "coffee", maxFailures: 3, traceLines: 0, reuse: true, only: "TestOrder" }), [
    "test-module", "--compact", "--max-failures", "3", "--trace-lines", "0", "--reuse", "--only", "TestOrder", "coffee",
  ]);
  assert.deepEqual(testModuleArgs({ module: "coffee", traceLines: 12 }), [
    "test-module", "--compact", "--trace-lines", "12", "coffee",
  ]);
  assert.deepEqual(updateModuleArgs({ module: "coffee", database: "cc_dev_coffee", maxFailures: 0 }), [
    "update-module", "--compact", "--max-failures", "0", "coffee", "cc_dev_coffee",
  ]);
});

test("testModuleArgs passes one class or method with --only", () => {
  assert.deepEqual(testModuleArgs({ module: "coffee" }), ["test-module", "--compact", "coffee"]);
  assert.deepEqual(testModuleArgs({ module: "coffee", only: "TestOrder.test_total" }), [
    "test-module", "--compact", "--only", "TestOrder.test_total", "coffee",
  ]);
  assert.deepEqual(testModuleArgs({ module: "coffee", database: "cc_test_x", only: "TestOrder" }), [
    "test-module", "--compact", "--only", "TestOrder", "coffee", "cc_test_x",
  ]);
});

test("formatUpdateReport relays the core's report of a compact update, without a test result line", () => {
  assert.deepEqual(updateModuleArgs({ module: "coffee", database: "cc_dev_coffee" }), [
    "update-module", "--compact", "coffee", "cc_dev_coffee",
  ]);
  const run = compactRun({
    phase: "update", database: "cc_dev_coffee", exit: 1,
    stdout: [
      "2026-11-20 10:00:00,000 1 INFO cc_dev_coffee odoo.modules.loading: Modules loaded.",
      "2026-11-20 10:00:01,000 1 WARNING cc_dev_coffee odoo.models: field x has no label",
      "2026-11-20 10:00:02,000 1 ERROR cc_dev_coffee odoo.modules.registry: Failed to load registry",
      "Traceback (most recent call last):",
      "ValueError: bad view",
      "",
    ].join("\n"),
  });
  const report = formatUpdateReport("coffee", { code: 1, stdout: run.stdout, stderr: "" });
  assert.deepEqual(report.split("\n"), [
    "module=coffee database=cc_dev_coffee exit=1",
    "problems: 1 (showing 1)",
    "- Failed to load registry [odoo.modules.registry]",
    "    Traceback (most recent call last):",
    "    ValueError: bad view",
    "warnings: 1 (odoo.models ×1: field x has no label)",
    "log: 5 lines, 1 errors, 1 warnings",
    `logs: ${run.out} ${run.err}`,
  ]);
});

test("formatUpdateReport passes a refusal through when no log was written", () => {
  const refused = { code: 2, stdout: "", stderr: "Database does not exist: cc_dev_coffee\n" };
  assert.equal(formatUpdateReport("coffee", refused), "exit=2\nDatabase does not exist: cc_dev_coffee");
});

test("formatTestReport relays the core's note when `only` matched no test", () => {
  const line = (count: number) =>
    `2026-11-20 10:00:00,000 1 INFO db odoo.tests.result: 0 failed, 0 error(s) of ${count} tests when loading database 'db'\n`;
  const report = (count: number, only?: string) => {
    const run = compactRun({ stdout: line(count), args: ["--module", "coffee", ...(only ? ["--only", only] : [])] });
    return formatTestReport("coffee", { code: 0, stdout: run.stdout, stderr: "" });
  };
  const note = "no test matched only=TestNope: check the class and method names";
  assert.ok(report(0, "TestNope").split("\n").includes(note));
  assert.ok(!report(3, "TestNope").includes("no test matched"));
  assert.ok(!report(10, "TestNope").includes("no test matched"));
  assert.ok(!report(0).includes("no test matched"), "a module without tests is not a filter mistake");
});

test("testModuleArgs and formatTestReport handle a reused test database", () => {
  assert.deepEqual(testModuleArgs({ module: "coffee", reuse: true, only: "TestOrder" }), [
    "test-module", "--compact", "--reuse", "--only", "TestOrder", "coffee",
  ]);
  assert.deepEqual(testModuleArgs({ module: "coffee", reuse: false }), ["test-module", "--compact", "coffee"]);
  const run = compactRun({ database: "cc_test_coffee", lifecycle: "database_lifecycle=reused mode=update\n" });
  const report = formatTestReport("coffee", { code: 0, stdout: run.stdout, stderr: "" });
  assert.equal(report.split("\n")[0], "module=coffee database=cc_test_coffee exit=0 database_lifecycle=reused mode=update");
});

test("viewInfoArgs forwards the optional type and module filters", () => {
  assert.deepEqual(viewInfoArgs({ model: "sale.order" }), ["view-info", "sale.order"]);
  assert.deepEqual(viewInfoArgs({ model: "sale.order", type: "form" }), ["view-info", "sale.order", "--type", "form"]);
  assert.deepEqual(viewInfoArgs({ model: "sale.order", module: "sale_stock", type: "list" }), [
    "view-info", "sale.order", "--type", "list", "--module", "sale_stock",
  ]);
});

// v0.24.0 S5: oasis_export_translations runs `export-translations <module> <database> [-l <lang>]...`.
test("exportTranslationsArgs exports the template without languages and one -l per language", () => {
  assert.deepEqual(exportTranslationsArgs({ module: "coffee", database: "cc_dev_x" }), [
    "export-translations", "coffee", "cc_dev_x",
  ]);
  assert.deepEqual(exportTranslationsArgs({ module: "coffee", database: "cc_dev_x", languages: [] }), [
    "export-translations", "coffee", "cc_dev_x",
  ]);
  assert.deepEqual(exportTranslationsArgs({ module: "coffee", database: "cc_dev_x", languages: ["es", "es_AR"] }), [
    "export-translations", "coffee", "cc_dev_x", "-l", "es", "-l", "es_AR",
  ]);
  // Any given language goes to the CLI, which refuses an invalid one before Odoo starts.
  assert.deepEqual(exportTranslationsArgs({ module: "coffee", database: "cc_dev_x", languages: [""] }), [
    "export-translations", "coffee", "cc_dev_x", "-l", "",
  ]);
});

test("moduleInfoArgs forwards the optional section", () => {
  assert.deepEqual(moduleInfoArgs({ module: "sale_mrp" }), ["module-info", "sale_mrp"]);
  assert.deepEqual(moduleInfoArgs({ module: "sale_mrp", section: "views" }), ["module-info", "sale_mrp", "--section", "views"]);
  // Any given section goes to the CLI, which reports an invalid one; only undefined means none.
  assert.deepEqual(moduleInfoArgs({ module: "sale_mrp", section: "" }), ["module-info", "sale_mrp", "--section", ""]);
  assert.deepEqual(moduleInfoArgs({ module: "sale_mrp", section: "bogus" }), [
    "module-info", "sale_mrp", "--section", "bogus",
  ]);
});

// v0.25.0 S11: oasis_find_module runs `oasis find-module`; the query stays one word after `--`, whatever it holds.
test("findModuleArgs passes the limit, or the default, and the query after --", () => {
  assert.deepEqual(findModuleArgs({ query: "mass production" }, 10), ["find-module", "--limit", "10", "--", "mass production"]);
  assert.deepEqual(findModuleArgs({ query: "--help", limit: 3 }, 10), ["find-module", "--limit", "3", "--", "--help"]);
  assert.deepEqual(findModuleArgs({ query: "" }, 10), ["find-module", "--limit", "10", "--", ""]);
});

test("findModuleResult is the CLI's output without its last newline, and its total", () => {
  assert.deepEqual(findModuleResult({ code: 0, stdout: "matches: 2/3\ncoffee — Coffee\ncoffee_shop\n", stderr: "" }),
    { text: "matches: 2/3\ncoffee — Coffee\ncoffee_shop", total: 3 });
  assert.deepEqual(findModuleResult({ code: 0, stdout: "matches: 0/0\n", stderr: "" }), { text: "matches: 0/0", total: 0 });
  // A configuration the CLI cannot read: the error the tool gave when it read the configuration itself.
  assert.throws(() => findModuleResult({ code: 2, stdout: "", stderr: "ERROR: Missing key x in /p/oasis-workspace.toml.\n" }),
    { message: "Cannot read the project configuration: ERROR: Missing key x in /p/oasis-workspace.toml." });
  assert.throws(() => findModuleResult({ code: 1, stdout: "", stderr: "" }),
    { message: "Cannot read the project configuration: find-module exited with 1" });
});
