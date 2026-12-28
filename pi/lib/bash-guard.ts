// The adapter's side of the bash guard (v0.34.0 S3): the core decides, the adapter presents. The rules (the
// tiers of the policy table, the classifier, the project facts, [tooling].agent_destructive, OASIS_SCRATCH_ALLOW)
// are in the core: `oasis guard check` (tools/guard.py, tools/guard_bash.py; docs/agent-contract.md "oasis guard
// check"). This module runs it on one command, or on one edit or write tool call's path (`--edit`, v0.35.0 S2), without
// a shell, reads its JSON decision, and words its two block reasons that name the harness (presentedReason). lib/destructive.ts acts on the decision (the dialog, the
// decision record). No Pi imports.
import { spawn } from "node:child_process";
import { PROGRAMS } from "./policy.ts";

/** One Tier B operation of a command, with what its confirmation shows (the core's `asks`). */
export interface GuardAsk {
  /** The operation (`drop-database`, `stop --postgres`, ...; `edit` for a setting file). */
  command: string;
  /** drop-database's literal name, else null. */
  database?: string | null;
  /** The target project: absent for the session's own, null when the text does not tell it. */
  project?: string | null;
  /** The setting file of an `edit`. */
  file?: string;
  /** What the dialog says it allows (`drop-database shop_dev_old`, `editing <file>`). */
  label: string;
  /** What the person types: the database name or `yes`. */
  answer: string;
  /** A setting file's note, with its leading space, else "". */
  why: string;
  /** How a refusal ends: `nothing ran`/`run it`, or `nothing changed`/`make the change`. */
  nothing: string;
  user: string;
}

/** The core's decision on one shell command (`oasis guard check`: one JSON object). */
export interface GuardDecision {
  decision: "allow" | "ask" | "deny";
  /** Why, in one sentence; for deny, the message to give the agent (in the core's words: presentedReason). */
  reason: string;
  /** The policy row that decided, null for a plain allow. */
  operation: string | null;
  program: string | null;
  programs: string[];
  /** The Tier B operations of the line, in order; at least one for ask. */
  asks: GuardAsk[];
  /** What decided an allow or deny of a Tier B line, as the decision record says it; else null. */
  note: string | null;
}

/**
 * Runs the core's decision on `command` run in `cwd` (absolute). `scratchDir` is the temporary directory when the
 * user started the harness with OASIS_SCRATCH_ALLOW=1, else null. Rejects when the core cannot answer: the caller
 * fails closed.
 */
export type GuardCheck = (command: string, cwd: string, scratchDir: string | null, signal?: AbortSignal) => Promise<GuardDecision>;

/**
 * How long one `oasis guard check` may take: it answers in about 65 ms; the rest is room for a loaded machine or git in
 * a large checkout.
 */
export const GUARD_TIMEOUT_MS = 10 * 1000;
/** The most standard output the core may print: a decision is one short line; more fails closed. */
export const GUARD_STDOUT_MAX = 1024 * 1024;
// The most of the core's standard error kept (its tail), of which a failure repeats STDERR_TAIL characters.
const STDERR_MAX = 64 * 1024;
const DECISIONS = new Set(["allow", "ask", "deny"]);
const ASK_TEXT = ["command", "label", "answer", "why", "nothing", "user"] as const;
// The most of the core's standard error a failure repeats.
const STDERR_TAIL = 400;

const isText = (value: unknown): value is string => typeof value === "string";
const textOrNull = (value: unknown) => value === null || isText(value);

/** The decision `oasis guard check` printed; throws when it is not one (the caller fails closed). */
export function parseDecision(stdout: string): GuardDecision {
  let value: unknown;
  try {
    value = JSON.parse(stdout);
  } catch {
    throw new Error("printed no JSON decision");
  }
  const decision = value as Record<string, unknown> | null;
  const valid = typeof decision === "object" && decision !== null && !Array.isArray(decision) &&
    DECISIONS.has(decision.decision as string) && isText(decision.reason) && textOrNull(decision.operation) &&
    textOrNull(decision.program) && Array.isArray(decision.programs) && decision.programs.every(isText) &&
    textOrNull(decision.note) && Array.isArray(decision.asks) &&
    decision.asks.every((ask) => typeof ask === "object" && ask !== null &&
      ASK_TEXT.every((key) => isText((ask as Record<string, unknown>)[key]))) &&
    (decision.decision !== "ask" || decision.asks.length > 0);
  if (!valid) throw new Error("printed a decision it does not document");
  return decision as unknown as GuardDecision;
}

export interface CoreGuardOptions {
  /** The interpreter of the entry point (default python3). */
  python?: string;
  timeoutMs?: number;
  /** The core's environment (default: this process's: HOME, XDG_CONFIG_HOME and CDPATH are read from it). */
  env?: Record<string, string | undefined>;
}

/**
 * The core's decision on an agent's edit or write tool call of `path` (absolute: the adapter resolves the tool's path
 * first) from a session in `cwd` (absolute). Rejects when the core cannot answer: the caller fails closed.
 */
export type EditCheck = (path: string, cwd: string, signal?: AbortSignal) => Promise<GuardDecision>;

