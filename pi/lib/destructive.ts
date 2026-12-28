// The agent's bash gate (S3, S4; v0.34.0 S3: the core decides): every agent shell command goes to `oasis guard check`
// (lib/bash-guard.ts), whose decision this gate applies as the layer always did: the deny tier (Tier C) blocks, the
// ask tier (Tier B) waits for the user's confirmation in a dialog, and every ask decision is recorded; what
// [tooling].agent_destructive and OASIS_SCRATCH_ALLOW decide is the core's. The agent's edit and write tools go to
// `oasis guard check --edit` (v0.35.0 S2: the files that hold that setting, a checkout's oasis-checkout.toml and the
// machine file are the core's to find), with the tool's path resolved as Pi resolves it (toolPath). A core that cannot
// answer blocks the call (it fails closed). The Pi effects are injected (dialogs, appendEntry, the core calls), so it
// is tested without Pi; pi/extensions/oasis.ts only adapts ctx and pi to these interfaces. No Pi imports.
import { posix } from "node:path";
import {
  type EditCheck, editGuardFailure, type GuardAsk, type GuardCheck, type GuardDecision, guardFailure, presentedReason,
} from "./bash-guard.ts";
import { type MenuEntry, plainLine } from "./menu.ts";

/** The custom session entry type of a decision: shown to the user, never sent to the model. */
export const DECISION_ENTRY = "oasis-agent-decision";
/** How long the dialog waits for an answer; no answer refuses. */
export const ASK_TIMEOUT_MS = 2 * 60 * 1000;

const APPROVED = "Agent command approved";
const REFUSED = "Agent command refused";

export interface GateUi {
  /** ctx.ui.input: undefined when cancelled, timed out or aborted. */
  input(
    title: string, placeholder: string | undefined, options: { timeout: number; signal?: AbortSignal },
  ): Promise<string | undefined>;
}

export interface GateContext {
  cwd: string;
  /** ctx.hasUI: false in subagents and headless runs, which cannot show a dialog. */
  hasUI: boolean;
  /** The agent's abort signal: aborting the turn closes the dialog (a refusal). */
  signal?: AbortSignal;
  ui: GateUi;
}

export interface GateEffects {
  /** The home directory an edit or write tool's `~` expands to (toolPath). */
  home: string;
  /** Records a decision as a custom session entry (DECISION_ENTRY). */
  appendEntry(entry: MenuEntry): void;
  /** The core's decision on an agent shell command (lib/bash-guard.ts coreGuard over the bundled entry point). */
  guardCheck: GuardCheck;
  /** The core's decision on an edit or write tool call (lib/bash-guard.ts coreEditGuard over the bundled entry point). */
  editCheck: EditCheck;
  /**
   * OASIS_SCRATCH_ALLOW as the layer read it when it loaded (v0.24.0 S7): with `1` the core gets the temporary
   * directory (`--scratch-dir`), and an ask command on scratch projects under it runs without a dialog. Never from a
   * tool or command argument. Default: unset.
   */
  scratchAllow?: string;
  /**
   * os.tmpdir() as the layer read it when it loaded: the scratch directory the core gets with OASIS_SCRATCH_ALLOW=1,
   * when it is absolute (the core decides whether it may hold scratch projects: not `/`, home or a parent of home).
   */
  tmpdir?: string;
  timeoutMs?: number;
}

export type GateResult = { block: true; reason: string } | undefined;

/** The command without terminal control sequences, line by line. */
function shown(command: string): string {
  return command.split("\n").map(plainLine).join("\n");
}

/** Where the agent's edit or write tool writes: Pi strips a leading `@`, expands `~` and resolves from cwd. */
function toolPath(path: string, cwd: string, home: string): string {
  let target = path.startsWith("@") ? path.slice(1) : path;
  if (target === "~" || target.startsWith("~/")) target = home + target.slice(1);
  return posix.resolve(cwd, target);
}

/**
 * The dialogs of one tool call's ask operations, one each, in order; the first refusal stops them, and the decision
 * is recorded. `intro` says what the agent wants (`run` a bash command, `call` a tool) and `text` shows it. Without a
 * dialog (a subagent, a headless run) it refuses at once.
 */
function confirmer(effects: GateEffects) {
  const timeout = effects.timeoutMs ?? ASK_TIMEOUT_MS;
  const seconds = Math.round(timeout / 1000);
  return async (asks: GuardAsk[], intro: string, text: string, ctx: GateContext): Promise<GateResult> => {
    const record = recorder(effects, text);
    if (!ctx.hasUI) {
      const [first] = asks;
      return record.refuse("no dialog",
        `${first.label} needs the user's confirmation in a dialog, and this session has none (a subagent or a headless ` +
          `run); ${first.nothing}. Ask the user to ${first.user} or to confirm it from an interactive session.`);
    }
    const typed: string[] = [];
    for (const action of asks) {
      const title = `oasis: the agent wants to ${intro}\n\n${text}\n\n` +
        `Type ${action.answer} to allow ${action.label}${action.why}. Esc, another answer or no answer within ${seconds} s refuses.`;
      const reply = await ctx.ui.input(title, undefined, { timeout, signal: ctx.signal });
      const retry = `Do not retry it: ask the user whether to ${action.user}.`;
      if (reply === undefined) {
        return record.refuse("no answer",
          `The user did not confirm ${action.label} (cancelled, or no answer within ${seconds} s); ${action.nothing}. ${retry}`);
      }
      if (reply.trim() !== action.answer) {
        return record.refuse("wrong answer", `The user's answer did not confirm ${action.label}; ${action.nothing}. ${retry}`);
      }
      typed.push(action.answer);
    }
    record.approve(`typed ${typed.join(", ")}`);
    return undefined;
  };
}

