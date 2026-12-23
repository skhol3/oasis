// Token-saving output shaping. No Pi imports: tested directly with node:test.
// v0.33.0 S4: the Odoo log is read by the core (tools/test_summary.py); this module only presents what it printed.

/** The caps a tool asks the core's report for (--max-failures, --trace-lines); the totals are never capped. */
export interface SummaryOptions {
  /** Problems shown in full. */
  maxFailures: number;
  /** Last traceback lines kept per problem (the end carries the assertion). */
  traceLines: number;
}

// The first line of the report test-module --compact (`result: `) and update-module --compact (`problems: `) print
// after their key=value lines (tools/test_summary.py test-report, update-report).
const REPORT_START = /^(?:result|problems): /;

/**
 * A compact run's output split at its report: `head` the key=value lines before it (phase, lifecycle, logs,
 * tests=, failed=, skipped=), `report` its lines, without the final newline. Without a report `report` is empty.
 * Only `head` is read for values: a report line quotes Odoo's messages, which may hold anything.
 */
export function splitReport(stdout: string): { head: string; report: string[] } {
  const lines = stdout.replace(/\n$/, "").split("\n");
  const start = lines.findIndex((line) => REPORT_START.test(line));
  if (start < 0) return { head: stdout, report: [] };
  return { head: lines.slice(0, start).join("\n"), report: lines.slice(start) };
}

/** Keep the first and last lines of long output and state how many were dropped. */
export function limitLines(text: string, maxLines: number): string {
  const lines = text.split("\n");
  if (lines.length <= maxLines) return text;
  const head = Math.floor(maxLines / 2);
  const tail = maxLines - head;
  return [
    ...lines.slice(0, head),
    `... ${lines.length - maxLines} lines omitted ...`,
    ...lines.slice(lines.length - tail),
  ].join("\n");
}
