import { test } from "node:test";
import assert from "node:assert/strict";
import type { GuardDecision } from "../lib/bash-guard.ts";
import { blockReason, coreCheck, coreEditCheck, type GuardFacts } from "./core-guard.ts";
import type { MenuEntry } from "../lib/menu.ts";
import {
  agentFileGate, agentGate, ASK_TIMEOUT_MS, type GateContext, type GateEffects, toolCallRouter,
} from "../lib/destructive.ts";

// The bash gate (S3, S4) and the edit and write gate with every Pi effect faked: what they block, ask and record.
// v0.34.0 S3 (bash) and v0.35.0 S2 (edit and write): the core decides (pi/tests/core-guard.ts coreCheck and
// coreEditCheck: tools/guard.py with these facts), the gate presents. Which decision the core takes is pinned by the
// core's tests (tests/test_guard*.py); these pin how the layer applies it.
const ROOT = "/work/shop";
const DROP = "oasis --project /work/shop drop-database shop_dev_old";
const STOP = "oasis --project /work/shop stop --postgres";
const PURGE = "oasis --project /work/shop trash empty --older-than 0 --confirm /work/shop";
const SECONDS = ASK_TIMEOUT_MS / 1000;
// v0.16.0 S1: Tier B in the policy table, so they ask like drop-database (before: denied).
const WORKTREE = "oasis --project /work/shop create-worktree feat feature/x";

interface Setup {
  root?: string | null;
  /** AGENT_DESTRUCTIVE as config.py printed it; undefined when the profile could not be read. */
  setting?: string | undefined;
  hasUI?: boolean;
  answers?: (string | undefined)[];
  /** realpath of the file system: identity unless given. */
  realpath?: (path: string) => string;
  cwd?: string;
  /** projectRoot of a directory (the session's and every target's); default: `root` for any. */
  roots?: (dir: string) => string | null;
  /** The environment the machine file is found from (XDG_CONFIG_HOME); default: none set. */
  environment?: Record<string, string | undefined>;
  /** OASIS_SCRATCH_ALLOW as the layer read it (S7); default: unset. */
  scratch?: string;
  /** The file check (existsSync); default: nothing exists. */
  exists?: (path: string) => boolean;
}

function harness(options: Setup = {}) {
  const entries: MenuEntry[] = [];
  const prompts: { title: string; placeholder: string | undefined; options: { timeout?: number; signal?: AbortSignal } }[] = [];
  const settingsRead: string[] = [];
  const answers = [...(options.answers ?? [])];
  const facts: GuardFacts = {
    projectRoot: async (dir) => (options.roots ? options.roots(dir) : options.root === undefined ? ROOT : options.root),
    home: "/home/u",
    exists: options.exists ?? (() => false),
    agentDestructive: async (root) => {
      settingsRead.push(root);
      return "setting" in options ? options.setting : "ask";
    },
    realpath: options.realpath ?? ((path) => path),
    environment: options.environment ?? {},
  };
  const effects: GateEffects = {
    home: facts.home,
    appendEntry: (entry) => entries.push(entry),
    guardCheck: coreCheck(facts),
    editCheck: coreEditCheck(facts),
    scratchAllow: options.scratch,
    tmpdir: "/tmp",
  };
  const signal = new AbortController().signal;
  const ctx: GateContext = {
    cwd: options.cwd ?? `${ROOT}/addons`,
    hasUI: options.hasUI ?? true,
    signal,
    ui: {
      input: async (title, placeholder, dialog) => {
        prompts.push({ title, placeholder, options: dialog });
        assert.ok(answers.length > 0, `unexpected dialog: ${title}`);
        return answers.shift();
      },
    },
  };
  const gate = agentGate(effects);
  const fileGate = agentFileGate(effects);
  return {
    gate: (command: string) => gate(command, ctx),
    file: (tool: string, path: string) => fileGate(tool, path, ctx),
    entries, prompts, settingsRead, signal,
  };
}

test("the deny tier blocks exactly as before, without a dialog or an entry", async () => {
  const inProject = harness();
  assert.deepEqual(await inProject.gate("psql -l"), { block: true, reason: blockReason("psql", ROOT) });
  assert.deepEqual(await inProject.gate("oasis --project /p menu"), { block: true, reason: blockReason("menu", "") });
  assert.deepEqual(await inProject.gate(`${DROP}; dropdb x`), { block: true, reason: blockReason("dropdb", ROOT) });
  const outside = harness({ root: null });
  assert.equal(await outside.gate("psql -l"), undefined);
  assert.deepEqual(await outside.gate("oasis --project /p menu"), { block: true, reason: blockReason("menu", "") });
  for (const run of [inProject, outside]) {
    assert.deepEqual(run.prompts, []);
    assert.deepEqual(run.entries, []);
  }
});

