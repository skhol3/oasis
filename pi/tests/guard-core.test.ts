import { test } from "node:test";
import { execFileSync } from "node:child_process";
import assert from "node:assert/strict";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  coreGuard, type CoreGuardOptions, GUARD_STDOUT_MAX, GUARD_TIMEOUT_MS, type GuardCheck, parseDecision,
} from "../lib/bash-guard.ts";
import type { MenuEntry } from "../lib/menu.ts";
import { ASK_TIMEOUT_MS, type GateEffects, toolCallRouter } from "../lib/destructive.ts";
import { OASIS } from "./core-guard.ts";

// v0.34.0 S3: the layer asks the real `oasis guard check` (the bundled entry point, without a shell, the command on
// standard input) for every agent shell command, and applies its decision as it always did: the same blocks, dialogs,
// messages and decision records. Synthetic projects in a scratch directory; HOME and XDG_CONFIG_HOME point into it, so
// the core never reads the user's configuration. A core that cannot answer blocks the command (it fails closed).
const SECONDS = ASK_TIMEOUT_MS / 1000;
const base = realpathSync(mkdtempSync(join(tmpdir(), "oasis-guard-core-")));
const ENV = {
  ...Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith("GIT_"))),
  HOME: join(base, "home"), XDG_CONFIG_HOME: join(base, "xdg"), GIT_CEILING_DIRECTORIES: base,
  GIT_CONFIG_GLOBAL: "/dev/null", GIT_CONFIG_NOSYSTEM: "1",
};
delete ENV.CDPATH;
const WORKSPACE = readFileSync(new URL("../../tests/fixture-workspace.toml", import.meta.url), "utf8").replaceAll("'../../", "'");

/** A checkout (a git repository) with its workspace file (and [tooling].agent_destructive when given) and addons/. */
function project(path: string, setting?: string): string {
  mkdirSync(join(path, "addons"), { recursive: true });
  execFileSync("git", ["init", "-q", path], { env: ENV, stdio: "ignore" });
  writeFileSync(join(path, "oasis-workspace.toml"), setting === undefined ? WORKSPACE
    : WORKSPACE.replace("workspace_version = 3\n", `workspace_version = 3\n\n[tooling]\nagent_destructive = '${setting}'\n`));
  return path;
}

const SHOP = project(join(base, "shop"));
const DENIED = project(join(base, "denied"), "deny");
const ALLOWED = project(join(base, "allowed"), "allow");
const SCRATCH = join(base, "scratch");
const CLONE = project(join(SCRATCH, "clone"));
const PLAIN = join(base, "plain");
for (const dir of ["home", "xdg", "plain"]) mkdirSync(join(base, dir));
test.after(() => rmSync(base, { recursive: true, force: true }));

/** A session in cwd whose bash commands the real core decides (or `guardCheck`), with dialog answers. */
function session(options: {
  cwd?: string; hasUI?: boolean; answers?: (string | undefined)[]; scratch?: boolean; guardCheck?: GuardCheck;
  core?: CoreGuardOptions; signal?: AbortSignal;
} = {}) {
  const entries: MenuEntry[] = [];
  const prompts: string[] = [];
  const answers = [...(options.answers ?? [])];
  const effects: GateEffects = {
    projectRoot: async () => null,
    home: ENV.HOME,
    agentDestructive: async () => undefined,
    appendEntry: (entry) => entries.push(entry),
    guardCheck: options.guardCheck ?? coreGuard(OASIS, { env: ENV, ...options.core }),
    environment: ENV,
    scratchAllow: options.scratch ? "1" : undefined,
    tmpdir: SCRATCH,
  };
  const route = toolCallRouter(effects);
  const ctx = {
    cwd: options.cwd ?? join(SHOP, "addons"), hasUI: options.hasUI ?? true, signal: options.signal,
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
    run: (command: string, tool = "bash") => route({ toolName: tool, input: { command } }, ctx),
  };
}

const BLOCKED = (program: string, root: string) =>
  `Direct ${program} is blocked in this Odoo project: it bypasses the database prefix guards. Use the oasis tools ` +
  `(oasis_test_module, oasis_module_state) or \`oasis --project ${root} <command>\` (test-module, update-module, ` +
  "install-module, odoo-shell, create-database, drop-database). If the user explicitly needs raw access, ask them to run it.";
const MENU = "menu is the user's interactive action menu; ask the user to run `oasis --project <root> menu` in a " +
  "terminal or to open the oasis panel in Gentle Shell.";

