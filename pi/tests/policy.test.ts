import { test } from "node:test";
import assert from "node:assert/strict";
import { classifyBash } from "../lib/bash-guard.ts";
import { POLICY } from "../lib/policy.generated.ts";
import { PLAN_WITHOUT_CONFIRM, tierOf } from "../lib/policy.ts";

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
  assert.equal(tierOf("worktree-init"), "B");
  assert.equal(tierOf("menu"), "C");
  assert.throws(() => tierOf("no such operation"), /not in the oasis policy table/);
});

test("Tier A operations an agent was denied before now run", () => {
  for (const command of [
    "oasis setup --apply",
    "oasis --project /p setup --community $SRC --apply",
    "~/.agents/skills/oasis/tools/setup --apply",
    "oasis --project /p worktree-init feat feature/x --dry-run",
  ]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
});

test("Tier B worktree-init asks instead of being denied", () => {
  const cases: [string, object[]][] = [
    // v0.25.0 S10: with its --confirm; without it, it prints the plan and refuses, and runs.
    ["oasis --project /p worktree-init feat feature/x --confirm /p-feat", [{ command: "worktree-init", project: "/p" }]],
    ["tools/worktree-init feat x --confirm /x", [{ command: "worktree-init" }]],
    ["oasis --project /p worktree-init feat feature/x", []],
    ["python3 -I -B tools/worktree_init.py feat x --dry-run $MORE", [{ command: "worktree-init" }]],
  ];
  for (const [command, asks] of cases) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks }, command);
  }
});

// v0.25.0 S10: the plan-only forms are the proven Tier B rows of the table, each with its --confirm entry.
test("PLAN_WITHOUT_CONFIRM names Tier B oasis rows with a --confirm entry, and the action rows nothing enforced are gone", () => {
  for (const operation of PLAN_WITHOUT_CONFIRM) {
    const entry = POLICY.find((row) => row.operation === operation);
    assert.ok(entry, operation);
    assert.deepEqual([entry.tier, entry.kind, entry.confirm !== null], ["B", "oasis", true], operation);
  }
  assert.deepEqual(POLICY.filter((row) => row.kind === "action").map((row) => row.operation), ["edit a setting file"]);
});
