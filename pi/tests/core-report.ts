// What `oasis test-module --compact` and `update-module --compact` print for synthetic Odoo logs (v0.33.0 S4):
// their key=value lines, then the report of tools/test_summary.py, the core's reader of the Odoo log, run here on
// the logs. The logs live in a private temporary directory, removed before this returns; only their paths remain
// in the text. Not a test file: imported by the tests of the layer that relays the report.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const TEST_SUMMARY = fileURLToPath(new URL("../../tools/test_summary.py", import.meta.url));

export interface CompactRun {
  /** What the core printed. */
  stdout: string;
  /** The paths it named. */
  out: string;
  err: string;
}

export function compactRun(run: {
  phase?: "tests" | "update";
  database?: string;
  exit?: number;
  /** Lines between the phase line and the log paths (database_lifecycle=...), each ending in a newline. */
  lifecycle?: string;
  /** Lines after the log paths (tests=, failed=, skipped=), each ending in a newline. */
  lines?: string;
  stdout?: string;
  stderr?: string;
  /** test_summary.py options (--module, --only, --mode, --max-failures, --trace-lines). */
  args?: string[];
}): CompactRun {
  const dir = mkdtempSync(join(tmpdir(), "oasis-compact-"));
  try {
    mkdirSync(join(dir, "run-1"));
    const out = join(dir, "run-1/stdout.log");
    const err = join(dir, "run-1/stderr.log");
    writeFileSync(out, run.stdout ?? "");
    writeFileSync(err, run.stderr ?? "");
    const phase = run.phase ?? "tests";
    const report = execFileSync("python3", ["-I", "-B", TEST_SUMMARY, phase === "tests" ? "test-report" : "update-report",
      ...(run.args ?? []), out, err], { encoding: "utf8" });
    return {
      stdout: `phase=${phase} database=${run.database ?? "db"} exit=${run.exit ?? 0}\n${run.lifecycle ?? ""}` +
        `stdout_log=${out}\nstderr_log=${err}\n${run.lines ?? ""}${report}`,
      out,
      err,
    };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
