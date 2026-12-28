import { test } from "node:test";
import { execFileSync } from "node:child_process";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { coreEditGuard, coreGuard, type CoreGuardOptions, type EditCheck, GUARD_TIMEOUT_MS } from "../lib/bash-guard.ts";
import type { MenuEntry } from "../lib/menu.ts";
import { ASK_TIMEOUT_MS, type GateEffects, toolCallRouter } from "../lib/destructive.ts";
import { OASIS } from "./core-guard.ts";

// v0.35.0 S2: the layer's edit and write gate asks the real `oasis guard check --edit` (the bundled entry point,
// without a shell) on the path the tool writes, and applies its decision with the dialog, wording and records it always
// had. The proof: the answers of the TypeScript gate it replaced, frozen in
// tests/fixtures/guard/typescript-edit-decisions.json (tests/test_guard_edit.py records them, on the same synthetic
// layout: build_layout there, layout here), are reached end to end through the router. Scratch directories only; HOME
// and XDG_CONFIG_HOME point into them, so the core never reads the user's configuration. A core that cannot answer
// blocks the call (it fails closed).
const SECONDS = ASK_TIMEOUT_MS / 1000;
const FIXTURE = new URL("../../tests/fixtures/guard/typescript-edit-decisions.json", import.meta.url);
// {fixtures}: the parent of {base} (tests/fixturesroot when it was recorded).
const fixtures = realpathSync(mkdtempSync(join(tmpdir(), "oasis-edit-core-")));
const base = join(fixtures, "base");
const ENV: Record<string, string | undefined> = {
  ...Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith("GIT_") && !key.startsWith("OASIS_"))),
  HOME: join(base, "home"), XDG_CONFIG_HOME: join(base, "config"), GIT_CEILING_DIRECTORIES: fixtures,
  GIT_CONFIG_GLOBAL: "/dev/null", GIT_CONFIG_NOSYSTEM: "1", PYTHONDONTWRITEBYTECODE: "1",
};
delete ENV.CDPATH;
test.after(() => rmSync(fixtures, { recursive: true, force: true }));

/** tests/test_guard_edit.py build_layout: projects that ask (shop), allow (open) and deny (closed), a worktree outside
 * its workspace (ws/main, wt), a directory outside any project with links (plain), the machine file in config. */
function layout() {
  const workspace = readFileSync(new URL("../../tests/fixture-workspace.toml", import.meta.url), "utf8");
  const git = (...args: string[]) => execFileSync("git", args, { env: ENV, stdio: "ignore" });
  const project = (path: string, setting: string | null) => {
    mkdirSync(join(path, "addons/x"), { recursive: true });
    writeFileSync(join(path, "addons/x/models.py"), "");
    writeFileSync(join(path, "oasis-workspace.toml"), setting === null ? workspace
      : workspace.replace("workspace_version = 3\n", `workspace_version = 3\n\n[tooling]\nagent_destructive = '${setting}'\n`));
  };
  for (const name of ["home", "plain", "config/oasis"]) mkdirSync(join(base, name), { recursive: true });
  writeFileSync(join(base, "config/oasis/config.toml"), "");
  project(join(base, "shop"), "ask");
  writeFileSync(join(base, "shop/oasis-checkout.toml"), "");
  git("init", "-q", join(base, "shop"));
  project(join(base, "open"), "allow");
  project(join(base, "closed"), "deny");
  project(join(base, "ws"), null);
  mkdirSync(join(base, "ws/main"));
  git("init", "-q", join(base, "ws/main"));
  git("-C", join(base, "ws/main"), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q",
    "--allow-empty", "-m", "x");
  git("-C", join(base, "ws/main"), "worktree", "add", "-q", "-b", "feat", join(base, "wt"));
  writeFileSync(join(base, "plain/notes.txt"), "");
  writeFileSync(join(base, "plain/oasis-checkout.toml"), "");
  symlinkSync(join(base, "shop/oasis-workspace.toml"), join(base, "plain/link.toml"));
  symlinkSync(join(base, "shop"), join(base, "plain/shoplink"));
  symlinkSync(join(base, "config/oasis/config.toml"), join(base, "plain/machine.toml"));
}
layout();

