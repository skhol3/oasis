// The core guard for the Gentle Shell tests (v0.34.0 S3): the adapter classifies nothing itself, so the guard tests
// ask the core (tools/guard.py, tools/guard_bash.py) through pi/tests/core-guard.py, never a stub.
//
// - classifyBash(command, context?): the core's classification, synchronous like the TypeScript one it replaced
//   (a worker holds the Python process; the test waits on it), with a session context given as data (ContextSpec).
// - blockReason(program, root): a deny-tier block as the agent reads it: the core's reason in the adapter's words;
//   blockedEverywhere(program): whether the core blocks it in every session.
// - coreCheck(facts): a GuardCheck that runs the core's decision (what `oasis guard check` prints) with the test's
//   facts: each one the decision reads is asked of `facts` while it runs; coreEditCheck(facts): the same EditCheck
//   (what `oasis guard check --edit` prints, v0.35.0 S2).
// The real `oasis guard check` (lib/bash-guard.ts coreGuard over the bundled entry point, OASIS) is in
// guard-core.test.ts.
import { type ChildProcessWithoutNullStreams, spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { Worker } from "node:worker_threads";
import { type EditCheck, type GuardCheck, type GuardDecision, presentedReason } from "../lib/bash-guard.ts";

const BRIDGE = fileURLToPath(new URL("./core-guard.py", import.meta.url));
/** The bundled entry point the layer runs. */
export const OASIS = fileURLToPath(new URL("../../oasis", import.meta.url));

/** A session context as data: every path in `files` exists (`true`: every path); the setting files a write reaches. */
export interface ContextSpec {
  cwd: string;
  home: string;
  files?: readonly string[] | true;
  /** The setting files a bash write reaches by path, and by name when the text does not tell the path. */
  settingFiles?: readonly string[];
  settingNames?: readonly string[];
}

export interface Classification {
  program: string | null;
  programs: string[];
  asks: Record<string, unknown>[];
}

// The synchronous bridge: a worker talks to the Python process and hands each answer over in shared memory.
const ANSWER_BYTES = 8 * 1024 * 1024;
const WORKER = `
const { workerData, parentPort } = require("node:worker_threads");
const { spawn } = require("node:child_process");
const { createInterface } = require("node:readline");
const state = new Int32Array(workerData.buffer, 0, 2);
const bytes = new Uint8Array(workerData.buffer, 8);
const child = spawn("python3", ["-B", workerData.bridge], { stdio: ["pipe", "pipe", "inherit"] });
const hand = (text) => {
  let data = Buffer.from(text, "utf8");
  if (data.length > bytes.length) data = Buffer.from(JSON.stringify({ error: "answer too large" }));
  bytes.set(data);
  Atomics.store(state, 1, data.length);
  Atomics.store(state, 0, 1);
  Atomics.notify(state, 0);
};
createInterface({ input: child.stdout }).on("line", hand);
child.on("exit", (code) => hand(JSON.stringify({ error: "core-guard.py exited with " + code })));
parentPort.on("message", (line) => child.stdin.write(line + "\\n"));
`;
let sync: { worker: Worker; state: Int32Array; bytes: Uint8Array } | undefined;

function ask(request: unknown): unknown {
  if (!sync) {
    const buffer = new SharedArrayBuffer(8 + ANSWER_BYTES);
    const worker = new Worker(WORKER, { eval: true, workerData: { buffer, bridge: BRIDGE } });
    worker.unref();
    sync = { worker, state: new Int32Array(buffer, 0, 2), bytes: new Uint8Array(buffer, 8) };
  }
  Atomics.store(sync.state, 0, 0);
  sync.worker.postMessage(JSON.stringify(request));
  if (Atomics.wait(sync.state, 0, 0, 120_000) === "timed-out") throw new Error("core-guard.py did not answer");
  const answer = JSON.parse(Buffer.from(sync.bytes.slice(0, Atomics.load(sync.state, 1))).toString("utf8"));
  if ("error" in answer) throw new Error(answer.error);
  return answer.result;
}

/** The core's classification of a command (tools/guard_bash.py classify_bash). */
export function classifyBash(command: string, context?: ContextSpec): Classification {
  return ask({ classify: command, context: context ?? null }) as Classification;
}

/** A deny-tier block of `program` as the agent reads it: the core's reason, presented by the adapter. */
export function blockReason(program: string, root: string): string {
  const reason = ask({ reason: [program, root] }) as string;
  return presentedReason({ decision: "deny", reason, operation: program, program, programs: [program], asks: [], note: null });
}

/** Whether the core blocks `program` in every session (a Tier C oasis command), not only in Odoo projects. */
export function blockedEverywhere(program: string): boolean {
  return ask({ everywhere: program }) as boolean;
}

/** The facts the core's decision reads, faked by a test (the adapter's GateEffects, as they were before S3). */
export interface GuardFacts {
  home: string;
  exists(path: string): boolean;
  projectRoot(dir: string): Promise<string | null>;
  agentDestructive(root: string): Promise<string | undefined>;
  realpath?(path: string): string;
  workspaceFile?(cwd: string): string | null;
  /** The environment (XDG_CONFIG_HOME, CDPATH); default process.env. */
  environment?: Record<string, string | undefined>;
}

// The asynchronous bridge: one Python process per test file; one check at a time.
let bridge: { child: ChildProcessWithoutNullStreams; lines: string[]; waiting: ((line: string) => void)[] } | undefined;
let queue: Promise<unknown> = Promise.resolve();

function nextLine(): Promise<string> {
  const open = bridge!;
  const line = open.lines.shift();
  return line !== undefined ? Promise.resolve(line) : new Promise((resolve) => open.waiting.push(resolve));
}

function open() {
  if (bridge) return bridge;
  const child = spawn("python3", ["-B", BRIDGE], { stdio: ["pipe", "pipe", "inherit"] });
  const lines: string[] = [];
  const waiting: ((line: string) => void)[] = [];
  const take = (line: string) => {
    const waiter = waiting.shift();
    if (waiter) waiter(line);
    else lines.push(line);
  };
  createInterface({ input: child.stdout }).on("line", take);
  child.on("exit", (code) => take(JSON.stringify({ error: `core-guard.py exited with ${code}` })));
  bridge = { child, lines, waiting };
  idle(true);
  return bridge;
}

/** An idle bridge does not keep the test process alive. */
function idle(yes: boolean) {
  const { child } = bridge!;
  for (const stream of [child, child.stdin, child.stdout] as { ref(): void; unref(): void }[]) {
    if (yes) stream.unref();
    else stream.ref();
  }
}

async function run(request: Record<string, unknown>, facts: GuardFacts): Promise<GuardDecision> {
  const { child } = open();
  idle(false);
  try {
    child.stdin.write(`${JSON.stringify(request)}\n`);
    for (;;) {
      const message = JSON.parse(await nextLine());
      if ("result" in message) return message.result as GuardDecision;
      if ("error" in message) throw new Error(message.error);
      let reply: { value?: unknown; error?: string };
      try {
        const effect = (facts as unknown as Record<string, (...args: unknown[]) => unknown>)[message.call];
        reply = { value: (await effect.apply(facts, message.args)) ?? null };
      } catch (error) {
        reply = { error: error instanceof Error ? error.message : String(error) };
      }
      child.stdin.write(`${JSON.stringify(reply)}\n`);
    }
  } finally {
    idle(true);
  }
}

/** A GuardCheck that runs the core's decision with the test's facts. */
export function coreCheck(facts: GuardFacts): GuardCheck {
  return (command, cwd, scratchDir) => {
    const request = {
      check: command, cwd, scratchDir, home: facts.home, environment: facts.environment ?? process.env,
      realpath: facts.realpath !== undefined, workspaceFile: facts.workspaceFile !== undefined,
    };
    const result = queue.then(() => run(request, facts));
    queue = result.catch(() => undefined);
    return result;
  };
}

/** An EditCheck that runs the core's edit decision with the test's facts (v0.35.0 S2). */
export function coreEditCheck(facts: GuardFacts): EditCheck {
  return (path, cwd) => {
    const request = {
      edit: path, cwd, home: facts.home, environment: facts.environment ?? process.env,
      realpath: facts.realpath !== undefined, workspaceFile: facts.workspaceFile !== undefined,
    };
    const result = queue.then(() => run(request, facts));
    queue = result.catch(() => undefined);
    return result;
  };
}
