// Argument building and result formatting for the oasis tools. No Pi imports.
import { limitLines, splitReport, type SummaryOptions } from "./output.ts";

export interface CoreResult {
  code: number;
  stdout: string;
  stderr: string;
}

/** v0.33.0 S4: the report's caps reach the core only when the tool was given them (its defaults are the core's). */
function capArgs(params: { maxFailures?: number; traceLines?: number }): string[] {
  return [
    ...(params.maxFailures !== undefined ? ["--max-failures", String(params.maxFailures)] : []),
    ...(params.traceLines !== undefined ? ["--trace-lines", String(params.traceLines)] : []),
  ];
}

export function testModuleArgs(params: {
  module: string;
  database?: string;
  only?: string;
  reuse?: boolean;
  maxFailures?: number;
  traceLines?: number;
}): string[] {
  return [
    "test-module", "--compact",
    ...capArgs(params),
    ...(params.reuse ? ["--reuse"] : []),
    ...(params.only ? ["--only", params.only] : []),
    params.module,
    ...(params.database ? [params.database] : []),
  ];
}

export function updateModuleArgs(params: {
  module: string;
  database: string;
  maxFailures?: number;
  traceLines?: number;
}): string[] {
  return ["update-module", "--compact", ...capArgs(params), params.module, params.database];
}

export function viewInfoArgs(params: { model: string; type?: string; module?: string }): string[] {
  return [
    "view-info", params.model,
    ...(params.type ? ["--type", params.type] : []),
    ...(params.module ? ["--module", params.module] : []),
  ];
}

export function moduleInfoArgs(params: { module: string; section?: string }): string[] {
  // Only undefined means no section: an empty or unknown one reaches the CLI, which refuses it.
  return ["module-info", params.module, ...(params.section !== undefined ? ["--section", params.section] : [])];
}

/** v0.24.0 S5: the template without languages, else one `-l <lang>` per language (the CLI checks them). */
export function exportTranslationsArgs(params: { module: string; database: string; languages?: string[] }): string[] {
  return [
    "export-translations", params.module, params.database,
    ...(params.languages ?? []).flatMap((language) => ["-l", language]),
  ];
}

/**
 * v0.25.0 S11: oasis_find_module runs `oasis find-module`; the query goes after `--`, so a query that starts with `-`
 * stays a query.
 */
export function findModuleArgs(params: { query: string; limit?: number }, defaultLimit: number): string[] {
  return ["find-module", "--limit", String(params.limit ?? defaultLimit), "--", params.query];
}

/**
 * The text oasis_find_module returns (find-module's output without its last newline, which is what the tool printed
 * when it read the manifests itself) and the match total. A failed run throws the error the tool gave then for a
 * configuration it could not read: find-module prints config.py's refusal.
 */
export function findModuleResult(result: CoreResult): { text: string; total: number } {
  if (result.code !== 0) {
    throw new Error(`Cannot read the project configuration: ${result.stderr.trim() || `find-module exited with ${result.code}`}`);
  }
  const text = result.stdout.replace(/\n$/, "");
  return { text, total: Number(/^matches: \d+\/(\d+)$/m.exec(text)?.[1] ?? 0) };
}

export function keyValues(output: string): Record<string, string> {
  const values: Record<string, string> = {};
  for (const line of output.split("\n")) {
    const path = /^(stdout_log|stderr_log)=(.*)$/.exec(line);
    if (path) {
      values[path[1]] = path[2];
      continue;
    }
    // v0.24.0 S8 F5: the reason Odoo logged is the rest of the line, spaces and `=` included.
    const skipped = /^skipped=(\d+) skip_reason=(.*)$/.exec(line);
    if (skipped) {
      values.skipped = skipped[1];
      values.skip_reason = skipped[2];
      continue;
    }
    for (const pair of line.split(" ")) {
      const index = pair.indexOf("=");
      if (index > 0) values[pair.slice(0, index)] = pair.slice(index + 1);
    }
  }
  return values;
}