test("a Tier A command runs, without a dialog or an entry", async () => {
  const run = session();
  for (const command of ["git status", `oasis --project ${SHOP} test-module coffee`, `oasis --project ${SHOP} drop-database --help`]) {
    assert.equal(await run.run(command), undefined, command);
  }
  assert.deepEqual([run.prompts, run.entries], [[], []]);
});

test("the deny tier blocks in every shell tool with the layer's words, without a dialog or an entry", async () => {
  for (const tool of ["bash", "bash_background", "monitor"]) {
    const run = session();
    assert.deepEqual(await run.run("psql -l", tool), { block: true, reason: BLOCKED("psql", SHOP) }, tool);
    assert.deepEqual(await run.run(`oasis --project ${SHOP} menu`, tool), { block: true, reason: MENU }, tool);
    assert.deepEqual([run.prompts, run.entries], [[], []]);
  }
  // dropdb and odoo-bin read the same, with their names.
  const others = session();
  assert.deepEqual(await others.run("dropdb shop_dev_old"), { block: true, reason: BLOCKED("dropdb", SHOP) });
  assert.deepEqual(await others.run("odoo-bin -c dev/odoo.conf"), { block: true, reason: BLOCKED("odoo-bin", SHOP) });
  assert.deepEqual([others.prompts, others.entries], [[], []]);
  // Outside an Odoo project psql runs, the menu does not.
  const outside = session({ cwd: PLAIN });
  assert.equal(await outside.run("psql -l"), undefined);
  assert.deepEqual(await outside.run("psql -l; oasis menu"), { block: true, reason: MENU });
});

test("a Tier B command asks with the same dialog, and the answer decides and is recorded", async () => {
  const drop = `oasis --project ${SHOP} drop-database shop_dev_old`;
  const approved = session({ answers: ["shop_dev_old"] });
  assert.equal(await approved.run(drop), undefined);
  assert.deepEqual(approved.prompts, [`oasis: the agent wants to run\n\n${drop}\n\n` +
    `Type shop_dev_old to allow drop-database shop_dev_old. Esc, another answer or no answer within ${SECONDS} s refuses.`]);
  assert.deepEqual(approved.entries, [{ label: "Agent command approved", command: drop, note: "typed shop_dev_old", output: "" }]);

  const stop = `oasis --project ${SHOP} stop --postgres`;
  const refused = session({ answers: ["yes", "no"] });
  assert.deepEqual(await refused.run(`${stop} && ${drop}`), {
    block: true, reason: "The user's answer did not confirm drop-database shop_dev_old; nothing ran. Do not retry it: ask " +
      "the user whether to run it.",
  });
  assert.equal(refused.prompts.length, 2);
  assert.ok(refused.prompts[0].endsWith(`Type yes to allow stop --postgres. Esc, another answer or no answer within ${SECONDS} s refuses.`));
  assert.deepEqual(refused.entries.map((entry) => entry.note), ["wrong answer"]);

  const cancelled = session({ answers: [undefined] });
  assert.deepEqual(await cancelled.run(stop), {
    block: true, reason: `The user did not confirm stop --postgres (cancelled, or no answer within ${SECONDS} s); nothing ran. ` +
      "Do not retry it: ask the user whether to run it.",
  });

  const headless = session({ hasUI: false });
  assert.deepEqual(await headless.run(stop), {
    block: true, reason: "stop --postgres needs the user's confirmation in a dialog, and this session has none (a " +
      "subagent or a headless run); nothing ran. Ask the user to run it or to confirm it from an interactive session.",
  });
  assert.deepEqual(headless.entries, [{ label: "Agent command refused", command: stop, note: "no dialog", output: "" }]);
});

test("agent_destructive and a name that is not literal decide as before, and are recorded", async () => {
  const denied = session({ cwd: DENIED });
  const stop = `oasis --project ${DENIED} stop --postgres`;
  assert.deepEqual(await denied.run(stop), {
    block: true, reason: "stop --postgres is denied to agents by [tooling].agent_destructive = \"deny\" in this project's " +
      "configuration; nothing ran. Ask the user to run it.",
  });
  // From another project the target's setting decides, and the reason names it.
  const other = session({ answers: [] });
  assert.deepEqual(await other.run(stop), {
    block: true, reason: "stop --postgres is denied to agents by [tooling].agent_destructive = \"deny\" in the " +
      `configuration of ${DENIED}; nothing ran. Ask the user to run it.`,
  });
  const allowed = session({ cwd: ALLOWED, hasUI: false });
  assert.equal(await allowed.run(`oasis --project ${ALLOWED} stop --postgres`), undefined);
  const literal = session();
  assert.deepEqual(await literal.run(`oasis --project ${SHOP} drop-database "$DB"`), {
    block: true, reason: "drop-database needs the database name written literally as its first argument, so the user " +
      "can confirm it; nothing ran. Rewrite the command with the name, or ask the user to run it.",
  });
  assert.deepEqual([...denied.entries, ...other.entries, ...allowed.entries, ...literal.entries].map((entry) => entry.note),
    ["agent_destructive = deny", "agent_destructive = deny", "agent_destructive = allow", "database name not literal"]);
});

