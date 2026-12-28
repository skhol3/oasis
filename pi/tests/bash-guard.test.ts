import { test } from "node:test";
import assert from "node:assert/strict";
// v0.34.0 S3: the classifier is the core's (tools/guard_bash.py); these tests ask it through pi/tests/core-guard.ts.
import { blockedEverywhere, blockReason, classifyBash } from "./core-guard.ts";
import { readFileSync } from "node:fs";
import { COMMANDS } from "../lib/policy.ts";

test("blocks odoo-bin, dropdb and psql in command position", () => {
  const blocked: [string, string][] = [
    ["odoo-bin -c dev/odoo.conf -d cc_dev_x -u coffee", "odoo-bin"],
    ["/opt/odoo/community/odoo-bin shell -d cc_dev_x", "odoo-bin"],
    ["python3 community/odoo-bin -d x --test-tags /coffee", "odoo-bin"],
    [".venv/bin/python -B ../odoo/odoo-bin -i coffee", "odoo-bin"],
    ["dropdb cc_test_coffee", "dropdb"],
    ["psql -U odoo -c 'DROP DATABASE x'", "psql"],
    ["cd dev && PGPASSWORD=x psql -h localhost", "psql"],
    ["ls; sudo -u postgres dropdb x", "dropdb"],
    ["echo ok || /usr/bin/psql x", "psql"],
    ["cat dump.sql | psql cc_dev_x", "psql"],
    ["env FOO=1 time nohup odoo-bin -d x", "odoo-bin"],
    ["docker compose -f dev/compose.yaml exec -T db psql -U odoo", "psql"],
    ["docker exec -it corpus-db dropdb -U odoo x", "dropdb"],
    ["bash -c 'psql -l'", "psql"],
    ["echo $(psql -Atc 'select 1')", "psql"],
  ];
  for (const [command, program] of blocked) {
    assert.equal(classifyBash(command).program, program, command);
  }
});

test("allows guarded tools, reading and searching that only mention the names", () => {
  const allowed = [
    "~/.agents/skills/oasis/oasis --project /p test-module coffee",
    "~/.agents/skills/oasis/oasis --project /p test-module coffee",
    "dev/scripts/test-module coffee",
    "grep -rn psql tools/",
    "rg odoo-bin README.md",
    "cat docs/dropdb-notes.md",
    "echo 'run psql later'",
    "git log --grep=dropdb",
    "python3 -m unittest tests.test_lifecycle",
    "ls community/odoo-bin",
    "pg_dump --help",
  ];
  for (const command of allowed) {
    assert.equal(classifyBash(command).program, null, command);
  }
});

test("blockReason names the program and redirects to the guarded commands", () => {
  const reason = blockReason("psql", "/work/coffee");
  assert.match(reason, /psql/);
  assert.match(reason, /`oasis --project \/work\/coffee <command>`/);
  assert.match(reason, /oasis_test_module/);
  assert.ok(!reason.includes("odoo19"), reason);
});

test("blockReason of another Tier C operation names its reason; one the table does not list gets a generic refusal", () => {
  // v0.25.0 S10: type a password left the table, so it gets the generic refusal like any unlisted operation.
  assert.equal(blockReason("type a password", "/work/coffee"),
    "type a password is not in the oasis policy table (oasis policy --json); only the user runs it.");
  assert.equal(blockReason("no-such-operation", "/work/coffee"),
    "no-such-operation is not in the oasis policy table (oasis policy --json); only the user runs it.");
});

// v0.16.0 S1 review: the tools refuse an abbreviated or `=` form of their flags (usage error, exit 2), and
// the guard still gives such a word the row it would name, so it never runs a Tier B command unasked.
test("an abbreviation or `=` form of a Tier B option gets that option's row; one of a Tier A option never lowers it", () => {
  const cases: [string, string][] = [
    ["oasis --project /p trash empty --conf /p", "trash empty --confirm"],
    ["oasis --project /p trash empty --c /p", "trash empty --confirm"],
    ["oasis --project /p trash empty --confirm=/p", "trash empty --confirm"],
    ["oasis --project /p stop --p", "stop --postgres"],
    ["oasis --project /p stop --postg", "stop --postgres"],
    ["oasis --project /p stop --postgres=x", "stop --postgres"],
    ["oasis --project /p create-worktree feat feature/x --dry", "create-worktree"],
    ["oasis --project /p create-worktree feat feature/x --dry-run=1", "create-worktree"],
  ];
  for (const [command, operation] of cases) {
    assert.deepEqual(classifyBash(command).asks.map((ask) => ask.command), [operation], command);
  }
  for (const command of ["oasis --project /p setup --ap", "oasis --project /p setup --apply=x",
    "oasis --project /p prune-test-databases --ap", "oasis --project /p stop"]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
});

test("an entry point whose command word cannot be determined gets the strictest row of any command word on it", () => {
  const asks: [string, object[]][] = [
    ["oasis --project /p --verbose x create-worktree feat feature/x", [{ command: "create-worktree", project: "/p" }]],
    ["oasis --foo bar create-worktree feat feature/x", [{ command: "create-worktree" }]],
    ["oasis $OPTS create-worktree feat feature/x", [{ command: "create-worktree" }]],
    // Even a known command word after an option the entry point does not have: argparse refuses that line,
    // and the guard does not guess which word it would run.
    ["oasis --foo status create-worktree feat feature/x", [{ command: "create-worktree" }]],
    ["oasis --foo bar drop-database cc_dev_x", [{ command: "drop-database", database: null }]],
  ];
  for (const [command, expected] of asks) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: expected }, command);
  }
  assert.deepEqual(classifyBash("oasis --foo bar menu"), { program: "menu", programs: ["menu"], asks: [] });
  // No command word of the table on it: nothing it could run, as before.
  for (const command of ["oasis --foo bar", "oasis --foo bar status", "oasis $CMD", "oasis --project /p -- status",
    "oasis --proj=/p --he"]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
  // The entry point's own options and `--` still determine the command word.
  assert.deepEqual(classifyBash("oasis --p /p -- status create-worktree"), { program: null, programs: [], asks: [] });
});

test("blocks combined shell flags, control keywords, eval and launchers", () => {
  const blocked: [string, string][] = [
    ["bash -lc 'psql -l'", "psql"],
    ["sh -ec 'dropdb x'", "dropdb"],
    ["if true; then psql; fi", "psql"],
    ["for d in a; do dropdb $d; done", "dropdb"],
    ["while true; do odoo-bin -d x; done", "odoo-bin"],
    ["! psql", "psql"],
    ["eval psql", "psql"],
    ["eval 'dropdb x'", "dropdb"],
    ["watch -n 5 psql -c 'select 1'", "psql"],
    ["find . -name '*.sql' -exec psql -f {} \\;", "psql"],
  ];
  for (const [command, program] of blocked) {
    assert.equal(classifyBash(command).program, program, command);
  }
});

// v0.16.0 S1: create-worktree is Tier B (the dialog), its literal --dry-run Tier A (it runs).
const asked = (command: string, context?: Parameters<typeof classifyBash>[1]) =>
  classifyBash(command, context).asks.map((action) => action.command);

test("create-worktree asks through any launcher; its literal dry run runs", () => {
  const blocked = [
    "~/.agents/skills/oasis/oasis --project /p create-worktree feat feature/x",
    "python3 -B /opt/oasis/oasis --project /p create-worktree feat feature/x --dry-run",
    "cd /p && oasis --project /p create-worktree feat x",
    "env A=1 python3 oasis --project /p create-worktree feat x",
    "tools/create-worktree feat x",
    "bash ~/.agents/skills/oasis/tools/create-worktree feat x",
    "python3 -I -B tools/worktree_init.py feat x",
    "bash -c 'oasis --project /p create-worktree feat x'",
    "echo $(oasis --project /p create-worktree feat x --dry-run)",
    "~/.agents/skills/oasis/oasis --project /p create-worktree feat feature/x",
    "python3 -B /opt/oasis/oasis --project /p create-worktree feat feature/x --dry-run",
    "cd /p && oasis --project /p create-worktree feat x",
    "env A=1 python3 oasis --project /p create-worktree feat x",
    "bash -c 'oasis --project /p create-worktree feat x'",
    "echo $(oasis --project /p create-worktree feat x --dry-run)",
    "timeout 60 oasis --project /p create-worktree feat x",
  ];
  for (const command of blocked) {
    assert.equal(classifyBash(command).program, null, command);
    assert.deepEqual(asked(command), command.includes("--dry-run") ? [] : ["create-worktree"], command);
  }
});

test("allows other oasis commands and reading or testing create-worktree", () => {
  const allowed = [
    "oasis --project /p status",
    "python3 -B oasis --project /p test-module coffee",
    "oasis --project /p status",
    "python3 -B oasis --project /p test-module coffee",
    "grep -n create-worktree oasis",
    "grep -n create-worktree README.md",
    "cat tools/worktree_init.py",
    "python3 -B -m unittest tests.test_worktree_init",
    "bash tools/test-module coffee",
    "git log --grep=create-worktree",
  ];
  for (const command of allowed) {
    assert.equal(classifyBash(command).program, null, command);
  }
});

// v0.21.0 S6: migrate is no oasis command any more (it only converted .odoo19-agent.toml): no form of it asks.
test("migrate is no oasis command: none of its forms asks", () => {
  for (const command of [
    "oasis --project /p migrate --apply",
    "oasis --proj /p migrate --apply --confirm /w/oasis-workspace.toml",
    "~/.agents/skills/oasis/oasis --project /p migrate --apply",
    "tools/migrate --apply",
    "python3 -I -B ~/.agents/skills/oasis/tools/migrate.py --apply",
  ]) {
    assert.equal(classifyBash(command).program, null, command);
    assert.deepEqual(asked(command), [], command);
  }
});

test("allows other commands that only mention migrate", () => {
  const allowed = [
    "oasis --project /p test-module migrate_tools",
    "oasis --project /p model-info x.y --field migrate",
    "oasis --project /p status",
    "python3 manage.py migrate",
    "npx prisma migrate dev",
    "./migrate.sh",
    "grep -n migrate tools/migrate.py",
    "cat tools/migrate.py",
    "python3 -B -m unittest tests.test_migrate",
    "git log --grep=migrate",
  ];
  for (const command of allowed) {
    assert.equal(classifyBash(command).program, null, command);
  }
});

test("text that bash would not run is not a command", () => {
  const allowed = [
    "git commit -m 'docs: explain `psql` usage'",
    "gh pr create --body 'run $(dropdb x) never'",
    "git commit -m 'docs: mention `oasis --project /p migrate`'",
    "cat > scripts/backup.sh <<'EOF'\npsql -l\nEOF",
    "cat >> README.md <<EOF\nodoo-bin shell -d x\nEOF",
    "cat <<-'END' > notes.md\n\tdropdb x\n\tEND\necho done",
    "echo \"it's fine\" && echo 'ok'",
    "git commit -m 'fix #12: explain `psql`'",
    "cat > notes.md <<'EOF'\n# psql notes\ndropdb is dangerous\nEOF",
    "sudo tee /etc/motd <<'EOF'\npsql -l\nEOF",
    "git add . && git commit -F - <<'EOF'\npsql is now guarded\nEOF",
    "git commit -m 'fix sh' -F - <<'EOF'\npsql -l\nEOF",
    "cat > notes.md <<'EOF' \\\n  2>/dev/null\npsql -l\nEOF",
    "git commit -m \"fix ssh\" -F - <<'EOF'\ndropdb x\nEOF",
    "gh pr create --title su --body-file - <<'EOF'\npsql -l\nEOF",
    "oasis --project /p migrate --help",
    "oasis --project /p migrate --plan",
    "oasis --project /p migrate --plan --workspace /work/coffee",
    "oasis --project /p migrate --workspace=/work/coffee --plan 2>&1 | tail -40",
    "python3 tools/migrate.py --plan",
    "oasis migrate -h 2>&1 | head -20",
    "python3 tools/migrate.py --help",
    "./tools/create-worktree --help",
    "oasis --project /p create-worktree -h",
  ];
  for (const command of allowed) {
    assert.equal(classifyBash(command).program, null, command);
  }
});