const localized = (text: string) => text.replaceAll("{base}", base).replaceAll("{fixtures}", fixtures);

/** A session in cwd whose edit and write tool calls the real core decides (or `editCheck`), with dialog answers. */
function session(options: {
  cwd?: string; hasUI?: boolean; answers?: (string | undefined)[]; editCheck?: EditCheck; core?: CoreGuardOptions;
  signal?: AbortSignal;
} = {}) {
  const entries: MenuEntry[] = [];
  const prompts: string[] = [];
  const answers = [...(options.answers ?? [])];
  const effects: GateEffects = {
    home: ENV.HOME!,
    appendEntry: (entry) => entries.push(entry),
    guardCheck: coreGuard(OASIS, { env: ENV }),
    editCheck: options.editCheck ?? coreEditGuard(OASIS, { env: ENV, ...options.core }),
  };
  const route = toolCallRouter(effects);
  const ctx = {
    cwd: options.cwd ?? join(base, "shop/addons"), hasUI: options.hasUI ?? true, signal: options.signal,
    ui: {
      input: async (title: string) => {
        prompts.push(title);
        assert.ok(answers.length > 0, `unexpected dialog: ${title}`);
        return answers.shift();
      },
    },
  };
  return {
    entries, prompts,
    file: (tool: string, path: string) => route({ toolName: tool, input: { path, content: "x" } }, ctx),
  };
}

// What tests/fixtures/guard/edit-oracle.ts reported of the TypeScript gate, for an `edit` call answered as asked.
const PROMPT = /\n\n(Type (.+?) to allow [^]*?)\. Esc, another answer or no answer within \d+ s refuses\.$/;

async function gateAnswer(cwd: string, path: string) {
  const entries: MenuEntry[] = [];
  const prompts: string[] = [];
  const route = toolCallRouter({
    home: ENV.HOME!, appendEntry: (entry) => entries.push(entry), guardCheck: coreGuard(OASIS, { env: ENV }),
    editCheck: coreEditGuard(OASIS, { env: ENV }),
  });
  const result = await route({ toolName: "edit", input: { path } }, {
    cwd, hasUI: true,
    ui: {
      input: async (title) => {
        const match = PROMPT.exec(title);
        if (!match) throw new Error(`unexpected dialog: ${title}`);
        prompts.push(match[1]);
        return match[2];
      },
    },
  });
  if (prompts.length > 0) {
    // Answered as asked: approved and recorded, as the TypeScript gate did.
    assert.equal(result, undefined);
    assert.deepEqual(entries.map((entry) => [entry.label, entry.command, entry.note]),
      [["Agent command approved", `edit ${path}`, `typed ${prompts.map(() => "yes").join(", ")}`]]);
    return { decision: "ask", prompts };
  }
  const note = entries.at(-1)?.note ?? null;
  if (result) return { decision: "deny", reason: result.reason, note };
  return { decision: "allow", note };
}

test("the edit gate reaches every frozen decision of the TypeScript gate, end to end through the real core", async () => {
  const frozen = JSON.parse(readFileSync(FIXTURE, "utf8")) as {
    sessions: string[]; paths: string[]; answers: Record<string, unknown>[][];
  };
  const cases = frozen.sessions.flatMap((name, row) => frozen.paths.map((path, column) => ({
    cwd: join(base, name), path: localized(path), expected: JSON.parse(localized(JSON.stringify(frozen.answers[row][column]))),
  })));
  assert.equal(cases.length, 387);
  const started = Date.now();
  const ours: unknown[] = new Array(cases.length);
  let next = 0;
  await Promise.all(Array.from({ length: 8 }, async () => {
    while (next < cases.length) {
      const index = next++;
      ours[index] = await gateAnswer(cases[index].cwd, cases[index].path);
    }
  }));
  const differences = cases.filter((one, index) => JSON.stringify(ours[index]) !== JSON.stringify(one.expected))
    .map((one) => `${one.cwd} ${one.path}\n  core:       ${JSON.stringify(ours[cases.indexOf(one)])}\n  typescript: ${JSON.stringify(one.expected)}`);
  assert.equal(differences.length, 0, `${differences.length} of ${cases.length} differ:\n${differences.slice(0, 10).join("\n")}`);
  assert.deepEqual(new Set(ours.map((answer) => (answer as { decision: string }).decision)), new Set(["allow", "ask", "deny"]));
  console.log(`edit gate differential: ${cases.length} cases identical, ${((Date.now() - started) / cases.length).toFixed(1)} ms ` +
    "per edit (8 at a time)");
});

