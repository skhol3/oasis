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