test("text that bash does run stays blocked", () => {
  const blocked: [string, string][] = [
    ["git commit -m \"docs: `psql -l`\"", "psql"],
    ["echo \"it's $(dropdb x)\"", "dropdb"],
    ["bash <<'EOF'\npsql -l\nEOF", "psql"],
    ["sudo sh <<EOF\ndropdb x\nEOF", "dropdb"],
    ["cat <<EOF\n$(psql -Atc 'select 1')\nEOF", "psql"],
    ["cat > f <<'EOF'\ntext\nEOF\npsql -l", "psql"],
    ["echo 'a' ; psql -l", "psql"],
    ["bash<<EOF\npsql -l\nEOF", "psql"],
    ["sh<<'EOF'\ndropdb x\nEOF", "dropdb"],
    ["source /dev/stdin <<'EOF'\ndropdb x\nEOF", "dropdb"],
    ["ssh host <<'EOF'\npsql -l\nEOF", "psql"],
    ["echo hi # don't stop\necho $(psql -l)", "psql"],
    ["true # <<EOF\npsql -l\nEOF", "psql"],
    ["echo $'it\\'s' $(dropdb x)", "dropdb"],
    ["echo hi;# don't\necho $(psql -l)", "psql"],
    ["true &&# don't\necho $(dropdb x)", "dropdb"],
    ["echo a\\ #$(psql -l)", "psql"],
    ["echo ${#items} $(psql -l)", "psql"],
    ["bash \\\n<<'EOF'\npsql -l\nEOF", "psql"],
    ["cat <<'EOF' |\npsql -l\nEOF\nsh", "psql"],
    ["ksh <<'EOF'\ndropdb x\nEOF", "dropdb"],
    ["fish <<'EOF'\npsql -l\nEOF", "psql"],
    ["docker exec -i db sh <<'EOF'\npsql -l\nEOF", "psql"],
    ["cat <<'EOF' | bash\ndropdb x\nEOF", "dropdb"],
    ["xargs -I{} {} <<'EOF'\npsql -l\nEOF", "psql"],
    ["cat <<'EOF' \\\n| sh\npsql -l\nEOF", "psql"],
    ["cat <<'EOF' | \\\nsh\ndropdb x\nEOF", "dropdb"],
    ["kubectl exec -i pod -- sh <<'EOF'\npsql -l\nEOF", "psql"],
    ["podman exec -i db bash <<'EOF'\ndropdb x\nEOF", "dropdb"],
    ["setsid sh <<'EOF'\npsql -l\nEOF", "psql"],
    ["setsid psql -l", "psql"],
    ["stdbuf -o L dropdb x", "dropdb"],
    ["ionice -c 3 odoo-bin -d x", "odoo-bin"],
    ["doas -u postgres psql", "psql"],
    ["sudo ssh host <<'EOF'\npsql -l\nEOF", "psql"],
    ["time su postgres <<'EOF'\ndropdb x\nEOF", "dropdb"],
    ["env A=1 source /dev/stdin <<'EOF'\npsql -l\nEOF", "psql"],
    ["{ ssh host; } <<'EOF'\npsql -l\nEOF", "psql"],
    ["if true; then eval \"$(cat)\"; fi <<'EOF'\ndropdb x\nEOF", "dropdb"],
    ["doas su - postgres <<'EOF'\npsql -l\nEOF", "psql"],
  ];
  for (const [command, program] of blocked) {
    assert.equal(classifyBash(command).program, program, command);
  }
});

test("create-worktree forms that may apply ask; literal dry runs run", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p create-worktree --plan", ["create-worktree"]],
    ["./tools/create-worktree shop feature/x --help", ["create-worktree"]],
    ["oasis --project /p create-worktree f b --dry-run `echo`", ["create-worktree"]],
    ["oasis --project /p create-worktree f b --dry-run $EXTRA", ["create-worktree"]],
    ["oasis --project /p create-worktree f b --dry-run; oasis --project /p create-worktree f b", ["create-worktree"]],
    // The tool prints the plan: nothing changes.
    ["oasis --project /p create-worktree f b --dry-run > plan.txt", []],
  ];
  for (const [command, asks] of cases) {
    assert.equal(classifyBash(command).program, null, command);
    assert.deepEqual(asked(command), asks, command);
  }
});

test("command -v / -V and which only look up the program", () => {
  for (const command of ["command -v psql", "command -V odoo-bin", "which dropdb", "type psql"]) {
    assert.equal(classifyBash(command).program, null, command);
  }
});

test("blocks agents from running the menu through the entry points or its tool, --catalog included", () => {
  const blocked = [
    "oasis --project /p menu",
    "oasis --project /p menu --catalog",
    "oasis --project=/p menu",
    "~/.agents/skills/oasis/oasis --project /p menu",
    "~/.agents/skills/oasis/oasis --project /p menu --catalog",
    "python3 -B /opt/oasis/oasis --project /p menu",
    "cd /p && oasis --project /p menu",
    "env A=1 python3 oasis --project /p menu",
    "bash -c 'oasis --project /p menu'",
    "echo $(oasis --project /p menu --catalog)",
    "timeout 60 oasis --project /p menu",
    "setsid oasis --project /p menu",
    "oasis --project /p menu --help --catalog",
    "oasis --project /p menu --catalog > catalog.json",
    "~/.agents/skills/oasis/tools/menu",
    "/home/u/.agents/skills/oasis/tools/actions.py --catalog",
    "bash ~/.agents/skills/oasis/tools/menu --catalog",
    "python3 -I -B ~/.agents/skills/oasis/tools/actions.py",
  ];
  for (const command of blocked) {
    assert.equal(classifyBash(command).program, "menu", command);
  }
});

test("allows the menu's help and commands that only mention menu", () => {
  const allowed = [
    "oasis --project /p menu --help",
    "oasis --project /p menu -h 2>&1 | head -20",
    "./tools/menu --help",
    "oasis --project /p test-module menu",
    "oasis --project /p model-info menu.item",
    "grep -n menu tools/actions.py",
    "cat tools/menu",
    "python3 -B -m unittest tests.test_menu",
    "./menu.sh",
    "python3 actions.py",
    "git log --grep=menu",
  ];
  for (const command of allowed) {
    assert.equal(classifyBash(command).program, null, command);
  }
});

test("blockReason for menu sends the user to the terminal menu or the panel", () => {
  assert.equal(
    blockReason("menu", "/work/coffee"),
    "menu is the user's interactive action menu; ask the user to run `oasis --project <root> menu` in a " +
      "terminal or to open the oasis panel in Gentle Shell.",
  );
});

test("user-run programs are blocked in every session, the others only in Odoo projects", () => {
  assert.equal(blockedEverywhere("menu"), true);
  for (const program of ["psql", "dropdb", "odoo-bin"]) assert.equal(blockedEverywhere(program), false, program);
});

// v0.21.0 S6: the entry point name and install directory before 0.17.0 (`odoo19`, ~/.agents/skills/odoo19) are
// no oasis names any more; the entry point is `oasis` wherever it is installed.
test("the pre-0.17.0 odoo19 names are not oasis's", () => {
  for (const command of [
    "odoo19 menu",
    "~/.agents/skills/odoo19/odoo19 --project /p menu --catalog",
    "~/.agents/skills/odoo19/tools/menu",
  ]) {
    assert.equal(classifyBash(command).program, null, command);
  }
  // v0.36.0 L7: without a session context the home is not known, so `$HOME/...` is a directory the text does not
  // tell, where a tool script named like the menu is oasis's own.
  assert.equal(classifyBash("$HOME/.agents/skills/odoo19/tools/actions.py --catalog").program, "menu");
  assert.equal(classifyBash("~/.agents/skills/odoo19/oasis --project /p menu").program, "menu");
  assert.deepEqual(asked("odoo19 --project /p drop-database cc_dev_x"), []);
  // An old install still on disk: its tool scripts are plain programs that ask nothing, and odoo-bin, dropdb and
  // psql stay blocked wherever they run from (v0.21.0 L5).
  for (const command of ["~/.agents/skills/odoo19/tools/drop-database x", "odoo19 --project /p drop-database x"]) {
    assert.deepEqual(asked(command), [], command);
  }
  for (const [command, program] of [
    ["~/.agents/skills/odoo19/tools/odoo-bin -c dev/odoo.conf -d x", "odoo-bin"],
    ["cd ~/.agents/skills/odoo19/tools && odoo-bin -d x", "odoo-bin"],
    ["ODOO19_PROJECT_ROOT=/p ~/.agents/skills/odoo19/tools/stop && odoo-bin -d x", "odoo-bin"],
    ["bash ~/.agents/skills/odoo19/tools/start; dropdb x", "dropdb"],
    ["~/.agents/skills/odoo19/tools/odoo-shell x | psql x", "psql"],
  ]) {
    assert.equal(classifyBash(command).program, program, command);
  }
});

test("menu's script forms are blocked only in the installed bundle, not in unrelated projects", () => {
  const allowed = [
    "./tools/menu",
    "tools/menu --catalog",
    "bash /work/shop/tools/menu",
    "python3 tools/actions.py",
    "python3 -B /work/shop/tools/actions.py --catalog",
    "/opt/oasis/tools/menu",
  ];
  for (const command of allowed) {
    assert.equal(classifyBash(command).program, null, command);
  }
  const blocked = [
    "oasis menu",
    "oasis menu",
    "~/.agents/skills/oasis/oasis --project /p menu",
    "~/.agents/skills/oasis/tools/menu",
    "sh /home/u/.agents/skills/oasis/tools/menu",
    "python3 -I -B ~/.agents/skills/oasis/tools/actions.py --catalog",
  ];
  for (const command of blocked) {
    assert.equal(classifyBash(command).program, "menu", command);
  }
});

// v0.32.0 S6: create-worktree is Tier B (the dialog) through the entry points and its tool script, in any directory;
// its literal dry run runs.
test("create-worktree asks; its literal dry run runs (v0.32.0 S6)", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p create-worktree feat feature/x", ["create-worktree"]],
    ["oasis --project /p create-worktree feat feature/x --confirm /p-feat", ["create-worktree"]],
    ["~/.agents/skills/oasis/oasis --project /p create-worktree feat x --path /w/p-feat", ["create-worktree"]],
    ["oasis --project /p create-worktree f b --dry", ["create-worktree"]],
    ["oasis --foo bar create-worktree feat feature/x", ["create-worktree"]],
    ["./tools/create-worktree feat x", ["create-worktree"]],
    ["bash /work/shop/create-worktree feat x", ["create-worktree"]],
    ["oasis --project /p create-worktree feat feature/x --dry-run", []],
    ["oasis --project /p create-worktree --help", []],
  ];
  for (const [command, asks] of cases) {
    assert.equal(classifyBash(command).program, null, command);
    assert.deepEqual(asked(command), asks, command);
  }
  for (const cwd of ["/work/shop", "/home/u/.agents/skills/oasis"]) {
    const context = { cwd, home: "/home/u", files: [] };
    assert.deepEqual(asked("tools/create-worktree feat x", context), ["create-worktree"], cwd);
    assert.deepEqual(asked("oasis --project /p create-worktree feat x", context), ["create-worktree"], cwd);
  }
  assert.deepEqual(classifyBash("oasis --project /p create-worktree feat x").asks,
    [{ command: "create-worktree", project: "/p" }]);
});

