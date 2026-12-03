// The core policy table (tools/policy.py) as the guard reads it: each operation's tier, and what a
// harness does with a tier. lib/policy.generated.ts is generated from the table; no Pi imports.
import { POLICY, type PolicyEntry, type Tier } from "./policy.generated.ts";

export type { PolicyEntry, Tier } from "./policy.generated.ts";

const STRICTNESS: Record<Tier, number> = { A: 0, B: 1, C: 2 };
const BY_OPERATION = new Map<string, PolicyEntry>(POLICY.map((entry) => [entry.operation, entry]));
// The oasis commands' rows by command (the operation's first word); the other words are its arguments.
const BY_COMMAND = new Map<string, PolicyEntry[]>();
for (const entry of POLICY.filter((row) => row.kind === "oasis")) {
  const command = entry.operation.split(" ")[0];
  BY_COMMAND.set(command, [...(BY_COMMAND.get(command) ?? []), entry]);
}

/** The table's entry of an operation, or null for one it does not list. */
export function findEntry(operation: string): PolicyEntry | null {
  return BY_OPERATION.get(operation) ?? null;
}

/** The table's entry of an operation; throws for one it does not list (the guard drifted from it). */
export function policyEntry(operation: string): PolicyEntry {
  const entry = findEntry(operation);
  if (!entry) throw new Error(`${operation} is not in the oasis policy table (tools/policy.py)`);
  return entry;
}

export function tierOf(operation: string): Tier {
  return policyEntry(operation).tier;
}

/** The words after the command of a command's rows (`empty`, `--confirm`, `--postgres`, ...), none for another. */
export function rowWords(command: string): string[] {
  return (BY_COMMAND.get(command) ?? []).flatMap((row) => row.operation.split(" ").slice(1));
}

/**
 * v0.25.0 S10: the Tier B rows whose tool, run without `--confirm`, only prints its plan or its refusal and changes
 * nothing (it may start the database service, Tier A, to read what it plans): drop-database, create-database
 * (`--validate` only), adopt-database, copy-database (the plan; the copy lock it takes changes no data),
 * recreate-postgres-volume, stop --postgres and worktree-init (git reads only; resuming adds nothing). Each one is
 * proven by its code and pinned by a test (tests/test_*.py). Without a word that is or may be `--confirm`, such a
 * command runs like a Tier A row, so the person is asked only for the form that changes something. A row added to the
 * table is not in this list until its tool is proven the same way.
 */
export const PLAN_WITHOUT_CONFIRM: ReadonlySet<string> = new Set([
  "drop-database", "create-database", "adopt-database", "copy-database", "recreate-postgres-volume",
  "stop --postgres", "worktree-init",
]);
const CONFIRM_OPTION = "--confirm";

/**
 * The row an oasis command runs with these literal arguments, read for `--confirm`: a PLAN_WITHOUT_CONFIRM row without
 * a word that names `--confirm` (also abbreviated or with `=`, see names) is its plan-only form, Tier A.
 */
function withoutConfirm(entry: PolicyEntry, args: string[]): PolicyEntry {
  if (entry.tier !== "B" || !PLAN_WITHOUT_CONFIRM.has(entry.operation)) return entry;
  if (args.some((arg) => names(arg, CONFIRM_OPTION, true))) return entry;
  return {
    ...entry, operation: `${entry.operation} (without --confirm)`, tier: "A", confirm: null,
    reason: "prints its plan or its refusal; changes nothing",
  };
}

/** The oasis commands the table lists. */
export const COMMANDS: ReadonlySet<string> = new Set(BY_COMMAND.keys());
/** The programs outside oasis the table lists: odoo-bin, dropdb, psql. */
export const PROGRAMS: ReadonlySet<string> = new Set(
  POLICY.filter((entry) => entry.kind === "program").map((entry) => entry.operation));

function strictest(rows: PolicyEntry[]): PolicyEntry {
  return rows.reduce((found, row) => (STRICTNESS[row.tier] > STRICTNESS[found.tier] ? row : found));
}

/** The stricter of two entries; the first on a tie. */
export function stricter(first: PolicyEntry, second: PolicyEntry): PolicyEntry {
  return STRICTNESS[second.tier] > STRICTNESS[first.tier] ? second : first;
}

/**
 * Whether an argument names an option word of a row: exactly, or (`loose`) in a form a parser might
 * take for it: `--apply=<value>`, or an abbreviation of at least `--` and one letter (`--ap`).
 */
function names(arg: string, word: string, loose: boolean): boolean {
  if (arg === word) return true;
  return loose && (arg.startsWith(`${word}=`) || (arg.length >= 3 && arg.startsWith("--") && word.startsWith(arg)));
}

/** The row whose words after the command all appear in args, the most specific one, the stricter on a tie. */
function matchingRow(rows: PolicyEntry[], args: string[], loose: boolean): PolicyEntry {
  const words = (row: PolicyEntry) => row.operation.split(" ").slice(1);
  const matching = rows.filter((row) => words(row).every((word) => args.some((arg) => names(arg, word, loose))));
  if (matching.length === 0) return strictest(rows);
  const most = Math.max(...matching.map((row) => words(row).length));
  return strictest(matching.filter((row) => words(row).length === most));
}

/**
 * The operation an oasis command runs with these arguments, or null for a command the table does
 * not list: the row whose words after the command all appear in args, the most specific one (the
 * stricter on a tie). The oasis tools refuse an abbreviated or `=` form of
 * their flags, and the guard does not rely on it: such a form also counts as the word it may stand
 * for, and the stricter of both readings applies, so `trash empty --conf /p` asks like `trash empty --confirm /p` while
 * `worktree-init f b --dry` does not run like `--dry-run`. With an argument that is not literal
 * (`literal` false: it may expand to anything), or no matching row, the command's strictest row. A literal line of a
 * PLAN_WITHOUT_CONFIRM row with no word that names `--confirm` is its plan-only form, Tier A (v0.25.0 S10).
 * `line`: every argument of the line, where `--confirm` is looked for when args are only some of them (the selectors
 * of bash-guard.ts quietSelectors leave out an option that takes a value, `--confirm` included); default args.
 */
export function operationOf(command: string, args: string[], literal: boolean, line: string[] = args): PolicyEntry | null {
  const rows = BY_COMMAND.get(command);
  if (!rows) return null;
  if (!literal) return strictest(rows);
  return withoutConfirm(stricter(matchingRow(rows, args, false), matchingRow(rows, args, true)), line);
}
