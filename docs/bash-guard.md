# Bash guard

The Gentle Shell layer checks every bash command the agent runs before it runs, and every call of
Pi's `edit` and `write` tools on the files that hold `[tooling].agent_destructive`, on a checkout's
`oasis-checkout.toml` and on the machine file. Each command falls in one of three tiers, taken from
the core [policy table](agent-contract.md): it runs (Tier A, allow), the user confirms it first
(Tier B, ask), or only the user can run it (Tier C, deny). The guard is what makes a person confirm a Tier B command
in Gentle Shell: the CLI's `--confirm` marks a deliberate step and is no guarantee (see [What enforces a
tier](agent-contract.md#what-enforces-a-tier)).

## In the core: `oasis guard check`

The rules of this page are in the core: `tools/guard_bash.py` classifies a command (`tools/guard_scan.py` says what it
cannot read with certainty, since v0.36.0) and `oasis guard check` prints the
decision with the project facts ([Agent contract](agent-contract.md#oasis-guard-check)), so any harness can apply them.
Since v0.34.0 the Gentle Shell layer classifies nothing itself: for every agent shell command it runs `oasis guard
check --cwd <session directory> -` through the bundled entry point (without a shell, the command on standard input as
the agent wrote it; `--scratch-dir` with [Scratch projects](#scratch-projects)) and applies the decision: it runs,
it is blocked with the core's reason, or the dialog below asks for each of its Tier B operations. The block reasons of
the core name no harness; the layer gives two of them its own words: `the oasis panel in Gentle Shell` for the menu and
`the oasis tools (oasis_test_module, oasis_module_state)` for a direct `odoo-bin`, `dropdb` or `psql`. When the core
cannot answer (it exits non-zero, prints anything but a decision or more than 1 MiB on standard output, or gives no
answer within 10 s, which leaves room for a loaded machine, the turn aborted included), the command is blocked, never
run: ``The oasis guard could not decide this command: `oasis guard check`
<why>. Nothing ran: ...``. It adds about 65 ms to each agent shell command. The edits of Pi's `edit` and `write` tools on
the setting files are still judged in the layer, by the same rules (`pi/lib/destructive.ts`); since v0.35.0 the core
gives the same decision on an edit or write of a path, `oasis guard check --edit <absolute path>`
([Agent contract](agent-contract.md#an-edit-or-write---edit)), and `tests/test_guard_edit.py` compares it with that
gate, whose decisions are frozen in `tests/fixtures/guard/typescript-edit-decisions.json`.

`tests/test_guard_differential.py` compares the core with the TypeScript classifier it replaced, whose decisions are
frozen in `tests/fixtures/guard/typescript-decisions.json.gz` (recorded before the layer called the core): every
command the Gentle Shell guard tests used then and variants of each (quoting, redirections, heredocs, `cd` chains,
prefixes, wrappers, pipes, substitutions), with the same decisions. Two differences are known. `bash-guard.ts` looked
its wrappers up in a plain object, so a command word that names a property every JavaScript object has (`constructor`,
`toString`, ...) counted there as a wrapper (`constructor psql -l` was blocked like `psql -l`, and `toString -x psql`
threw); bash runs a program of that name, and the core judges that one. And since v0.35.0 (S5) a denied program is
judged in the directory it runs in (see [Where a denied program runs](#where-a-denied-program-runs)), where the
TypeScript guard judged only the session's: the test lists each frozen request that now differs (from a session
outside any project, `dropdb` in a heredoc that `source` or `eval` runs, `$(psql)` on a line whose command word is a
substitution, a relative `cd` with `CDPATH` set, `psql` in a function body), and every other one still agrees. Since
v0.36.0 the guard refuses what it cannot read with certainty (see [What it cannot read](#what-it-cannot-read)); the test
checks each frozen request that changed with it against the rule that changed it, and pins how many each rule changed:
a form the TypeScript reader misread decides as the same line written without it (S2), a command word with an
expansion is denied with that word's reason (S3), a line it cannot read that names something protected is denied with
that construct's reason (S1), a write to a variable target on a line that names a setting file adds its dialog (S4),
and a command word that expands only before its last `/` decides as the same line with that directory written in.

## Guarded tools

Every tool that runs its `command` input as shell text is checked the same way, so the same
command gets the same decision (the same deny reason, the same dialog and `agent_destructive`, or
it runs) whichever tool runs it:

- `bash` (Pi);
- `bash_background` and `monitor` (Gentle Shell's background jobs).

Calls nested in another tool, such as `tools.bash(...)` or `tools.bash_background(...)` in a
`codemode` script, go through Pi's `tool_call` event under the nested tool's name, so they are
checked like the agent's own calls. A call whose `command` is not a string, and every other tool
(`job_stop`, `job_list`, ...), is left alone. Commands the user types (`!` in the editor) are not
agent tool calls and are not checked. In the rest of this page, a bash command is any of them.

```mermaid
flowchart TD
    A["Agent bash, bash_background<br/>or monitor command"] --> B{"Text bash would run?"}
    B -->|"no: single-quoted text, a comment,<br/>a heredoc body no command reads"| OK["Runs"]
    B -->|yes| R{"A command word with an expansion,<br/>or a construct it cannot read on a line<br/>that names something protected?"}
    R -->|yes| W["Blocked: write it so the<br/>guard can read it"]
    R -->|no| C{"An oasis command of Tier C<br/>(menu), not only --help or -h?"}
    C -->|yes| X["Blocked in every session:<br/>only the user runs it"]
    C -->|no| E{"odoo-bin, dropdb or psql in an Odoo project:<br/>the session's, the directory it runs in,<br/>or a directory the text does not tell?"}
    E -->|yes| Y["Blocked: use the guarded<br/>oasis command instead"]
    E -->|no| ASK{"A Tier B oasis command (drop-database,<br/>trash empty --confirm,<br/>create-worktree, stop --postgres,<br/>copy-database, ...), or a write to<br/>a file that holds agent_destructive,<br/>a checkout's oasis-checkout.toml<br/>or the machine file?"}
    ASK -->|no| OK
    ASK -->|yes| S{"[tooling].agent_destructive: the stricter<br/>of the session's and the target project's"}
    S -->|allow| OK
    S -->|deny| Z["Blocked: ask the user to run it"]
    S -->|"ask (default)"| T{"OASIS_SCRATCH_ALLOW=1 and every project<br/>under the temporary directory?<br/>(not a setting file)"}
    T -->|yes| OK
    T -->|no| Q{"Dialog: the user types the<br/>database name or yes"}
    Q -->|"typed it"| OK
    Q -->|"other answer, Esc, 2 min,<br/>no dialog (subagent, headless)"| Z
```

## Tiers

<!-- Generated by `python3 -B tools/policy.py --guard`; tests/test_policy.py checks it. -->
| Tier | Agent bash command | What happens |
| --- | --- | --- |
| A (allow) | `setup`, `setup --apply`, `create-database --plan`, `create-database --dry-run`, `create-database`, `start`, `restart`, `stop`, `status`, `start-postgres`, `install-module`, `update-module`, `export-translations`, `load-translations`, `test-module`, `verify-module`, `lint-module`, `scaffold`, `odoo-shell`, `list-databases`, `module-state`, `find-module`, `model-info`, `module-info`, `view-info`, `xmlid-info`, `doctor`, `doctor --environment`, `policy`, `prune-test-databases`, `prune-test-databases --apply`, `trash`, `trash empty`, `create-worktree --dry-run`, `guard check` | Runs |
| B (ask) | `stop --postgres`, `drop-database`, `adopt-database`, `copy-database`, `recreate-postgres-volume`, `trash empty --confirm`, `create-worktree` | Runs after the user confirms it in a dialog, with or without its `--confirm` (see [The dialog](#the-dialog)), unless `[tooling].agent_destructive` says `deny` or `allow`; so do changes to the setting files (see [The setting files](#the-setting-files)), which `allow` never skips |
| C (deny) | `menu`, `odoo-bin`, `dropdb`, `psql` | Blocked; only the user runs it (`odoo-bin`, `dropdb` and `psql` only in Odoo projects) |

An oasis command's operation is the table row whose words all appear in its arguments, the most
specific one (`trash empty --confirm` over `trash empty`, `create-worktree --dry-run` over
`create-worktree`; the stricter on a tie). An argument that is not
literal (`$ARGS`, a glob, a substitution) may expand to anything, so the command's strictest row
applies: `oasis create-worktree f b --dry-run $EXTRA` asks, `oasis setup $ARGS` runs. Any command's `--help` or
`-h` alone runs.

A brace expansion is not literal either: bash expands an unquoted `{a,b}`, `{1..3}` or `x{,}` into several
words, so `oasis trash empty {--confirm,/p}` and `oasis trash empty{,} --confirm /p` (both run `trash empty
--confirm /p`) and `oasis stop {--postgres,}` ask. Only a `{` that is a word of its own (followed by a
blank) and a `}` where a command starts (after `;`, a line break, `)` or `done`) are a group: `{ oasis --project /p
status; }` runs and `{ oasis --project /p stop --postgres; }` asks, as before. Quoted or escaped braces are text
(`'{a,b}'`), and a command word with a brace expansion (`{cd,/x}`) is not known, as `$CD` is: since v0.36.0 both are refused
([What it cannot read](#what-it-cannot-read)).

Except for quoted variables the command cannot read as options: when every argument that is not literal is
such a word, the command is judged by its words as for a literal line and by the selectors its parser reads, and when
both give a Tier A row (`create-worktree --dry-run`, `prune-test-databases`, `prune-test-databases --apply`, `trash`
(`restore` included), `trash empty`, `stop`) it runs; a Tier B row still asks, as before. Every `create-database` row
is Tier A since v0.25.0 (S17), so none of its lines asks. The selectors are the words without the values of the
options below, whatever those values look like: `create-worktree "feat_$x" b --path --dry-run` (`--dry-run` may be
`--path`'s value) asks. A literal line is judged by its words as before: the tools refuse those forms (exit 2,
nothing changed). A quiet word:

- is one word bash passes as written: each `$` is a `$name` or `${name}` inside double quotes (`"$f"`, `"${f}"`,
  `"cc_dev_$x"`); not `$@`, `$1`, `${x:-y}`, `${a[@]}`, a substitution (`"$(...)"`, backticks), a backslash or
  backtick inside the quotes, nor anything unquoted that bash expands (`$f`, `$ARGS`, a glob, braces, `$'...'`),
  which bash may split into several words (`--confirm <db>`) or replace; single-quoted text is literal; and
- cannot be read as an option: the value of the option before it, which the tool's parser takes whatever it is
  (`create-database`: `--answers`, `--answer`, `--lang`, `--country`, `--confirm`; `trash`: `--older-than`,
  `--confirm`, and `restore`, whose next word is the trash name (`trash restore "$name"` runs); `create-worktree`:
  `--path`, `--confirm`), one of those options written with its value
  (`--answers="$f"`), or a word that starts with a literal character other than `-` (`"openalliance_odoo_dev_$x"`).
  A quoted variable where the command reads an option (`stop "$x"`, `stop "-$x"`, `trash empty "$x"`,
  `create-worktree "$x" b --dry-run`) may be `--confirm` or `--postgres`, so the command asks.

The policy rows differ only by options, so such a word cannot select another row. The tools agree:
`create-worktree --dry-run` changes nothing whatever comes with it; `prune-test-databases` and `stop` refuse a word that
is not one of their options; `trash` reads `restore` and `empty` only as its first argument, and `trash empty` drops nothing
without `--confirm`. Lines whose words bash reads again keep the strictest row: `eval`, a shell's `-c`, a heredoc a shell
reads (an unquoted heredoc expands its variables into code), `watch` (it runs its words through `sh -c`) and `xargs`
(it adds its input as arguments). A loop is no exception: its body is judged as any command, so
`for x in a b; do oasis --project /p create-worktree "feat_$x" "feature/$x" --dry-run; done` runs, while the same loop
with `feat_$x` unquoted, or without `--dry-run`, asks.

A redirection is not an argument: the guard judges a command by the words bash passes it, as bash
splits them, without its redirections and their targets: `>`, `>>`, `2>`, `&>`, `&>>`, `>|`, `2>&1`, `>&2`, `<`,
`<<<` and heredocs, with or without a space before the target, quoted or not, also attached to a word
(`--json>out`), before the command word or between its options. So `oasis --project /p create-database --plan
--json > "$OUT"` is the Tier A `--plan` it is, and a target that is not literal (`> "$OUT"`) is not an argument
that may expand to anything. A Tier B command with a redirection still asks (`oasis drop-database <name> 2>&1`,
`oasis trash empty --confirm>log /p`), and a redirection before a program never hides it (`2>/dev/null psql -l` is
blocked like `psql -l`). Only a redirection bash makes counts: a quoted or escaped `">"` is an argument, and so is
the word after it.

Nor does an assignment before a program hide it: since v0.35.0 the command word after any assignments is found
whatever their values hold, so `x=$(date) psql -l`, ``x=`date` psql -l``, `x='a b'$(date) psql -l`, `a=(1 2) psql
-l`, `a+=x psql -l`, `a[0]=x psql -l` and `a=1 b=$(date) dropdb x` are blocked like `psql -l` (before v0.35.0 a
substitution, `+=` or a subscript in the value hid the program, in a project too). The substitution's own commands
are judged as well (`x=$(psql -l) ls`); `x=$(date) ls` runs.

The oasis tools never abbreviate their options (`setup`, `prune-test-databases`, `stop`, `drop-database` and
`create-worktree` parse them by hand and refuse an abbreviation or a value on a flag, such as `--ap` or
`--apply=x`, with their usage, exit 2), and the
guard does not rely on it: an abbreviation (`--ap`, `--appl`, at least `--` and one letter) or `=`
form (`--apply=x`) of a row's option also counts as that option, and the stricter of both readings
applies. So `oasis trash empty --conf /p` and `oasis stop --postg` ask like their
full forms, while `oasis create-worktree f b --dry` still asks (it is not `--dry-run`).

The entry point's command word is the first word after its own options (`--project` and its forms,
`--help`, `--`). When it is not known from the text (an option the entry point does not have before
it, a word that is not literal, or one that is not an oasis command), the strictest row of any oasis
command word on the line applies: `oasis --x y create-worktree feat feature/x` and `oasis $OPTS
create-worktree feat feature/x` ask, `oasis --x y menu` is blocked, and a line with no oasis command
word (`oasis $CMD`) runs, as before.

The ask commands are recognized through `oasis` (also as `python3 -B <path>/oasis`,
behind `sudo`, `env`, `timeout` and the other wrappers, inside `bash -c`, `eval` or `$(...)`) and
through oasis's own tool scripts (`tools/drop-database`, `tools/stop`, `tools/prune-test-databases`, ...),
recognized like the menu's scripts (see [Action menu](action-menu.md)): the installed bundle's from anywhere, an
oasis checkout's when the path resolves to it. A relative path (`tools/stop`) is resolved against the directory the
command runs in: the session's, or a literal `cd` before it. `tools/stop` or `tools/prune-test-databases` of another project is
not oasis's and runs. `create-worktree`'s scripts (`tools/create-worktree` and `worktree_init.py`) count in any
directory. The
Python scripts of `create-database` (`dev_users.py`, `dev_users_runtime.py`, v0.20.0), which create the
database themselves, count in any directory too and ask, whatever their arguments, as `create-database` did before
v0.25.0 (the command itself runs since then: S17). When one command holds a denied program and an ask command, the deny tier
decides first, exactly as before. The entry points' `--project` is also recognized as argparse
takes it: `--project=<dir>` and its unambiguous prefixes (`--proj <dir>`, `--p=<dir>`), so
`oasis --proj /p menu` is blocked and `oasis --proj /p drop-database <name>` asks,
like their `--project` forms. `--project` is optional: an entry point run without it works on the
git top level of the directory it runs in, and the guard judges it against that directory (see
[The setting](#the-setting)).

A command line is judged on every command it holds, not only the first denied one: `psql -l;
oasis --project /p menu` is blocked outside an Odoo project too, because `menu` is Tier C in every
session. In an Odoo project the reason names the first denied program, as before; outside one, the
first Tier C oasis command. A line whose
only denied programs are `odoo-bin`, `dropdb` or `psql` still runs outside Odoo projects, judged where each of them
runs (below).

### Where a denied program runs

Since v0.35.0 (S5) `odoo-bin`, `dropdb` and `psql` are judged in the directory they run in, as an entry point without
`--project` is (see [The setting](#the-setting)): the session's directory, or the one after a literal `cd <dir>` or
`pushd <dir>` earlier on the line, `env -C <dir>` (`--chdir`) or `sudo -D <dir>` (`--chdir`). The stricter of the
session's and that directory's project decides:

- in a session inside an Odoo project nothing changes: the program is blocked and the reason names the session's
  project, wherever the line moves;
- from a session outside any project, a program that runs in an Odoo project is blocked with the same reason, naming
  that project's root: `cd /work/shop && psql -l`, `env -C /work/shop psql -l` and `sudo -D /work/shop psql -l` are
  blocked from the oasis repository; `psql -l`, and `cd /srv/plain && psql -l` into a directory outside any project,
  still run;
- from a session outside any project, a program in a directory the text does not tell is blocked too, because that
  directory may be an Odoo project (the guard fails safe, as an ask command's unknown target counts as `ask`): after
  `cd "$DIR"` or `env -C "$DIR"`, `popd`, a change the guard does not follow (`builtin cd`, `eval`, `source` or `.`,
  a command word that is not literal such as `$CD`), inside a substitution on a line that changes directory
  (`cd /x && echo "$(psql -l)"`), and after a relative `cd` or `pushd` bash may look up in `CDPATH` (`cd addons`, not
  `cd ./addons`, `cd ../addons`, `cd .`; `cd .hidden` is looked up) when `CDPATH` is set or the line names it. Its
  reason says so: name the directory literally, or ask the user to run it;
- a program inside a function definition's body (`f() { psql -l; }`, `function f { dropdb x; }`) runs where the
  function is called, not where it is written, so from a session outside any project it counts as running in a
  directory the text does not tell and is blocked with that reason: `f() { psql -l; }; cd /work/shop; f`, and the
  definition alone. A definition after a reserved word or a wrapper counts the same (`if true; then f() { psql -l;
  }; fi`, `! f() ...`, `do f() ...`, `while f() ...`, `time f() ...`), and so does `function NAME` with any
  compound command as its body, whatever the name (`function f if true; then psql -l; fi`, `function f while ...`,
  `for`, `until`, `case`, `[[ ]]`, `function a-b { ...; }`). The guard does not look for where a body ends
  (a `}` or `)` in quotes, an array, a `[[ ]]` pattern or a case pattern made it end too early): from the first
  definition on, the rest of the line counts as running in a directory the text does not tell, so `f() { ls; }; psql
  -l` is blocked there too (write it as two commands). A line with no such program still runs. Only programs the
  guard already finds count: a command
  in `trap '...'` or an `alias` value is not read (see [What it does not catch](#what-it-does-not-catch)).

### What it cannot read

Since v0.36.0 the guard refuses a line it cannot read with certainty instead of guessing, in every session (inside an
Odoo project and outside one). The refusal is a `deny` with `note` null whose reason says what it could not read and
how to write the line so it can, so the agent rewrites it without asking anyone. A line already denied for another
reason keeps that reason.

- A command word with an expansion: bash runs what the expansion gives, which the text does not show (`$CMD -l`,
  `"$PYTHON" -m unittest`, `${P}ql`, `p?ql`, `{psql,-l}`, `$(echo psql) -l`, `` `echo psql` ``, `$S/$T`,
  `$S/ps${q}l`, `$S/{psql,x}`, `$S/p*ql`, and the same after a wrapper, `eval`, `bash -c` or in a loop:
  `for p in psql; do $p -l; done`, `eval "$GO"`). It is refused whatever the line names; name the program
  literally (`~/.agents/skills/oasis/tools/trash`, `python3`).
- Unless the text still names the program: a command word that expands only before its last `/` and whose last
  part is written literally is judged by that last part, in a directory the text does not tell
  (`$S/skills/oasis/oasis drop-database x` asks, `$S/skills/oasis/oasis doctor` runs, `$P/bin/psql -l` is judged
  as `psql -l`, `$V/bin/python odoo-bin ...` as python on odoo-bin, `$F/run.sh` runs as `/x/run.sh` does). In such
  a directory a tool script whose name asks or is denied (`drop-database`, `stop`, `trash`, `menu`,
  `actions.py`, ...) counts as oasis's own: `$X/tools/drop-database x` asks. `$HOME`, `${HOME}` and `~` are the
  home the guard knows, unless the line names HOME or runs `eval`, `source` or `.`: so
  `$HOME/.agents/skills/oasis/tools/trash empty --confirm /p` asks as the `~/...` form does. A substitution right
  before the `/` is judged so only when quoted (`"$(dirname x)"/psql`; unquoted, `$(dirname x)/psql` is refused).
- Or the line tells the value: a variable the line assigns once, by a plain `NAME=value` command, is read as that
  value wherever it is used after the assignment (in a subshell, loop, `if`, group, pipe or function body too), as
  far as the line tells it and through other variables of the line (`x=psql; $x -l` is judged as `psql -l`,
  `O=/x/oasis; "$O" drop-database y` asks as `/x/oasis drop-database y` does, `S=$(cat f); O=$S/skills/oasis/oasis;
  (cd $S/x && $O scaffold m)` runs, by the last part). Unquoted, a value with blanks is split as bash splits it, and
  the first word is the program (`S="psql -l /x"; $S/oasis` is judged as `psql -l /x/oasis`, `O="python3 -B
  /x/oasis"; $O doctor` runs). When the assignment may not have run there (after `&&`, `||` or `|`, in a pipe, the
  background, a subshell, a group, a compound command or a function body, or after one of them), the line is judged
  both ways, with the value and with the word gone (the next word is then the command), and the stricter decision
  holds: `false && O=/x/oasis; $O psql -l` is blocked like `psql -l`, `cd X && O=/x/oasis; $O doctor` runs, `...;
  $O drop-database y` asks. A variable counts only when nothing else on the line names it as a word (another
  assignment, a prefix `x=1 cmd`, `for x`, `read x`, `export x`, `unset x`, `printf -v x`, `${x:=...}`), the line
  runs no `eval`, `source` or `.` (they may set any variable unseen) and names no `IFS`, and the shell does not set it
  itself (`PWD`, `REPLY`, ...). So `x=psql $x` (a prefix applies after the expansion), `x=psql; read x; $x`,
  `export x=psql; $x`, `x=$(echo psql); $x`, an array (`x=(psql -l); $x`, `${x[0]}`, `"${x[@]}"`), a line with
  `declare "$n"=...`, `printf -v "$n"`, `read "$n"` or `unset "$n"` (the name is an expansion, so any variable may be
  set), a use before the assignment and a use inside `$(...)` or `bash -c` are refused. Reading stays linear and
  bounded: a value longer than 1024 characters, or a variable past the line's first 1000, is not told (its use as a
  command word is refused), and a command word is judged through at most 3 variables that may not be set.
- The rewrite each refusal asks for: `$PYTHON -m pytest` -> `PY=python3; $PY -m pytest` on the same line, or
  `python3 -m pytest`; `"${cmd[@]}"` -> the command written out (`psql -l`); a function that runs `"$@"` (`run() {
  "$@"; }; run oasis ...`) -> the calls written out (`oasis --project /p doctor`); `eval "$(...)"` or `$(...) args` ->
  the command it prints, run as its own written-out command. The deny reason names the one that fits its word.
- When the text names something the guard protects (a denied program such as `psql`, `dropdb` or `odoo-bin`, the
  `oasis` entry point or one of its tool scripts such as `tools/stop` or `create-worktree`, or a setting file), it
  also refuses a line where a shell or `source` runs commands the text does not show (`echo 'psql -l' | sh`,
  `... | bash -s`, `bash <(echo 'psql -l')`, `bash <<< 'psql -l'`, `source <(...)`, `source /dev/stdin`), and a
  line with a construct its reader does not read as bash does: an unterminated quote or `$(...)`, a backslash
  inside backquotes, `case` inside `$(...)`, a here-document delimiter other than a name (`EOF`, `'EOF'`, `"EOF"`,
  `\EOF`), an array subscript with quotes or an expansion. A name counts as a word of its own or a path's last
  part (`psql`, `/usr/bin/psql`, `./oasis`): `/home/x/Projects/oasis/README.md`, the session's project path (an
  existing directory named `oasis`) and `psql-notes` name nothing. A line that names nothing protected keeps its
  decision (`echo hi | sh` runs). A shell that reads a here-document is read as before (`bash <<'EOF' ... EOF`).

The reader also reads as bash does, since v0.36.0, the forms it got wrong before: `\"` inside double quotes
(`echo "a\"b" && psql -l` is blocked like `psql -l`, and `echo "\"; psql -l; echo \""` runs: the `psql` is in the
string), `$'...'` with its escapes and `$"..."` (`$'psql' -l`, `x=$'\'' psql -l`), a quoted `)` or `(` and a comment
inside `$(...)` (`x=$(echo ")") psql -l`), a subscript with a space in an assignment (`a[1 2]=x psql -l`) and a
backslash-newline, inside a word too (`ps\<newline>ql -l`), a `case` clause's pattern after the first (`*)`, `(*)`, `a|b*)`, `;&`, `;;&`, inside `$(...)` too: no command
word, and every clause's commands are judged), `builtin command psql` and `builtin exec psql`, a compound array assignment (`declare -A M=([k]="a b")`, `a=(psql -l)`
assigns, runs nothing), a parameter expansion with blanks (`${x%% *}`) and, in a here-document, the escapes `\$`,
`` \` `` and `\\` (`` \`\${cwd} `` is text).

## The dialog

In an interactive session (TUI or RPC) the layer shows, before anything runs:

```text
oasis: the agent wants to run

oasis --project /work/shop drop-database shop_dev_old --confirm shop_dev_old

Type shop_dev_old to allow drop-database shop_dev_old. Esc, another answer or no answer within 120 s refuses.
```

- `drop-database` asks for the database name, every other Tier B command and a change to a setting file for `yes`
  (exactly, surrounding spaces aside). The command is shown as the agent wrote it, without terminal
  control sequences. The CLI runs every Tier B command only with `--confirm <exact name>` (see
  [Agent contract](agent-contract.md)). The guard asks whether or not the line has `--confirm`: a command without
  it that the user confirms then only prints its plan or its refusal and changes nothing.
- One bash command with several ask commands gets one dialog each, in order; the first refusal
  stops it.
- A wrong answer, Esc, no answer within 2 minutes, or aborting the agent's turn blocks the command
  and tells the agent that the user did not confirm it and to ask the user. A session without a
  dialog (a subagent, or a headless `-p`/JSON run) blocks it the same way, without asking.
- `drop-database` needs its database name written literally (`drop-database shop_dev_old`, not
  `drop-database $NAME`), so the user confirms the name that runs; otherwise it is blocked before
  any dialog.
- Every ask decision, approved or refused, is recorded in the session as an *Agent command
  approved* or *Agent command refused* entry with the command and the reason (`typed
  shop_dev_old`, `wrong answer`, `no answer`, `no dialog`, `database name not literal`,
  `agent_destructive = deny`, `agent_destructive = allow`, `OASIS_SCRATCH_ALLOW = 1`). Pi shows these entries but never sends
  them to the model.

## The setting

`[tooling].agent_destructive` in the workspace file (see [Workspace file](workspace-file.md))
decides the ask tier for the agent:

```toml
[tooling]
agent_destructive = 'ask'    # default: the dialog; 'deny' blocks them; 'allow' runs them without a dialog
```

- The layer reads it through `tools/config.py` (`AGENT_DESTRUCTIVE=...`) at each ask command, so
  a change applies to the next command, for the session's project and for the project the command
  targets: the entry point's `--project <dir>`, or the `OASIS_PROJECT_ROOT` assigned before a tool script (`OASIS_PROJECT_ROOT=<dir> <tool>`, `env
  OASIS_PROJECT_ROOT=<dir> <tool>`). The stricter of the two decides (`deny` over `ask` over
  `allow`), so `oasis --project <other> drop-database <name> --confirm <name>` from an `allow` project still asks
  or is denied when the other project says so; a refusal by the target names it (`... = "deny" in
  the configuration of <root>`). A session outside an Odoo project, a configuration that cannot be read,
  and a target that is not literal (`--project "$DIR"`, `OASIS_PROJECT_ROOT+=<dir>`), not an Odoo project, unreadable, or set
  elsewhere on the line (`export OASIS_PROJECT_ROOT=...; <tool>`) count as `ask` (for projects under the temporary
  directory, see [Scratch projects](#scratch-projects)).
- An entry point without `--project` targets the directory it runs in, as the command line tells
  it: the session's directory (the session's project alone decides), or the directory after a
  literal `cd <dir>` or `pushd <dir>` earlier on the line, `env -C <dir>` (`--chdir`) or `sudo -D
  <dir>` (`--chdir`). There the stricter of the session's and that directory's project decides, as
  with `--project <dir>`: `cd /work/other && oasis drop-database <name> --confirm <name>` from an `allow` project
  is denied when `/work/other` says `deny`. A directory the text does not tell (`cd "$DIR"`, after
  `popd`, or a substitution such as `$(oasis stop --postgres --confirm <p>)` on a line that changes directory)
  and a directory outside any Odoo project count as `ask`. So does every command after a change
  of directory the guard does not follow: `cd`, `pushd` or `popd` behind `builtin`, `command` or
  `time` (`builtin cd /work/other && oasis stop --postgres --confirm <p>`), `eval`, `source` or `.` (whatever
  they run: `eval "$GO"`, `source ./env.sh`), and a command word that is not literal (`$CD
  /work/other`, a glob or a substitution), which may be `cd`; the session's project is never
  assumed after them (since v0.36.0 such a command word is refused outright, and so is `eval "$GO"`: [What it cannot
  read](#what-it-cannot-read)). `command -v` only looks a program up and changes nothing. Nothing is
  loosened: a command that asked before still asks.
- `deny` turns the ask tier into deny; `allow` lets those commands run without a dialog (each run
  is still recorded). Neither changes the allow or deny tiers.
- Only the user sets it: `oasis-checkout.toml` refuses the key, no tool or command argument
  changes it, and an invalid value stops every command with `Invalid tooling agent_destructive:
  use ask, deny or allow.` `oasis doctor` prints `PASS agent_destructive=<value>`.

## Scratch projects

`OASIS_SCRATCH_ALLOW=1` in the environment Gentle Shell starts with lets the agent run an ask command on
throwaway projects without a dialog, such as the temporary clones of a field run while developing oasis. The layer
reads it, with the temporary directory (`os.tmpdir()`: `TMPDIR`, else `/tmp`), when it starts and on `/reload`, like
`OASIS_MENU_KEY`; no tool or command argument sets it, and an agent's `export` does not reach it. Example:
`OASIS_SCRATCH_ALLOW=1 gentle-shell`.

Scratch is decided by the project's path only, never by what its configuration points at: a workspace file under the
temporary directory can name any compose file, database service or prefix, so a command on a "scratch" project can
reach real databases. The setting is meant for oasis development sessions only (field runs on temporary clones),
never for a session that works on real projects. The temporary directory must not be a parent of real projects
(such as `~/Projects`), and it may not be `/`, a relative path, the home directory or one that contains it (then
nothing counts as scratch). A per-session temporary directory (`TMPDIR=$(mktemp -d) OASIS_SCRATCH_ALLOW=1
gentle-shell`) narrows the scratch area to it.

An ask command (Tier B) then runs without a dialog only when all of these hold; it is recorded as an *Agent command
approved* entry with `OASIS_SCRATCH_ALLOW = 1`, a session without a dialog included:

- every project the guard resolves for it has a real path (links resolved) under the real path of the temporary
  directory, below it and with a path-segment boundary (`/tmp/x` is under `/tmp`, `/tmpx/x` is not, nor is the
  temporary directory itself): the session's project, when the session is in an Odoo project, and the project the
  command targets (`--project <dir>`, `OASIS_PROJECT_ROOT=<dir>`, a literal `cd`, `pushd`, `env -C` or `sudo -D`, or
  the session's own project), as in [The setting](#the-setting);
- that target is literal and known: an Odoo project the text names, not `--project "$DIR"`, `cd "$DIR"`, a directory
  outside any project, `OASIS_PROJECT_ROOT` set elsewhere on the line, or an entry point without `--project` in a
  session outside any project;
- none of those projects says `agent_destructive = 'deny'` (the stricter of them is `ask`; `allow` runs as before);
- every target and every `cd` or `pushd` directory of the line is an existing directory when the guard decides: the
  guard decides before the line runs, so a path the line creates (`ln -s <real project> /tmp/<clone>/x && oasis
  --project /tmp/<clone>/x ...`), a missing one (`cd /tmp/<clone>/typo`) or a file asks. A path that exists and that
  the same line replaces (`rm -rf /tmp/<clone> && ln -s <real project> /tmp/<clone> && oasis --project /tmp/<clone>
  ...`) is still judged by what it was: the guard cannot see it change, which is one more reason the setting is for
  oasis development sessions only;
- the guard can follow the line's directory changes: on a line with `cd`, `pushd` or `popd` (or a change it cannot
  read, such as `eval` or `builtin cd`), each `cd`, `pushd` and `popd` is the first word of its command and is
  followed directly by `&&` and a further command, and the line has no subshell `( )`, group `{ }`, pipe `|`, `||`
  or bare `&`; nested lines (`bash -c`, `eval`, `$(...)`) count the same. So `cd /tmp/<clone> && oasis stop
  --postgres --confirm <p>` runs, while `cd /tmp/<clone>; oasis ...`, `cd <real> && (cd /tmp/<clone> && true); oasis ...` and
  `cd /tmp/<clone> | cat; oasis ...` ask. A relative `cd` target bash may look up in `CDPATH` (`cd addons`, not
  `cd ./addons`) asks when `CDPATH` is set or the line names it.

So a session outside an Odoo project, such as the oasis repository, no longer forces the dialog for
`oasis --project /tmp/<clone> copy-database ...`. Any other case keeps the rules above: a real project (outside the
temporary directory) as the session's or the target, a target that is not literal or not known, or one command of
the line outside the temporary directory still asks. Unset, empty or any value but exactly `1` changes nothing.
Nothing else is loosened: the deny tier, `deny`, `drop-database` with a name that is not literal, and the changes to
the setting files (see [The setting files](#the-setting-files)), which always reach the dialog, stay as they are.

## The setting files

The files that hold `[tooling].agent_destructive` are in the ask tier too, so the agent cannot
turn the setting to `allow` by itself: any file named `oasis-workspace.toml` in the session's
directory or one of its parents (where `tools/config.py` looks for it; the real path of the
session's directory counts as well). In a linked worktree
with no workspace file at or above it, the workspace file its main checkout reads, found through
git, is one of them too: it holds that worktree's setting (see
[Workspace file](workspace-file.md#discovery-precedence-and-versions)).

A checkout's `oasis-checkout.toml` is in the same tier: it refuses `agent_destructive`, but it sets
the checkout's `checkout_slug`, which moves its database namespace, and its environment. It counts
at the root of a checkout, where `tools/config.py` reads it: the session's checkout, a checkout a
write reaches by its path or after a literal `cd` (`cd /work/other && sed -i ... oasis-checkout.toml`,
the checkout `--project /work/other` names), and a linked worktree outside the workspace directory,
whose main checkout's workspace file is found through git. Its dialog says `(it sets checkout_slug,
the database namespace, and the environment)`. An `oasis-checkout.toml` below a checkout's root
(`addons/x/oasis-checkout.toml`) or outside any Odoo project is never read and does not ask; a bash
write whose target the text does not tell (`> "$ROOT"/oasis-checkout.toml`) counts by its name, and since v0.36.0
a write to a target held in a variable asks too when the line names a setting file anywhere, unless the target's
last part is spelled out and is another file's name (`> "$dir/out.log"`) (only a
write target counts: sed's script, `-e` and `-f` values and cp's or mv's `-S` suffix are not files) (`f=../oasis-checkout.toml;
sed -i s/a/b/ "$f"` asks with the checkout file's note, `tee -a log.txt < ../oasis-workspace.toml "$x"` asks for
`$x`).

The [machine file](workspace-file.md#machine-file) is in the same tier. No command reads
it but `oasis setup`, whose conversion of a `workspace_version` 1 or 2 file copies its Odoo source paths
into the new workspace file: an edit the user did not ask for would steer the source every converted
project then uses, so it stays a setting file while an old workspace file may still be converted.
It counts at `$XDG_CONFIG_HOME/oasis/config.toml` (when that variable is absolute) and
`~/.config/oasis/config.toml` in any case, from any session directory. Its dialog says `(the machine
file: setup copies its Odoo source paths into a converted workspace file)`; a bash write whose target
the text does not tell counts when it ends in `oasis/config.toml`.

The core judges an edit or write tool call of a path the same way: `oasis guard check --edit <absolute path>`
([Agent contract](agent-contract.md#an-edit-or-write---edit)).

These edits always reach the dialog: `allow` does not cover them, so an agent cannot change its own
permission, a checkout's database namespace or the Odoo source without the user, and without a UI
they are refused. `deny` blocks them.

- Pi's `edit` and `write` tool calls on such a file, written as the agent passed it (relative to
  the session's directory, `~/...`, `@path`) or through a link that reaches it.
- Bash writes to such a file: a redirection (`>`, `>>`, `2>`, `&>`, `&>>`, `>|`, `>&<file>`, with or without a
  space, also attached to a word such as `echo x>oasis-workspace.toml`), `tee`, `sed -i` (or
  `--in-place`), and `mv` or `cp` onto it or into its directory (`cp new oasis-workspace.toml`,
  `cp -t <dir> oasis-workspace.toml`), also behind wrappers and inside `bash -c`. A target the text
  does not tell (`> "$ROOT"/oasis-workspace.toml`, `> "$XDG_CONFIG_HOME"/oasis/config.toml`) counts
  by its file name, and one held in a variable (`> "$f"`) counts when the line names a setting file
  (`f=/work/shop/oasis-workspace.toml; echo y >> "$f"`, since v0.36.0). Reading the file
  (`cat`, `grep`, `sed -n`, `cp` from it) is not a change.

The dialog names the file:

```text
oasis: the agent wants to call

edit ../oasis-workspace.toml

Type yes to allow editing /work/shop/oasis-workspace.toml (it holds [tooling].agent_destructive). Esc, another answer or no answer within 120 s refuses.
```

A bash command shows `oasis: the agent wants to run` and the command instead, with one dialog per
file and per ask command, in the order bash reaches them. The setting decides these changes like the other ask commands
(`deny` blocks them, `allow` lets them run), a session without a dialog blocks them, and each
decision is recorded as an *Agent command approved* or *Agent command refused* entry with `edit
<path>` or `write <path>` (or the bash command) as its command. Refusals tell the agent that
nothing changed and to ask the user to make the change.

## What it blocks

A bash guard that blocks the agent's direct `odoo-bin`, `dropdb` and `psql` in Odoo projects (the session's, or the one
the command moves into: [Where a denied program runs](#where-a-denied-program-runs)) and points to the guarded commands.

In every session it also blocks the Tier C oasis commands: `menu` (through `oasis`, or its scripts `tools/menu` and `tools/actions.py` when they are oasis's, `--catalog` included; see [Action menu](action-menu.md) for how a script is recognized), which only the user runs; asking only for its help (`--help` or `-h` as the single argument) is allowed.

How the guard changed from release to release is in the README's [Contract changes](../README.md#contract-changes).

## What it does not catch

It is a guard rail, not a sandbox: scripts, commands piped into a shell that the line builds without naming what they
run (`printf 'ps%sl' q | sh`, `base64 -d <<< ... | sh`, `curl ... | sh`; a line that names it is refused: [What it
cannot read](#what-it-cannot-read)), an
alias (`alias o=oasis`, then `o drop-database ...`), a command `trap` runs later (`trap 'psql -l' EXIT`), arguments that arrive on standard input (`xargs oasis stop <<<
--postgres`, `... | xargs oasis ...`: xargs adds words the text does not show), a tool's Python file called directly
(`python3 ~/.agents/skills/oasis/tools/trash.py purge ...`; only `worktree_init.py`, `dev_users.py` and
`dev_users_runtime.py` are classified), a copy of oasis's tools outside an oasis tree or a link to a tool under
another name (`./stop-link`), `ssh`, `su -c` or `python3 -m odoo` are not caught, and neither are a project's own copies of the earlier project wrappers in `dev/scripts/` (`dev/scripts/drop-database`, `dev/scripts/stop`; oasis ships no templates): to the guard they are plain programs. Writes to a setting file by other programs (a Python or Node one-liner, `dd`, `install`, `ln`), by a target held in a variable on a line that does not name the file (`> "$f"` with `f` set elsewhere), or moving or removing the file (`mv oasis-workspace.toml x`, `rm`) are not caught either.

Nor are these forms of a program name, which bash runs but the guard does not read as one (pinned by
`tests/test_guard_differential.py` `KNOWN_GAPS`, so a change to them shows):

- `coproc psql ...` and `env -S "psql ..."`;
- wrappers the guard does not know: `strace`, `flock`, `chrt`, `unbuffer`, `firejail`, `systemd-run`, `chroot`,
  `runuser` and `script -c "..."`;
- `python3` on a tool's `.py` file (`adopt_database.py`, `copy_database.py`, `trash.py`, as above);
- text a shell runs that the line builds without naming the program (`printf 'ps%sl -l' q | sh`);
- text piped to a shell or given to one by `<<<` whose program name is split by quotes or hidden in an expansion
  (`echo "ps""ql -l" | sh`, `bash <<< '${y:-psql} -l'`): the name is not in the text as a word, so the line is not
  refused;
- a directory part whose value the line does not tell, which bash splits when it holds blanks: `S=$(cat f);
  $S/oasis` is judged by `oasis`, while bash runs `psql` when `f` holds `psql -l /x` (when the line tells the value,
  it is split as bash splits it).

The forms listed here before v0.36.0 (a backslash-newline in a program name, `$'...'` and `$"..."` quotes, a program
held in a variable or printed by a substitution, `a[1 2]=x psql -l`, a quoted `)` inside `$(...)`, an escaped quote
inside `$'...'`) are read or refused since then ([What it cannot read](#what-it-cannot-read)).

To bypass it, run the command yourself or disable the package.

## Text that bash would not run

Text that bash would not run is not blocked: substitutions inside single quotes, comments, and heredoc bodies that no command runs, such as `git commit -F - <<'EOF'` or `cat > file <<'EOF'`. A heredoc body is still checked when a command on its opening line runs what it reads: a shell (`bash`, `sh`, `zsh`, `dash`, `ksh`, `mksh`, `ash`, `fish`, `csh`, `tcsh`), `source`, `.`, `eval`, `ssh`, `su` or `xargs`, also behind `sudo`, `doas`, `env`, `timeout`, `setsid`, `stdbuf`, `ionice`, `docker exec` and similar wrappers, on a continued line or after a trailing pipe.

How the menu scripts `tools/menu` and `tools/actions.py` are recognized is described under [Action menu](action-menu.md).