test("the create-worktree script forms count in any directory (unchanged), and ask", () => {
  const cases: [string, string[]][] = [
    ["./tools/create-worktree feat x", ["create-worktree"]],
    // v0.33.0 S7: worktree_init.py, the Python create-worktree runs, counts as create-worktree.
    ["python3 /work/shop/worktree_init.py feat x", ["create-worktree"]],
    ["python3 -I -B tools/worktree_init.py feat x --dry-run $MORE", ["create-worktree"]],
  ];
  for (const [command, asks] of cases) {
    assert.equal(classifyBash(command).program, null, command);
    assert.deepEqual(asked(command), asks, command);
  }
});

// v0.33.0 S7: worktree-init, the old name of create-worktree, is gone: it is no oasis command, so the guard reads it as
// any unknown command word (`oasis unknown`): nothing asks, and the entry point exits 2. Its script name is no oasis
// script either. On a line with a known command word, that word's row applies, as for any unknown word.
test("worktree-init is classified like any unknown oasis command (v0.33.0 S7)", () => {
  const none = { program: null, programs: [], asks: [] };
  for (const args of ["feat feature/x", "x y", "feat feature/x --confirm /p-feat", "feat feature/x --dry-run",
    "--help", ""]) {
    for (const entry of ["oasis --project /p", "oasis", "~/.agents/skills/oasis/oasis --project /p",
      "python3 -B /opt/oasis/oasis --project /p"]) {
      const command = `${entry} worktree-init ${args}`.trim();
      assert.deepEqual(classifyBash(command), none, command);
      assert.deepEqual(classifyBash(command), classifyBash(command.replace("worktree-init", "unknown")), command);
    }
  }
  for (const command of ["./tools/worktree-init feat x", "tools/worktree-init feat x",
    "bash ~/.agents/skills/oasis/tools/worktree-init feat x"]) {
    assert.deepEqual(classifyBash(command), none, command);
    for (const cwd of ["/work/shop", "/home/u/.agents/skills/oasis"]) {
      assert.deepEqual(asked(command, { cwd, home: "/home/u", files: true }), [], `${cwd}: ${command}`);
    }
  }
  assert.deepEqual(classifyBash("oasis --project /p worktree-init f b; oasis --project /p drop-database cc_dev_x"),
    classifyBash("oasis --project /p drop-database cc_dev_x"));
  assert.equal(COMMANDS.has("worktree-init"), false);
});

// A fake file system for the menu script checks: the installed bundle, an oasis source checkout and
// an unrelated project that happens to have tools/menu and tools/actions.py.
const HOME = "/home/u";
const BUNDLE = `${HOME}/.agents/skills/oasis`;
const SOURCE = "/work/oasis";
const FILES = new Set([
  ...[BUNDLE, SOURCE].flatMap((root) => [`${root}/oasis`, `${root}/tools/actions.py`, `${root}/tools/menu`]),
  "/work/shop/tools/menu",
  "/work/shop/tools/actions.py",
]);
const at = (cwd: string) => ({ cwd, home: HOME, files: [...FILES] });

test("menu scripts are blocked by what they resolve to, also relative or after a literal cd", () => {
  const blocked: [string, string][] = [
    ["/work/shop", "cd ~/.agents/skills/oasis && tools/menu"],
    ["/work/shop", "cd ~/.agents/skills/oasis/tools && ./menu --catalog"],
    ["/work/shop", "cd ~/.agents/skills/oasis/tools; python3 actions.py"],
    [BUNDLE, "python3 tools/actions.py"],
    [BUNDLE, "python3 -I -B tools/actions.py --catalog"],
    [`${BUNDLE}/tools`, "./menu"],
    [SOURCE, "tools/menu"],
    [SOURCE, "bash tools/menu --catalog"],
    ["/tmp", "cd /work/oasis; python3 -B tools/actions.py"],
    ["/work/shop", "cd /work && cd oasis && tools/menu"],
    ["/work/shop", "cd ../oasis && ./tools/menu"],
    ["/work/shop", "/work/oasis/tools/menu"],
    ["/work/shop", "~/.agents/skills/oasis/tools/menu"],
    ["/work/shop", "cd ~ && .agents/skills/oasis/tools/menu"],
    ["/work/shop", "cd && .agents/skills/oasis/tools/menu"],
    ["/work/shop", "pushd /work/oasis && tools/menu"],
    [BUNDLE, "bash -c 'tools/menu'"],
    [BUNDLE, "echo $(tools/menu --catalog)"],
    [BUNDLE, "timeout 60 tools/menu"],
    // Unknown targets: blocked when the word is tools/menu or tools/actions.py and the session
    // works inside an oasis tree.
    [SOURCE, "cd $DIR && tools/menu"],
    [`${SOURCE}/docs`, "$OASIS/tools/actions.py"],
    [BUNDLE, "cd $(mktemp -d) && tools/menu"],
  ];
  for (const [cwd, command] of blocked) {
    assert.equal(classifyBash(command, at(cwd)).program, "menu", `${cwd}: ${command}`);
  }
});

test("an unresolved path spelled like the installed bundle stays blocked from any directory", () => {
  for (const command of [
    "$HOME/.agents/skills/oasis/tools/menu",
    "${HOME}/.agents/skills/oasis/tools/menu --catalog",
    "python3 $HOME/.agents/skills/oasis/tools/actions.py",
    "~other/.agents/skills/oasis/tools/menu",
  ]) {
    assert.equal(classifyBash(command, at("/work/shop")).program, "menu", command);
  }
});

test("unrelated tools/menu scripts stay allowed with the session context", () => {
  const allowed: [string, string][] = [
    ["/work/shop", "./tools/menu"],
    ["/work/shop", "tools/menu --catalog"],
    ["/work/shop", "python3 tools/actions.py"],
    ["/work/shop", "bash tools/menu"],
    ["/work/shop", "/work/shop/tools/menu"],
    [BUNDLE, "cd /work/shop && tools/menu"],
    ["/work/shop", "cd $DIR && tools/menu"],
    [SOURCE, "cd $DIR && ./menu"],
    ["/work/shop", "cd ~/.agents/skills/oasis && ./menu"],
    [BUNDLE, "tools/menu --help"],
    [BUNDLE, "cat tools/menu"],
    [BUNDLE, "grep -n menu tools/actions.py"],
    [SOURCE, "python3 -B -m unittest tests.test_menu"],
  ];
  for (const [cwd, command] of allowed) {
    assert.equal(classifyBash(command, at(cwd)).program, null, `${cwd}: ${command}`);
  }
});

test("with the session context the entry points and create-worktree are unchanged", () => {
  const cases: [string, string | null][] = [
    ["oasis menu", "menu"],
    ["oasis --project /p menu --catalog", "menu"],
    ["~/.agents/skills/oasis/oasis --project /p menu", "menu"],
    ["oasis --project /p menu --help", null],
    ["oasis --project /p create-worktree f b --dry-run", null],
    ["psql -l", "psql"],
  ];
  for (const cwd of ["/work/shop", BUNDLE, SOURCE]) {
    for (const [command, program] of cases) {
      assert.equal(classifyBash(command, at(cwd)).program, program, `${cwd}: ${command}`);
    }
    for (const [command, asks] of [
      ["tools/create-worktree feat x", ["create-worktree"]],
      ["oasis --project /p create-worktree feat x", ["create-worktree"]],
    ] as const) {
      assert.deepEqual(asked(command, at(cwd)), asks, `${cwd}: ${command}`);
    }
  }
});

test("the extension asks the core for each shell command: the bundled entry point, the session cwd", () => {
  // v0.34.0 S3: the extension gives the gates (lib/destructive.ts) the core's guard over the bundled entry point;
  // toolCallRouter gives each call its cwd (pi/tests/destructive.test.ts and guard-core.test.ts prove it by
  // behaviour). The gate passes the command, the cwd and the scratch directory, and classifies nothing itself.
  const source = readFileSync(new URL("../extensions/oasis.ts", import.meta.url), "utf8");
  assert.match(source, /const OASIS = fileURLToPath\(new URL\("\.\.\/\.\.\/oasis", import\.meta\.url\)\);/);
  assert.match(source, /const gateEffects: GateEffects = \{[^]*?home: homedir\(\),[^]*?guardCheck: coreGuard\(OASIS\),/);
  assert.match(source, /const routeToolCall = toolCallRouter\(gateEffects\);/);
  const gate = readFileSync(new URL("../lib/destructive.ts", import.meta.url), "utf8");
  assert.match(gate, /decision = await effects\.guardCheck\(command, ctx\.cwd, scratchDir, ctx\.signal\);/);
  assert.doesNotMatch(gate, /classifyBash|directoryChanges/);
});

test("a deny-tier block reads as it always did: the core's reason in the layer's words (v0.34.0 S3)", () => {
  for (const program of ["psql", "dropdb", "odoo-bin"]) {
    assert.equal(blockReason(program, "/work/coffee"),
      `Direct ${program} is blocked in this Odoo project: it bypasses the database prefix guards. Use the oasis tools ` +
        "(oasis_test_module, oasis_module_state) or `oasis --project /work/coffee <command>` (test-module, " +
        "update-module, install-module, odoo-shell, create-database, drop-database). If the user explicitly needs raw " +
        "access, ask them to run it.");
  }
});

// S3 tiers: the ask commands (drop-database, stop --postgres, trash empty --confirm) through the entry
// points and the oasis tools, judged like the deny tier's commands.
const DROP = (database: string | null) => ({ command: "drop-database", database });
const STOP = { command: "stop --postgres" };
const PURGE = { command: "trash empty --confirm" };
// An ask command with the project it targets: the entry point's --project, a tool script's
// OASIS_PROJECT_ROOT (v0.21.0 S6: not ODOO19_PROJECT_ROOT); null when the text does not tell it.
const AT = (action: object, project: string | null) => ({ ...action, project });

test("classifyBash finds the ask commands through the entry points and their launchers", () => {
  const cases: [string, object[]][] = [
    ["oasis --project /p drop-database cc_dev_x", [AT(DROP("cc_dev_x"), "/p")]],
    ["oasis --project /p drop-database cc_test_x --terminate", [AT(DROP("cc_test_x"), "/p")]],
    ["oasis --project=/p drop-database 'cc_dev_x'", [AT(DROP("cc_dev_x"), "/p")]],
    ["~/.agents/skills/oasis/oasis --project /p drop-database cc_dev_x 2>&1 | tail -5", [AT(DROP("cc_dev_x"), "/p")]],
    ["python3 -B /opt/oasis/oasis --project /p drop-database cc_dev_x", [AT(DROP("cc_dev_x"), "/p")]],
    ["cd /p && timeout 60 oasis --project /p drop-database cc_dev_x", [AT(DROP("cc_dev_x"), "/p")]],
    ["bash -c 'oasis --project /p drop-database cc_dev_x'", [AT(DROP("cc_dev_x"), "/p")]],
    ["echo $(oasis --project /p drop-database cc_dev_x)", [AT(DROP("cc_dev_x"), "/p")]],
    ["oasis --project /p drop-database $DB", [AT(DROP(null), "/p")]],
    ["oasis --project /p drop-database \"$(cat name)\"", [AT(DROP(null), "/p")]],
    ["oasis --project /p drop-database", [AT(DROP(null), "/p")]],
    ["oasis --project /p drop-database --terminate", [AT(DROP(null), "/p")]],
    ["oasis --project /p stop --postgres", [AT(STOP, "/p")]],
    ["env A=1 python3 oasis --project /p stop --postgres", [AT(STOP, "/p")]],
    ["oasis --project /p trash empty --confirm /p", [AT(PURGE, "/p")]],
    ["oasis --project /p trash empty --older-than 0 --confirm /p", [AT(PURGE, "/p")]],
    ["sudo -u me oasis --project /p trash empty --confirm /p --older-than 3", [AT(PURGE, "/p")]],
    ["oasis --project /p drop-database a_dev_x && oasis --project /p stop --postgres", [AT(DROP("a_dev_x"), "/p"), AT(STOP, "/p")]],
  ];
  for (const [command, asks] of cases) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks }, command);
  }
});

