import { test } from "node:test";
import assert from "node:assert/strict";
// v0.34.0 S3: the classifier is the core's (tools/guard_bash.py), asked through pi/tests/core-guard.ts.
import { classifyBash } from "./core-guard.ts";
import { POLICY } from "../lib/policy.generated.ts";
import { tierOf } from "../lib/policy.ts";

// What the guard does with each tier (tools/policy.py HARNESS): A runs, B asks, C is denied.
const HARNESS = { A: "allow", B: "ask", C: "deny" } as const;

// v0.16.0 S1: the guard takes its tiers from the core policy table (tools/policy.py, generated into
// lib/policy.generated.ts; tests/test_policy.py fails when that module drifts from the table).

test("every example of the table gets its tier's decision: A runs, B asks, C is denied", () => {
  const examples = POLICY.filter((entry) => entry.example !== null);
  assert.ok(examples.length > 20);
  for (const entry of examples) {
    const { programs, asks } = classifyBash(entry.example as string);
    const decision = programs.length > 0 ? "deny" : asks.length > 0 ? "ask" : "allow";
    assert.equal(decision, HARNESS[entry.tier], `${entry.operation} (${entry.tier}): ${entry.example}`);
  }
});

test("tierOf reads the table and refuses an operation it does not list", () => {
  assert.equal(tierOf("setup --apply"), "A");
  assert.equal(tierOf("create-worktree"), "B");
  assert.equal(tierOf("menu"), "C");
  assert.throws(() => tierOf("no such operation"), /not in the oasis policy table/);
  // v0.33.0 S7: worktree-init, the old name of create-worktree, has no row.
  for (const operation of ["worktree-init", "worktree-init --dry-run"]) {
    assert.throws(() => tierOf(operation), /not in the oasis policy table/, operation);
  }
});

test("Tier A operations an agent was denied before now run", () => {
  for (const command of [
    "oasis setup --apply",
    "oasis --project /p setup --community $SRC --apply",
    "~/.agents/skills/oasis/tools/setup --apply",
    "oasis --project /p create-worktree feat feature/x --dry-run",
  ]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
});

test("Tier B create-worktree asks instead of being denied", () => {
  const cases: [string, object[]][] = [
    ["oasis --project /p create-worktree feat feature/x", [{ command: "create-worktree", project: "/p" }]],
    ["tools/create-worktree feat x", [{ command: "create-worktree" }]],
    ["python3 -I -B tools/worktree_init.py feat x --dry-run $MORE", [{ command: "create-worktree" }]],
  ];
  for (const [command, asks] of cases) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks }, command);
  }
});

// v0.25.0 S17 (reverses v0.20.0 S5): create-database is Tier A with no --confirm entry, so the guard asks nothing for
// it, with or without --confirm; drop-database, copy-database and adopt-database stay Tier B and still ask (L9).
test("create-database asks nothing, with or without --confirm; drop, copy and adopt still ask (v0.25.0 S17)", () => {
  const row = POLICY.find((entry) => entry.operation === "create-database");
  assert.deepEqual([row?.tier, row?.confirm], ["A", null]);
  for (const command of [
    "oasis --project /p create-database coffee cc_dev_x",
    "oasis --project /p create-database coffee cc_dev_x --confirm cc_dev_x",
  ]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
  const asks: [string, object][] = [
    ["oasis --project /p drop-database cc_dev_x --confirm cc_dev_x",
      { command: "drop-database", database: "cc_dev_x", project: "/p" }],
    ["oasis --project /p copy-database cc_dev_x cc_dev_y --confirm cc_dev_y", { command: "copy-database", project: "/p" }],
    ["oasis --project /p adopt-database cc15_dev_x --confirm cc15_dev_x", { command: "adopt-database", project: "/p" }],
  ];
  for (const [command, ask] of asks) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [ask] }, command);
  }
});
