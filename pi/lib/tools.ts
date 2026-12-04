// Argument building and result formatting for the oasis tools. No Pi imports.
import { limitLines, summarizeTestLog, type SummaryOptions } from "./output.ts";

export interface CoreResult {
  code: number;
  stdout: string;
  stderr: string;
}

export function testModuleArgs(params: {
  module: string;
  database?: string;
  only?: string;
  reuse?: boolean;
}): string[] {
  return [
    "test-module", "--compact",
    ...(params.reuse ? ["--reuse"] : []),
    ...(params.only ? ["--only", params.only] : []),
    params.module,
    ...(params.database ? [params.database] : []),
  ];
}

export function updateModuleArgs(params: { module: string; database: string }): string[] {
  return ["update-module", "--compact", params.module, params.database];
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

/** Compact test-module report: the result line, failures, and where the full logs are. */
export function formatTestRun(
  module: string,
  result: CoreResult,
  readLog: (path: string) => string,
  options: SummaryOptions,
  maxLines = 60,
  only?: string,
): string {
  const values = keyValues(result.stdout);
  // Without logs the core refused before running tests; its message is already short.
  if (!values.stdout_log) return formatPlain(result, maxLines);
  const stderrLog = values.stderr_log ?? "";
  // A disposable database (no explicit or configured one) is reported as dropped or not.
  // A reused one is reported with how the run prepared it (install or update).
  const detail = values.mode !== undefined ? `mode=${values.mode}` : `dropped=${values.dropped ?? ""}`;
  const lifecycle = values.database_lifecycle ? ` database_lifecycle=${values.database_lifecycle} ${detail}` : "";
  const summary = summarizeTestLog(readLog(values.stdout_log), stderrLog ? readLog(stderrLog) : "", options);
  // Odoo reports success when a class or method filter matches nothing, or when the module has no
  // tests at all: say so, so an install-only pass is not read as passing tests.
  const noTests = /^result: .* of 0 tests\b/m.test(summary);
  const unmatched = !noTests ? []
    : only ? [`no test matched only=${only}: check the class and method names`]
    : [`no tests ran: the run only ${values.mode === "update" ? "updated" : "installed"} ${module}`];
  // Odoo passes a run whose tests it skipped (a tour without websocket-client): the core says how many and why.
  const skipped = values.skipped !== undefined ? [`skipped: ${values.skipped} (${values.skip_reason ?? ""})`] : [];
  return [
    `module=${module} database=${values.database ?? ""} exit=${result.code}${lifecycle}`,
    summary,
    ...skipped,
    ...unmatched,
    `logs: ${values.stdout_log} ${stderrLog}`.trimEnd(),
  ].join("\n");
}

/** Compact update-module report: errors, grouped warnings, and where the full logs are. */
export function formatUpdateRun(
  module: string,
  result: CoreResult,
  readLog: (path: string) => string,
  options: SummaryOptions,
  maxLines = 60,
): string {
  const values = keyValues(result.stdout);
  // Without logs the core refused before updating; its message is already short.
  if (!values.stdout_log) return formatPlain(result, maxLines);
  const stderrLog = values.stderr_log ?? "";
  return [
    `module=${module} database=${values.database ?? ""} exit=${result.code}`,
    summarizeTestLog(readLog(values.stdout_log), stderrLog ? readLog(stderrLog) : "", options, false),
    `logs: ${values.stdout_log} ${stderrLog}`.trimEnd(),
  ].join("\n");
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

/** How the summary reaches the disk: injected so this module stays free of Pi and fs access. */
export interface RunLogFiles {
  realpath: RealPath;
  readLog: (path: string) => string;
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
 * paths, and only inside the checkout's log locations (runLogLocations, runLogRealPath).
 */
export function formatBackgroundRun(
  module: string,
  output: string,
  config: Record<string, string>,
  files: RunLogFiles,
  options: SummaryOptions,
  maxLines = 60,
): string {
  const values = keyValues(output);
  const locations = runLogLocations(config);
  const stdoutLog = values.stdout_log ? runLogRealPath(values.stdout_log, locations, files.realpath) : null;
  const stderrLog = values.stderr_log ? runLogRealPath(values.stderr_log, locations, files.realpath) : "";
  if (!stdoutLog || stderrLog === null) {
    throw new Error(
      "Pass the output of `oasis --project <root> test-module --compact <module>`: " +
        "it must name the run's stdout_log and stderr_log.",
    );
  }
  const checked = new Map([[values.stdout_log, stdoutLog], [values.stderr_log, stderrLog]]);
  const readLog = (path: string): string => {
    const real = checked.get(path);
    return real ? files.readLog(real) : "";
  };
  const code = Number.parseInt(values.exit ?? "", 10);
  const result = { code: Number.isInteger(code) ? code : 1, stdout: output, stderr: "" };
  return formatTestRun(module, result, readLog, options, maxLines);
}
