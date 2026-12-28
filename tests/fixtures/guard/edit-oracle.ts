// The TypeScript edit and write gate (pi/lib/destructive.ts agentFileGate) as an oracle for tests/test_guard_edit.py
// (v0.35.0 S1, S2): one JSON request per line on stdin, {"cwd", "path"} (an absolute path), one JSON answer per line on
// stdout. It runs the gate with the effects pi/extensions/oasis.ts gives it (git, tools/config.py, the file system),
// as the adapter runs it, for an `edit` tool call in a session with a dialog. An answer is `ask` with the dialogs'
// "Type ... to allow ..." lines (each answered as asked), `deny` with the block reason and the recorded note, or
// `allow`. `python3 -B tests/test_guard_edit.py --record` runs it to freeze typescript-edit-decisions.json; it works
// only while pi/lib/destructive.ts still judges edits itself (before v0.35.0 T4).
import { execFileSync } from "node:child_process";
import { realpathSync } from "node:fs";
import { homedir } from "node:os";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { agentFileGate, type GateEffects, settingReader } from "../../../pi/lib/destructive.ts";
import type { MenuEntry } from "../../../pi/lib/menu.ts";
import { projectRootResolver } from "../../../pi/lib/project.ts";
import { parseAssignments } from "../../../pi/lib/status.ts";

const CONFIG_PY = fileURLToPath(new URL("../../../tools/config.py", import.meta.url));

const projectRoot = projectRootResolver(async (start) => {
  try {
    return execFileSync("git", ["-C", start, "rev-parse", "--show-toplevel"], {
      cwd: start, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"],
    }).trim() || null;
  } catch {
    return null;
  }
});
const projectConfig = async (root: string) => {
  try {
    const stdout = execFileSync("python3", ["-B", CONFIG_PY, root], { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
    return { config: parseAssignments(stdout) };
  } catch (error) {
    return { error: String(error) };
  }
};

const PROMPT = /\n\n(Type (.+?) to allow [^]*?)\. Esc, another answer or no answer within \d+ s refuses\.$/;

async function gate(request: { cwd: string; path: string }) {
  const entries: MenuEntry[] = [];
  const effects: GateEffects = {
    projectRoot: (cwd) => projectRoot(cwd),
    home: homedir(),
    agentDestructive: settingReader(projectConfig),
    appendEntry: (entry) => entries.push(entry),
    guardCheck: async () => {
      throw new Error("the edit gate asks no shell decision");
    },
    realpath: realpathSync,
  };
  const prompts: string[] = [];
  const result = await agentFileGate(effects)("edit", request.path, {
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

const lines = createInterface({ input: process.stdin });
for await (const line of lines) {
  if (!line.trim()) continue;
  let answer: unknown;
  try {
    answer = await gate(JSON.parse(line));
  } catch (error) {
    answer = { error: error instanceof Error ? error.message : String(error) };
  }
  process.stdout.write(`${JSON.stringify(answer)}\n`);
}