test("classifyBash names the project an ask command targets, as the entry point and the tools read it", () => {
  const OTHER = "/work/other";
  const cases: [string, object[]][] = [
    ["oasis --project /work/other drop-database cc_dev_x", [AT(DROP("cc_dev_x"), OTHER)]],
    ["oasis --project=/work/other stop --postgres", [AT(STOP, OTHER)]],
    // argparse takes an unambiguous prefix of --project, and the last one given.
    ["oasis --proj /work/other trash empty --confirm /work/other", [AT(PURGE, OTHER)]],
    ["oasis --p=/work/other drop-database cc_dev_x", [AT(DROP("cc_dev_x"), OTHER)]],
    ["oasis --project /work/shop --project /work/other stop --postgres", [AT(STOP, OTHER)]],
    ["oasis --project /work/other/./addons/.. stop --postgres", [AT(STOP, OTHER)]],
    ["oasis --project ~/shop stop --postgres", [AT(STOP, "/home/u/shop")]],
    ["oasis --project $P drop-database cc_dev_x", [AT(DROP("cc_dev_x"), null)]],
    ["oasis --project \"$(pwd)\" stop --postgres", [AT(STOP, null)]],
    ["oasis --project=~/shop stop --postgres", [AT(STOP, null)]],
    ["oasis --project", []],
    ["oasis stop --postgres", [STOP]],
    ["ODOO19_PROJECT_ROOT=/work/other ~/.agents/skills/oasis/tools/drop-database cc_dev_x", [DROP("cc_dev_x")]],
    ["env OASIS_PROJECT_ROOT=/work/other ~/.agents/skills/oasis/tools/stop --postgres", [AT(STOP, OTHER)]],
    ["OASIS_PROJECT_ROOT= ODOO19_PROJECT_ROOT=/work/other bash ~/.agents/skills/oasis/tools/trash empty --confirm /p",
      [PURGE]],
    ["ODOO19_PROJECT_ROOT=/work/shop OASIS_PROJECT_ROOT=/work/other ~/.agents/skills/oasis/tools/stop --postgres",
      [AT(STOP, OTHER)]],
    ["OASIS_PROJECT_ROOT=\"$P\" ~/.agents/skills/oasis/tools/stop --postgres", [AT(STOP, null)]],
    ["OASIS_PROJECT_ROOT=../other ~/.agents/skills/oasis/tools/stop --postgres", [AT(STOP, OTHER)]],
    ["~/.agents/skills/oasis/tools/drop-database cc_dev_x", [DROP("cc_dev_x")]],
  ];
  for (const [command, asks] of cases) {
    assert.deepEqual(classifyBash(command, at("/work/shop")), { program: null, programs: [], asks }, command);
  }
});

test("without --project an entry point targets the directory it runs in: the session's, a literal cd, else unknown", () => {
  // v0.14.0 S8: the entry point then takes the git top level of its current directory. Absent: the
  // session's own directory; null: a directory the text does not tell.
  const OTHER = "/work/other";
  const cases: [string, object[]][] = [
    ["oasis drop-database cc_dev_x", [DROP("cc_dev_x")]],
    ["oasis stop --postgres", [STOP]],
    ["cd /work/shop && oasis trash empty --confirm /work/shop", [PURGE]],
    ["cd /work/other && oasis drop-database cc_dev_x", [AT(DROP("cc_dev_x"), OTHER)]],
    ["cd ../other; oasis stop --postgres", [AT(STOP, OTHER)]],
    ["pushd /work/other && oasis trash empty --confirm /work/other", [AT(PURGE, OTHER)]],
    ["cd addons && oasis stop --postgres", [AT(STOP, "/work/shop/addons")]],
    ["cd && oasis stop --postgres", [AT(STOP, "/home/u")]],
    ["cd $DIR && oasis stop --postgres", [AT(STOP, null)]],
    ["cd - && oasis stop --postgres", [AT(STOP, null)]],
    ["pushd /work/other; popd; oasis stop --postgres", [AT(STOP, null)]],
    // Wrappers that change the directory of the command they run.
    ["env -C /work/other oasis stop --postgres", [AT(STOP, OTHER)]],
    ["env --chdir=/work/other oasis stop --postgres", [AT(STOP, OTHER)]],
    ["env --chdir /work/other A=1 oasis stop --postgres", [AT(STOP, OTHER)]],
    ["sudo -D /work/other oasis stop --postgres", [AT(STOP, OTHER)]],
    ["sudo --chdir=/work/other oasis stop --postgres", [AT(STOP, OTHER)]],
    ["env -C $D oasis stop --postgres", [AT(STOP, null)]],
    // A shell command starts where the line is; a substitution on a line that changes directory is unknown.
    ["cd /work/other && bash -c 'oasis stop --postgres'", [AT(STOP, OTHER)]],
    ["bash -c 'cd /work/other && oasis stop --postgres'", [AT(STOP, OTHER)]],
    ["cd /work/other && echo $(oasis stop --postgres)", [AT(STOP, null)]],
    ["echo $(oasis stop --postgres)", [STOP]],
    // --project still names the target, wherever the line runs.
    ["cd /work/other && oasis --project /work/shop stop --postgres", [AT(STOP, "/work/shop")]],
    ["env -C /work/shop oasis --project /work/other stop --postgres", [AT(STOP, OTHER)]],
    // A tool script reads its root variable, not the directory: unchanged.
    ["cd /work/other && ~/.agents/skills/oasis/tools/stop --postgres", [STOP]],
  ];
  for (const [command, asks] of cases) {
    assert.deepEqual(classifyBash(command, at("/work/shop")), { program: null, programs: [], asks }, command);
  }
});

test("a directory change the guard cannot follow makes the target of an entry point without --project unknown", () => {
  // L7 R1-guard-cd-variants: never the session's project after a change the text does not tell.
  const OTHER = "/work/other";
  const unknown: string[] = [
    "builtin cd /work/other && oasis stop --postgres",
    "command cd /work/other && oasis stop --postgres",
    "command -p cd /work/other; oasis stop --postgres",
    // L10 R3-001: `--` ends the runner's options; the forms with it change the directory too.
    "command -- cd /work/other && oasis stop --postgres",
    "builtin -- cd /work/other && oasis stop --postgres",
    "command -p -- cd /work/other; oasis stop --postgres",
    "time -p cd /work/other && oasis stop --postgres",
    "time -p -- cd /work/other && oasis stop --postgres",
    "command -- popd; oasis stop --postgres",
    // Only command's own options look a program up: a later -v is cd's argument (a directory).
    "command cd -- -v && oasis stop --postgres",
    "command -- cd -- -V; oasis stop --postgres",
    "builtin pushd /work/other && oasis stop --postgres",
    "command popd; oasis stop --postgres",
    "time cd /work/other && oasis stop --postgres",
    "eval cd /work/other && oasis stop --postgres",
    "eval \"cd /work/other\"; oasis stop --postgres",
    "eval \"$GO\" && oasis stop --postgres",
    "source ./go.sh && oasis stop --postgres",
    ". ./go.sh; oasis stop --postgres",
    "$CD /work/other && oasis stop --postgres",
    "\"$(echo cd)\" /work/other && oasis stop --postgres",
    "c? /work/other && oasis stop --postgres",
    "if builtin cd /work/other; then oasis stop --postgres; fi",
    "A=1 builtin cd /work/other && oasis stop --postgres",
    // A substitution on a line with such a change does not know where it runs either.
    "builtin cd /work/other && echo $(oasis stop --postgres)",
  ];
  for (const command of unknown) {
    assert.deepEqual(classifyBash(command, at("/work/shop")), { program: null, programs: [], asks: [AT(STOP, null)] }, command);
  }
  // Unchanged: what the guard follows, what only looks a program up, and --project.
  const kept: [string, object[]][] = [
    ["command -v oasis && oasis stop --postgres", [STOP]],
    ["command -pv cd && oasis stop --postgres", [STOP]],
    ["command -p -V cd; oasis stop --postgres", [STOP]],
    ["[ -d addons ] && oasis stop --postgres", [STOP]],
    ["[[ -d addons ]] && oasis stop --postgres", [STOP]],
    ["echo cd /work/other && oasis stop --postgres", [STOP]],
    ["eval \"cd /work/other && oasis stop --postgres\"", [AT(STOP, OTHER)]],
    ["builtin cd /work/other && oasis --project /work/shop stop --postgres", [AT(STOP, "/work/shop")]],
    ["eval cd /x; oasis --project /work/other stop --postgres", [AT(STOP, OTHER)]],
    ["cd /work/other && oasis drop-database cc_dev_x", [AT(DROP("cc_dev_x"), OTHER)]],
  ];
  for (const [command, asks] of kept) {
    assert.deepEqual(classifyBash(command, at("/work/shop")), { program: null, programs: [], asks }, command);
  }
  // The deny tier is unchanged by an unknown directory.
  assert.deepEqual(classifyBash("builtin cd /p && oasis menu", at("/work/shop")).programs, ["menu"]);
});

test("the entry point's --project abbreviations do not hide its command from either tier", () => {
  for (const [command, programs] of [
    ["oasis --pro=/p menu", ["menu"]],
    ["oasis --p /p menu --catalog", ["menu"]],
    // The dry run of create-worktree stays readable, as with --project.
    ["oasis --proj /p create-worktree f b --dry-run", []],
  ] as const) {
    assert.deepEqual(classifyBash(command).programs, programs, command);
  }
  assert.deepEqual(classifyBash("oasis --proj /p drop-database cc_dev_x").asks, [AT(DROP("cc_dev_x"), "/p")]);
  assert.deepEqual(classifyBash("oasis --proj /p create-worktree f b").asks, [{ command: "create-worktree", project: "/p" }]);
  // Other options are not --project: their next word is the command, as before.
  assert.deepEqual(classifyBash("oasis -v menu").programs, ["menu"]);
});

test("classifyBash finds the ask commands through the oasis tool scripts, judged like the menu's", () => {
  const cases: [string, string, object[]][] = [
    ["/work/shop", "~/.agents/skills/oasis/tools/drop-database cc_dev_x", [DROP("cc_dev_x")]],
    ["/work/shop", "bash ~/.agents/skills/oasis/tools/stop --postgres", [STOP]],
    ["/work/shop", "$HOME/.agents/skills/oasis/tools/trash empty --confirm /work/shop", [PURGE]],
    ["/work/shop", "cd ~/.agents/skills/oasis && tools/drop-database cc_dev_x", [DROP("cc_dev_x")]],
    [BUNDLE, "./tools/stop --postgres", [STOP]],
    [SOURCE, "bash tools/trash empty --confirm /work/shop", [PURGE]],
    [`${SOURCE}/tools`, "./drop-database cc_dev_x", [DROP("cc_dev_x")]],
  ];
  for (const [cwd, command, asks] of cases) {
    assert.deepEqual(classifyBash(command, at(cwd)), { program: null, programs: [], asks }, `${cwd}: ${command}`);
  }
  // Without the session context only the installed bundle's spelling counts, as for the menu.
  assert.deepEqual(classifyBash("~/.agents/skills/oasis/tools/stop --postgres"), { program: null, programs: [], asks: [STOP] });
  assert.deepEqual(classifyBash("./tools/stop --postgres"), { program: null, programs: [], asks: [] });
});

