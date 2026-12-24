// The TypeScript guard as an oracle for tests/test_guard_differential.py (v0.34.0 S2): one JSON request per line on
// stdin, one JSON answer per line on stdout. It stays until the TypeScript classifier is removed.
//
// {"mode": "classify", "command", "context": null | FakeContext}: classifyBash, and directoryChanges with a context.
// {"mode": "gate", "command", "cwd", "fake": FakeEffects}: agentGate with fake effects (both sides build them alike).
// {"mode": "gate", "command", "cwd", "real": {"scratchDir": null | dir}}: agentGate with the effects of
//   pi/extensions/oasis.ts (git, tools/config.py, the file system), as the adapter runs it.
// {"define": name, "value": FakeContext | FakeEffects} answers nothing: later requests name it ("context" or "fake" a
//   string), so a large corpus does not repeat its session.
// A gate answer is the decision a session with a dialog reaches: `ask` with the dialogs' "Type ... to allow ..."
// lines (each answered as asked), `deny` with the block reason, or `allow`; `note` is the recorded entry's note.
import { execFileSync } from "node:child_process";
import { existsSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { classifyBash, directoryChanges, type GuardContext } from "../lib/bash-guard.ts";
import { agentGate, type GateEffects, settingReader } from "../lib/destructive.ts";
import type { MenuEntry } from "../lib/menu.ts";
import { projectRootResolver } from "../lib/project.ts";
import { parseAssignments } from "../lib/status.ts";

const CONFIG_PY = fileURLToPath(new URL("../../tools/config.py", import.meta.url));

interface FakeContext {
  cwd: string;
  home: string;
  files: string[];
  /** Whether bash writes to the setting files ask (a name rule, mirrored by the Python side). */
  settings: boolean;
}

interface FakeEffects {
  home: string;
  files: string[];
  dirs: string[];
  projects: string[];
  settings: Record<string, string | null>;
  links: Record<string, string>;
  workspace: string | null;
  environment: Record<string, string>;
  scratch?: string;
  tmpdir?: string;
}

const SETTING_NAMES = ["oasis-workspace.toml", "oasis-checkout.toml"];

function fakeContext(spec: FakeContext): GuardContext {
  const files = new Set(spec.files);
  return {
    cwd: spec.cwd,
    home: spec.home,
    exists: (path) => files.has(path),
    settingFile: spec.settings
      ? (path, word) => {
        const name = path ?? word;
        const base = name.slice(name.lastIndexOf("/") + 1);
        return SETTING_NAMES.includes(base) || name.endsWith("oasis/config.toml") ? name : null;
      }
      : undefined,
  };
}

function fakeEffects(spec: FakeEffects, entries: MenuEntry[]): GateEffects {
  const files = new Set(spec.files);
  const dirs = new Set(spec.dirs);
  const exists = (path: string) => files.has(path) || dirs.has(path) || (path.endsWith("/.") && dirs.has(path.slice(0, -2)));
  const under = (path: string, base: string) => path === base || path.startsWith(`${base}/`);
  return {
    projectRoot: async (dir) => {
      let found: string | null = null;
      for (const project of spec.projects) if (under(dir, project) && (found === null || project.length > found.length)) found = project;
      return found;
    },
    home: spec.home,
    exists,
    agentDestructive: async (root) => (root in spec.settings ? spec.settings[root] ?? undefined : "ask"),
    appendEntry: (entry) => entries.push(entry),
    realpath: (path) => {
      if (!exists(path)) throw new Error(`ENOENT: ${path}`);
      let best = "";
      for (const from of Object.keys(spec.links)) if (under(path, from) && from.length > best.length) best = from;
      return best ? spec.links[best] + path.slice(best.length) : path;
    },
    workspaceFile: () => spec.workspace,
    environment: spec.environment,
    scratchAllow: spec.scratch,
    tmpdir: spec.tmpdir,
  };
}

// The real effects, as pi/extensions/oasis.ts builds them; each git and config.py answer is kept (fixtures do not
// change while the oracle runs).
const topLevels = new Map<string, string | null>();
const projectRoot = projectRootResolver(async (start) => {
  if (!topLevels.has(start)) {
    try {
      topLevels.set(start, execFileSync("git", ["-C", start, "rev-parse", "--show-toplevel"], {
        cwd: start, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"],
      }).trim() || null);
    } catch {
      topLevels.set(start, null);
    }
  }
  return topLevels.get(start) ?? null;
});
const configs = new Map<string, { config?: Record<string, string>; error?: string }>();
const projectConfig = async (root: string) => {
  if (!configs.has(root)) {
    try {
      const stdout = execFileSync("python3", ["-B", CONFIG_PY, root], { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
      configs.set(root, { config: parseAssignments(stdout) });
    } catch (error) {
      configs.set(root, { error: String(error) });
    }
  }
  return configs.get(root)!;
};

function realEffects(scratchDir: string | null, entries: MenuEntry[]): GateEffects {
  return {
    projectRoot: (cwd) => projectRoot(cwd),
    home: homedir(),
    exists: existsSync,
    agentDestructive: settingReader(projectConfig),
    appendEntry: (entry) => entries.push(entry),
    realpath: realpathSync,
    scratchAllow: scratchDir === null ? undefined : "1",
    tmpdir: scratchDir ?? undefined,
  };
}

const PROMPT = /\n\n(Type (.+?) to allow [^]*?)\. Esc, another answer or no answer within \d+ s refuses\.$/;

async function gate(request: { command: string; cwd: string; fake?: FakeEffects; real?: { scratchDir: string | null } }) {
  const entries: MenuEntry[] = [];
  const effects = request.fake ? fakeEffects(request.fake, entries) : realEffects(request.real?.scratchDir ?? null, entries);
  const prompts: string[] = [];
  const result = await agentGate(effects)(request.command, {
    cwd: request.cwd,
    hasUI: true,
    ui: {
      input: async (title) => {
        const match = PROMPT.exec(title);
        if (!match) throw new Error(`unexpected dialog: ${title}`);
        prompts.push(match[1]);
        return match[2];
      },
    },
  });
  if (prompts.length > 0) return { decision: "ask", prompts };
  const note = entries.at(-1)?.note ?? null;
  if (result) return { decision: "deny", reason: result.reason, note };
  return { decision: "allow", note };
}

const defined = new Map<string, unknown>();

async function answer(line: string): Promise<unknown> {
  const request = JSON.parse(line);
  if (typeof request.define === "string") {
    defined.set(request.define, request.value);
    return undefined;
  }
  for (const key of ["context", "fake"]) if (typeof request[key] === "string") request[key] = defined.get(request[key]);
  try {
    if (request.mode === "classify") {
      const context = request.context ? fakeContext(request.context) : undefined;
      const result = classifyBash(request.command, context);
      return context ? { result, directories: directoryChanges(request.command, context) } : { result };
    }
    return await gate(request);
  } catch (error) {
    return { error: error instanceof Error ? error.message : String(error) };
  }
}

const lines = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of lines) {
  if (!line.trim()) continue;
  const result = await answer(line);
  if (result !== undefined) process.stdout.write(`${JSON.stringify(result)}\n`);
}