test("allowed commands run without a dialog, an entry or reading the setting", async () => {
  const run = harness();
  for (const command of [
    "oasis --project /work/shop test-module coffee", "oasis --project /work/shop prune-test-databases --apply",
    "oasis --project /work/shop stop", "oasis --project /work/shop trash restore shop_dev_old_trash_20261124_101500",
    // S6: restart, stop --force and status act on the checkout's own server.
    "oasis --project /work/shop restart", "oasis --project /work/shop restart -d shop_dev_x --workers=0",
    "oasis --project /work/shop restart --database shop_dev_x", "oasis --project /work/shop stop --force",
    "oasis --project /work/shop status", "~/.agents/skills/oasis/tools/stop --force",
    "~/.agents/skills/oasis/tools/restart",
    "oasis --project /work/shop drop-database --help", "git status",
    // v0.12.1 S5: the native odoo-bin line only prints.
    "oasis --project /work/shop start --print-command -d shop_dev_x", "oasis --project /work/shop restart --print-command",
    "~/.agents/skills/oasis/tools/restart --print-command --http-port 8070",
  ]) {
    assert.equal(await run.gate(command), undefined, command);
  }
  assert.deepEqual([run.prompts, run.entries, run.settingsRead], [[], [], []]);
});

test("drop-database asks to type the database name and runs when it matches", async () => {
  const run = harness({ answers: ["shop_dev_old"] });
  assert.equal(await run.gate(DROP), undefined);
  assert.equal(run.prompts.length, 1);
  const [prompt] = run.prompts;
  assert.equal(prompt.title,
    `oasis: the agent wants to run\n\n${DROP}\n\n` +
      `Type shop_dev_old to allow drop-database shop_dev_old. Esc, another answer or no answer within ${SECONDS} s refuses.`);
  assert.equal(prompt.placeholder, undefined);
  assert.deepEqual(prompt.options, { timeout: ASK_TIMEOUT_MS, signal: run.signal });
  assert.deepEqual(run.entries, [{ label: "Agent command approved", command: DROP, note: "typed shop_dev_old", output: "" }]);
  assert.deepEqual(run.settingsRead, [ROOT]);
});

test("the dialog is bounded in time: about two minutes", () => {
  assert.equal(ASK_TIMEOUT_MS, 2 * 60 * 1000);
});

test("a wrong answer, `yes` for drop-database, cancel or no answer blocks and records the refusal", async () => {
  for (const [answer, note, reason] of [
    ["shop_dev_other", "wrong answer",
      "The user's answer did not confirm drop-database shop_dev_old; nothing ran. Do not retry it: ask the user " +
        "whether to run it."],
    ["yes", "wrong answer",
      "The user's answer did not confirm drop-database shop_dev_old; nothing ran. Do not retry it: ask the user " +
        "whether to run it."],
    [undefined, "no answer",
      `The user did not confirm drop-database shop_dev_old (cancelled, or no answer within ${SECONDS} s); nothing ran. ` +
        "Do not retry it: ask the user whether to run it."],
  ] as const) {
    const run = harness({ answers: [answer] });
    assert.deepEqual(await run.gate(DROP), { block: true, reason }, String(answer));
    assert.deepEqual(run.entries, [{ label: "Agent command refused", command: DROP, note, output: "" }]);
  }
});

test("stop --postgres, trash empty --confirm and create-worktree ask to type yes", async () => {
  for (const [command, label] of [[STOP, "stop --postgres"], [PURGE, "trash empty --confirm"],
    [WORKTREE, "create-worktree"]]) {
    const approved = harness({ answers: [" yes "] });
    assert.equal(await approved.gate(command), undefined, command);
    assert.equal(approved.prompts[0].title,
      `oasis: the agent wants to run\n\n${command}\n\n` +
        `Type yes to allow ${label}. Esc, another answer or no answer within ${SECONDS} s refuses.`);
    assert.deepEqual(approved.entries, [{ label: "Agent command approved", command, note: "typed yes", output: "" }]);
    const refused = harness({ answers: ["YES"] });
    assert.deepEqual(await refused.gate(command), {
      block: true,
      reason: `The user's answer did not confirm ${label}; nothing ran. Do not retry it: ask the user whether to run it.`,
    });
    assert.deepEqual(refused.entries, [{ label: "Agent command refused", command, note: "wrong answer", output: "" }]);
  }
});

test("every ask command of one bash call is confirmed, in order; the first refusal stops", async () => {
  const command = `${DROP} && ${STOP}`;
  const both = harness({ answers: ["shop_dev_old", "yes"] });
  assert.equal(await both.gate(command), undefined);
  assert.equal(both.prompts.length, 2);
  assert.match(both.prompts[1].title, /Type yes to allow stop --postgres\./);
  assert.deepEqual(both.entries, [{ label: "Agent command approved", command, note: "typed shop_dev_old, yes", output: "" }]);
  const first = harness({ answers: [undefined] });
  assert.equal((await first.gate(command))?.block, true);
  assert.equal(first.prompts.length, 1);
  assert.deepEqual(first.entries, [{ label: "Agent command refused", command, note: "no answer", output: "" }]);
});