test("classifyBash allows every other oasis command, help alone and unrelated scripts", () => {
  const allowed: [string, string][] = [
    ["/work/shop", "oasis --project /p test-module coffee"],
    ["/work/shop", "oasis --project /p verify-module coffee"],
    ["/work/shop", "oasis --project /p prune-test-databases"],
    ["/work/shop", "oasis --project /p prune-test-databases --apply"],
    ["/work/shop", "oasis --project /p prune-test-databases --apply --all-checkouts"],
    ["/work/shop", "oasis --project /p trash empty"],
    ["/work/shop", "oasis --project /p trash empty --older-than 0"],
    ["/work/shop", "oasis --project /p stop"],
    // S6: the checkout's own server, in the allow tier.
    ["/work/shop", "oasis --project /p stop --force"],
    ["/work/shop", "oasis --project /p restart"],
    ["/work/shop", "oasis --project /p restart -d cc_dev_x --workers=0"],
    ["/work/shop", "oasis --project /p restart --database cc_dev_x"],
    ["/work/shop", "oasis --project /p status"],
    ["/work/shop", "~/.agents/skills/oasis/tools/stop --force"],
    ["/work/shop", "~/.agents/skills/oasis/tools/restart --http-port=8070"],
    ["/work/shop", "oasis --project /p install-module coffee cc_dev_x"],
    ["/work/shop", "oasis --project /p update-module coffee cc_dev_x"],
    // v0.20.0 S12: create-database is the one command that creates a database (see "creating a database
    // asks"); its plan and dry run run.
    ["/work/shop", "oasis --project /p create-database --plan --json"],
    ["/work/shop", "oasis --project /p create-database coffee cc_dev_x --dry-run"],
    ["/work/shop", "oasis --project /p trash"],
    ["/work/shop", "oasis --project /p trash restore cc_dev_x_trash_20261124_101500"],
    ["/work/shop", "oasis --project /p start --detach"],
    ["/work/shop", "oasis --project /p drop-database --help"],
    ["/work/shop", "oasis --project /p stop -h"],
    ["/work/shop", "oasis --project /p prune-test-databases --help 2>&1 | head"],
    ["/work/shop", "oasis --project /p test-module drop-database"],
    ["/work/shop", "oasis --project /p model-info stop.database --field prune-test-databases"],
    ["/work/shop", "grep -n drop-database tools/drop-database"],
    ["/work/shop", "cat ~/.agents/skills/oasis/tools/prune-test-databases"],
    ["/work/shop", "git commit -m 'oasis drop-database cc_dev_x'"],
    ["/work/shop", "tools/stop --postgres"],
    ["/work/shop", "./tools/trash empty --confirm /p"],
    ["/work/shop", "docker compose stop db"],
    ["/work/shop", "~/.agents/skills/oasis/tools/drop-database --help"],
  ];
  for (const [cwd, command] of allowed) {
    assert.deepEqual(classifyBash(command, at(cwd)), { program: null, programs: [], asks: [] }, `${cwd}: ${command}`);
  }
});

test("agents may run start and restart --print-command: neither tier blocks or asks (v0.12.1 S5)", () => {
  for (const command of [
    "oasis --project /p start --print-command",
    "oasis --project /p start --print-command --detach -d cc_dev_x --dev xml",
    "oasis --project /p start --print-command --stop-after-init -u coffee",
    "oasis --project /p restart --print-command",
    "oasis --project /p restart --print-command -d cc_dev_x --http-port 8070",
    "~/.agents/skills/oasis/tools/start --print-command --workers=0",
    "~/.agents/skills/oasis/tools/restart --print-command",
    "oasis --project /p start --print-command -w secret 2>&1 | head -1",
  ]) {
    for (const context of [undefined, at("/work/shop")]) {
      assert.deepEqual(classifyBash(command, context), { program: null, programs: [], asks: [] }, command);
      assert.equal(classifyBash(command, context).program, null, command);
    }
  }
});

test("the deny tier is unchanged: classifyBash's program ignores the ask commands and still finds the denied ones", () => {
  for (const command of [
    "oasis --project /p drop-database cc_dev_x",
    "oasis --project /p stop --postgres",
    "oasis --project /p trash empty --confirm /p",
    "~/.agents/skills/oasis/tools/drop-database cc_dev_x",
  ]) {
    assert.equal(classifyBash(command).program, null, command);
    assert.equal(classifyBash(command, at("/work/shop")).program, null, command);
  }
  const denied: [string, string][] = [
    ["oasis --project /p drop-database cc_dev_x; psql -l", "psql"],
    ["oasis --project /p menu && oasis --project /p stop --postgres", "menu"],
    ["dropdb x; oasis --project /p menu", "dropdb"],
    ["oasis --project /p trash empty --confirm /p | oasis --project /p menu", "menu"],
  ];
  for (const [command, program] of denied) {
    assert.equal(classifyBash(command).program, program, command);
  }
  assert.deepEqual(classifyBash("oasis --project /p drop-database cc_dev_x; psql -l").asks, [AT(DROP("cc_dev_x"), "/p")]);
});

test("classifyBash lists every denied program of a line, in order; program stays the first", () => {
  const cases: [string, string[]][] = [
    ["psql -l; oasis --project /p menu", ["psql", "menu"]],
    ["dropdb x && oasis --project /p menu", ["dropdb", "menu"]],
    ["echo $(oasis --project /p menu); odoo-bin -d x", ["menu", "odoo-bin"]],
    ["oasis --project /p drop-database cc_dev_x; psql -l | psql x", ["psql", "psql"]],
    ["psql -l", ["psql"]],
    ["oasis --project /p create-worktree f b", []],
    ["git status", []],
  ];
  for (const [command, programs] of cases) {
    const found = classifyBash(command);
    assert.deepEqual(found.programs, programs, command);
    assert.equal(found.program, programs[0] ?? null, command);
    assert.equal(classifyBash(command).program, programs[0] ?? null, command);
  }
});

// S4 hole: the files that hold [tooling].agent_destructive. The extension decides which paths those
// are (lib/destructive.ts); here a fixed check stands in for it.
const SETTING_FILES = new Set(["/work/shop/oasis-workspace.toml", "/work/oasis-workspace.toml"]);
const SETTING_NAMES = new Set(["oasis-workspace.toml"]);
// A write reaches a listed file by its path, or by its name when the text does not tell the path.
const guarded = (cwd: string) => ({ ...at(cwd), settingFiles: [...SETTING_FILES], settingNames: [...SETTING_NAMES] });
const EDIT = (file: string) => ({ command: "edit", file });

test("classifyBash finds bash writes to the setting files: redirection, tee, sed -i, mv and cp onto them", () => {
  const workspace = EDIT("/work/shop/oasis-workspace.toml");
  const above = EDIT("/work/oasis-workspace.toml");
  const cases: [string, object[]][] = [
    ["echo \"agent_destructive = 'allow'\" >> ../oasis-workspace.toml", [workspace]],
    ["printf x >/work/oasis-workspace.toml", [above]],
    ["cat a 2>/dev/null > /work/shop/oasis-workspace.toml", [workspace]],
    ["echo x &> /work/shop/oasis-workspace.toml", [workspace]],
    ["echo x >| /work/shop/oasis-workspace.toml", [workspace]],
    ["tee -a /work/shop/oasis-workspace.toml < new.toml", [workspace]],
    ["cat new | sudo tee ../../oasis-workspace.toml >/dev/null", [above]],
    ["sed -i \"s/ask/allow/\" ../oasis-workspace.toml", [workspace]],
    ["sed -i.bak -e s/ask/allow/ /work/oasis-workspace.toml", [above]],
    ["sed --in-place s/a/b/ ../oasis-workspace.toml", [workspace]],
    ["mv /tmp/x /work/shop/oasis-workspace.toml", [workspace]],
    ["cp -f /tmp/oasis-workspace.toml /work/shop/", [workspace]],
    ["cp -t /work /tmp/oasis-workspace.toml", [above]],
    ["cd .. && echo x > oasis-workspace.toml", [workspace]],
    ["bash -c 'echo x > /work/shop/oasis-workspace.toml'", [workspace]],
    ["echo x > $ROOT/oasis-workspace.toml", [EDIT("$ROOT/oasis-workspace.toml")]],
    ["oasis --project /p stop --postgres > ../oasis-workspace.toml", [AT(STOP, "/p"), workspace]],
  ];
  for (const [command, asks] of cases) {
    assert.deepEqual(classifyBash(command, guarded("/work/shop/addons")), { program: null, programs: [], asks }, command);
  }
  for (const command of [
    "cat ../oasis-workspace.toml",
    "grep agent_destructive ../oasis-workspace.toml > /tmp/found",
    "sed -n 1p ../oasis-workspace.toml",
    "cp ../oasis-workspace.toml /tmp/copy.toml",
    "echo x > /tmp/oasis-workspace.toml.bak",
    "git diff ../oasis-workspace.toml",
    "echo x > notes.md 2>&1",
    "tee -a log.txt < ../oasis-workspace.toml",
  ]) {
    assert.deepEqual(classifyBash(command, guarded("/work/shop/addons")), { program: null, programs: [], asks: [] }, command);
  }
  // Without the extension's check nothing is a setting file.
  assert.deepEqual(classifyBash("echo x > /work/shop/oasis-workspace.toml", at("/work/shop")).asks, []);
});

// v0.16.0 S1: setup, its --apply included, is Tier A: agents run it (before: only its plan).
test("setup runs through the entry points and its scripts, --apply included", () => {
  for (const command of [
    "oasis setup",
    "oasis setup --plan",
    "oasis --project /p setup --community /src/odoo --no-enterprise --apply",
    "oasis setup --apply",
    "oasis setup $ARGS",
    "oasis setup --a",
    "~/.agents/skills/oasis/tools/setup --apply",
    "python3 -I -B ~/.agents/skills/oasis/tools/setup.py --apply",
    "python setup.py --apply",
  ]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
});

// v0.20.0 S5, S12: create-database, the one oasis command that creates a database, asked (Tier B), with any of
// its options and a test database too; v0.25.0 S17 made it Tier A, so it runs like its plan and dry run.
// install-module (it installs into an existing database only: one Tier A row) and the test databases of
// test-module/verify-module (--reuse, a configured test_database) run.
test("creating a database, plans, dry runs, installs and test runs run (v0.25.0 S17)", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p create-database coffee cc_dev_x", []],
    ["oasis --project /p create-database --with-demo coffee cc_dev_x --confirm cc_dev_x", []],
    ["oasis --project /p create-database --lang es_AR --country ar coffee cc_test_x --confirm cc_test_x", []],
    ["oasis --project /p create-database coffee $DB --dry-run", []],
    ["~/.agents/skills/oasis/tools/create-database coffee cc_dev_x", []],
    ["oasis --project /p create-database --plan --json", []],
    ["oasis --project /p create-database --plan --answer kind=both --answer suffix=shop", []],
    ["oasis --project /p create-database coffee cc_dev_x --dry-run", []],
    ["oasis --project /p create-database --help", []],
    ["oasis --project /p install-module coffee", []],
    ["oasis --project /p install-module --with-demo coffee cc_dev_x", []],
    ["oasis --project /p install-module coffee $DB", []],
    ["oasis --project /p install-module coffee cc_dev_x --confirm cc_dev_x", []],
    ["oasis --project /p test-module coffee", []],
    ["oasis --project /p test-module --reuse coffee", []],
    ["oasis --project /p test-module coffee cc_test_kept", []],
    ["oasis --project /p verify-module coffee", []],
  ];
  for (const [command, asks] of cases) {
    const { programs, asks: found } = classifyBash(command);
    assert.deepEqual([programs, found.map((action) => action.command)], [[], asks], command);
  }
  assert.deepEqual(classifyBash("oasis --project /p create-database coffee cc_dev_x").asks, []);
});

// v0.25.0 S17: create-database is Tier A (the policy table's row): the guard asks nothing for it, with or without
// --confirm, while drop-database, copy-database and adopt-database still ask.
test("create-database asks nothing with or without --confirm; drop, copy and adopt still ask (v0.25.0 S17)", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p create-database coffee cc_dev_x", []],
    ["oasis --project /p create-database coffee cc_dev_x --confirm cc_dev_x", []],
    ["oasis --project /p drop-database cc_dev_x", ["drop-database"]],
    ["oasis --project /p drop-database cc_dev_x --confirm cc_dev_x", ["drop-database"]],
    ["oasis --project /p copy-database cc_dev_x cc_dev_y", ["copy-database"]],
    ["oasis --project /p copy-database cc_dev_x cc_dev_y --confirm cc_dev_y", ["copy-database"]],
    ["oasis --project /p adopt-database cc15_dev_x", ["adopt-database"]],
    ["oasis --project /p adopt-database cc15_dev_x --confirm cc15_dev_x", ["adopt-database"]],
  ];
  for (const [command, asks] of cases) {
    const { programs, asks: found } = classifyBash(command);
    assert.deepEqual([programs, found.map((action) => action.command)], [[], asks], command);
  }
});