/**
 * One run of the bundled entry point, as the adapter runs every oasis command, without a shell: `python3 -B <entry>
 * <args>`, `input` on standard input. It resolves to the decision it printed and rejects when the core exits non-zero,
 * prints anything but a decision or more than GUARD_STDOUT_MAX, does not answer within the timeout, or the agent's
 * turn is aborted.
 */
function runCore(
  entry: string, args: string[], input: string, options: CoreGuardOptions, signal?: AbortSignal,
): Promise<GuardDecision> {
  const python = options.python ?? "python3";
  const timeoutMs = options.timeoutMs ?? GUARD_TIMEOUT_MS;
  return new Promise((resolve, reject) => {
    // The core reads no directory but --cwd: it runs from `/`, which always exists.
    const child = spawn(python, ["-B", entry, ...args], { cwd: "/", env: options.env ?? process.env, stdio: ["pipe", "pipe", "pipe"] });
    const stdoutChunks: Buffer[] = [];
    let stderr = "";
    let failure: string | null = null;
    const stop = (why: string) => {
      failure ??= why;
      child.kill("SIGKILL");
    };
    const timer = setTimeout(() => stop(`did not answer within ${timeoutMs / 1000} s`), timeoutMs);
    const abort = () => stop("was stopped: the agent's turn was aborted");
    if (signal?.aborted) abort();
    else signal?.addEventListener("abort", abort, { once: true });
    let stdoutBytes = 0;
    child.stdout.on("data", (chunk: Buffer) => {
      if (failure !== null) return;
      stdoutBytes += chunk.length;
      if (stdoutBytes > GUARD_STDOUT_MAX) return stop("printed more than 1 MiB on standard output");
      stdoutChunks.push(chunk);
    });
    child.stderr.setEncoding("utf8").on("data", (chunk: string) => {
      stderr = (stderr + chunk).slice(-STDERR_MAX);
    });
    // A core that exits before it reads its input closes the pipe: its exit decides.
    child.stdin.on("error", () => {});
    child.stdin.end(input);
    child.on("error", (error) => {
      failure ??= `could not start (${error.message})`;
    });
    child.on("close", (code, signalName) => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", abort);
      if (failure === null && code !== 0) {
        const tail = stderr.trim().slice(-STDERR_TAIL);
        failure = `exited with ${code ?? signalName}${tail ? `: ${tail}` : ""}`;
      }
      if (failure !== null) return reject(new Error(failure));
      try {
        resolve(parseDecision(Buffer.concat(stdoutChunks).toString("utf8")));
      } catch (error) {
        reject(error);
      }
    });
  });
}

/**
 * GuardCheck through the bundled entry point (runCore): `python3 -B <entry> guard check --cwd <cwd>
 * [--scratch-dir <dir>] -`, the command on standard input as it is.
 */
export function coreGuard(entry: string, options: CoreGuardOptions = {}): GuardCheck {
  return (command, cwd, scratchDir, signal) => runCore(entry,
    ["guard", "check", "--cwd", cwd, ...(scratchDir === null ? [] : ["--scratch-dir", scratchDir]), "-"], command, options,
    signal);
}

/**
 * EditCheck through the bundled entry point (runCore), the same way (v0.35.0 S2): `python3 -B <entry> guard check
 * --cwd <cwd> --edit <path>`, nothing on standard input. `--scratch-dir` changes no edit, so it is never given.
 */
export function coreEditGuard(entry: string, options: CoreGuardOptions = {}): EditCheck {
  return (path, cwd, signal) => runCore(entry, ["guard", "check", "--cwd", cwd, "--edit", path], "", options, signal);
}

/** What the agent is told when the core could not decide: the command is blocked (the guard fails closed). */
export function guardFailure(error: unknown): string {
  const why = error instanceof Error ? error.message : String(error);
  return `The oasis guard could not decide this command: \`oasis guard check\` ${why}. Nothing ran: the guard ` +
    "blocks what it cannot decide. Tell the user the guard failed; do not run the command another way.";
}

/** What the agent is told when the core could not decide an edit or write: it is blocked (the guard fails closed). */
export function editGuardFailure(error: unknown): string {
  const why = error instanceof Error ? error.message : String(error);
  return `The oasis guard could not decide this edit: \`oasis guard check --edit\` ${why}. Nothing changed: the ` +
    "guard blocks what it cannot decide. Tell the user the guard failed; do not make the change another way.";
}

// The two block reasons whose words name the harness (the core names none: "the oasis panel", "the oasis tools"), and
// the Gentle Shell words they get here.
const MENU = "menu";
const PANEL = [" or to open the oasis panel.", " or to open the oasis panel in Gentle Shell."] as const;
const TOOLS = ["Use the oasis tools or ", "Use the oasis tools (oasis_test_module, oasis_module_state) or "] as const;

/**
 * The reason the agent reads for a decision: the core's, but a block of the menu names the oasis panel in Gentle
 * Shell, and a block of a direct odoo-bin, dropdb or psql names the layer's oasis tools (`operation` is the program).
 */
export function presentedReason(decision: GuardDecision): string {
  if (decision.decision !== "deny" || decision.note !== null || decision.operation === null) return decision.reason;
  const [core, adapter] = decision.operation === MENU ? PANEL : PROGRAMS.has(decision.operation) ? TOOLS : ["", ""];
  return core && decision.reason.includes(core) ? decision.reason.replace(core, adapter) : decision.reason;
}