/** Exit code plus bounded stdout/stderr, for commands whose output is already terse. */
export function formatPlain(result: CoreResult, maxLines: number): string {
  const body = [result.stdout.trim(), result.stderr.trim()].filter(Boolean).join("\n");
  return `exit=${result.code}\n${limitLines(body, maxLines)}`;
}

/**
 * The report a compact run printed, under a `module=` header line made of its key=value lines (the report quotes
 * Odoo, so it is never read for values). A core that printed no report still gets the log locations.
 */
function relayReport(report: string[], first: string, values: Record<string, string>): string {
  const logs = report.length ? [] : [`logs: ${values.stdout_log} ${values.stderr_log ?? ""}`.trimEnd()];
  return [first, ...report, ...logs].join("\n");
}

/**
 * Compact test-module report (v0.33.0 S4): a header line, then what the core printed after its key=value lines
 * (tools/test_summary.py test-report: result, stats, problems, warnings, the control line, skips, the no-tests
 * note, the log locations), unchanged. The core read the logs; nothing here does.
 */
export function formatTestReport(module: string, result: CoreResult, maxLines = 60): string {
  const { head, report } = splitReport(result.stdout);
  const values = keyValues(head);
  // Without logs the core refused before running tests; its message is already short.
  if (!values.stdout_log) return formatPlain(result, maxLines);
  // A disposable database (no explicit or configured one) is reported as dropped or not.
  // A reused one is reported with how the run prepared it (install or update).
  const detail = values.mode !== undefined ? `mode=${values.mode}` : `dropped=${values.dropped ?? ""}`;
  const lifecycle = values.database_lifecycle ? ` database_lifecycle=${values.database_lifecycle} ${detail}` : "";
  return relayReport(report, `module=${module} database=${values.database ?? ""} exit=${result.code}${lifecycle}`,
    values);
}

/** Compact update-module report: a header line, then the core's report (update-report), unchanged. */
export function formatUpdateReport(module: string, result: CoreResult, maxLines = 60): string {
  const { head, report } = splitReport(result.stdout);
  const values = keyValues(head);
  // Without logs the core refused before updating; its message is already short.
  if (!values.stdout_log) return formatPlain(result, maxLines);
  return relayReport(report, `module=${module} database=${values.database ?? ""} exit=${result.code}`, values);
}

/**
 * formatTestReport with the arguments callers passed when this layer read the logs (lib/menu.ts): the core
 * prints the report now, with the caps it was given, so `readLog`, `options` and `only` are not read.
 */
export function formatTestRun(
  module: string,
  result: CoreResult,
  _readLog?: (path: string) => string,
  _options?: SummaryOptions,
  maxLines = 60,
  _only?: string,
): string {
  return formatTestReport(module, result, maxLines);
}

/** formatUpdateReport with the arguments of formatTestRun (lib/menu.ts). */
export function formatUpdateRun(
  module: string,
  result: CoreResult,
  _readLog?: (path: string) => string,
  _options?: SummaryOptions,
  maxLines = 60,
): string {
  return formatUpdateReport(module, result, maxLines);
}

/**
 * Where a checkout's compact runs write their logs (the rules of tools/log_dirs.py), from its
 * tools/config.py values: `logs` is LOGS_DIR, already resolved: [tooling].logs, else (v0.17.0) logs next
 * to the workspace file. Without it no path is a run log.
 */
export interface RunLogLocations {
  logs?: string;
}

/** The real path of an existing path (node:fs realpathSync); throws when it cannot resolve. */
export type RealPath = (path: string) => string;

/**
 * How the summary reaches the disk: injected so this module stays free of Pi and fs access. `summarize` runs
 * tools/test_summary.py with these arguments (the core's reader of the Odoo log, v0.33.0 S4).
 */
export interface RunLogFiles {
  realpath: RealPath;
  summarize: (args: string[]) => Promise<CoreResult>;
}