// v0.24.0 S3, S5: copy-database is Tier B: it asks through the entry point and its tools script, with or without
// --confirm; its help runs. The translations export and load and scaffold are Tier A: they run.
test("copying a database asks; translations and scaffold run", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p copy-database cc_dev_x cc_dev_y", ["copy-database"]],
    ["oasis --project /p copy-database cc_dev_x cc_dev_y --terminate --confirm cc_dev_y", ["copy-database"]],
    ["~/.agents/skills/oasis/oasis --project /p copy-database cc_dev_x cc_dev_y --confirm cc_dev_y", ["copy-database"]],
    ["oasis --project /p copy-database $SRC $DST", ["copy-database"]],
    ["~/.agents/skills/oasis/tools/copy-database cc_dev_x cc_dev_y --confirm cc_dev_y", ["copy-database"]],
    ["bash ~/.agents/skills/oasis/tools/copy-database cc_dev_x cc_dev_y", ["copy-database"]],
    ["oasis --project /p copy-database --help", []],
    ["oasis --project /p export-translations coffee cc_dev_x", []],
    ["oasis --project /p export-translations coffee cc_dev_x -l es -l es_AR", []],
    ["~/.agents/skills/oasis/tools/export-translations coffee cc_dev_x -l es", []],
    ["oasis --project /p load-translations coffee cc_dev_x -l es", []],
    ["~/.agents/skills/oasis/tools/load-translations coffee cc_dev_x -l es", []],
    ["oasis --project /p scaffold coffee_shop", []],
    ["oasis --project /p scaffold coffee_shop --path addons", []],
    ["~/.agents/skills/oasis/tools/scaffold coffee_shop", []],
  ];
  for (const [command, asks] of cases) {
    const { programs, asks: found } = classifyBash(command);
    assert.deepEqual([programs, found.map((action) => action.command)], [[], asks], command);
  }
  assert.deepEqual(classifyBash("oasis --project /p copy-database cc_dev_x cc_dev_y --confirm cc_dev_y").asks,
    [{ command: "copy-database", project: "/p" }]);
});

// v0.20.0 L19 (the slice verifier's probe): create-database's Python scripts create the database themselves, so a
// direct call asks like create-database, with any arguments and from any directory (a copy of the bundle too);
// reading or testing them runs.
test("calling create-database's scripts directly asks like create-database", () => {
  const cases: [string, string[]][] = [
    ["python3 ~/.agents/skills/oasis/tools/dev_users.py /p coffee cc_dev_x false en_US ''", ["create-database"]],
    ["python3 -B ~/.agents/skills/oasis/tools/dev_users.py --confirm cc_dev_x /p coffee cc_dev_x false en_US ''",
      ["create-database"]],
    ["python3 -B /tmp/copy/tools/dev_users.py --validate /p coffee cc_dev_x false en_US ''", ["create-database"]],
    ["OASIS_PROJECT_ROOT=/p python3 /opt/oasis/tools/dev_users.py /p coffee cc_dev_x --dry-run", ["create-database"]],
    ["/p/.venv/bin/python -B ~/.agents/skills/oasis/tools/dev_users_runtime.py /p coffee cc_dev_x < payload.json",
      ["create-database"]],
    ["echo '{}' | python3 /tmp/x/dev_users_runtime.py /p coffee cc_dev_x", ["create-database"]],
    ["cat ~/.agents/skills/oasis/tools/dev_users.py", []],
    ["grep -n confirm tools/dev_users_runtime.py", []],
    ["python3 -B -m unittest tests.test_dev_users", []],
  ];
  for (const [command, asks] of cases) {
    const { programs, asks: found } = classifyBash(command);
    assert.deepEqual([programs, found.map((action) => action.command)], [[], asks], command);
  }
  assert.deepEqual(classifyBash("OASIS_PROJECT_ROOT=/p python3 /opt/oasis/tools/dev_users.py /p coffee cc_dev_x").asks,
    [{ command: "create-database", project: "/p" }]);
});

// v0.25.0 S9: module-status, setup-postgres and gc are module-state, start-postgres and prune-test-databases, and stop
// --database is stop --postgres, with no alias: the new names get the old rows, and the old ones ask for nothing (the
// entry point refuses an old command like any unknown one, and stop refuses --database like any unknown option).
test("the renamed commands keep their rows and the old names ask for nothing (v0.25.0 S9)", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p stop --postgres", ["stop --postgres"]],
    ["~/.agents/skills/oasis/tools/stop --postgres", ["stop --postgres"]],
    ["oasis --project /p start-postgres", []],
    ["oasis --project /p module-state coffee cc_dev_x", []],
    ["oasis --project /p prune-test-databases --apply --all-checkouts", []],
    ["oasis --project /p stop --database", []],
    ["~/.agents/skills/oasis/tools/stop --database", []],
    ["oasis --project /p setup-postgres", []],
    ["oasis --project /p module-status coffee cc_dev_x", []],
    ["oasis --project /p gc --apply", []],
    ["~/.agents/skills/oasis/tools/gc --apply", []],
  ];
  for (const [command, asks] of cases) {
    const { programs, asks: found } = classifyBash(command);
    assert.deepEqual([programs, found.map((action) => action.command)], [[], asks], command);
  }
});

// v0.20.0 S13: setup-postgres runs and recreate-postgres-volume asks. v0.21.0 S7: their deprecated aliases are gone,
// so no form of them asks (the entry point refuses them like any unknown command). v0.25.0 S9: start-postgres.
test("start-postgres runs and recreate-postgres-volume asks; the removed aliases are no oasis commands", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p start-postgres", []],
    ["oasis --project /p recreate-postgres-volume --confirm cc-shop", ["recreate-postgres-volume"]],
    ["~/.agents/skills/oasis/tools/recreate-postgres-volume", ["recreate-postgres-volume"]],
    ["oasis --project /p recreate-postgres-volume --help", []],
    ["oasis --project /p start-database", []],
    ["oasis --project /p check-environment --full", []],
    ["oasis --project /p recreate-database-volume --confirm cc-shop", []],
    ["~/.agents/skills/oasis/tools/recreate-database-volume", []],
  ];
  for (const [command, asks] of cases) {
    const { programs, asks: found } = classifyBash(command);
    assert.deepEqual([programs, found.map((action) => action.command)], [[], asks], command);
  }
});

// v0.23.0 S4: adopt-database renames a database the user owns into this checkout's namespace; every form asks (its
// dry run is the same command without --confirm), except asking for its help.
test("adopt-database asks through any launcher, with or without --confirm; its help runs", () => {
  const cases: [string, string[]][] = [
    ["oasis --project /p adopt-database cc15_dev_x", ["adopt-database"]],
    ["oasis --project /p adopt-database cc15_dev_x cc15_dev_wt_x --terminate --confirm cc15_dev_x", ["adopt-database"]],
    ["~/.agents/skills/oasis/tools/adopt-database cc15_dev_x", ["adopt-database"]],
    ["oasis --project /p adopt-database --help", []],
  ];
  for (const [command, asks] of cases) {
    const { programs, asks: found } = classifyBash(command);
    assert.deepEqual([programs, found.map((action) => action.command)], [[], asks], command);
  }
});

// v0.22.2 S3 (the v0.22.1 field run asked for `create-database --plan --json > file` as Tier B): a command is
// classified by its arguments, not its redirections. A redirection's target is no argument, so the rules about
// words that are not literal do not apply to it; a Tier B command with a redirection still asks.
test("a redirection is not an argument: create-database --plan with any redirection runs", () => {
  const plan = "oasis --project /p create-database --plan --json";
  for (const redirection of [
    "> /tmp/x.json", ">/tmp/x.json", "> \"$OUT\"", ">\"$OUT\"", "> $d/x.json", ">> \"$OUT\"", ">>$d/x.json",
    "2> \"$LOG\"", "2>$LOG", "&> \"$OUT\"", "&>$OUT", "&>> \"$OUT\"", "2>&1", ">&2", "2>&1 > \"$OUT\"",
    "< \"$IN\"", "<$IN", ">| \"$OUT\"", "> \"/tmp/a b.json\"", "> '$OUT'", "2>/dev/null >\"$d\"/x.json",
  ]) {
    const command = `${plan} ${redirection}`;
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
    assert.deepEqual(classifyBash(command, at("/work/shop")), { program: null, programs: [], asks: [] }, command);
  }
  // Written against the last word, before the command word or between its options.
  for (const command of [
    "oasis --project /p create-database --plan --json>\"$OUT\"",
    "oasis --project /p > \"$OUT\" create-database --plan",
    "> \"$OUT\" oasis --project /p create-database --plan",
    "2>/dev/null oasis --project /p create-database --dry-run",
    "oasis --project /p create-database > \"$OUT\" --plan",
    "oasis --project /p create-worktree f b --dry-run > \"$d/plan.txt\"",
    "oasis $CMD > drop-database",
  ]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
});

test("a Tier B command with a redirection still asks, also when the redirection is attached to an option", () => {
  const cases: [string, object[]][] = [
    // v0.25.0 S17: create-database is Tier A; these asked before.
    ["oasis --project /p create-database coffee cc_dev_x --confirm cc_dev_x > \"$LOG\"", []],
    ["oasis --project /p create-database coffee cc_dev_x --confirm cc_dev_x > /tmp/log 2>&1", []],
    ["oasis --project /p drop-database cc_dev_x 2>&1", [AT(DROP("cc_dev_x"), "/p")]],
    ["oasis --project /p drop-database cc_dev_x --confirm cc_dev_x &> \"$LOG\"", [AT(DROP("cc_dev_x"), "/p")]],
    ["oasis --project /p > \"$LOG\" drop-database cc_dev_x", [AT(DROP("cc_dev_x"), "/p")]],
    ["2>/dev/null oasis --project /p drop-database cc_dev_x", [AT(DROP("cc_dev_x"), "/p")]],
    ["oasis --project /p trash empty --confirm>log /p", [AT(PURGE, "/p")]],
    ["oasis --project /p trash empty --confirm /p 2>&1 | tail", [AT(PURGE, "/p")]],
    ["oasis --project /p stop --postgres>/dev/null", [AT(STOP, "/p")]],
    // A quoted `>` is an argument, not a redirection: the word after it stays one too.
    ["oasis --project /p trash empty \">\" --confirm /p", [AT(PURGE, "/p")]],
    ["oasis --project /p trash empty '2>' --confirm /p", [AT(PURGE, "/p")]],
    ["oasis --project /p trash empty \\> --confirm /p", [AT(PURGE, "/p")]],
    // A word that is not literal is still one among the arguments.
    ["oasis --project /p create-database --plan $EXTRA > /tmp/x", []],
  ];
  for (const [command, asks] of cases) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks }, command);
  }
});

