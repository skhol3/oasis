import { test } from "node:test";
import assert from "node:assert/strict";
import {
  exportTranslationsArgs, findModuleArgs, findModuleResult, formatPlain, formatTestRun, formatUpdateRun, moduleInfoArgs,
  testModuleArgs, updateModuleArgs, viewInfoArgs,
} from "../lib/tools.ts";

const STAMP = "2026-11-16 18:00:00,123 4242";

test("testModuleArgs always asks the core for compact output", () => {
  assert.deepEqual(testModuleArgs({ module: "coffee" }), ["test-module", "--compact", "coffee"]);
  assert.deepEqual(testModuleArgs({ module: "coffee", database: "cc_test_x" }), [
    "test-module", "--compact", "coffee", "cc_test_x",
  ]);
});

test("formatTestRun summarizes the logs the core reported", () => {
  const logs: Record<string, string> = {
    "/p/logs/main/run-1/stdout.log": `${STAMP} INFO db odoo.tests.result: 0 failed, 0 error(s) of 3 tests`,
    "/p/logs/main/run-1/stderr.log": "",
  };
  const core = {
    code: 0,
    stdout:
      "phase=tests database=cc_test_coffee exit=0\n" +
      "stdout_log=/p/logs/main/run-1/stdout.log\nstderr_log=/p/logs/main/run-1/stderr.log\n",
    stderr: "",
  };
  assert.equal(
    formatTestRun("coffee", core, (path) => logs[path] ?? "", { maxFailures: 10, traceLines: 6 }),
    [
      "module=coffee database=cc_test_coffee exit=0",
      "result: 0 failed, 0 error(s) of 3 tests",
      "problems: 0",
      "log: 0 lines, 0 errors, 0 warnings",
      "logs: /p/logs/main/run-1/stdout.log /p/logs/main/run-1/stderr.log",
    ].join("\n"),
  );
});

test("formatTestRun carries the disposable database lifecycle line", () => {
  const logs: Record<string, string> = {
    "/p/run-2/stdout.log": `${STAMP} INFO db odoo.tests.result: 1 failed, 0 error(s) of 3 tests`,
    "/p/run-2/stderr.log": "",
  };
  const core = {
    code: 1,
    stdout:
      "phase=tests database=cc_test_coffee_r1a2b3c exit=1\n" +
      "database_lifecycle=disposable dropped=yes\n" +
      "stdout_log=/p/run-2/stdout.log\nstderr_log=/p/run-2/stderr.log\n",
    stderr: "",
  };
  const report = formatTestRun("coffee", core, (path) => logs[path] ?? "", { maxFailures: 10, traceLines: 6 });
  assert.equal(
    report.split("\n")[0],
    "module=coffee database=cc_test_coffee_r1a2b3c exit=1 database_lifecycle=disposable dropped=yes",
  );
  assert.equal(report.split("\n").at(-1), "logs: /p/run-2/stdout.log /p/run-2/stderr.log");
});

