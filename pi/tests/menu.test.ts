import { test } from "node:test";
import assert from "node:assert/strict";
import { entryLines, shellJoin } from "../lib/menu.ts";

test("shellJoin quotes like shlex.join", () => {
  assert.equal(shellJoin(["a", "b c", "", "it's", "-d", "x=1", "/p/a_b.c"]), "a 'b c' '' 'it'\"'\"'s' -d x=1 /p/a_b.c");
  assert.equal(shellJoin(["/opt/oasis/oasis", "--project", "/work/a project", "stop"]),
    "/opt/oasis/oasis --project '/work/a project' stop");
});

test("entryLines shows the command and exit, and the last lines unless expanded", () => {
  const output = Array.from({ length: 30 }, (_, index) => `line ${index + 1}`).join("\n");
  const entry = { label: "Show the server status", command: "oasis status", exit: 0, output };
  const collapsed = entryLines(entry, false, 20);
  assert.deepEqual(collapsed.slice(0, 2), ["oasis: Show the server status (exit 0)", "$ oasis status"]);
  assert.equal(collapsed[2], "… 10 earlier lines");
  assert.deepEqual(collapsed.slice(3), output.split("\n").slice(10));
  assert.deepEqual(entryLines(entry, true, 20).slice(2), output.split("\n"));
  assert.deepEqual(entryLines({ label: "L", command: "c", note: "terminal only: run it in a terminal", output: "" },
    false, 20), ["oasis: L (terminal only: run it in a terminal)", "$ c"]);
  // Terminal control sequences in command output never reach the TUI.
  assert.deepEqual(entryLines({ label: "L", command: "c", exit: 1, output: "\x1b[31mred\x1b[0m\tx\r\nbell\x07" },
    false, 20).slice(2), ["red    x", "bell"]);
  // S4: the native odoo-bin line of a start / restart run follows the command, never cut.
  assert.deepEqual(entryLines({ label: "L", command: "c", exit: 0, native: "/env/python /odoo/odoo-bin", output: "x" },
    false, 20), ["oasis: L (exit 0)", "$ c", "native: /env/python /odoo/odoo-bin", "x"]);
});