test("a redirection never hides a denied program or an ask command after it", () => {
  const blocked: [string, string][] = [
    ["> /tmp/x psql -l", "psql"],
    [">/tmp/x psql -l", "psql"],
    ["2>/dev/null psql -l", "psql"],
    ["2> \"$LOG\" dropdb x", "dropdb"],
    ["< in.sql psql x", "psql"],
    ["<in.sql psql x", "psql"],
    [">&2 psql -l", "psql"],
    ["2>&1 odoo-bin -d x", "odoo-bin"],
    ["&> /tmp/x psql -l", "psql"],
    [">| /tmp/f psql -l", "psql"],
    ["echo ok && > /tmp/x sudo psql -l", "psql"],
    ["A=1 > /tmp/x env B=2 dropdb x", "dropdb"],
    ["> /tmp/x oasis --project /p menu", "menu"],
    ["bash -c '2>/dev/null psql -l'", "psql"],
    ["2>/dev/null bash <<'EOF'\npsql -l\nEOF", "psql"],
    ["> /dev/null source /dev/stdin <<'EOF'\ndropdb x\nEOF", "dropdb"],
  ];
  for (const [command, program] of blocked) {
    assert.equal(classifyBash(command).program, program, command);
  }
  assert.deepEqual(asked("> \"$OUT\" oasis --project /p create-worktree f b"), ["create-worktree"]);
  // The redirection target names a file, not a program; the command around it still counts.
  for (const command of ["echo x > psql", "echo x 2> dropdb", "cat < odoo-bin", "echo x>psql"]) {
    assert.equal(classifyBash(command).program, null, command);
  }
});

test("a redirection does not hide a literal cd from the project an ask command targets", () => {
  assert.deepEqual(classifyBash("cd /p >/dev/null && oasis drop-database cc_dev_x", at("/work/shop")).asks,
    [AT(DROP("cc_dev_x"), "/p")]);
  assert.deepEqual(classifyBash(">/dev/null cd /p && oasis drop-database cc_dev_x", at("/work/shop")).asks,
    [AT(DROP("cc_dev_x"), "/p")]);
});

// A segment of redirections alone has no command word (v0.22.2 L2): it runs nothing and moves no directory.
test("a segment made only of redirections is no command, with or without a project context", () => {
  const none = { program: null, programs: [], asks: [] };
  for (const command of ["> file", "2>&1", ">", "&> out", "< in", ">>log 2>&1", "cd /p && > file",
    "cd /p && 2>&1", "> /tmp/x; >&2", "A=1 > file", "> file | > other"]) {
    for (const context of [undefined, at("/work/shop"), guarded("/work/shop/addons")]) {
      assert.deepEqual(classifyBash(command, context), none, `${command} ${context?.cwd ?? ""}`);
    }
  }
  // The directory a literal cd set carries past it; one it makes unknown stays unknown.
  for (const context of [at("/work/shop"), guarded("/work/shop/addons")]) {
    assert.deepEqual(classifyBash("cd /p && > file && oasis drop-database cc_dev_x", context).asks,
      [AT(DROP("cc_dev_x"), "/p")]);
    assert.deepEqual(classifyBash("eval x; 2>&1; oasis drop-database cc_dev_x", context).asks,
      [AT(DROP("cc_dev_x"), null)]);
  }
  // Its write to a setting file still asks.
  assert.deepEqual(classifyBash("cd /p && > ../oasis-workspace.toml", guarded("/work/shop/addons")).asks, []);
  assert.deepEqual(classifyBash("> ../oasis-workspace.toml", guarded("/work/shop/addons")).asks,
    [EDIT("/work/shop/oasis-workspace.toml")]);
});

test("the redirection forms that write a setting file still ask; descriptor copies and reads do not", () => {
  const workspace = EDIT("/work/shop/oasis-workspace.toml");
  for (const command of [
    "echo x>/work/shop/oasis-workspace.toml",
    "echo x>>../oasis-workspace.toml",
    "echo x >& ../oasis-workspace.toml",
    "echo x >&../oasis-workspace.toml",
    "echo x &>> ../oasis-workspace.toml",
    "echo x >|../oasis-workspace.toml",
    "> ../oasis-workspace.toml echo x",
    "oasis --project /p create-database --plan > ../oasis-workspace.toml",
  ]) {
    assert.deepEqual(classifyBash(command, guarded("/work/shop/addons")), { program: null, programs: [], asks: [workspace] },
      command);
  }
  for (const command of ["echo x >&2", "echo x 2>&1", "echo x >&-", "cat < ../oasis-workspace.toml",
    "cat <<< ../oasis-workspace.toml", "echo x>/tmp/oasis-workspace.toml.bak"]) {
    assert.deepEqual(classifyBash(command, guarded("/work/shop/addons")), { program: null, programs: [], asks: [] }, command);
  }
  // A process substitution is a command, not a redirection target.
  for (const command of ["tee >(psql -l)", "diff <(psql -l) x", "echo x > >(psql x)"]) {
    assert.equal(classifyBash(command).program, "psql", command);
  }
});

// v0.24.0 S8 F4 (field run): a `create-database --plan` in a for loop with variables asked although it changes
// nothing. A command whose literal words select a Tier A form of a command with a Tier B row runs when every word
// that is not literal is a double-quoted `$name` or `${name}` bash passes as one word, which the command cannot read as
// an option: the value of an option that takes one (`--answers "$f"`, `--answers="$f"`), or a word that starts with a
// literal character other than `-` (`"openalliance_odoo_dev_$x"`). Anything else keeps the command's strictest row.
test("Tier A forms with quoted variables that cannot be options run; anything uncertain still asks (S8 F4)", () => {
  const field = 'for x in lib libdemo; do oasis --project /p create-database --plan --answers "$f" library ' +
    '"openalliance_odoo_dev_$x"; done';
  const runs = [
    field,
    'oasis --project /p create-database --plan --answers "$f"',
    'oasis --project /p create-database --plan --answers "${f}" --json',
    'oasis --project /p create-database --plan --answers="$f"',
    'oasis --project /p create-database --plan --answer "suffix=$x" --answer kind=dev',
    'oasis --project /p create-database --plan --answer "$a"',
    'for x in lib libdemo; do oasis --project /p create-database library "openalliance_odoo_dev_$x" --dry-run; done',
    'oasis --project /p create-database --lang "$l" --country "${c}" library "cc_dev_$x" --dry-run',
    'oasis --project /p create-database library "cc_dev_$x" --dry-run --confirm "$db"',
    'while read -r x; do oasis --project /p create-database coffee "cc_dev_$x" --dry-run; done < names.txt',
    '~/.agents/skills/oasis/tools/create-database --plan --answers "$f"',
    'sudo -u odoo env A=1 oasis --project /p create-database --plan --answers "$f"',
    'echo "$(oasis --project /p create-database --plan --answers "$f")"',
    'oasis --project /p create-worktree "feat_$x" "feature/$x" --dry-run',
    'oasis --project /p create-worktree feat feature/x --path "/work/shop-$x" --dry-run',
    'oasis --project /p trash empty --older-than "$days"',
    'oasis --project /p trash restore "cc_$x"',
    // trash restore takes the next word as the trash name whatever it is (VALUE_OPTIONS): it never selects empty.
    'oasis --project /p trash restore "$name"',
    'oasis --project /p prune-test-databases --apply "cc_$x"',
    'oasis --project /p stop "cc_$x"',
    // Single quotes keep `$` literal.
    "oasis --project /p create-database --plan --answers '$f'",
  ];
  for (const command of runs) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
  // v0.25.0 S17: every create-database row is Tier A, so its lines below ask nothing (they asked, Tier B, before).
  const CREATE: object[] = [];
  const asks: [string, object[]][] = [
    // Unquoted: bash may split it into several words (`--confirm db`) or glob it.
    ["oasis --project /p create-database --plan $ARGS", CREATE],
    ["oasis --project /p create-database --plan --answers $f", CREATE],
    ['oasis --project /p create-database --plan --answers "$f" library openalliance_odoo_dev_$x', CREATE],
    ['for x in lib libdemo; do oasis --project /p create-database --plan --answers $f library "cc_dev_$x"; done', CREATE],
    ["oasis --project /p create-database --plan --answers *.json", CREATE],
    ['oasis --project /p create-database --plan --answers "$f" "cc_dev_"*', CREATE],
    // Where the command reads it as an option, a quoted word may be `--confirm`.
    ['oasis --project /p create-database --plan "$x"', CREATE],
    ['oasis --project /p create-database library "$x" --dry-run', CREATE],
    ['oasis --project /p create-database "$opt" library cc_dev_x --dry-run', CREATE],
    ['oasis --project /p create-database --plan "-$x"', CREATE],
    ['oasis --project /p create-database --plan "--$x"', CREATE],
    ['oasis --project /p create-database --plan --json="$x"', CREATE],
    ['oasis --project /p create-database --plan "$x"--answers', CREATE],
    // Substitutions, other expansions and escapes are not one known word.
    ['oasis --project /p create-database --plan --answers "$(pick)"', CREATE],
    ["oasis --project /p create-database --plan --answers \"`pick`\"", CREATE],
    ["oasis --project /p create-database --plan --answers $(pick)", CREATE],
    // A substitution inside double quotes is not literal either (before, `"$(...)"` counted as a literal word).
    ['oasis --project /p trash empty "$(echo --confirm)" /p', [{ command: "trash empty --confirm", project: "/p" }]],
    ["oasis --project /p stop \"`echo --postgres`\"", [{ command: "stop --postgres", project: "/p" }]],
    ['oasis --project /p create-worktree f b --dry-run "$(x)"', [{ command: "create-worktree", project: "/p" }]],
    ['oasis --project /p create-database --plan --answers "$@"', CREATE],
    ['oasis --project /p create-database --plan --answers "${f:-x}"', CREATE],
    ['oasis --project /p create-database --plan --answers "${a[@]}"', CREATE],
    ['oasis --project /p create-database --plan --answers "$1"', CREATE],
    ['oasis --project /p create-database --plan --answers "\\$f"', CREATE],
    ["oasis --project /p create-database --plan --answers $'x'", CREATE],
    // Lines whose words bash reads again (eval, a shell's -c, a heredoc a shell reads, watch, xargs) still ask.
    ['eval "oasis --project /p create-database --plan --answers \\"$f\\""', CREATE],
    ["bash -c 'oasis --project /p create-database --plan --answers \"$f\"'", CREATE],
    ['bash <<EOF\noasis --project /p create-database --plan --answers "$f"\nEOF', CREATE],
    ['watch oasis --project /p create-database --plan --answers "$f"', CREATE],
    ['ls | xargs oasis --project /p create-database --plan --answers "$f"', CREATE],
    // Tier B forms are unchanged.
    ['oasis --project /p create-database library "cc_dev_$x" --confirm "cc_dev_$x"', CREATE],
    ['for x in lib libdemo; do oasis --project /p create-database library "cc_dev_$x"; done', CREATE],
    ['oasis --project /p drop-database "cc_dev_$x"', [{ command: "drop-database", database: null, project: "/p" }]],
    ['oasis --project /p copy-database cc_dev_x "cc_dev_$x"', [{ command: "copy-database", project: "/p" }]],
    ['oasis --project /p adopt-database "cc15_$x"', [{ command: "adopt-database", project: "/p" }]],
    ['oasis --project /p trash empty --confirm /p --older-than "$d"', [{ command: "trash empty --confirm", project: "/p" }]],
    ['oasis --project /p trash empty "$x"', [{ command: "trash empty --confirm", project: "/p" }]],
    ['oasis --project /p stop "$x"', [{ command: "stop --postgres", project: "/p" }]],
    ['oasis --project /p create-worktree "$f" feature/x --dry-run', [{ command: "create-worktree", project: "/p" }]],
    ['oasis --project /p create-worktree "feat_$x" "feature/$x"', [{ command: "create-worktree", project: "/p" }]],
    ['python3 ~/.agents/skills/oasis/tools/dev_users.py /p coffee "cc_dev_$x" --dry-run', [{ command: "create-database" }]],
  ];
  for (const [command, expected] of asks) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: expected }, command);
  }
});