test("formatTestRun relays a core refusal unchanged when no logs were produced", () => {
  const core = { code: 2, stdout: "", stderr: "Test databases must use the cc_test_ prefix.\n" };
  assert.equal(
    formatTestRun("coffee", core, () => "", { maxFailures: 10, traceLines: 6 }),
    "exit=2\nTest databases must use the cc_test_ prefix.",
  );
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

test("formatTestRun says when the core reported skipped tests, and why", () => {
  // v0.24.0 S8 F5: a run with a skipped tour passes (exit 0); the report says it was skipped.
  const stdout = "phase=tests database=cc_test_coffee exit=0\nstdout_log=/l/out\nstderr_log=/l/err\n" +
    "skipped=1 skip_reason=websocket-client module is not installed\n";
  const log = `${STAMP} INFO db odoo.tests.result: 0 failed, 0 error(s) of 3 tests`;
  const report = (text: string) => formatTestRun("coffee", { code: 0, stdout: text, stderr: "" },
    (path) => (path === "/l/out" ? log : ""), { maxFailures: 10, traceLines: 6 });
  assert.equal(report(stdout), [
    "module=coffee database=cc_test_coffee exit=0",
    "result: 0 failed, 0 error(s) of 3 tests",
    "problems: 0",
    "log: 0 lines, 0 errors, 0 warnings",
    "skipped: 1 (websocket-client module is not installed)",
    "logs: /l/out /l/err",
  ].join("\n"));
  // Without the line (no skipped test, or a core before v0.24.0) the report is unchanged.
  assert.ok(!report(stdout.split("skipped=")[0]).includes("skipped"));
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

test("formatUpdateRun reports errors and warnings of a compact update, without a test result line", () => {
  assert.deepEqual(updateModuleArgs({ module: "coffee", database: "cc_dev_coffee" }), [
    "update-module", "--compact", "coffee", "cc_dev_coffee",
  ]);
  const logs: Record<string, string> = {
    "/p/logs/main/run-a/stdout.log": [
      "2026-11-20 10:00:00,000 1 INFO cc_dev_coffee odoo.modules.loading: Modules loaded.",
      "2026-11-20 10:00:01,000 1 WARNING cc_dev_coffee odoo.models: field x has no label",
      "2026-11-20 10:00:02,000 1 ERROR cc_dev_coffee odoo.modules.registry: Failed to load registry",
      "Traceback (most recent call last):",
      "ValueError: bad view",
      "",
    ].join("\n"),
    "/p/logs/main/run-a/stderr.log": "",
  };
  const stdout = "phase=update database=cc_dev_coffee exit=1\nstdout_log=/p/logs/main/run-a/stdout.log\nstderr_log=/p/logs/main/run-a/stderr.log\n";
  const report = formatUpdateRun("coffee", { code: 1, stdout, stderr: "" }, (path) => logs[path], { maxFailures: 10, traceLines: 6 });
  assert.deepEqual(report.split("\n"), [
    "module=coffee database=cc_dev_coffee exit=1",
    "problems: 1 (showing 1)",
    "- Failed to load registry [odoo.modules.registry]",
    "    Traceback (most recent call last):",
    "    ValueError: bad view",
    "warnings: 1 (odoo.models ×1: field x has no label)",
    "log: 5 lines, 1 errors, 1 warnings",
    "logs: /p/logs/main/run-a/stdout.log /p/logs/main/run-a/stderr.log",
  ]);
});

test("formatUpdateRun passes a refusal through when no log was written", () => {
  const refused = { code: 2, stdout: "", stderr: "Database does not exist: cc_dev_coffee\n" };
  assert.equal(
    formatUpdateRun("coffee", refused, () => { throw new Error("no log to read"); }, { maxFailures: 10, traceLines: 6 }),
    "exit=2\nDatabase does not exist: cc_dev_coffee",
  );
});

test("formatTestRun says so when `only` matched no test", () => {
  const line = (count: number) =>
    `2026-11-20 10:00:00,000 1 INFO db odoo.tests.result: 0 failed, 0 error(s) of ${count} tests when loading database 'db'\n`;
  const stdout = "phase=tests database=db exit=0\nstdout_log=/l/out\nstderr_log=/l/err\n";
  const report = (count: number, only?: string) =>
    formatTestRun("coffee", { code: 0, stdout, stderr: "" }, (path) => (path === "/l/out" ? line(count) : ""),
      { maxFailures: 10, traceLines: 6 }, 60, only);
  const note = "no test matched only=TestNope: check the class and method names";
  assert.ok(report(0, "TestNope").split("\n").includes(note));
  assert.ok(!report(3, "TestNope").includes("no test matched"));
  assert.ok(!report(10, "TestNope").includes("no test matched"));
  assert.ok(!report(0).includes("no test matched"), "a module without tests is not a filter mistake");
});

test("testModuleArgs and formatTestRun handle a reused test database", () => {
  assert.deepEqual(testModuleArgs({ module: "coffee", reuse: true, only: "TestOrder" }), [
    "test-module", "--compact", "--reuse", "--only", "TestOrder", "coffee",
  ]);
  assert.deepEqual(testModuleArgs({ module: "coffee", reuse: false }), ["test-module", "--compact", "coffee"]);
  const stdout = "phase=tests database=cc_test_coffee exit=0\ndatabase_lifecycle=reused mode=update\nstdout_log=/l/out\nstderr_log=/l/err\n";
  const report = formatTestRun("coffee", { code: 0, stdout, stderr: "" }, () => "", { maxFailures: 10, traceLines: 6 });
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