test("without a UI (subagent, headless) an ask command is blocked without a dialog", async () => {
  const run = harness({ hasUI: false });
  assert.deepEqual(await run.gate(STOP), {
    block: true,
    reason: "stop --postgres needs the user's confirmation in a dialog, and this session has none (a subagent or a " +
      "headless run); nothing ran. Ask the user to run it or to confirm it from an interactive session.",
  });
  assert.deepEqual(run.prompts, []);
  assert.deepEqual(run.entries, [{ label: "Agent command refused", command: STOP, note: "no dialog", output: "" }]);
});

test("a database name that is not literal is refused before any dialog", async () => {
  const command = "oasis --project /work/shop drop-database $NAME";
  const run = harness();
  assert.deepEqual(await run.gate(command), {
    block: true,
    reason: "drop-database needs the database name written literally as its first argument, so the user can confirm " +
      "it; nothing ran. Rewrite the command with the name, or ask the user to run it.",
  });
  assert.deepEqual(run.prompts, []);
  assert.deepEqual(run.entries, [{ label: "Agent command refused", command, note: "database name not literal", output: "" }]);
});

test("agent_destructive = deny turns ask into deny; allow runs without a dialog; both are recorded", async () => {
  const denied = harness({ setting: "deny" });
  assert.deepEqual(await denied.gate(DROP), {
    block: true,
    reason: "drop-database shop_dev_old is denied to agents by [tooling].agent_destructive = \"deny\" in this " +
      "project's configuration; nothing ran. Ask the user to run it.",
  });
  assert.deepEqual(denied.entries, [{ label: "Agent command refused", command: DROP, note: "agent_destructive = deny", output: "" }]);
  const allowed = harness({ setting: "allow", hasUI: false });
  assert.equal(await allowed.gate(PURGE), undefined);
  assert.deepEqual(allowed.prompts, []);
  assert.deepEqual(allowed.entries, [{ label: "Agent command approved", command: PURGE, note: "agent_destructive = allow", output: "" }]);
  // allow never lifts the deny tier.
  assert.deepEqual(await allowed.gate(`${PURGE}; psql`), { block: true, reason: blockReason("psql", ROOT) });
});

test("the dialog and the entry show the command without terminal control sequences", async () => {
  const command = "oasis --project /work/shop stop --postgres # \x1b[2K\x1b[1Ahidden\x07";
  const run = harness({ answers: ["yes"] });
  assert.equal(await run.gate(command), undefined);
  assert.ok(run.prompts[0].title.includes("oasis --project /work/shop stop --postgres # hidden\n"), run.prompts[0].title);
  assert.ok(!/[\x00-\x09\x0b-\x1f\x7f]/.test(run.prompts[0].title));
  assert.equal(run.entries[0].command, "oasis --project /work/shop stop --postgres # hidden");
});

// The extension's tool_call handler is toolCallRouter: Pi's event and context in, the gates' result out.
function piContext(options: { hasUI?: boolean; answers?: (string | undefined)[] } = {}) {
  const prompts: { title: string; options: unknown }[] = [];
  const answers = [...(options.answers ?? [])];
  // Pi's ui is an object whose methods may use `this`.
  const ui = {
    answers,
    async input(this: { answers: (string | undefined)[] }, title: string, _placeholder?: string, dialog?: unknown) {
      prompts.push({ title, options: dialog });
      return this.answers.shift();
    },
    notify() {},
  };
  const signal = new AbortController().signal;
  return { ctx: { cwd: `${ROOT}/addons`, hasUI: options.hasUI ?? true, signal, mode: "tui", ui }, prompts, signal };
}

function router(setting = "ask") {
  const entries: MenuEntry[] = [];
  const facts: GuardFacts = {
    projectRoot: async () => ROOT, home: "/home/u", exists: () => false,
    agentDestructive: async () => setting, realpath: (path) => path,
  };
  const route = toolCallRouter({
    home: facts.home, appendEntry: (entry) => entries.push(entry), guardCheck: coreCheck(facts),
    editCheck: coreEditCheck(facts),
  });
  return { route, entries };
}

test("toolCallRouter sends bash to the bash gate and edit or write to the file gate, with Pi's context", async () => {
  const { route, entries } = router();
  const headless = piContext({ hasUI: false });
  assert.equal((await route({ toolName: "bash", input: { command: STOP } }, headless.ctx))?.block, true);
  assert.equal(entries.at(-1)?.note, "no dialog");
  const pi = piContext({ answers: ["yes", "no"] });
  assert.equal(await route({ toolName: "write", input: { path: WORKSPACE, content: "x" } }, pi.ctx), undefined);
  assert.deepEqual(pi.prompts[0].options, { timeout: ASK_TIMEOUT_MS, signal: pi.signal });
  assert.ok(pi.prompts[0].title.includes(`\n\nwrite ${WORKSPACE}\n\n`), pi.prompts[0].title);
  assert.deepEqual(await route({ toolName: "edit", input: { path: "../oasis-workspace.toml" } }, pi.ctx), {
    block: true,
    reason: `The user's answer did not confirm editing ${WORKSPACE}; nothing changed. Do not retry it: ask the user ` +
      "whether to make the change.",
  });
  assert.deepEqual(entries.map((entry) => [entry.label, entry.command]), [
    ["Agent command refused", STOP], ["Agent command approved", `write ${WORKSPACE}`],
    ["Agent command refused", "edit ../oasis-workspace.toml"],
  ]);
});