function withoutTrailingSlash(path: string): string {
  return path.length > 1 ? path.replace(/\/+$/, "") : path;
}

export function runLogLocations(config: Record<string, string>): RunLogLocations {
  return config.LOGS_DIR ? { logs: withoutTrailingSlash(config.LOGS_DIR) } : {};
}

// <logs>/<checkout>/run-<id>/; <checkout> is `main` or a checkout slug.
const CHECKOUT_RUN = /^[a-z0-9][a-z0-9_]{0,19}\/run-[A-Za-z0-9_]+\/(?:stdout|stderr)\.log$/;

function below(path: string, base: string): string | null {
  return base.startsWith("/") && path.startsWith(`${base}/`) ? path.slice(base.length + 1) : null;
}

function lexical(path: string): boolean {
  return path.startsWith("/") && !path.split("/").some((part) => part === ".." || part === ".");
}

function resolve(realpath: RealPath, path: string): string | null {
  try {
    const real = realpath(path);
    return typeof real === "string" && lexical(real) ? real : null;
  } catch {
    return null;
  }
}

/** Whether `path` has the shape of a run log in this (lexical or real) logs directory. */
function runLogShape(path: string, logs: string | undefined): boolean {
  if (!logs || !lexical(path)) return false;
  const rest = below(path, logs);
  return rest !== null && CHECKOUT_RUN.test(rest);
}

/**
 * The real path of a log a compact run of this checkout writes, or null: stdout.log or stderr.log
 * in <logs>/<checkout>/run-<id>/.
 * The named path must have that shape, and so must its real path inside the real logs directory, so
 * a symlinked run directory or log file cannot lead elsewhere. A path that cannot be resolved is refused.
 */
export function runLogRealPath(path: string, locations: RunLogLocations, realpath: RealPath): string | null {
  if (!runLogShape(path, locations.logs)) return null;
  const real = resolve(realpath, path);
  if (real === null || !locations.logs) return null;
  const logs = resolve(realpath, locations.logs);
  return logs !== null && runLogShape(real, logs) ? real : null;
}

/**
 * Summary of a compact test run that was started outside the tool (for example in the
 * background): `output` is what `oasis ... test-module --compact` printed and `config` the
 * checkout's tools/config.py values. Only the run logs it names are read, through their real
 * paths, and only inside the checkout's log locations (runLogLocations, runLogRealPath): by
 * tools/test_summary.py test-report, with the tool's caps, whose report follows the header of formatTestReport.
 */
export async function formatBackgroundRun(
  module: string,
  output: string,
  config: Record<string, string>,
  files: RunLogFiles,
  options: SummaryOptions,
  maxLines = 60,
): Promise<string> {
  // The report quotes Odoo: only the key=value lines before it name the logs.
  const { head } = splitReport(output);
  const values = keyValues(head);
  const locations = runLogLocations(config);
  const stdoutLog = values.stdout_log ? runLogRealPath(values.stdout_log, locations, files.realpath) : null;
  const stderrLog = values.stderr_log ? runLogRealPath(values.stderr_log, locations, files.realpath) : "";
  if (!stdoutLog || stderrLog === null) {
    throw new Error(
      "Pass the output of `oasis --project <root> test-module --compact <module>`: " +
        "it must name the run's stdout_log and stderr_log.",
    );
  }
  const summary = await files.summarize([
    "test-report", "--module", module,
    ...(values.mode === "update" ? ["--mode", "update"] : []),
    "--max-failures", String(options.maxFailures), "--trace-lines", String(options.traceLines),
    stdoutLog, stderrLog,
  ]);
  if (summary.code !== 0) {
    throw new Error(`Cannot summarize the run logs: ${summary.stderr.trim() || `test_summary.py exited with ${summary.code}`}`);
  }
  const code = Number.parseInt(values.exit ?? "", 10);
  const result = { code: Number.isInteger(code) ? code : 1, stdout: `${head}\n${summary.stdout}`, stderr: "" };
  return formatTestReport(module, result, maxLines);
}