test("a bash write to a setting file asks, naming the file, even where agent_destructive allows", async () => {
  const run = session({ cwd: join(ALLOWED, "addons"), answers: ["yes"] });
  const command = "echo x > ../oasis-workspace.toml";
  assert.equal(await run.run(command), undefined);
  assert.deepEqual(run.prompts, [`oasis: the agent wants to run\n\n${command}\n\nType yes to allow editing ` +
    `${ALLOWED}/oasis-workspace.toml (it holds [tooling].agent_destructive). Esc, another answer or no answer within ` +
    `${SECONDS} s refuses.`]);
  assert.deepEqual(run.entries.map((entry) => entry.note), ["typed yes"]);
});

test("with OASIS_SCRATCH_ALLOW=1 the core gets the temporary directory and decides scratch projects", async () => {
  const command = `oasis --project ${CLONE} stop --postgres`;
  const scratch = session({ cwd: PLAIN, scratch: true, hasUI: false });
  assert.equal(await scratch.run(command), undefined);
  assert.deepEqual(scratch.entries.map((entry) => entry.note), ["OASIS_SCRATCH_ALLOW = 1"]);
  // A project outside it still asks; without the setting the scratch project does too.
  assert.equal((await scratch.run(`oasis --project ${SHOP} stop --postgres`))?.block, true);
  const off = session({ cwd: PLAIN, hasUI: false });
  assert.equal((await off.run(command))?.block, true);
  assert.deepEqual([...scratch.entries, ...off.entries].map((entry) => entry.note),
    ["OASIS_SCRATCH_ALLOW = 1", "no dialog", "no dialog"]);
});

test("the core reads the command as it is: lines, leading dashes and control sequences", async () => {
  const run = session({ answers: ["yes"] });
  assert.deepEqual(await run.run("--x\npsql -l"), { block: true, reason: BLOCKED("psql", SHOP) });
  assert.equal(await run.run("-- echo $(printf x)"), undefined);
  const stop = `oasis --project ${SHOP} stop --postgres`;
  assert.equal(await run.run(`${stop} \u001b[31m# red\u001b[0m`), undefined);
  assert.ok(run.prompts[0].includes(`\n\n${stop} # red\n\n`), run.prompts[0]);
});

// Fail closed: a core that cannot answer blocks the command, without a dialog or an entry, and says why.
const STUBS = join(base, "stubs");
mkdirSync(STUBS);
function stub(name: string, body: string): string {
  const path = join(STUBS, `${name}.py`);
  writeFileSync(path, `import sys, time\nsys.stdin.read()\n${body}\n`);
  return path;
}
const FAILED = (why: string) => `The oasis guard could not decide this command: \`oasis guard check\` ${why}. Nothing ran: ` +
  "the guard blocks what it cannot decide. Tell the user the guard failed; do not run the command another way.";

test("a core that exits non-zero, prints no decision or an undocumented one blocks the command (fails closed)", async () => {
  const cases: [string, string][] = [
    [stub("exit", "sys.stderr.write('Traceback: boom\\n'); sys.exit(3)"), "exited with 3: Traceback: boom"],
    [stub("usage", "sys.stderr.write('Usage: oasis guard check ...\\n'); sys.exit(2)"), "exited with 2: Usage: oasis guard check ..."],
    [stub("silent", "sys.exit(1)"), "exited with 1"],
    [stub("text", "print('allow')"), "printed no JSON decision"],
    [stub("empty", "pass"), "printed no JSON decision"],
    [stub("unknown", "print('{\"decision\": \"maybe\", \"reason\": \"x\"}')"), "printed a decision it does not document"],
    [stub("partial", "print('{\"decision\": \"allow\"}')"), "printed a decision it does not document"],
    [stub("askless", "print('{\"decision\": \"ask\", \"reason\": \"x\", \"operation\": \"stop --postgres\", \"program\": null, " +
      "\"programs\": [], \"asks\": [], \"note\": null}')"), "printed a decision it does not document"],
    [stub("array", "print('[]')"), "printed a decision it does not document"],
  ];
  for (const [entry, why] of cases) {
    const run = session({ guardCheck: coreGuard(entry, { env: ENV }) });
    for (const command of ["git status", `oasis --project ${SHOP} stop --postgres`]) {
      assert.deepEqual(await run.run(command), { block: true, reason: FAILED(why) }, `${entry}: ${command}`);
    }
    assert.deepEqual([run.prompts, run.entries], [[], []], entry);
  }
  // Only the decision is trusted: a bare word, or the fields under a `__proto__` key, are not one.
  const allowJson = '{"decision": "allow", "reason": "x", "operation": null, "program": null, "programs": [], "asks": [], "note": null}';
  assert.throws(() => parseDecision('"deny "'), /printed a decision it does not document/);
  assert.throws(() => parseDecision("deny "), /printed no JSON decision/);
  assert.throws(() => parseDecision(`{"__proto__": ${allowJson}}`), /printed a decision it does not document/);
  assert.equal(parseDecision(allowJson).decision, "allow");
  // The stub's decision, once it is one, is applied: the checks above are of the failures only.
  const allow = stub("allow", "print('{\"decision\": \"allow\", \"reason\": \"x\", \"operation\": null, \"program\": null, " +
    "\"programs\": [], \"asks\": [], \"note\": null}')");
  assert.equal(await session({ guardCheck: coreGuard(allow, { env: ENV }) }).run("git status"), undefined);
});

