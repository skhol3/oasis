// The report when the module has no tests (v0.16.0 S4.8): it says no tests ran, so an install-only pass is not read
// as passing tests. v0.33.0 S4: the core prints the note (tools/test_summary.py); formatTestReport relays it, and these
// reports are the ones this layer gave when it read the logs itself.
import { test } from "node:test";
import assert from "node:assert/strict";
import { formatTestReport } from "../lib/tools.ts";
import { compactRun } from "./core-report.ts";

const STAMP = "2026-11-16 18:00:00,123 4242";

/** One result line as Odoo logs it: odoo.tests.result (16+) or odoo.tests.runner (15). */
function resultLine(count: number, logger = "odoo.tests.result"): string {
  const level = count ? "INFO" : "WARNING";
  return `${STAMP} ${level} db ${logger}: 0 failed, 0 error(s) of ${count} tests when loading database 'db'\n`;
}

/** The report of a compact run with this log, its paths spelled /l/out and /l/err. */
function report(log: string, lifecycle = "", only?: string, lines = ""): string {
  // test-module passes --mode update for a reused database it updated.
  const mode = /mode=update/.test(lifecycle) ? ["--mode", "update"] : [];
  const run = compactRun({ stdout: log, lifecycle, lines, args: ["--module", "coffee", ...mode, ...(only ? ["--only", only] : [])] });
  return formatTestReport("coffee", { code: 0, stdout: run.stdout, stderr: "" }).replaceAll(run.out, "/l/out")
    .replaceAll(run.err, "/l/err");
}

test("formatTestReport says no tests ran when the module has none, on Odoo 19 and Odoo 15", () => {
  for (const logger of ["odoo.tests.result", "odoo.tests.runner"]) {
    assert.equal(
      report(resultLine(0, logger)),
      [
        "module=coffee database=db exit=0",
        "result: 0 failed, 0 error(s) of 0 tests when loading database 'db'",
        "problems: 0",
        "log: 1 lines, 0 errors, 0 warnings",
        "no tests ran: the run only installed coffee",
        "logs: /l/out /l/err",
      ].join("\n"),
    );
  }
});

test("formatTestReport says the run only updated the module on a reused database in update mode", () => {
  assert.ok(report(resultLine(0), "database_lifecycle=reused mode=update\n").split("\n")
    .includes("no tests ran: the run only updated coffee"));
  assert.ok(report(resultLine(0), "database_lifecycle=reused mode=install\n").split("\n")
    .includes("no tests ran: the run only installed coffee"));
  assert.ok(report(resultLine(0), "database_lifecycle=disposable dropped=yes\n").split("\n")
    .includes("no tests ran: the run only installed coffee"));
});

test("formatTestReport keeps its other reports unchanged", () => {
  // Tests ran: no extra line.
  assert.equal(
    report(resultLine(3)),
    "module=coffee database=db exit=0\nresult: 0 failed, 0 error(s) of 3 tests when loading database 'db'\n" +
      "problems: 0\nlog: 1 lines, 0 errors, 0 warnings\nlogs: /l/out /l/err",
  );
  // No result line at all (the run stopped before reporting): still "not reported".
  assert.equal(
    report(""),
    "module=coffee database=db exit=0\nresult: not reported\nproblems: 0\nlog: 0 lines, 0 errors, 0 warnings\n" +
      "logs: /l/out /l/err",
  );
  // An `only` filter that matched nothing keeps its own note, alone.
  assert.equal(
    report(resultLine(0), "", "TestNope"),
    "module=coffee database=db exit=0\nresult: 0 failed, 0 error(s) of 0 tests when loading database 'db'\n" +
      "problems: 0\nlog: 1 lines, 0 errors, 0 warnings\n" +
      "no test matched only=TestNope: check the class and method names\nlogs: /l/out /l/err",
  );
});

test("formatTestReport reads failed=0 as no failure (v0.30.0 S1)", () => {
  // test-module --compact prints `tests=<n>` and `failed=0` when Odoo's summary says no test failed: the report is
  // the one without these lines.
  const passed = report(resultLine(3), "", undefined, "tests=3\nfailed=0\n");
  assert.equal(passed, report(resultLine(3)));
  assert.equal(passed, "module=coffee database=db exit=0\nresult: 0 failed, 0 error(s) of 3 tests when loading " +
    "database 'db'\nproblems: 0\nlog: 1 lines, 0 errors, 0 warnings\nlogs: /l/out /l/err");
});