test("the tool's path is resolved as Pi resolves it before the core judges it; the dialog shows it as written", async () => {
  const shop = join(base, "shop/oasis-workspace.toml");
  for (const [tool, path] of [["edit", "../oasis-workspace.toml"], ["write", "@../oasis-workspace.toml"], ["edit", shop]]) {
    const run = session({ answers: ["yes"] });
    assert.equal(await run.file(tool, path), undefined, path);
    assert.deepEqual(run.prompts, [`oasis: the agent wants to call\n\n${tool} ${path}\n\nType yes to allow editing ${shop} ` +
      `(it holds [tooling].agent_destructive). Esc, another answer or no answer within ${SECONDS} s refuses.`], path);
    assert.deepEqual(run.entries, [{ label: "Agent command approved", command: `${tool} ${path}`, note: "typed yes", output: "" }]);
  }
  // `~` is the layer's home: the machine file at ~/.config, from any session.
  const home = session({ cwd: join(base, "plain"), answers: ["yes"] });
  assert.equal(await home.file("edit", "~/.config/oasis/config.toml"), undefined);
  assert.ok(home.prompts[0].includes(`Type yes to allow editing ${base}/home/.config/oasis/config.toml (the machine file: ` +
    "setup copies its Odoo source paths into a converted workspace file)."), home.prompts[0]);
  // The core gets `guard check --cwd <cwd> --edit <absolute path>`, nothing on standard input.
  const argv = stub("argv", "import json\nprint(json.dumps({'decision': 'deny', 'reason': json.dumps([sys.argv[1:], " +
    "sys.stdin.read()]), 'operation': None, 'program': None, 'programs': [], 'asks': [], 'note': None}))", false);
  const seen = await session({ editCheck: coreEditGuard(argv, { env: ENV }) }).file("edit", "@~/x/../y.py");
  assert.deepEqual(JSON.parse(seen!.reason), [["guard", "check", "--cwd", join(base, "shop/addons"), "--edit",
    `${base}/home/y.py`], ""]);
});

test("a refused, unanswered, dialog-less or denied edit reads as before", async () => {
  const shop = join(base, "shop/oasis-workspace.toml");
  const wrong = session({ answers: ["no"] });
  assert.deepEqual(await wrong.file("edit", shop), {
    block: true, reason: `The user's answer did not confirm editing ${shop}; nothing changed. Do not retry it: ask the ` +
      "user whether to make the change.",
  });
  const none = session({ answers: [undefined] });
  assert.deepEqual(await none.file("write", shop), {
    block: true, reason: `The user did not confirm editing ${shop} (cancelled, or no answer within ${SECONDS} s); nothing ` +
      "changed. Do not retry it: ask the user whether to make the change.",
  });
  const headless = session({ hasUI: false });
  assert.deepEqual(await headless.file("edit", shop), {
    block: true, reason: `editing ${shop} needs the user's confirmation in a dialog, and this session has none (a subagent ` +
      "or a headless run); nothing changed. Ask the user to make the change or to confirm it from an interactive session.",
  });
  const closed = join(base, "closed/oasis-workspace.toml");
  const denied = session({ cwd: join(base, "closed/addons") });
  assert.deepEqual(await denied.file("edit", "../oasis-workspace.toml"), {
    block: true, reason: `editing ${closed} is denied to agents by [tooling].agent_destructive = "deny" in this project's ` +
      "configuration; nothing changed. Ask the user to make the change.",
  });
  assert.deepEqual([...wrong.entries, ...none.entries, ...headless.entries, ...denied.entries]
    .map((entry) => [entry.label, entry.note]), [["Agent command refused", "wrong answer"],
    ["Agent command refused", "no answer"], ["Agent command refused", "no dialog"],
    ["Agent command refused", "agent_destructive = deny"]]);
  assert.deepEqual([headless.prompts, denied.prompts], [[], []]);
  // Any other file is allowed, without a dialog or an entry.
  const other = session();
  assert.equal(await other.file("write", "x/models.py"), undefined);
  assert.deepEqual([other.prompts, other.entries], [[], []]);
});