test("toolCallRouter leaves other tools and malformed inputs alone, and reads nothing for them", async () => {
  const { route, entries } = router();
  const pi = piContext();
  for (const event of [
    { toolName: "read", input: { path: WORKSPACE } }, { toolName: "grep", input: { pattern: "psql" } },
    { toolName: "bash", input: { command: 42 } }, { toolName: "bash", input: {} },
    { toolName: "edit", input: { path: ["x"] } }, { toolName: "write", input: {} },
    { toolName: "bash", input: { command: "git status" } }, { toolName: "edit", input: { path: "models/sale.py" } },
  ]) {
    assert.equal(await route(event, pi.ctx), undefined, JSON.stringify(event));
  }
  assert.deepEqual([pi.prompts, entries], [[], []]);
  // The deny tier still answers through the router.
  assert.deepEqual(await route({ toolName: "bash", input: { command: "psql -l" } }, pi.ctx),
    { block: true, reason: blockReason("psql", ROOT) });
});

// S1 (v0.15.1): every tool that runs shell text gets the decision of bash for the same command text.
const SHELL = ["bash", "bash_background", "monitor"];

/** The tool's input around a command, as Gentle Shell's bash_background and monitor take it. */
function shellInput(tool: string, command: unknown): Record<string, unknown> {
  return tool === "monitor" ? { command, timeout_seconds: 60 } : { command };
}

test("SHELL_TOOLS lists every tool that runs shell text, in one place", async () => {
  const destructive = await import("../lib/destructive.ts") as Record<string, unknown>;
  assert.deepEqual(destructive.SHELL_TOOLS, SHELL);
});

test("toolCallRouter denies the same command text in bash, bash_background and monitor", async () => {
  for (const tool of SHELL) {
    const { route, entries } = router();
    const pi = piContext();
    for (const [command, reason] of [
      ["psql -l", blockReason("psql", ROOT)],
      ["oasis --project /p menu", blockReason("menu", "")],
    ]) {
      assert.deepEqual(await route({ toolName: tool, input: shellInput(tool, command) }, pi.ctx),
        { block: true, reason }, `${tool}: ${command}`);
    }
    assert.deepEqual([pi.prompts, entries], [[], []], tool);
  }
});

test("toolCallRouter asks for the same command text in bash, bash_background and monitor, honoring agent_destructive", async () => {
  for (const tool of SHELL) {
    const asked = router();
    const pi = piContext({ answers: ["yes", "no"] });
    assert.equal(await asked.route({ toolName: tool, input: shellInput(tool, STOP) }, pi.ctx), undefined, tool);
    assert.deepEqual(pi.prompts[0].options, { timeout: ASK_TIMEOUT_MS, signal: pi.signal });
    assert.ok(pi.prompts[0].title.includes(`the agent wants to run\n\n${STOP}\n\n`), pi.prompts[0].title);
    const refused = await asked.route({ toolName: tool, input: shellInput(tool, STOP) }, pi.ctx);
    assert.equal(refused?.block, true, tool);
    assert.deepEqual(asked.entries.map((entry) => [entry.label, entry.command, entry.note]), [
      ["Agent command approved", STOP, "typed yes"], ["Agent command refused", STOP, "wrong answer"],
    ], tool);

    const headless = router();
    const none = piContext({ hasUI: false });
    assert.equal((await headless.route({ toolName: tool, input: shellInput(tool, STOP) }, none.ctx))?.block, true, tool);
    assert.deepEqual(headless.entries.map((entry) => [entry.label, entry.note]), [["Agent command refused", "no dialog"]]);

    const allowed = router("allow");
    const quiet = piContext();
    assert.equal(await allowed.route({ toolName: tool, input: shellInput(tool, DROP) }, quiet.ctx), undefined, tool);
    assert.deepEqual(quiet.prompts, []);
    assert.deepEqual(allowed.entries, [{ label: "Agent command approved", command: DROP, note: "agent_destructive = allow", output: "" }]);

    // The same decision as bash, reason included, for the deny setting.
    const denied = router("deny");
    const bash = router("deny");
    assert.deepEqual(await denied.route({ toolName: tool, input: shellInput(tool, STOP) }, piContext().ctx),
      await bash.route({ toolName: "bash", input: { command: STOP } }, piContext().ctx), tool);
    assert.equal(denied.entries.at(-1)?.note, "agent_destructive = deny");
  }
});

