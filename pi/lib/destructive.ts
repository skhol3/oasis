// The agent's bash gate (S3, S4; v0.34.0 S3: the core decides): every agent shell command goes to `oasis guard check`
// (lib/bash-guard.ts), whose decision this gate applies as the layer always did: the deny tier (Tier C) blocks, the
// ask tier (Tier B) waits for the user's confirmation in a dialog, and every ask decision is recorded; what
// [tooling].agent_destructive and OASIS_SCRATCH_ALLOW decide is the core's. A core that cannot answer blocks the
// command (it fails closed). The agent's edit and write tools on the files that hold that setting (agentFileGate),
// and on a checkout's oasis-checkout.toml and the machine file, are judged here: the core has no edit mode yet. The
// Pi effects are injected (dialogs, appendEntry, the configuration read, the core call), so it is tested without Pi;
// pi/extensions/oasis.ts only adapts ctx and pi to these interfaces. No Pi imports.
import { posix } from "node:path";
import { type GuardAsk, type GuardCheck, type GuardDecision, guardFailure, presentedReason } from "./bash-guard.ts";
import { type MenuEntry, plainLine } from "./menu.ts";
import { CHECKOUT_NAME, findWorkspaceFile, machineFile, WORKSPACE_NAME } from "./project.ts";

/** The custom session entry type of a decision: shown to the user, never sent to the model. */
export const DECISION_ENTRY = "oasis-agent-decision";
/** How long the dialog waits for an answer; no answer refuses. */
export const ASK_TIMEOUT_MS = 2 * 60 * 1000;
/** The values of [tooling].agent_destructive; anything else (or an unreadable configuration) is ask. */
export const AGENT_DESTRUCTIVE = ["ask", "deny", "allow"] as const;
export type AgentDestructive = (typeof AGENT_DESTRUCTIVE)[number];

const APPROVED = "Agent command approved";
const REFUSED = "Agent command refused";
// The files that hold [tooling].agent_destructive: a workspace file in the session's directory or
// above it, where tools/config.py finds it (an oasis-checkout.toml refuses the key).
// Also the workspace file a linked worktree reads through git (findWorkspaceFile), and the machine
// file, which holds the Odoo source paths (see settingFiles). A checkout's oasis-checkout.toml
// sets its checkout_slug, the database namespace, and its environment (see checkoutFiles).
const SETTING_NAMES = new Set([WORKSPACE_NAME]);
const NOTE = " (it holds [tooling].agent_destructive)";
const MACHINE_NOTE = " (the machine file: setup copies its Odoo source paths into a converted workspace file)";
const CHECKOUT_NOTE = " (it sets checkout_slug, the database namespace, and the environment)";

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
  /** The session's Odoo checkout root, or null outside a project (the edit and write gate). */
  projectRoot(cwd: string): Promise<string | null>;
  home: string;
  /** AGENT_DESTRUCTIVE of tools/config.py for root; undefined when the configuration cannot be read. */
  agentDestructive(root: string): Promise<string | undefined>;
  /** Records a decision as a custom session entry (DECISION_ENTRY). */
  appendEntry(entry: MenuEntry): void;
  /** The core's decision on an agent shell command (lib/bash-guard.ts coreGuard over the bundled entry point). */
  guardCheck: GuardCheck;
  /** realpathSync: the real path of an existing path; throws when it does not exist. Default: none. */
  realpath?(path: string): string;
  /** The workspace file a session in cwd reads (project.ts findWorkspaceFile, the default). */
  workspaceFile?(cwd: string): string | null;
  /** The environment the machine file is found from (XDG_CONFIG_HOME). Default: process.env. */
  environment?: Record<string, string | undefined>;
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

/** An edit tool call on a setting file (agentFileGate); for a bash write the core gives a GuardAsk. */
interface EditAction {
  command: "edit";
  file: string;
}

/** The command without terminal control sequences, line by line. */
function shown(command: string): string {
  return command.split("\n").map(plainLine).join("\n");
}

function setting(value: string | undefined): AgentDestructive {
  return AGENT_DESTRUCTIVE.find((known) => known === value) ?? "ask";
}

/** A path's real path through effects.realpath (its directory's when it does not exist), else itself. */
function realOf(effects: GateEffects): (path: string) => string {
  return (path) => {
    if (!effects.realpath) return path;
    try {
      return effects.realpath(path);
    } catch {
      try {
        return posix.join(effects.realpath(posix.dirname(path)), posix.basename(path));
      } catch {
        return path;
      }
    }
  };
}

/** The machine files a write may reach: where tools/config.py reads it, and ~/.config's in any case. */
function machineFiles(effects: GateEffects): Set<string> {
  const real = realOf(effects);
  const files = [machineFile(effects.environment ?? process.env, effects.home), machineFile({}, effects.home)];
  return new Set(files.flatMap((file) => [posix.normalize(file), real(file)]));
}

/**
 * The setting file an edit or write tool call on `path` (absolute) reaches from a session in cwd (the core's
 * setting_files judges a bash write the same way): a path named
 * oasis-workspace.toml in cwd or above it, the workspace file the session's
 * checkout reads when it is elsewhere (a linked worktree outside the workspace directory reads its
 * main checkout's, found through git), or the machine file (machineFiles); as written or as its real
 * path (a link, or a linked directory, reaches the file it names; above the real cwd too). Any path
 * named oasis-checkout.toml is a candidate here; checkoutFiles keeps those at a checkout's root.
 */