// Fail closed: a core that cannot answer blocks the edit, without a dialog or an entry, and says why.
const STUBS = join(fixtures, "stubs");
mkdirSync(STUBS);
function stub(name: string, body: string, read = true): string {
  const path = join(STUBS, `${name}.py`);
  writeFileSync(path, `import sys, time\n${read ? "sys.stdin.read()\n" : ""}${body}\n`);
  return path;
}
const FAILED = (why: string) => `The oasis guard could not decide this edit: \`oasis guard check --edit\` ${why}. Nothing ` +
  "changed: the guard blocks what it cannot decide. Tell the user the guard failed; do not make the change another way.";

test("a core that exits non-zero, prints no decision, floods, is late, is aborted or cannot start blocks the edit", async () => {
  const slow = stub("slow", "time.sleep(30)");
  const cases: [EditCheck, string][] = [
    [coreEditGuard(stub("exit", "sys.stderr.write('Traceback: boom\\n'); sys.exit(3)"), { env: ENV }), "exited with 3: Traceback: boom"],
    [coreEditGuard(stub("usage", "sys.stderr.write('Usage: oasis guard check ...\\n'); sys.exit(2)"), { env: ENV }),
      "exited with 2: Usage: oasis guard check ..."],
    [coreEditGuard(stub("text", "print('allow')"), { env: ENV }), "printed no JSON decision"],
    [coreEditGuard(stub("partial", "print('{\"decision\": \"allow\"}')"), { env: ENV }), "printed a decision it does not document"],
    [coreEditGuard(stub("flood", "sys.stdout.write('x' * (4 * 1024 * 1024)); sys.stdout.flush(); time.sleep(30)"), { env: ENV }),
      "printed more than 1 MiB on standard output"],
    [coreEditGuard(slow, { env: ENV, timeoutMs: 300 }), "did not answer within 0.3 s"],
    [async () => { throw new Error("broke"); }, "broke"],
  ];
  const started = Date.now();
  for (const [editCheck, why] of cases) {
    const run = session({ editCheck });
    for (const path of ["x/models.py", "../oasis-workspace.toml"]) {
      assert.deepEqual(await run.file("edit", path), { block: true, reason: FAILED(why) }, `${why}: ${path}`);
    }
    assert.deepEqual([run.prompts, run.entries], [[], []], why);
  }
  assert.ok(Date.now() - started < GUARD_TIMEOUT_MS);
  const controller = new AbortController();
  const aborted = session({ editCheck: coreEditGuard(slow, { env: ENV }), signal: controller.signal });
  const pending = aborted.file("edit", "x/models.py");
  setTimeout(() => controller.abort(), 100);
  assert.deepEqual(await pending, { block: true, reason: FAILED("was stopped: the agent's turn was aborted") });
  const missing = await session({ core: { python: join(fixtures, "no-python3") } }).file("write", "x/models.py");
  assert.match(missing!.reason, /^The oasis guard could not decide this edit: `oasis guard check --edit` could not start \(spawn .*no-python3 ENOENT\)\. Nothing changed/);
});