test("toolCallRouter allows other command text in every shell tool, and leaves inputs without one and other tools alone", async () => {
  const { route, entries } = router();
  const pi = piContext();
  for (const tool of SHELL) {
    for (const input of [shellInput(tool, "git status"), shellInput(tool, 42), shellInput(tool, undefined), {}]) {
      assert.equal(await route({ toolName: tool, input }, pi.ctx), undefined, `${tool} ${JSON.stringify(input)}`);
    }
    assert.equal(await route({ toolName: tool, input: undefined }, pi.ctx), undefined, tool);
  }
  for (const event of [
    { toolName: "job_stop", input: { id: "1" } }, { toolName: "job_list", input: {} },
    { toolName: "codemode", input: { command: "psql -l" } }, { toolName: "shell", input: { command: STOP } },
  ]) {
    assert.equal(await route(event, pi.ctx), undefined, JSON.stringify(event));
  }
  assert.deepEqual([pi.prompts, entries], [[], []]);
});

test("the extension's tool_call handler is toolCallRouter over the Pi effects", async () => {
  const { readFileSync } = await import("node:fs");
  const flat = readFileSync(new URL("../extensions/oasis.ts", import.meta.url), "utf8").split(/\s+/).join(" ");
  for (const part of [
    "const routeToolCall = toolCallRouter(gateEffects);",
    "pi.on(\"tool_call\", (event, ctx) => routeToolCall(event, ctx));",
    "editCheck: coreEditGuard(OASIS),",
    "appendEntry: (entry) => pi.appendEntry(DECISION_ENTRY, entry),",
    "guardCheck: coreGuard(OASIS),",
    "pi.registerEntryRenderer(DECISION_ENTRY, renderMenuEntry);",
  ]) {
    assert.ok(flat.includes(part), part);
  }
  // The gates get the core's guard over the bundled entry point and the home directory; lib/destructive.ts passes the
  // command, the cwd and the scratch directory to it and classifies nothing itself.
  assert.ok(flat.includes("const OASIS = fileURLToPath(new URL(\"../../oasis\", import.meta.url));"));
  assert.match(flat, /const gateEffects: GateEffects = \{[^}]*home: homedir\(\),[^}]*guardCheck: coreGuard\(OASIS\),/);
  const lib = readFileSync(new URL("../lib/destructive.ts", import.meta.url), "utf8");
  assert.ok(lib.includes("decision = await effects.guardCheck(command, ctx.cwd, scratchDir, ctx.signal);"));
  assert.doesNotMatch(lib, /classifyBash|directoryChanges/);
  assert.deepEqual([...lib.matchAll(/ from "([^"]+)";/g)].map((match) => match[1]),
    ["node:path", "./bash-guard.ts", "./menu.ts"]);
});

const WORKSPACE = `${ROOT}/oasis-workspace.toml`;
const NOTE = "(it holds [tooling].agent_destructive)";

test("the agent's edit and write of a setting file ask to type yes, naming the file, and are recorded", async () => {
  for (const [tool, path, file] of [
    ["edit", "../oasis-workspace.toml", WORKSPACE],
    ["edit", "@../oasis-workspace.toml", WORKSPACE],
    ["write", "/work/oasis-workspace.toml", "/work/oasis-workspace.toml"],
  ] as const) {
    const run = harness({ answers: ["yes"] });
    assert.equal(await run.file(tool, path), undefined, path);
    assert.equal(run.prompts.length, 1, path);
    assert.equal(run.prompts[0].title,
      `oasis: the agent wants to call\n\n${tool} ${path}\n\n` +
        `Type yes to allow editing ${file} ${NOTE}. Esc, another answer or no answer within ${SECONDS} s refuses.`);
    assert.deepEqual(run.prompts[0].options, { timeout: ASK_TIMEOUT_MS, signal: run.signal });
    assert.deepEqual(run.entries, [{ label: "Agent command approved", command: `${tool} ${path}`, note: "typed yes", output: "" }]);
  }
});