function settingFiles(effects: GateEffects, cwd: string): (path: string) => string | null {
  const real = realOf(effects);
  const exact = machineFiles(effects);
  const governed = (effects.workspaceFile ?? findWorkspaceFile)(cwd);
  if (governed) for (const file of [posix.normalize(governed), real(governed)]) exact.add(file);
  const governing = new Set<string>();
  for (const start of [posix.normalize(cwd), real(cwd)]) {
    for (let dir = start; ; dir = posix.dirname(dir)) {
      governing.add(dir);
      if (dir === posix.dirname(dir)) break;
    }
  }
  return (path) => {
    const candidates = [path, real(path)];
    for (const candidate of candidates) {
      if (exact.has(candidate)) return candidate;
      if (SETTING_NAMES.has(posix.basename(candidate)) && governing.has(posix.dirname(candidate))) return candidate;
    }
    return candidates.find((candidate) => posix.basename(candidate) === CHECKOUT_NAME) ?? null;
  };
}

/**
 * The ask actions without the oasis-checkout.toml edits tools/config.py never reads: a file of that
 * name counts at a checkout's root (projectRoot of its directory is that directory, as written or
 * as its real path): the session's checkout, one a literal cd or --project target reaches, a linked
 * worktree outside its workspace (found through git).
 */
async function checkoutFiles(effects: GateEffects, asks: EditAction[]): Promise<EditAction[]> {
  const real = realOf(effects);
  const kept: EditAction[] = [];
  for (const action of asks) {
    if (posix.basename(action.file) === CHECKOUT_NAME) {
      const dirs = new Set([posix.dirname(action.file), posix.dirname(real(action.file))]);
      let root = false;
      for (const dir of dirs) {
        const found = await effects.projectRoot(dir);
        if (found !== null && (found === dir || found === real(dir))) root = true;
      }
      if (!root) continue;
    }
    kept.push(action);
  }
  return kept;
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
 * The tool_call gate for agent bash commands: the core decides (`oasis guard check`, GateEffects.guardCheck) and the
 * gate applies its decision. A deny of the deny tier blocks with the core's reason in the layer's words
 * (presentedReason), without an entry; a deny or an allow that [tooling].agent_destructive, a database name that is
 * not literal or OASIS_SCRATCH_ALLOW decided is recorded with the core's note; an ask goes to the dialogs. A core
 * that cannot answer (it exits non-zero, prints no decision, times out) blocks the command: the gate fails closed.
 */
export function agentGate(effects: GateEffects): (command: string, ctx: GateContext) => Promise<GateResult> {
  const confirm = confirmer(effects);
  // With OASIS_SCRATCH_ALLOW=1 the core gets the temporary directory; one that is not absolute holds no scratch.
  const scratchDir = effects.scratchAllow === "1" && effects.tmpdir?.startsWith("/") ? effects.tmpdir : null;
  return async (command, ctx) => {
    let decision: GuardDecision;
    try {
      decision = await effects.guardCheck(command, ctx.cwd, scratchDir, ctx.signal);
    } catch (error) {
      return { block: true, reason: guardFailure(error) };
    }
    const text = shown(command);
    if (decision.decision === "ask") return confirm(decision.asks, "run", text, ctx);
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
 * The tool_call gate for the agent's edit and write tools: a path that reaches a setting file (see settingFiles and
 * checkoutFiles) goes through the ask tier, as `<tool> <path>`; any other path is allowed. The session project's
 * [tooling].agent_destructive = deny blocks it; allow never covers it (the agent may not change its own permission
 * without the user), so it always reaches the dialog, or is refused without one.
 */
export function agentFileGate(effects: GateEffects): (tool: string, path: string, ctx: GateContext) => Promise<GateResult> {
  const confirm = confirmer(effects);
  return async (tool, path, ctx) => {
    const target = toolPath(path, ctx.cwd, effects.home);
    const file = settingFiles(effects, ctx.cwd)(target);
    if (file === null) return undefined;
    const kept = await checkoutFiles(effects, [{ command: "edit", file }]);
    if (kept.length === 0) return undefined;
    const text = shown(`${tool} ${path}`);
    const root = await effects.projectRoot(ctx.cwd);
    const mode: AgentDestructive = root ? setting(await effects.agentDestructive(root)) : "ask";
    const label = `editing ${file}`;
    if (mode === "deny") {
      return recorder(effects, text).refuse("agent_destructive = deny",
        `${label} is denied to agents by [tooling].agent_destructive = "deny" in this project's configuration; ` +
          "nothing changed. Ask the user to make the change.");
    }
    const machine = machineFiles(effects);
    const why = machine.has(file) ? MACHINE_NOTE : posix.basename(file) === CHECKOUT_NAME ? CHECKOUT_NOTE : NOTE;
    return confirm([{ command: "edit", file, label, answer: "yes", why, nothing: "nothing changed", user: "make the change" }],
      "call", text, ctx);
  };
}

/** What tools/config.py read for a root, as the extension's projectConfig returns it. */
export type ProfileRead = (root: string) => Promise<{ config?: Record<string, string>; error?: string }>;

/**
 * GateEffects.agentDestructive over a config.py read: AGENT_DESTRUCTIVE when the configuration
 * loads; undefined (so ask) when it reports an error, lacks the key or the read throws.
 */
export function settingReader(read: ProfileRead): (root: string) => Promise<string | undefined> {
  return async (root) => {
    try {
      return (await read(root)).config?.AGENT_DESTRUCTIVE;
    } catch {
      return undefined;
    }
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