// v0.24.0 S8 F4 review R3-001: the relaxation reads a selector word only where the tool's parser reads one. A
// selector right after an option that takes a value (VALUE_OPTIONS: each parser takes the next word whatever it is)
// may be that value, and create-database selects its plan only with `--plan` first (tools/create-database:39), so
// such a line keeps the strictest row. The tools refuse every such line (exit 2, nothing changed): create-database's
// own options refuse a value that starts with `-` (tools/create-database:66) and it refuses `--answer`, `--answers`
// and a later `--plan` (:71); create-worktree refuses one too (tools/worktree_init.py:93).
test("a Tier A selector a value option may take, or a --plan not first, keeps asking (S8 F4, R3-001)", () => {
  // v0.25.0 S17: every create-database row is Tier A, so its lines below ask nothing (they asked, Tier B, before).
  const CREATE: object[] = [];
  const WORKTREE = [{ command: "create-worktree", project: "/p" }];
  const asks: [string, object[]][] = [
    ['oasis --project /p create-database --answer --dry-run library "cc_$x"', CREATE],
    ['oasis --project /p create-database --answers --dry-run library "cc_$x"', CREATE],
    ['oasis --project /p create-database --lang --dry-run library "cc_dev_$x"', CREATE],
    ['oasis --project /p create-database --country --dry-run library "cc_dev_$x"', CREATE],
    ['oasis --project /p create-database library "cc_dev_$x" --confirm --dry-run', CREATE],
    ['oasis --project /p create-database --answers --plan "$f"', CREATE],
    ['oasis --project /p create-database --answers --plan library "cc_$x"', CREATE],
    ['oasis --project /p create-database --with-demo --plan --answers "$f"', CREATE],
    ['oasis --project /p create-database library "cc_dev_$x" --plan', CREATE],
    ['~/.agents/skills/oasis/tools/create-database --answer --dry-run library "cc_$x"', []],
    ['oasis --project /p create-worktree "feat_$x" feature/x --path --dry-run', WORKTREE],
    ['oasis --project /p create-worktree "feat_$x" feature/x --confirm --dry-run', WORKTREE],
    // A redirection between them is not a word: `--dry-run` is still the word after `--answer`.
    ['oasis --project /p create-database --answer >log --dry-run library "cc_$x"', CREATE],
  ];
  for (const [command, expected] of asks) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: expected }, command);
  }
  const runs = [
    // The selector where the parser reads it, the values after their options.
    'oasis --project /p create-database --plan --answer --dry-run --answers "$f"',
    'oasis --project /p create-database --dry-run --answer x library "cc_$x"',
    'oasis --project /p create-database --lang es library "cc_dev_$x" --dry-run',
    'oasis --project /p create-worktree "feat_$x" feature/x --path /w/x --dry-run',
    'oasis --project /p trash empty --older-than "$d"',
    // Literal lines are judged by their words as before (v0.22.2): the tools refuse these, exit 2.
    "oasis --project /p create-database --answer --dry-run library cc_dev_x",
    "oasis --project /p create-database --answers --plan f",
    "oasis --project /p create-database library cc_dev_x --plan",
  ];
  for (const command of runs) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
});

// v0.24.0 S8 F4 review R3-002: redirections next to quoted variables are not words, so the words as written stay
// aligned with the words bash passes (commandIndexes): a value after a redirection is still its option's value, and a
// quoted variable after one is still read where the command reads an option.
test("redirections next to quoted variables keep each word's place (S8 F4, R3-002)", () => {
  const runs = [
    'oasis --project /p create-database --plan --answers "$f" > "$OUT"',
    'oasis --project /p create-database --plan --answers "$f" 2>&1',
    'oasis --project /p create-database --plan --answers "$f" >log',
    'oasis --project /p create-database --plan --answers "$f">"$OUT" 2>&1',
    'oasis --project /p create-database --plan --answers > "$OUT" "$f"',
    'oasis --project /p create-database --plan --answers 2>&1 "$f"',
    'oasis --project /p create-database --plan 2>"$ERR" --answers "$f" >log',
    'oasis --project /p create-database library "cc_dev_$x" >log --dry-run',
    'for x in a b; do oasis --project /p create-database library "cc_dev_$x" --dry-run > "out_$x" 2>&1; done',
  ];
  for (const command of runs) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
  // v0.25.0 S17: every create-database row is Tier A, so its lines below ask nothing (they asked, Tier B, before).
  const CREATE: object[] = [];
  const asks: [string, object[]][] = [
    ['oasis --project /p create-database --plan > "$OUT" "$x"', CREATE],
    ['oasis --project /p create-database --plan 2>&1 "$x"', CREATE],
    ['oasis --project /p create-database --plan "$x" >log', CREATE],
    ['oasis --project /p create-database --plan --answers "$f" >log "$x"', CREATE],
    ['oasis --project /p create-database --plan --answers "$f" 2>&1 "$x"', CREATE],
    ['oasis --project /p create-database library "cc_dev_$x" > "$OUT" 2>&1', CREATE],
  ];
  for (const [command, expected] of asks) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: expected }, command);
  }
});

// v0.24.0 S8 F4 independent verify: Tier A forms with quoted variables in every position the relaxation reads, and
// the lines it must not relax (a substitution glued to an option, a quoted variable where the parser reads an option,
// a Tier B selector after a value, lines behind env or xargs).
test("quoted variables relax only Tier A forms whose parser cannot read them as options (S8 F4, verify)", () => {
  const runs = [
    'oasis --project /p create-database --plan --answers "$f" library "cc_dev_$x"',
    'oasis --project /p create-database --dry-run --lang "$l" library cc_dev_x',
    'oasis --project /p prune-test-databases --apply --older-than "$d"',
    'oasis --project /p trash empty --older-than "$d"',
    'oasis --project /p create-worktree feat b --path "$p" --confirm="$c" --dry-run',
    'oasis --project /p stop "cc_$x"',
  ];
  for (const command of runs) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
  // v0.25.0 S17: every create-database row is Tier A, so its lines below ask nothing (they asked, Tier B, before).
  const CREATE: object[] = [];
  const TRASH = [{ command: "trash empty --confirm", project: "/p" }];
  const STOP = [{ command: "stop --postgres", project: "/p" }];
  const asks: [string, object[]][] = [
    ['oasis --project /p create-database "$(echo --)lang" --dry-run library cc_dev_x', CREATE],
    ['oasis --project /p create-database --lang "$x" "$y" --dry-run library cc_dev_x', CREATE],
    ['oasis --project /p create-database --plan --answers "$f" "$x"', CREATE],
    ['oasis --project /p create-database --with-demo --plan --answers "$f"', CREATE],
    ['oasis --project /p trash empty --older-than "$d" --confirm /p', TRASH],
    ['oasis --project /p trash empty --confirm "$c"', TRASH],
    ['oasis --project /p trash empty --older-than "$d" --confirm "$c"', TRASH],
    ['oasis --project /p stop "--$x"', STOP],
    ['oasis --project /p create-worktree feat b --confirm "$c"', [{ command: "create-worktree", project: "/p" }]],
    ['env oasis --project /p create-database library "cc_dev_$x"', CREATE],
    ['timeout 5 xargs oasis --project /p stop "cc_$x"', STOP],
  ];
  for (const [command, expected] of asks) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: expected }, command);
  }
});

// v0.24.0 S8 F4 independent verify (present since before v0.24.0): an unquoted `{` or `}` inside a word was read as a
// group, so the guard missed a brace expansion bash makes: `gc --apply {--trash,--confirm,/p}` ran `gc --apply
// --trash --confirm /p` and classified as `gc --apply` (v0.25.0 S8: that command is now `trash empty --confirm /p`,
// spelled `trash empty {--confirm,/p}` below). Only a standalone `{` (followed by a blank) and a `}` in
// command position are group syntax; a word with an unquoted brace expansion is not literal, so the command gets its
// strictest row, and a quiet word never relaxes it to Tier A (the expansion can add words).
test("a brace expansion in an oasis command is not literal; { } groups and ${var} still work (S8 F4, verify)", () => {
  // v0.25.0 S17: every create-database row is Tier A, so its lines below ask nothing (they asked, Tier B, before).
  const CREATE: object[] = [];
  const TRASH = [{ command: "trash empty --confirm", project: "/p" }];
  const STOP = [{ command: "stop --postgres", project: "/p" }];
  const asks: [string, object[]][] = [
    ["oasis --project /p trash empty {--confirm,/p}", TRASH],
    ["oasis --project /p trash empty{,} --confirm /p", TRASH],
    ["oasis --project /p trash empty --conf{irm,} /p", TRASH],
    ["oasis --project /p stop {--postgres,}", STOP],
    ["oasis --project /p stop --post{gres,} cc_dev_x", STOP],
    ['oasis --project /p create-database --plan --answers "$f" {1..3}', CREATE],
    ['oasis --project /p create-database --plan --answers "$f" "cc_"{a,b}', CREATE],
    ["oasis --project /p create-database --dry-run library cc_dev_x{,}", CREATE],
    ['oasis --project /p create-database --plan --answers {"$f",--confirm}', CREATE],
    ["oasis --project /p create-worktree feat b --dry-run{,}", [{ command: "create-worktree", project: "/p" }]],
    ["oasis --project /p drop-database cc_dev_{a,b}", [{ command: "drop-database", database: null, project: "/p" }]],
    // Groups: a standalone `{` and a `}` in command position, also after a function's `()`.
    ["{ oasis --project /p stop --postgres; }", STOP],
    ["{ oasis --project /p trash empty --confirm /p;}", TRASH],
    ["{\noasis --project /p stop --postgres\n}", STOP],
    ["f() { oasis --project /p stop --postgres; }; f", STOP],
    ["f(){ oasis --project /p stop --postgres; }", STOP],
    ["true && { oasis --project /p stop --postgres; } >log", STOP],
    // `${var}` unquoted is one non-literal word, as before.
    ["oasis --project /p stop ${DB}", STOP],
    ["oasis --project /p trash empty ${X}", TRASH],
    // An escape is not literal, as before (quotedWord).
    ["oasis --project /p create-database --plan --answers \\{a,b\\}", CREATE],
  ];
  for (const [command, expected] of asks) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: expected }, command);
  }
  const runs = [
    "{ oasis --project /p status; }",
    "{ oasis --project /p prune-test-databases --apply; }",
    'oasis --project /p create-database --plan --answers "${f}"',
    // Quoted braces are literal text.
    "oasis --project /p create-database --plan --answers '{a,b}'",
    'oasis --project /p create-database --plan --answers "{a,b}"',
  ];
  for (const command of runs) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
  // A command word with a brace expansion may be `cd` (`{cd,/work/other}` runs `cd /work/other`): the directory after
  // it is unknown, as after `$CD /work/other`.
  assert.deepEqual(
    classifyBash("{cd,/work/other} && oasis stop --postgres", at("/work/shop")),
    { program: null, programs: [], asks: [{ command: "stop --postgres", project: null }] },
  );
  // The deny tier still sees programs in a group.
  assert.equal(classifyBash("{ psql -l; }").program, "psql");
  assert.equal(classifyBash("f(){ psql -l; }").program, "psql");
});

// v0.25.0 S13: trash's first argument selects its operation (tools/trash: `empty`, `restore`), so a first argument
// that is not a literal word (a quoted or unquoted variable, a substitution, a word part literal and part variable)
// may expand to `empty`: the line takes trash's strictest row.
test("trash with a first argument that is not literal asks trash empty --confirm (S13)", () => {
  const TRASH = [{ command: "trash empty --confirm", project: "/p" }];
  for (const command of [
    'oasis --project /p trash e"$x" --confirm /p',
    'oasis --project /p trash "$x" --confirm /p',
    "oasis --project /p trash $x --confirm /p",
    "oasis --project /p trash $(echo empty) --confirm /p",
  ]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: TRASH }, command);
  }
});

test("trash with a literal first argument keeps its row (S13)", () => {
  // The results at 9e07a14, before S13.
  for (const command of [
    "oasis --project /p trash",
    "oasis --project /p trash restore cc_dev_x_trash_20261124_101500",
    'oasis --project /p trash restore "$name"',
    "oasis --project /p trash empty",
  ]) {
    assert.deepEqual(classifyBash(command), { program: null, programs: [], asks: [] }, command);
  }
});