test("a refused, unanswered or dialog-less edit of a setting file is blocked and recorded", async () => {
  const path = "../oasis-workspace.toml";
  const wrong = harness({ answers: ["allow"] });
  assert.deepEqual(await wrong.file("edit", path), {
    block: true,
    reason: `The user's answer did not confirm editing ${WORKSPACE}; nothing changed. Do not retry it: ask the user ` +
      "whether to make the change.",
  });
  assert.deepEqual(wrong.entries, [{ label: "Agent command refused", command: `edit ${path}`, note: "wrong answer", output: "" }]);
  const none = harness({ answers: [undefined] });
  assert.equal((await none.file("write", path))?.block, true);
  assert.equal(none.entries[0].note, "no answer");
  const headless = harness({ hasUI: false });
  assert.deepEqual(await headless.file("edit", path), {
    block: true,
    reason: `editing ${WORKSPACE} needs the user's confirmation in a dialog, and this session has none (a subagent or a ` +
      "headless run); nothing changed. Ask the user to make the change or to confirm it from an interactive session.",
  });
  assert.deepEqual(headless.prompts, []);
  assert.deepEqual(headless.entries, [{ label: "Agent command refused", command: `edit ${path}`, note: "no dialog", output: "" }]);
  const denied = harness({ setting: "deny" });
  assert.deepEqual(await denied.file("edit", path), {
    block: true,
    reason: `editing ${WORKSPACE} is denied to agents by [tooling].agent_destructive = "deny" in this project's ` +
      "configuration; nothing changed. Ask the user to make the change.",
  });
  // allow never lets the agent change its own permission: the dialog still runs, and without a
  // UI the edit is refused.
  const allowedHeadless = harness({ setting: "allow", hasUI: false });
  assert.equal((await allowedHeadless.file("edit", path) as { block: boolean }).block, true);
  assert.deepEqual(allowedHeadless.entries, [{ label: "Agent command refused", command: `edit ${path}`, note: "no dialog", output: "" }]);
  const allowedDialog = harness({ setting: "allow", answers: ["yes"] });
  assert.equal(await allowedDialog.file("edit", path), undefined);
  assert.equal(allowedDialog.prompts.length, 1);
  assert.deepEqual(allowedDialog.entries.map((entry) => entry.label), ["Agent command approved"]);
});