test("a core that floods standard output blocks the command; a long standard error keeps only its tail", async () => {
  assert.equal(GUARD_STDOUT_MAX, 1024 * 1024);
  const flood = stub("flood", "sys.stdout.write('x' * (4 * 1024 * 1024)); sys.stdout.flush(); time.sleep(30)");
  const started = Date.now();
  const run = session({ guardCheck: coreGuard(flood, { env: ENV }) });
  assert.deepEqual(await run.run("git status"), { block: true, reason: FAILED("printed more than 1 MiB on standard output") });
  assert.ok(Date.now() - started < 10_000);
  // A decision padded past the cap is not trusted either.
  const padded = stub("padded", "print('{\"decision\": \"allow\", \"reason\": \"' + 'x' * (2 * 1024 * 1024) + '\", " +
    "\"operation\": null, \"program\": null, \"programs\": [], \"asks\": [], \"note\": null}')");
  assert.deepEqual(await session({ guardCheck: coreGuard(padded, { env: ENV }) }).run("git status"),
    { block: true, reason: FAILED("printed more than 1 MiB on standard output") });
  const noisy = stub("noisy", "sys.stderr.write('a' * (8 * 1024 * 1024) + 'the end'); sys.exit(3)");
  const reason = (await session({ guardCheck: coreGuard(noisy, { env: ENV }) }).run("git status"))?.reason ?? "";
  assert.match(reason, /exited with 3: a+the end\. Nothing ran/);
  assert.ok(reason.length < 1000, String(reason.length));
  assert.deepEqual([run.prompts, run.entries], [[], []]);
});

test("a core that does not answer in time, an aborted turn or no interpreter blocks the command (fails closed)", async () => {
  assert.equal(GUARD_TIMEOUT_MS, 10 * 1000);
  const slow = stub("slow", "time.sleep(30)");
  const started = Date.now();
  const late = session({ guardCheck: coreGuard(slow, { env: ENV, timeoutMs: 300 }) });
  assert.deepEqual(await late.run("git status"), { block: true, reason: FAILED("did not answer within 0.3 s") });
  assert.ok(Date.now() - started < 10_000);
  const controller = new AbortController();
  const aborted = session({ guardCheck: coreGuard(slow, { env: ENV }), signal: controller.signal });
  const pending = aborted.run("git status");
  setTimeout(() => controller.abort(), 100);
  assert.deepEqual(await pending, { block: true, reason: FAILED("was stopped: the agent's turn was aborted") });
  const locked = join(base, "locked-python3");
  writeFileSync(locked, "#!/bin/sh\n");
  chmodSync(locked, 0o644);
  const denied = await session({ core: { python: locked } }).run("git status");
  assert.equal(denied?.block, true);
  assert.match(denied!.reason, /^The oasis guard could not decide this command: `oasis guard check` could not start \(spawn .*locked-python3 EACCES\)\. Nothing ran/);
  const missing = session({ core: { python: join(base, "no-python3") } });
  const result = await missing.run("git status");
  assert.equal(result?.block, true);
  assert.match(result!.reason, /^The oasis guard could not decide this command: `oasis guard check` could not start \(spawn .*no-python3 ENOENT\)\. Nothing ran/);
  // A guardCheck that throws is a failure too.
  const thrown = session({ guardCheck: async () => { throw new Error("broke"); } });
  assert.deepEqual(await thrown.run("git status"), { block: true, reason: FAILED("broke") });
  for (const run of [late, aborted, missing, thrown]) assert.deepEqual([run.prompts, run.entries], [[], []]);
});