/** The decision record of one tool call: an approved or refused entry with its note; a refusal blocks. */
function recorder(effects: GateEffects, text: string) {
  const record = (approved: boolean, note: string) =>
    effects.appendEntry({ label: approved ? APPROVED : REFUSED, command: text, note, output: "" });
  return {
    approve: (note: string) => record(true, note),
    refuse: (note: string, reason: string): GateResult => {
      record(false, note);
      return { block: true, reason };
    },
  };
}

/**
 * A core decision applied to one tool call, as the layer always did: an ask goes to the dialogs (confirmer); a deny
 * blocks with the core's reason in the layer's words (presentedReason), without an entry when no Tier B rule decided
 * it (note null), else recorded with the core's note; an allow with a note is recorded too.
 */
function applier(effects: GateEffects) {
  const confirm = confirmer(effects);
  return (decision: GuardDecision, intro: string, text: string, ctx: GateContext): Promise<GateResult> | GateResult => {
    if (decision.decision === "ask") return confirm(decision.asks, intro, text, ctx);
    if (decision.note === null) {
      return decision.decision === "deny" ? { block: true, reason: presentedReason(decision) } : undefined;
    }
    const record = recorder(effects, text);
    if (decision.decision === "deny") return record.refuse(decision.note, presentedReason(decision));
    record.approve(decision.note);
    return undefined;
  };
}

/**
 * The tool_call gate for agent bash commands: the core decides (`oasis guard check`, GateEffects.guardCheck) and the
 * gate applies its decision (applier): a deny of the deny tier blocks without an entry; a deny or an allow that
 * [tooling].agent_destructive, a database name that is not literal or OASIS_SCRATCH_ALLOW decided is recorded with the
 * core's note; an ask goes to the dialogs. A core that cannot answer (it exits non-zero, prints no decision, times
 * out) blocks the command: the gate fails closed.
 */
export function agentGate(effects: GateEffects): (command: string, ctx: GateContext) => Promise<GateResult> {
  const apply = applier(effects);
  // With OASIS_SCRATCH_ALLOW=1 the core gets the temporary directory; one that is not absolute holds no scratch.
  const scratchDir = effects.scratchAllow === "1" && effects.tmpdir?.startsWith("/") ? effects.tmpdir : null;
  return async (command, ctx) => {
    let decision: GuardDecision;
    try {
      decision = await effects.guardCheck(command, ctx.cwd, scratchDir, ctx.signal);
    } catch (error) {
      return { block: true, reason: guardFailure(error) };
    }
    return apply(decision, "run", shown(command), ctx);
  };
}

/**
 * The tool_call gate for the agent's edit and write tools (v0.35.0 S2): the core decides (`oasis guard check --edit`,
 * GateEffects.editCheck) on the path the tool writes (toolPath: absolute), and the gate applies its decision
 * (applier), shown as `<tool> <path>` as the agent wrote it. A path that reaches a setting file asks; the session
 * project's [tooling].agent_destructive = deny blocks it and allow never covers it (the core's rules); any other path
 * is allowed. A core that cannot answer blocks the call: the gate fails closed.
 */
export function agentFileGate(effects: GateEffects): (tool: string, path: string, ctx: GateContext) => Promise<GateResult> {
  const apply = applier(effects);
  return async (tool, path, ctx) => {
    let decision: GuardDecision;
    try {
      decision = await effects.editCheck(toolPath(path, ctx.cwd, effects.home), ctx.cwd, ctx.signal);
    } catch (error) {
      return { block: true, reason: editGuardFailure(error) };
    }
    return apply(decision, "call", shown(`${tool} ${path}`), ctx);
  };
}

/** Pi's tool_call event, as far as the gates read it. */
export interface ToolCallEvent {
  toolName: string;
  input: unknown;
}

/** Pi's ExtensionContext, as far as the gates read it: ui.input is called as a method of ui. */
export interface ToolCallContext {
  cwd: string;
  hasUI: boolean;
  signal?: AbortSignal;
  ui: GateUi;
}

/**
 * The tools that run their `command` input as shell text: Pi's bash and Gentle Shell's
 * bash_background and monitor. Each gets agentGate's decision for the same text. Calls nested in
 * another tool (codemode's tools.bash(...)) reach the tool_call handler under these names too.
 */
export const SHELL_TOOLS: readonly string[] = ["bash", "bash_background", "monitor"];

/**
 * The extension's tool_call handler: an agent shell command (SHELL_TOOLS) goes to agentGate, an
 * edit or write tool call to agentFileGate with its path, with the session's cwd, hasUI, abort
 * signal and input dialog; any other tool, or an input without a string command or path, is left alone.
 */
export function toolCallRouter(effects: GateEffects): (event: ToolCallEvent, ctx: ToolCallContext) => Promise<GateResult> {
  const gate = agentGate(effects);
  const fileGate = agentFileGate(effects);
  return async (event, ctx) => {
    const context: GateContext = {
      cwd: ctx.cwd,
      hasUI: ctx.hasUI,
      signal: ctx.signal,
      ui: { input: (title, placeholder, options) => ctx.ui.input(title, placeholder, options) },
    };
    const input = (event.input ?? {}) as { command?: unknown; path?: unknown };
    if (event.toolName === "edit" || event.toolName === "write") {
      return typeof input.path === "string" ? fileGate(event.toolName, input.path, context) : undefined;
    }
    if (!SHELL_TOOLS.includes(event.toolName)) return undefined;
    return typeof input.command === "string" ? gate(input.command, context) : undefined;
  };
}