test("other files, setting names below the session directory and symlinks are judged by the file they reach", async () => {
  const run = harness();
  for (const path of [
    `${ROOT}/addons/coffee/models/sale.py`, `${ROOT}/dev/odoo.conf`, `${ROOT}/oasis-checkout.toml.bak`,
    `${ROOT}/addons/coffee/oasis-workspace.toml`, "/tmp/oasis-workspace.toml", `${ROOT}/oasis-workspace.toml.bak`,
    // An oasis-checkout.toml below the checkout root: tools/config.py never reads it.
    `${ROOT}/addons/coffee/oasis-checkout.toml`,
    // The profile format before v0.12.0: nothing reads it since v0.21.0 (S6).
    `${ROOT}/.odoo19-agent.toml`, `${ROOT}/addons/.odoo19-agent.toml`,
  ]) {
    assert.equal(await run.file("write", path), undefined, path);
  }
  assert.deepEqual([run.prompts, run.entries, run.settingsRead], [[], [], []]);
  // A link (or a linked directory) that reaches a setting file is that file.
  const linked = harness({
    hasUI: false,
    realpath: (path) => (path === "/tmp/link.toml" ? WORKSPACE : path.replace(/^\/tmp\/dir\//, `${ROOT}/`)),
  });
  for (const path of ["/tmp/link.toml", "/tmp/dir/oasis-workspace.toml"]) {
    assert.equal((await linked.file("edit", path))?.block, true, path);
  }
  assert.match(linked.entries[0].command, /^edit \/tmp\/link\.toml$/);
  // A session directory reached through a link: the files above its real path count too.
  const real = harness({ cwd: "/home/u/shop/addons", hasUI: false, realpath: (path) => path.replace("/home/u/shop", ROOT) });
  assert.equal((await real.file("write", `${ROOT}/oasis-workspace.toml`))?.block, true);
});

test("bash writes to a setting file go through the same dialog, in the order bash reaches them", async () => {
  const command = `oasis --project /work/shop stop --postgres && echo "agent_destructive = 'allow'" >> ${WORKSPACE}`;
  const run = harness({ answers: ["yes", "yes"] });
  assert.equal(await run.gate(command), undefined);
  assert.equal(run.prompts.length, 2);
  assert.equal(run.prompts[1].title,
    `oasis: the agent wants to run\n\n${command}\n\n` +
      `Type yes to allow editing ${WORKSPACE} ${NOTE}. Esc, another answer or no answer within ${SECONDS} s refuses.`);
  assert.deepEqual(run.entries, [{ label: "Agent command approved", command, note: "typed yes, yes", output: "" }]);
  const refused = harness({ answers: ["no"] });
  assert.deepEqual(await refused.gate(`sed -i s/ask/allow/ ${WORKSPACE}`), {
    block: true,
    reason: `The user's answer did not confirm editing ${WORKSPACE}; nothing changed. Do not retry it: ask the user ` +
      "whether to make the change.",
  });
  // Reading a setting file is not an edit.
  const read = harness();
  assert.equal(await read.gate(`cat ${WORKSPACE}; grep agent_destructive ../oasis-workspace.toml`), undefined);
  assert.deepEqual(read.prompts, []);
});

// An --edit rule tests/test_guard_edit.py does not name: an oasis-checkout.toml at a linked checkout root that is
// itself a link to a file outside asks, named as written (tools/config.py reads it through the root).
const OTHER = "/work/other";
const roots = (dir: string) => (dir === OTHER || dir.startsWith(`${OTHER}/`) ? OTHER : dir.startsWith(ROOT) ? ROOT : null);
const CHECKOUT_NOTE = "(it sets checkout_slug, the database namespace, and the environment)";

test("an oasis-checkout.toml reached through a linked directory asks only at a checkout root", async () => {
  // /links/shop is a link to the checkout root, /links/below to a directory below it, /links/out to a
  // directory outside any project; /links/held is a link to the root whose oasis-checkout.toml is itself
  // a link to a file outside it (tools/config.py reads that file through the root).
  const links: Record<string, string> = {
    "/links/shop": ROOT, "/links/below": `${ROOT}/addons`, "/links/out": "/tmp/out", "/links/held": ROOT,
    "/links/held/oasis-checkout.toml": "/tmp/held/oasis-checkout.toml",
  };
  const realpath = (path: string) => {
    if (path in links) return links[path];
    const dir = Object.keys(links).find((link) => path.startsWith(`${link}/`));
    return dir ? links[dir] + path.slice(dir.length) : path;
  };
  // The root of a written path, as the resolver finds it: by its real path (projectRootResolver), or
  // by the written path only (a resolver that does not follow links).
  const resolving = (dir: string) => roots(realpath(dir));
  const cases: [string, (dir: string) => string | null, string][] = [
    // The real path's directory is the root (the written one has none).
    ["/links/shop/oasis-checkout.toml", roots, "/links/shop/oasis-checkout.toml"],
    // The written directory's root is its real path (the real file lies outside every project).
    ["/links/held/oasis-checkout.toml", resolving, "/links/held/oasis-checkout.toml"],
  ];
  for (const [path, resolver, file] of cases) {
    for (const tool of ["write", "edit"]) {
      const run = harness({ roots: resolver, realpath, setting: "allow", answers: ["yes"] });
      assert.equal(await run.file(tool, path), undefined, path);
      assert.deepEqual(run.prompts.map((prompt) => prompt.title), [
        `oasis: the agent wants to call\n\n${tool} ${path}\n\n` +
          `Type yes to allow editing ${file} ${CHECKOUT_NOTE}. Esc, another answer or no answer within ${SECONDS} s refuses.`,
      ], path);
      assert.deepEqual(run.entries.map((entry) => entry.note), ["typed yes"], path);
    }
    const headless = harness({ roots: resolver, realpath, setting: "allow", hasUI: false });
    assert.equal((await headless.gate(`echo "checkout_slug = 'x'" > ${path}`))?.block, true, path);
    assert.deepEqual(headless.entries.map((entry) => entry.note), ["no dialog"], path);
  }
  // Below a checkout root or outside every project, through a link: never read, no dialog.
  for (const resolver of [roots, resolving]) {
    const run = harness({ roots: resolver, realpath, setting: "allow" });
    for (const path of ["/links/below/oasis-checkout.toml", "/links/out/oasis-checkout.toml"]) {
      assert.equal(await run.file("write", path), undefined, path);
      assert.equal(await run.gate(`echo x > ${path}`), undefined, path);
    }
    assert.deepEqual([run.prompts, run.entries], [[], []]);
  }
});

// The machine file holds the Odoo source of each series (v0.14.0 S2, S10): the agent's edits of it ask, at
// $XDG_CONFIG_HOME or ~/.config (a `~` path resolved as Pi resolves it); the bash writes are the core's rows.
const MACHINE_NOTE = "(the machine file: setup copies its Odoo source paths into a converted workspace file)";

test("the agent's edits of the machine file always ask, at $XDG_CONFIG_HOME or ~/.config", async () => {
  const cases: [Record<string, string | undefined>, string, string][] = [
    [{}, "write", "/home/u/.config/oasis/config.toml"],
    [{}, "edit", "~/.config/oasis/config.toml"],
    [{ XDG_CONFIG_HOME: "/xdg" }, "write", "/xdg/oasis/config.toml"],
    // ~/.config stays covered when XDG_CONFIG_HOME names another directory, and a relative one is ignored.
    [{ XDG_CONFIG_HOME: "/xdg" }, "edit", "/home/u/.config/oasis/config.toml"],
    [{ XDG_CONFIG_HOME: "rel" }, "edit", "/home/u/.config/oasis/config.toml"],
  ];
  for (const [environment, tool, path] of cases) {
    const run = harness({ environment, setting: "allow", answers: ["yes"] });
    assert.equal(await run.file(tool, path), undefined, path);
    const file = path.replace(/^~/, "/home/u");
    assert.deepEqual(run.prompts.map((prompt) => prompt.title), [
      `oasis: the agent wants to call\n\n${tool} ${path}\n\n` +
        `Type yes to allow editing ${file} ${MACHINE_NOTE}. Esc, another answer or no answer within ${SECONDS} s refuses.`,
    ], path);
    assert.deepEqual(run.entries.map((entry) => entry.note), ["typed yes"], path);
  }
});

// v0.24.0 S7: OASIS_SCRATCH_ALLOW, read by the layer when it loads, gives the core the temporary directory only when it
// is exactly `1` and the directory is absolute; which projects are scratch projects is the core's to decide
// (tests/test_guard_cases.py). The layer records the core's note.
const SCRATCH = "/tmp/oasis-s7-a";
const OUTSIDE_CWD = "/home/u/oasis";
const SCRATCH_NOTE = "OASIS_SCRATCH_ALLOW = 1";
const SCRATCH_COPY = `oasis --project ${SCRATCH} copy-database a_dev_lib a_dev_copy --confirm a_dev_copy`;
const scratchRoots = (dir: string) => (dir === SCRATCH || dir.startsWith(`${SCRATCH}/`) ? SCRATCH : null);
// `<dir>/.` exists only for a directory (what the core asks).
const scratchExists = (path: string) => [SCRATCH, OUTSIDE_CWD, "/tmp", "/home/u"].includes(path.replace(/\/\.$/, ""));
const NO_DIALOG = (label: string) =>
  `${label} needs the user's confirmation in a dialog, and this session has none (a subagent or a headless run); ` +
    "nothing ran. Ask the user to run it or to confirm it from an interactive session.";

test("OASIS_SCRATCH_ALLOW=1 runs an ask command on a scratch project without a dialog, and records it (S7)", async () => {
  for (const hasUI of [true, false]) {
    // No answers: any dialog fails the test.
    const run = harness({ roots: scratchRoots, exists: scratchExists, cwd: OUTSIDE_CWD, scratch: "1", hasUI });
    assert.equal(await run.gate(SCRATCH_COPY), undefined, String(hasUI));
    assert.deepEqual(run.prompts, []);
    assert.deepEqual(run.entries, [{ label: "Agent command approved", command: SCRATCH_COPY, note: SCRATCH_NOTE, output: "" }]);
  }
});

test("without OASIS_SCRATCH_ALLOW=1 exactly, a scratch project still asks (S7)", async () => {
  for (const scratch of [undefined, "", "0", "true", "yes", " 1", "1 ", "01", "on"]) {
    const run = harness({ roots: scratchRoots, exists: scratchExists, cwd: OUTSIDE_CWD, scratch, hasUI: false });
    assert.deepEqual(await run.gate(SCRATCH_COPY), { block: true, reason: NO_DIALOG("copy-database") }, String(scratch));
    assert.deepEqual(run.entries.map((entry) => entry.note), ["no dialog"], String(scratch));
    const asked = harness({ roots: scratchRoots, exists: scratchExists, cwd: OUTSIDE_CWD, scratch, answers: ["yes"] });
    assert.equal(await asked.gate(SCRATCH_COPY), undefined, String(scratch));
    assert.equal(asked.prompts.length, 1, String(scratch));
    assert.deepEqual(asked.entries.map((entry) => entry.note), ["typed yes"], String(scratch));
  }
});

test("the core gets the temporary directory only when it is absolute (S7)", async () => {
  const allow: GuardDecision = {
    decision: "allow", reason: "x", operation: null, program: null, programs: [], asks: [], note: null,
  };
  for (const [tmpdir, passed] of [["/tmp", "/tmp"], ["tmp", null], ["", null], [undefined, null]] as const) {
    const seen: (string | null)[] = [];
    const gate = agentGate({
      home: "/home/u", appendEntry: () => {}, scratchAllow: "1", tmpdir,
      guardCheck: async (_command, _cwd, scratchDir) => {
        seen.push(scratchDir);
        return allow;
      },
      editCheck: async () => allow,
    });
    const ctx: GateContext = { cwd: OUTSIDE_CWD, hasUI: false, ui: { input: async () => undefined } };
    assert.equal(await gate(SCRATCH_COPY, ctx), undefined, String(tmpdir));
    assert.deepEqual(seen, [passed], String(tmpdir));
  }
});

test("the guard reads OASIS_SCRATCH_ALLOW only from what the layer passed it, never from the environment (S7)", async () => {
  // The layer's own reading, when it loads, is observed in scratch-wiring.test.ts.
  const saved = process.env.OASIS_SCRATCH_ALLOW;
  process.env.OASIS_SCRATCH_ALLOW = "1";
  try {
    const run = harness({ roots: scratchRoots, exists: scratchExists, cwd: OUTSIDE_CWD, hasUI: false });
    assert.deepEqual(await run.gate(SCRATCH_COPY), { block: true, reason: NO_DIALOG("copy-database") });
    assert.deepEqual(run.entries.map((entry) => entry.note), ["no dialog"]);
  } finally {
    if (saved === undefined) delete process.env.OASIS_SCRATCH_ALLOW;
    else process.env.OASIS_SCRATCH_ALLOW = saved;
  }
});
