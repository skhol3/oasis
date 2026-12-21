import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import * as nodeModule from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";

// v0.28.0 S1 (v0.27.0 L7 advisory): the prompt context asks tools/odoo_versions.py whether the project's series has
// recipes (seriesRecipes in extensions/oasis.ts). Observed through the extension factory and its before_agent_start
// handler; Pi's runtime packages are not installed here, so the two it imports at run time are stubbed, as in
// scratch-wiring.test.ts.
const STUBS: Record<string, string> = {
  typebox: "export const Type = new Proxy({}, { get: () => () => ({}) });",
  "@earendil-works/pi-tui": [
    "export class Box {}", "export class Text {}", "export const decodeKittyPrintable = () => undefined;",
    "export const truncateToWidth = (text) => text;", "export const visibleWidth = (text) => text.length;",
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
const skip = registerHooks === undefined ? "needs node:module registerHooks (Node 22.15+ or 23.5+)" : false;

type Handler = (event: unknown, ctx: unknown) => Promise<unknown>;
type Exec = { code: number; stdout: string; stderr: string };
type RecipesAnswer = Exec | "throw";

const ROUTE = (series: string) => `(recipes: ~/.agents/skills/oasis/odoo-*/references/${series}/).`;
const NONE = (series: string) => `(Odoo ${series} has no recipe yet).`;

/** The layer with a fake exec: no git, config.py gives the series (and `community` as ODOO_SOURCE when given),
 * odoo_versions.py `recipes` gives `answer`. */
async function load(series: string, answer: RecipesAnswer, community?: string) {
  const { default: oasisLayer } = await import("../extensions/oasis.ts");
  const handlers: Record<string, Handler[]> = {};
  const reads: string[][] = [];
  const configReads: string[] = [];
  const known: Record<string, unknown> = {
    on: (event: string, handler: Handler) => (handlers[event] ??= []).push(handler),
    exec: async (command: string, args: string[]): Promise<Exec> => {
      if (command === "python3" && args.at(-1) === "recipes") {
        reads.push(args.slice(-2));
        if (answer === "throw") throw new Error("spawn failed");
        return answer;
      }
      if (command === "python3" && args.some((arg) => arg.endsWith("/tools/config.py"))) {
        configReads.push(String(layer.community));
        const source = layer.community === undefined ? "" : `ODOO_SOURCE='${layer.community}'\n`;
        return { code: 0, stdout: `ODOO_VERSION=${series}\n${source}`, stderr: "" };
      }
      return { code: 1, stdout: "", stderr: "" };
    },
  };
  const pi = new Proxy(known, { get: (target, name: string) => target[name] ?? (() => undefined) });
  oasisLayer(pi as never);
  const [start] = handlers.before_agent_start;
  const layer = {
    reads,
    configReads,
    /** What config.py answers as ODOO_SOURCE from now on. */
    community,
    context: async (cwd: string) => {
      const result = await start({ systemPrompt: "base" }, { cwd }) as { systemPrompt: string };
      return result.systemPrompt;
    },
  };
  return layer;
}

function withProject(body: (project: string) => Promise<void>): () => Promise<void> {
  return async () => {
    const project = realpathSync(mkdtempSync(join(tmpdir(), "oasis-series-recipes-")));
    try {
      writeFileSync(join(project, "oasis-workspace.toml"), "");
      await body(project);
    } finally {
      rmSync(project, { recursive: true, force: true });
    }
  };
}

test("a series whose recipes answer is false gets the no-recipe context, read once", { skip },
  withProject(async (project) => {
    const layer = await load("20.0", { code: 0, stdout: "false\n", stderr: "" });
    for (let call = 0; call < 2; call++) {
      const context = await layer.context(project);
      assert.ok(context.includes(NONE("20.0")), context);
      assert.ok(!context.includes("(recipes: "), context);
    }
    assert.deepEqual(layer.reads, [["20.0", "recipes"]]);
  }));

test("a series whose recipes answer is true gets the recipe route, read once", { skip },
  withProject(async (project) => {
    const layer = await load("19.0", { code: 0, stdout: "true\n", stderr: "" });
    for (let call = 0; call < 2; call++) {
      const context = await layer.context(project);
      assert.ok(context.includes(ROUTE("19.0")), context);
      assert.ok(!context.includes("has no recipe yet"), context);
    }
    assert.deepEqual(layer.reads, [["19.0", "recipes"]]);
  }));

test("an empty or failed recipes read falls back to the recipe route", { skip }, withProject(async (project) => {
  // An empty answer is not `false`: it is kept as the recipe route, read once.
  const empty = await load("20.0", { code: 0, stdout: "", stderr: "" });
  for (let call = 0; call < 2; call++) assert.ok((await empty.context(project)).includes(ROUTE("20.0")));
  assert.deepEqual(empty.reads, [["20.0", "recipes"]]);
  // A failed read (an exit status, or exec itself failing) is not kept: the next context asks again.
  for (const answer of [{ code: 2, stdout: "", stderr: "Unsupported Odoo version\n" }, "throw"] as RecipesAnswer[]) {
    const failed = await load("20.0", answer);
    for (let call = 0; call < 2; call++) {
      const context = await failed.context(project);
      assert.ok(context.includes(ROUTE("20.0")), context);
      assert.ok(!context.includes("has no recipe yet"), context);
    }
    assert.deepEqual(failed.reads, [["20.0", "recipes"], ["20.0", "recipes"]]);
  }
}));

// v0.28.0 S4: a series without recipes names the Odoo source's own skills (<community>/skills/, from config.py's
// ODOO_SOURCE), read in place, only when that directory exists; a series with recipes never names it.
const POINTER = (skills: string) => `(Odoo 20.0 has no recipe yet; read its own skills in place: ${skills}/).`;

test("a series without recipes names the Odoo source's skills directory only when it exists", { skip },
  withProject(async (project) => {
    const community = join(project, "source");
    mkdirSync(community);
    const layer = await load("20.0", { code: 0, stdout: "false\n", stderr: "" }, community);
    const before = await layer.context(project);
    assert.ok(before.includes(NONE("20.0")), before);
    assert.ok(!before.includes("skills in place"), before);
    // Looked up for each prompt: the directory appearing later is named then.
    mkdirSync(join(community, "skills"));
    const after = await layer.context(project);
    assert.ok(after.includes(POINTER(join(community, "skills"))), after);
    assert.deepEqual(layer.reads, [["20.0", "recipes"]]);
  }));

test("a series with recipes never names the Odoo source's skills directory", { skip },
  withProject(async (project) => {
    const community = join(project, "source");
    mkdirSync(join(community, "skills"), { recursive: true });
    const layer = await load("19.0", { code: 0, stdout: "true\n", stderr: "" }, community);
    const context = await layer.context(project);
    assert.ok(context.includes(ROUTE("19.0")), context);
    assert.ok(!context.includes("skills in place"), context);
  }));

// v0.29.0 S2: the community path is read with the series, once per root and session (projectSeries); only the
// skills directory under it is looked up for each prompt. A community changed later counts after /reload.
test("the community path is read once per root while its skills directory is looked up for each prompt", { skip },
  withProject(async (project) => {
    const first = join(project, "first");
    const second = join(project, "second");
    mkdirSync(join(first, "skills"), { recursive: true });
    mkdirSync(join(second, "skills"), { recursive: true });
    const layer = await load("20.0", { code: 0, stdout: "false\n", stderr: "" }, first);
    assert.ok((await layer.context(project)).includes(POINTER(join(first, "skills"))));
    layer.community = second;
    const later = await layer.context(project);
    assert.ok(later.includes(POINTER(join(first, "skills"))), later);
    assert.deepEqual(layer.configReads, [first]);
    rmSync(join(first, "skills"), { recursive: true });
    const removed = await layer.context(project);
    assert.ok(removed.includes(NONE("20.0")) && !removed.includes("skills in place"), removed);
    assert.deepEqual(layer.configReads, [first]);
  }));
