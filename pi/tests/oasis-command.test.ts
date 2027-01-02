import { after, test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import * as nodeModule from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";

// The layer as Pi loads it (the extension factory, every Pi effect faked): the /oasis command, its completions, the
// shortcuts and the drawing of its session entries. Pi's runtime packages are not installed here, so the two the
// extension imports at run time are stubbed: a Box keeps its children and a Text its text.
const STUBS: Record<string, string> = {
  typebox: "export const Type = new Proxy({}, { get: () => () => ({}) });",
  "@earendil-works/pi-tui": [
    "export class Box { children = []; addChild(child) { this.children.push(child); } }",
    "export class Text { constructor(text) { this.text = text; } }",
  ].join("\n"),
};
const registerHooks = (nodeModule as { registerHooks?: (hooks: unknown) => void }).registerHooks;
registerHooks?.({
  resolve(specifier, context, nextResolve) {
    const stub = STUBS[specifier];
    if (stub === undefined) return nextResolve(specifier, context);
    return { url: `data:text/javascript,${encodeURIComponent(stub)}`, shortCircuit: true };
  },
});
const skip = registerHooks === undefined && "needs node:module registerHooks (Node 22.15+ or 23.5+)";

// A synthetic project, and a scratch home outside Gentle Shell: /oasis setup writes no overlay.
const BASE = realpathSync(mkdtempSync(join(tmpdir(), "oasis-command-")));
const ROOT = join(BASE, "shop");
mkdirSync(ROOT);
writeFileSync(join(ROOT, "oasis-workspace.toml"), "");
process.env.HOME = BASE;
for (const name of Object.keys(process.env)) if (/^(GENTLE|PI_)/.test(name)) delete process.env[name];
after(() => rmSync(BASE, { recursive: true, force: true }));

type Draw = (entry: { data?: unknown }, options: unknown, theme: unknown) => { children: { text: string }[] } | undefined;
interface Command {
  description: string;
  getArgumentCompletions(prefix: string): { value: string }[] | null;
  handler(args: string, ctx: unknown): Promise<void>;
}

/** What the faked programs answer: the checkout's git state, its configuration, server record and the CLI's commands. */
function answer(program: string, args: string[]): string {
  const line = args.join(" ");
  if (program === "git") {
    if (line.includes("--show-toplevel")) return `${ROOT}\n`;
    return line.includes("rev-parse") ? "main\n.git\n.git\n" : "";
  }
  if (line.includes("config.py")) return "";
  if (line.includes("runtime_state.py show")) return "";
  if (line.includes("--dry-run")) return `worktree: ${BASE}/tea\ndry run: nothing changed\n`;
  return line.endsWith(" doctor") ? "PASS python=3.12\n" : "{}";
}

async function load(menuKey?: string) {
  if (menuKey === undefined) delete process.env.OASIS_MENU_KEY;
  else process.env.OASIS_MENU_KEY = menuKey;
  const { default: oasisLayer } = await import("../extensions/oasis.ts");
  const commands: Record<string, Command> = {};
  const draws: Record<string, Draw> = {};
  const shortcuts: string[] = [];
  const ran: string[] = [];
  const messages: { customType: string; content: string }[] = [];
  const notices: string[] = [];
  const starts: ((event: unknown, ctx: unknown) => Promise<unknown>)[] = [];
  const known: Record<string, unknown> = {
    on: (event: string, handler: (typeof starts)[number]) => event === "session_start" && starts.push(handler),
    registerCommand: (name: string, command: Command) => { commands[name] = command; },
    registerEntryRenderer: (type: string, draw: Draw) => { draws[type] = draw; },
    registerShortcut: (key: string) => shortcuts.push(key),
    getActiveTools: () => [],
    sendMessage: (message: (typeof messages)[number]) => messages.push(message),
    exec: async (program: string, args: string[]) => {
      if (program !== "git") ran.push(args.join(" ").replace(/\S*\/(?=oasis |tools\/)/g, ""));
      return { code: 0, stdout: answer(program, args), stderr: "" };
    },
  };
  oasisLayer(new Proxy(known, { get: (target, name: string) => target[name] ?? (() => undefined) }) as never);
  const ctx = {
    cwd: ROOT, mode: "tui", ui: {
      notify: (message: string, level: string) => notices.push(`${level}: ${message}`),
      confirm: async () => false,
      addAutocompleteProvider: () => undefined,
      custom: () => assert.fail("/oasis opens no overlay"),
    },
  };
  return {
    commands, draws, shortcuts, ran, messages, notices,
    oasis: (args: string) => commands.oasis.handler(args, ctx),
    start: async () => { for (const handler of starts) await handler({}, ctx); },
  };
}

test("/oasis without arguments shows the project status", { skip }, async () => {
  const layer = await load();
  assert.deepEqual(Object.keys(layer.commands), ["oasis"]);
  for (const args of ["", "  "]) {
    layer.messages.length = 0;
    await layer.oasis(args);
    assert.deepEqual(layer.messages.map((message) => message.customType), ["oasis-status"]);
    assert.ok(layer.messages[0].content.startsWith(`Odoo project: ${ROOT}\n`), layer.messages[0].content);
    assert.ok(layer.messages[0].content.endsWith("\ngit: main, main checkout, clean\nserver: stopped"), layer.messages[0].content);
  }
  assert.deepEqual(layer.notices, []);
});

test("/oasis setup, doctor and create-worktree run their oasis command", { skip }, async () => {
  const layer = await load();
  await layer.oasis("setup");
  await layer.oasis("doctor");
  assert.deepEqual(layer.messages.map((message) => message.customType), ["oasis-setup", "oasis-doctor"]);
  assert.ok(layer.messages[0].content.startsWith("oasis setup: "), layer.messages[0].content);
  assert.equal(layer.messages[1].content, "PASS python=3.12");
  await layer.oasis("create-worktree tea feature/tea");
  assert.deepEqual(layer.notices, ["info: oasis create-worktree: nothing changed."]);
  assert.deepEqual(layer.ran, ["status --json", "setup --plan --json", "doctor", "create-worktree tea feature/tea --dry-run"]
    .map((command) => `-B oasis --project ${ROOT} ${command}`));
});

const THEME = {
  fg: (color: string, text: string) => `<${color}>${text}`, bg: (_color: string, text: string) => text,
  bold: (text: string) => `*${text}*`,
};

// A decision record of this session, and the two entry types an older session's file may hold: the decisions, and the
// results of the action panel (removed in v0.38.0), whose entries keep their drawing.
test("the decision record and the entries of earlier sessions are drawn", { skip }, async () => {
  const { draws } = await load();
  const draw = (type: string, data: unknown, expanded = false) => draws[type]({ data },
    { expanded, keyHint: (key: string, text: string) => `${key} ${text}` }, THEME)?.children.map((child) => child.text);
  assert.deepEqual(Object.keys(draws).sort(), ["oasis-agent-decision", "oasis-menu-result"]);
  for (const type of Object.keys(draws)) {
    assert.deepEqual(draw(type, { label: "Agent command approved", command: "oasis stop --postgres", note: "typed yes", output: "" }),
      ["<accent>*oasis: Agent command approved (typed yes)*", "<dim>$ oasis stop --postgres"], type);
    const output = Array.from({ length: 22 }, (_, index) => `line ${index + 1}`);
    const run = { label: "Restart", command: "oasis restart", exit: 1, native: "/env/python odoo-bin", output: output.join("\n") };
    const head = ["<error>*oasis: Restart (exit 1)*", "<dim>$ oasis restart", "<dim>native: /env/python odoo-bin"];
    assert.deepEqual(draw(type, run),
      [...head, ["… 2 earlier lines (app.tools.expand to expand)", ...output.slice(2)].join("\n")], type);
    assert.deepEqual(draw(type, run, true), [...head, output.join("\n")], type);
    assert.equal(draw(type, undefined), undefined, type);
  }
});

test("no shortcut opens a panel, whatever OASIS_MENU_KEY says (v0.38.0 S9)", { skip }, async () => {
  for (const key of [undefined, "alt+o", "ctrl+shift+m", "", "off", "o"]) {
    const layer = await load(key);
    await layer.start();
    assert.deepEqual([layer.shortcuts, layer.notices], [[], []], `OASIS_MENU_KEY=${key}`);
  }
});

test("/oasis menu gets the answer of any unknown argument and is never offered (v0.38.0 S9)", { skip }, async () => {
  const layer = await load();
  await layer.oasis("no-such-command");
  await layer.oasis("menu");
  const usage = "warning: Usage: /oasis [setup | doctor | create-worktree <feature> <branch>]";
  assert.deepEqual(layer.notices, [usage, usage]);
  assert.deepEqual([layer.messages, layer.ran], [[], []]);
  const offered = (prefix: string) => layer.commands.oasis.getArgumentCompletions(prefix)?.map((item) => item.value);
  assert.deepEqual(offered(""), ["setup", "doctor", "create-worktree "]);
  assert.equal(offered("me"), undefined);
  assert.doesNotMatch(layer.commands.oasis.description, /menu|panel/);
});
