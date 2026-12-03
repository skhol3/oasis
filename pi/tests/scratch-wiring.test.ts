import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";

// v0.24.0 S7, review R3-001: the layer reads OASIS_SCRATCH_ALLOW (and the temporary directory) when Pi loads it, and
// the guard decides with what it read. Observed through the extension factory itself: Pi's runtime packages are not
// installed here, so the two it imports at run time are stubbed (their values are never used by the guard).
const STUBS: Record<string, string> = {
  typebox: "export const Type = new Proxy({}, { get: () => () => ({}) });",
  "@earendil-works/pi-tui": [
    "export class Box {}", "export class Text {}", "export const decodeKittyPrintable = () => undefined;",
    "export const truncateToWidth = (text) => text;", "export const visibleWidth = (text) => text.length;",
  ].join("\n"),
};
registerHooks({
  resolve(specifier, context, nextResolve) {
    const stub = STUBS[specifier];
    if (stub === undefined) return nextResolve(specifier, context);
    return { url: `data:text/javascript,${encodeURIComponent(stub)}`, shortCircuit: true };
  },
});

type Handler = (event: unknown, ctx: unknown) => Promise<unknown>;

/** Loads the layer as Pi does (the factory, with process.env as it is now); its tool_call handler and entries. */
async function load() {
  const { default: oasisLayer } = await import("../extensions/oasis.ts");
  const handlers: Record<string, Handler[]> = {};
  const entries: { type: string; data: { note: string } }[] = [];
  const known: Record<string, unknown> = {
    on: (event: string, handler: Handler) => (handlers[event] ??= []).push(handler),
    // No git, no config.py: the project has no top level and its setting cannot be read (ask).
    exec: async () => ({ code: 1, stdout: "", stderr: "" }),
    appendEntry: (type: string, data: { note: string }) => entries.push({ type, data }),
  };
  const pi = new Proxy(known, { get: (target, name: string) => target[name] ?? (() => undefined) });
  oasisLayer(pi as never);
  const [toolCall] = handlers.tool_call;
  return {
    entries,
    gate: (command: string, cwd: string) => toolCall({ toolName: "bash", input: { command } }, {
      cwd, hasUI: false, ui: { input: async () => assert.fail("no dialog in this session") },
    }),
  };
}

test("the layer reads OASIS_SCRATCH_ALLOW when it loads, and the guard decides with it (S7)", async () => {
  const saved = process.env.OASIS_SCRATCH_ALLOW;
  const base = mkdtempSync(join(tmpdir(), "oasis-s7-wiring-"));
  try {
    // A scratch project (a workspace file) under the temporary directory, and a session outside any project.
    const project = join(base, "clone");
    const outside = join(base, "outside");
    mkdirSync(project);
    mkdirSync(outside);
    writeFileSync(join(project, "oasis-workspace.toml"), "");
    const command = `oasis --project ${project} stop --database`;

    process.env.OASIS_SCRATCH_ALLOW = "1";
    const allowed = await load();
    delete process.env.OASIS_SCRATCH_ALLOW;
    const asked = await load();
    // Set after the layer loaded: only a reload reads it again.
    process.env.OASIS_SCRATCH_ALLOW = "1";

    assert.equal(await allowed.gate(command, outside), undefined);
    assert.deepEqual(allowed.entries.map((entry) => [entry.type, entry.data.note]),
      [["oasis-agent-decision", "OASIS_SCRATCH_ALLOW = 1"]]);
    assert.equal((await asked.gate(command, outside) as { block?: boolean })?.block, true);
    assert.deepEqual(asked.entries.map((entry) => entry.data.note), ["no dialog"]);
    // A real path outside the temporary directory still asks with the setting on.
    assert.equal((await allowed.gate("oasis --project /nonexistent-oasis-s7 stop --database", outside) as
      { block?: boolean })?.block, true);
  } finally {
    if (saved === undefined) delete process.env.OASIS_SCRATCH_ALLOW;
    else process.env.OASIS_SCRATCH_ALLOW = saved;
    rmSync(base, { recursive: true, force: true });
  }
});
