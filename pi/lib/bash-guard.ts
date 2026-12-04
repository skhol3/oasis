// Classify bash commands that bypass the oasis guards (the deny tier) or that the user confirms
// first (the ask tier, see AskAction). No Pi imports: the extension injects the session's
// directory, home and a file check (GuardContext).
// Only programs in command position count, so searching or printing their
// names stays allowed. This is a guard rail for agents, not a sandbox.
import { posix } from "node:path";
import {
  COMMANDS, findEntry, operationOf, policyEntry, type PolicyEntry, PROGRAMS, rowWords, stricter, tierOf,
} from "./policy.ts";

// The tiers come from the core policy table (tools/policy.py, see lib/policy.ts): a Tier C program or
// oasis command is denied, a Tier B one asks, a Tier A one runs.
const BLOCKED = new Set([...PROGRAMS].filter((program) => tierOf(program) !== "A"));
// worktree-init's scripts count in any directory (unchanged).
const WORKTREE_INIT = "worktree-init";
const WORKTREE_INIT_SCRIPTS = new Set([WORKTREE_INIT, "worktree_init.py"]);
// create-database's Python scripts create the database themselves (v0.20.0 L19): in any directory, with any
// arguments, they ask like create-database (its Tier B row, never its plan's or dry run's).
const CREATE_DATABASE = "create-database";
const CREATE_DATABASE_SCRIPTS = new Set(["dev_users.py", "dev_users_runtime.py"]);
// The interactive action menu (its catalog included) is for the user, in a terminal or the Gentle
// Shell panel; agents run the commands it lists directly.
const MENU = "menu";
// Its scripts are blocked by what they are, not by their spelling: `tools/menu` and
// `tools/actions.py` are common names in other projects, and the menu itself refuses to run
// without a terminal. With a GuardContext, a script word is resolved against the session's
// directory and the literal `cd`/`pushd` targets before it in the same command, and blocked when
// it is an oasis menu script (see menuScript). Without one, only the installed bundle's spelling
// counts (MENU_SCRIPT).
const MENU_NAMES = new Set([MENU, "actions.py"]);
// The other oasis tool scripts, recognized like the menu's (see oasisScript): `stop`, `start`, `setup`
// and `setup.py` are common names too.
const SCRIPT_NAMES = new Set([...COMMANDS, "setup.py"]);
// A managed database name as the tools accept it; anything else is not known from the text.
const DATABASE_NAME = /^[A-Za-z0-9_]+$/;
// Expansion, globs or substitution leftovers: the word's path is not known from the text. A bare
// `_` is what substitutions() leaves for `$(...)` and backticks.
const NOT_LITERAL = /[$*?[\]{}`\\]/;
const CHANGE_DIRECTORY = new Set(["cd", "pushd"]);
// The options that take the next word as their value (or their value after `=`), of the commands with a Tier A form
// of a command that has a Tier B row (v0.24.0 S8 F4, see quietSelectors): each tool's own parser consumes the next
// word whatever it is. create-database: its own options and its plan's (tools/create-database,
// tools/database_plan.py); trash (tools/trash): empty's options, and `restore`, whose next word is the trash name
// whatever it is (v0.25.0 S8: `trash restore "$name"` never selects `empty`); worktree-init
// (tools/worktree_init.py). stop takes none. A selector word such an option may take (`--answer --dry-run`) is its
// value, not a selector (review R3-001).
const VALUE_OPTIONS: Record<string, Set<string>> = {
  "create-database": new Set(["--lang", "--country", "--confirm", "--answer", "--answers"]),
  trash: new Set(["restore", "--older-than", "--confirm"]),
  "worktree-init": new Set(["--path", "--confirm"]),
};
// Selector words a tool reads only as its first argument: create-database runs its plan only with `--plan` first
// (tools/create-database); anywhere else it is a usage error, not the plan.
const FIRST_ONLY: Record<string, Set<string>> = {
  "create-database": new Set(["--plan"]),
};
// A variable bash expands inside double quotes to exactly one word: `$name` or `${name}`.
const QUOTED_VARIABLE = /^\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})/;
// What substitutions() leaves of `$(...)` and backticks, alone or inside a quoted word.
const SUBSTITUTED = /(^|\s)_(\s|$)/;
// Wrappers that do not pass their command's words as written: watch joins them for `sh -c` (see WATCH), xargs adds its
// input (see XARGS).
const REREADING_WRAPPERS = new Set(["watch", "xargs"]);

/**
 * Where the session runs, from the extension: its cwd, the home directory and a file check.
 * `settingFile` names the file that holds [tooling].agent_destructive a bash write reaches: called
 * with the write target's absolute path, or null when the text does not tell it, and the word as
 * written; it returns the file to name in the dialog, or null when the target is not such a file.
 * Without it, no write is an ask command.
 */
export interface GuardContext {
  cwd: string;
  home: string;
  exists(path: string): boolean;
  /**
   * realpathSync: the real path of an existing path; throws when it does not exist. With it, a tool script word whose
   * path is not in an oasis tree also counts when its real path is (a project's `tools` linked to the installed
   * bundle, v0.25.0 S10). Default: links are not followed. A failure for a missing path (error code ENOENT, or
   * ENOTDIR: a component is no directory) means no oasis script; any other (EACCES, ELOOP, no code) counts as one
   * (T11: fail closed).
   */
  realpath?(path: string): string;
  settingFile?(path: string | null, word: string): string | null;
}

/**
 * How a bash command changes the shell's directory, as far as the guard follows it (v0.24.0 S7, for
 * OASIS_SCRATCH_ALLOW), its nested lines (`bash -c`, eval, substitutions) included. `followed` is false when a
 * line with cd, pushd, popd or a change the text does not tell (eval, `builtin cd`) also has a subshell, group,
 * pipe, `||` or bare `&`, or a cd, pushd or popd that is not its segment's first word or not followed directly by
 * `&&`: then a later command may run in another directory than the tracked one. `targets` are the cd and pushd
 * targets as resolved (null when not known); `searched`: one of them is a relative name bash may look up in CDPATH.
 */
export interface DirectoryChanges {
  followed: boolean;
  targets: (string | null)[];
  searched: boolean;
}

/**
 * The session context and the directory the next command runs in (null when unknown). `unsure`: the
 * command is in a substitution of a line that changes directory, so `dir` may not be where it runs.
 * `trace` collects the line's directory changes (DirectoryChanges).
 */
interface Where {
  context: GuardContext;
  dir: string | null;
  unsure?: boolean;
  trace?: DirectoryChanges;
}
// The entry point (v0.21.0 S6: only this name).
const ENTRY_POINTS = new Set(["oasis"]);
// The installed bundle's tools directory.
const BUNDLE_TOOLS = ["skills/oasis/tools"];
const SHELLS = new Set(["bash", "sh", "zsh", "dash"]);
// Programs that run what they read from a heredoc; its body is then classified as commands.
const HEREDOC_SHELLS = new Set([...SHELLS, "ksh", "mksh", "ash", "fish", "csh", "tcsh"]);
const HEREDOC_READERS = new Set([...HEREDOC_SHELLS, "source", ".", "eval", "ssh", "su"]);
const HELP_FLAGS = new Set(["--help", "-h"]);
// A word that starts like a redirection (also when quoted: see parseSegments for the ones bash makes).
const REDIRECTION = /^(?:\d*|&)[<>]/;
// A redirection operator at the start of a word, with its descriptor (`2>`) or `&` (`&>`, `&>>`); its target is
// the rest of the word or, when nothing follows it, the next word.
const OPERATOR = /^(?:\d*|&)(?:<<<|<<-|<<|<>|<&|<|>>|>\||>&|>)/;
// A redirection being written: a descriptor, `&`, and the operator's characters so far.
const OPERATOR_PREFIX = /^(?:\d*|&)[<>]*$/;
// A path bash passes as written: no expansion, substitution or glob.
const LITERAL_PATH = /^\/[A-Za-z0-9_.\/-]*$/;
const ASSIGNMENT = /^[A-Za-z_][A-Za-z0-9_]*=/;
// Reserved words that precede a command inside compound commands.
const KEYWORDS = new Set(["if", "then", "else", "elif", "while", "until", "do", "!"]);
// A short-option cluster that includes -c, e.g. -c, -lc, -ec.
const SHELL_COMMAND_FLAG = /^-[A-Za-z]*c[A-Za-z]*$/;
// Wrappers that run the next word as the command, with options that take a value.
const WRAPPERS: Record<string, Set<string>> = {
  sudo: new Set(["-u", "-g", "-h", "-p", "-C", "-D", "-U", "--user", "--group", "--chdir"]),
  env: new Set(["-u", "-C", "--unset", "--chdir"]),
  time: new Set(),
  nohup: new Set(),
  exec: new Set(["-a"]),
  command: new Set(),
  nice: new Set(["-n"]),
  timeout: new Set(["-s", "-k", "--signal", "--kill-after"]),
  setsid: new Set(),
  stdbuf: new Set(["-i", "-o", "-e"]),
  ionice: new Set(["-c", "-n", "-p"]),
  doas: new Set(["-u", "-C"]),
};
/**
 * The options of a wrapper parsed as getopt parses them (v0.25.0 T11): short options grouped in one word (`-0n 2`), a
 * long option or its unique prefix (`--arg` for `--arg-file`), with `=<value>` or, when its value is `required`, the
 * next word; an `optional` value only in the same word. The first word that is no option (or the one after `--`) is
 * the command.
 */
type OptionValue = "none" | "required" | "optional";
interface GetoptSpec {
  short: Record<string, OptionValue>;
  long: Record<string, OptionValue>;
}
// GNU findutils xargs (`xargs --help`; checked with xargs 4.11: `--max-lines 1` and `-l 1` run `1`, `--arg 0` reads
// the file `0`). `-I`, `-i` and `--replace` name the replace string, `-a`/`--arg-file` the file it reads words from.
const XARGS: GetoptSpec = {
  short: {
    "0": "none", a: "required", d: "required", E: "required", e: "optional", I: "required", i: "optional",
    L: "required", l: "optional", n: "required", o: "none", P: "required", p: "none", r: "none", s: "required",
    t: "none", x: "none",
  },
  long: {
    null: "none", "arg-file": "required", delimiter: "required", eof: "optional", replace: "optional",
    "max-lines": "optional", "max-args": "required", "open-tty": "none", interactive: "none",
    "no-run-if-empty": "none", "max-chars": "required", verbose: "none", "show-limits": "none", exit: "none",
    "max-procs": "required", "process-slot-var": "required", version: "none", help: "none",
  },
};
// procps-ng watch (`watch --help`): `-d`/`--differences` take no next word (`[=permanent]`); `-x`/`--exec` runs the
// command's words as they are instead of joining them for `sh -c`.
const WATCH: GetoptSpec = {
  short: {
    b: "none", c: "none", C: "none", d: "optional", e: "none", f: "none", g: "none", h: "none", q: "required",
    n: "required", p: "none", r: "none", s: "required", t: "none", w: "none", v: "none", x: "none",
  },
  long: {
    beep: "none", color: "none", "no-color": "none", differences: "optional", errexit: "none", follow: "none",
    chgexit: "none", equexit: "required", interval: "required", precise: "none", "no-rerun": "none",
    shotsdir: "required", "no-title": "none", "no-wrap": "none", exec: "none", help: "none", version: "none",
  },
};
const GETOPT_WRAPPERS: Record<string, GetoptSpec> = { xargs: XARGS, watch: WATCH };

/**
 * A getopt wrapper's options from words[index + 1] (GetoptSpec): the index of its command and each option it read,
 * by its short letter or long name, with its value ("" for none).
 */
function getoptOptions(words: string[], index: number, spec: GetoptSpec): { next: number; options: [string, string][] } {
  const options: [string, string][] = [];
  let i = index + 1;
  while (i < words.length && words[i].startsWith("-") && words[i] !== "-") {
    const word = words[i++];
    if (word === "--") break;
    if (word.startsWith("--")) {
      const equals = word.indexOf("=");
      const given = equals < 0 ? word.slice(2) : word.slice(2, equals);
      const names = Object.keys(spec.long);
      const name = names.includes(given) ? given : names.filter((long) => long.startsWith(given)).length === 1
        ? names.find((long) => long.startsWith(given))! : given;
      const kind = spec.long[name] ?? "none";
      if (equals >= 0) options.push([name, word.slice(equals + 1)]);
      else if (kind === "required") options.push([name, words[i++] ?? ""]);
      else options.push([name, ""]);
      continue;
    }
    for (let k = 1; k < word.length; k++) {
      const kind = spec.short[word[k]] ?? "none";
      if (kind === "none") {
        options.push([word[k], ""]);
        continue;
      }
      const rest = word.slice(k + 1);
      options.push([word[k], rest === "" && kind === "required" ? words[i++] ?? "" : rest]);
      break;
    }
  }
  return { next: i, options };
}

/** The replace string of xargs's options (`-I R`, `-i[R]`, `--replace[=R]`; `{}` without one), or null without them. */
function replaceString(options: [string, string][]): string | null {
  let found: string | null = null;
  for (const [name, value] of options) {
    if (name === "I") found = value;
    else if (name === "i" || name === "replace") found = value === "" ? "{}" : value;
  }
  return found === "" ? null : found;
}
// What a word xargs replaces holds instead of its replace string: an expansion, so the word is not literal. xargs puts
// the same input in each place, and the word stays one argument (see replacedCommands).
const REPLACED = "${xargs}";

/**
 * T8: the oasis commands a word xargs replaces (REPLACED) may be: those its literal parts fit with the same text in each
 * place of its replace string (`${xargs}tatu${xargs}` only `status`); null when it has another expansion.
 */
function replacedCommands(word: string): string[] | null {
  const parts = word.split(REPLACED);
  if (parts.some((part) => NOT_LITERAL.test(part) || SUBSTITUTED.test(part))) return null;
  const source = parts.map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .reduce((text, part, k) => (k === 0 ? part : `${text}${k === 1 ? "(.*)" : "\\1"}${part}`), "");
  const pattern = new RegExp(`^${source}$`);
  return [...COMMANDS].filter((command) => pattern.test(command));
}

// The wrapper options that run the command in another directory (`env -C <dir>`, `sudo -D <dir>`).
const CHANGE_DIRECTORY_OPTIONS: Record<string, { short: string; long: string }> = {
  env: { short: "-C", long: "--chdir" },
  sudo: { short: "-D", long: "--chdir" },
};
const DOCKER_VALUE_OPTIONS = new Set([
  "-f", "--file", "-p", "--project-name", "--project-directory", "--env-file", "--profile",
  "-u", "--user", "-w", "--workdir", "-e", "--env", "--index",
]);
const PYTHON_VALUE_OPTIONS = new Set(["-X", "-W", "-c", "-m"]);

function basename(word: string): string {
  return word.slice(word.lastIndexOf("/") + 1);
}

/** The absolute path a word names, or null when it depends on expansion or an unknown directory. */
function literalPath(word: string, where: Where): string | null {
  if (word === "_" || NOT_LITERAL.test(word)) return null;
  let path = word;
  if (path === "~" || path.startsWith("~/")) path = where.context.home + path.slice(1);
  else if (path.startsWith("~")) return null; // ~user
  if (!path.startsWith("/")) {
    if (where.dir === null) return null;
    path = posix.join(where.dir, path);
  }
  return posix.normalize(path);
}

/** Whether dir holds an oasis tree: the `oasis` entry point and `tools/actions.py`. */
function oasisTree(dir: string, context: GuardContext): boolean {
  return context.exists(posix.join(dir, "oasis")) && context.exists(posix.join(dir, "tools/actions.py"));
}

function insideOasisTree(dir: string, context: GuardContext): boolean {
  for (let current = posix.normalize(dir); ; current = posix.dirname(current)) {
    if (oasisTree(current, context)) return true;
    if (current === posix.dirname(current)) return false;
  }
}

/** Whether a word ends in `<directory>/<its name>`, or is exactly that. */
function spelledIn(word: string, directory: string): boolean {
  const tail = `${directory}/${basename(word)}`;
  return word === tail || word.endsWith(`/${tail}`);
}

/**
 * Whether a word names one of oasis's tool scripts `names` (the menu's `menu` or `actions.py`, or
 * an ask command's). Resolved to a file, it must sit in a `tools` directory whose parent is an
 * oasis tree. When its path is unknown (expansion, an unknown `cd` target), it counts when spelled
 * like the installed bundle (`.../skills/oasis/tools/menu`) or, spelled `tools/<name>`, when the
 * session works inside an oasis tree. Without a context, only the installed bundle's spelling counts.
 */
function oasisScript(word: string, names: Set<string>, where: Where | undefined): boolean {
  if (!names.has(basename(word))) return false;
  // The installed bundle's spelling counts from anywhere, as before the session context,
  // also when the rest of the path is an expansion (`$HOME/...`, `${HOME}/...`).
  const bundled = BUNDLE_TOOLS.some((directory) => spelledIn(word, directory));
  if (bundled || !where) return bundled;
  const path = literalPath(word, where);
  if (path === null) return spelledIn(word, "tools") && insideOasisTree(where.context.cwd, where.context);
  if (inOasisTools(path, where.context)) return true;
  // v0.25.0 S10: a link (the script, or a directory on its path) that reaches an oasis tree's tools.
  if (!where.context.realpath) return false;
  let real: string;
  try {
    real = posix.normalize(where.context.realpath(path));
  } catch (error) {
    // v0.25.0 T11: only a missing path is no script; a link the guard cannot resolve may reach oasis's tools.
    const code = (error as { code?: unknown } | null)?.code;
    return code !== "ENOENT" && code !== "ENOTDIR";
  }
  return real !== path && (BUNDLE_TOOLS.some((directory) => spelledIn(real, directory)) || inOasisTools(real, where.context));
}

/** Whether an absolute path is a file of an oasis tree's `tools` directory. */
function inOasisTools(path: string, context: GuardContext): boolean {
  const tools = posix.dirname(path);
  return posix.basename(tools) === "tools" && oasisTree(posix.dirname(tools), context);
}

function menuScript(word: string, where: Where | undefined): boolean {
  return oasisScript(word, MENU_NAMES, where);
}

/**
 * The directory after a `cd`/`pushd` segment: the literal target resolved from the current one,
 * home without a target, null (unknown) for `-`, `+N` or anything expanded.
 */
function changedDirectory(args: string[], where: Where): string | null {
  const target = changeTarget(args);
  if (target === undefined) return where.context.home;
  if (target === "-" || /^[+-]\d+$/.test(target)) return null;
  return literalPath(target, where);
}
/** The target word of a `cd`/`pushd` segment's arguments (after its options and `--`), undefined without one. */
function changeTarget(args: string[]): string | undefined {
  const rest = args.filter((word) => !REDIRECTION.test(word));
  let i = 0;
  while (i < rest.length && /^-[LPe@]+$/.test(rest[i])) i++;
  if (rest[i] === "--") i++;
  return rest[i];
}

/** Whether bash may look a cd target up in CDPATH: a relative name whose first component is not `.` or `..`. */
function searchedTarget(target: string | undefined): boolean {
  return target !== undefined && !/^(?:[/~]|\.\.?(?:\/|$))/.test(target);
}

/**
 * Whether a `#` at `index` starts a comment: at the start of a word, which an escaped character
 * (`a\ #b`, with the escaped one at `escapedAt`) does not begin.
 */
function startsComment(text: string, index: number, escapedAt: number): boolean {
  return index === 0 || (escapedAt !== index - 1 && /[\s;&|(]/.test(text[index - 1]));
}

/**
 * Pull out $(...), `...` and (v0.25.0 T11) <(...) and >(...) bodies so they are classified as commands too. With
 * `quotes`, text inside single quotes is left alone, as bash does; heredoc bodies pass `quotes = false`, because
 * quotes are literal there (and bash runs no process substitution in them). `processes`: a process substitution was
 * pulled out (its parentheses no longer reach followable, which reads them as a subshell, so findingsIn does).
 */
function substitutions(command: string, quotes = true): { outer: string; inner: string[]; processes: boolean } {
  const inner: string[] = [];
  let processes = false;
  let outer = "";
  let inDouble = false;
  let escapedAt = -1;
  for (let i = 0; i < command.length; i++) {
    const c = command[i];
    if (quotes && c === "\\" && i + 1 < command.length) {
      outer += c + command[++i];
      escapedAt = i;
    } else if (quotes && !inDouble && c === "#" && startsComment(command, i, escapedAt)) {
      // A comment runs to the end of the line; quotes inside it mean nothing.
      const end = command.indexOf("\n", i);
      i = (end < 0 ? command.length : end) - 1;
    } else if (quotes && !inDouble && c === "$" && command[i + 1] === "'") {
      // ANSI-C quoting: $'...' with backslash escapes.
      let j = i + 2;
      while (j < command.length && command[j] !== "'") j += command[j] === "\\" ? 2 : 1;
      outer += command.slice(i, j + 1);
      i = j;
    } else if (quotes && c === '"') {
      inDouble = !inDouble;
      outer += c;
    } else if (quotes && c === "'" && !inDouble) {
      const end = command.indexOf("'", i + 1);
      const stop = end < 0 ? command.length - 1 : end;
      outer += command.slice(i, stop + 1);
      i = stop;
    } else if (
      quotes && !inDouble && (c === "<" || c === ">") && command[i + 1] === "(" && !/[<>&]/.test(command[i - 1] ?? "")
    ) {
      // v0.25.0 T11: a process substitution, `<(...)` or `>(...)`, runs its body as `$(...)` does, and bash passes a
      // path in its place (`/dev/fd/63`): a word of the command it is in (`xargs -a <(...) oasis ...` is xargs's).
      i = pullBody(command, i + 2, inner);
      outer += " _ ";
      processes = true;
    } else if (c === "$" && command[i + 1] === "(") {
      i = pullBody(command, i + 2, inner);
      outer += " _ ";
    } else if (c === "`") {
      const end = command.indexOf("`", i + 1);
      const stop = end < 0 ? command.length : end;
      inner.push(command.slice(i + 1, stop));
      outer += " _ ";
      i = stop;
    } else {
      outer += c;
    }
  }
  return { outer, inner, processes };
}

/**
 * T8: pull the body of a `$(`, `<(` or `>(` that starts at `from` into `inner` and return the index of its `)`. A body
 * that does not close keeps the rest of the text (fail closed: its commands are still classified).
 */
function pullBody(text: string, from: number, inner: string[]): number {
  const end = closingParenthesis(text, from);
  inner.push(text.slice(from, end < 0 ? text.length : end));
  return end < 0 ? text.length : end;
}

/**
 * T8: the index of the `)` that closes a body starting at `from`, read as bash reads it (single and double quotes,
 * `$'...'`, backslash escapes, comments, nested parentheses and `$(...)`), or -1 when the text does not close it.
 */
function closingParenthesis(text: string, from: number): number {
  let depth = 1;
  let escapedAt = -1;
  for (let i = from; i < text.length; i++) {
    const c = text[i];
    if (c === "\\") escapedAt = ++i;
    else if (c === "$" && text[i + 1] === "'") {
      for (i += 2; i < text.length && text[i] !== "'"; i++) if (text[i] === "\\") i++;
    } else if (c === "'") i = text.indexOf("'", i + 1);
    else if (c === '"') {
      for (i++; i >= 0 && i < text.length && text[i] !== '"'; i++) {
        if (text[i] === "\\") i++;
        else if (text[i] === "$" && text[i + 1] === "(") i = closingParenthesis(text, i + 2) - 1;
      }
    } else if (c === "#" && startsComment(text, i, escapedAt)) i = text.indexOf("\n", i);
    else if (c === "(") depth++;
    else if (c === ")" && --depth === 0) return i;
    if (i < 0 || i >= text.length) return -1;
  }
  return -1;
}

interface Heredoc {
  delimiter: string;
  stripTabs: boolean;
  quoted: boolean;
}

/** The heredocs a line opens, ignoring `<<` inside quotes and here-strings (`<<<`). */
function heredocsOpened(line: string): Heredoc[] {
  const found: Heredoc[] = [];
  let quote = "";
  let escapedAt = -1;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (quote) {
      if (c === quote) quote = "";
      else if (c === "\\" && quote === '"') i++;
    } else if (c === "'" || c === '"') {
      quote = c;
    } else if (c === "\\") {
      escapedAt = ++i;
    } else if (c === "#" && startsComment(line, i, escapedAt)) {
      break; // the rest of the line is a comment
    } else if (c === "<" && line[i + 1] === "<" && line[i + 2] !== "<" && line[i - 1] !== "<") {
      const match = /^<<(-?)\s*(\\?)(['"]?)([A-Za-z_][A-Za-z0-9_]*)\3/.exec(line.slice(i));
      if (match) {
        found.push({ delimiter: match[4], stripTabs: match[1] === "-", quoted: Boolean(match[2] || match[3]) });
        i += match[0].length - 1;
      }
    }
  }
  return found;
}

/**
 * Whether a command on the heredoc's opening line runs what it reads (`bash <<EOF`,
 * `cat <<EOF | sh`, `docker exec db sh <<EOF`). Only words in command position count, so
 * `git add . && git commit -F - <<EOF` does not. A shell name counts as any whole word, since
 * wrappers this guard does not know also run it (`kubectl exec pod -- sh <<EOF`). Any command on
 * the line counts, not only the one the heredoc is attached to: the check errs towards
 * classifying the body.
 */
function readsCommands(opener: string): boolean {
  return parseSegments(opener).some((segment) => {
    // Redirections are not part of the command (`bash<<EOF`, `2>/dev/null bash <<EOF`).
    const words = commandWords(segment);
    if (words.some((word) => HEREDOC_SHELLS.has(basename(word)))) return true;
    let i = 0;
    for (;;) {
      while (i < words.length && (ASSIGNMENT.test(words[i]) || KEYWORDS.has(words[i]))) i++;
      if (i >= words.length) return false;
      // xargs runs its input lines as arguments of any command, or as the command itself.
      if (basename(words[i]) === "xargs") return true;
      const next = unwrap(words, i);
      if (next === undefined) return HEREDOC_READERS.has(basename(words[i]));
      if (next === null) return false;
      i = next;
    }
  });
}

/**
 * Separate heredoc bodies from commands. A body is data unless a command on its opening line runs
 * what it reads (see readsCommands): then it stays in `text` and is classified as commands. The
 * opening line includes the lines it continues and the lines that continue it (`\` + newline;
 * the body starts after them) and, after a trailing `|`, the line that follows the body. `data` holds the bodies of unquoted heredocs, where bash still
 * runs substitutions. An unterminated heredoc is left as commands.
 */
function heredocs(command: string): { text: string; data: string[]; read: boolean } {
  const lines = command.split("\n");
  const text: string[] = [];
  const data: string[] = [];
  let read = false;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    text.push(line);
    let opener = line;
    for (let k = i - 1; k >= 0 && lines[k].endsWith("\\"); k--) opener = `${lines[k].slice(0, -1)} ${opener}`;
    const opened = heredocsOpened(line);
    // Lines that continue the opening line come before the body.
    while (opened.length > 0 && lines[i].endsWith("\\") && i + 1 < lines.length) {
      opener = `${opener.slice(0, -1)} ${lines[++i]}`;
      text.push(lines[i]);
    }
    for (const heredoc of opened) {
      const matches = (candidate: string) =>
        (heredoc.stripTabs ? candidate.replace(/^\t+/, "") : candidate) === heredoc.delimiter;
      const end = lines.findIndex((candidate, index) => index > i && matches(candidate));
      if (end < 0) break;
      const body = lines.slice(i + 1, end);
      const piped = /\|\s*$/.test(opener) ? ` ${lines[end + 1] ?? ""}` : "";
      if (readsCommands(opener + piped)) {
        text.push(...body);
        read = true;
      } else if (!heredoc.quoted) data.push(body.join("\n"));
      i = end;
    }
  }
  return { text: text.join("\n"), data, read };
}

/**
 * A simple command's words, and the indexes of the words that are redirections bash makes: an operator
 * written without quotes or escapes, with its target in the word or, when nothing follows the operator,
 * in the next word.
 */
interface Segment {
  words: string[];
  /** Each word as written, its quotes and escapes included (see quotedWord). */
  raws: string[];
  redirections: Set<number>;
  /**
   * The control operators before and after it, as written up to the previous and next segment (or the line's start
   * and end): `&&`, `;`, `|`, `(`, a line break, ...; blanks between two operators kept as one space (`& &`).
   */
  before: string;
  after: string;
}

// What ends a word: a blank or a metacharacter (or the end of the text).
const WORD_END = /^[\s;&|()<>]?$/;
// Reserved words that end a compound command, after which `}` closes a group (`{ for ...; done }`).
const CLOSERS = new Set(["done", "fi", "esac"]);

/**
 * Split into simple commands, honoring quotes and control operators. As bash does, an unquoted `<` or
 * `>` starts a redirection word also inside a word (`--json>out`), and `&` or `|` right after its
 * operator belongs to it (`2>&1`, `>&2`, `&>out`, `>|out`) instead of ending the command. `{` and `}` are group
 * syntax only as words of their own: `{` followed by a blank (or a metacharacter), `}` where a command starts
 * (after `;`, a line break, `)` or `done`). Anywhere else they belong to the word (v0.24.0 S8 F4 verify), so a
 * brace expansion (`--apply{,}`, `{--confirm,/p}`, `{1..3}`) and `${name}` stay one word that is not literal. A
 * backslash-newline outside single quotes is a line continuation bash removes (v0.25.0 S10).
 */
function parseSegments(command: string): Segment[] {
  const result: Segment[] = [];
  let words: string[] = [];
  let raws: string[] = [];
  let redirections = new Set<number>();
  let word = "";
  let raw = "";
  let inWord = false;
  // How many leading characters of the word were written without quotes or escapes.
  let plain = 0;
  // The control operators since the last segment.
  let operators = "";
  const endWord = () => {
    if (inWord) {
      const operator = OPERATOR.exec(word);
      if (operator && operator[0].length <= plain) redirections.add(words.length);
      words.push(word);
      raws.push(raw);
    }
    word = "";
    raw = "";
    inWord = false;
    plain = 0;
  };
  const endSegment = () => {
    endWord();
    if (words.length) {
      if (result.length) result[result.length - 1].after = operators;
      result.push({ words, raws, redirections, before: operators, after: "" });
      operators = "";
    }
    words = [];
    raws = [];
    redirections = new Set();
  };
  // `source` is the text as written (quotes and escapes included); without it, the text itself.
  const add = (text: string, quoted: boolean, source = text) => {
    if (!quoted && plain === word.length) plain += text.length;
    word += text;
    raw += source;
    inWord = true;
  };
  // Whether the word so far is an unquoted redirection operator being written (or a descriptor before one).
  const operatorSoFar = () => plain === word.length && OPERATOR_PREFIX.test(word);
  for (let i = 0; i < command.length; i++) {
    const c = command[i];
    if (c === "'") {
      const end = command.indexOf(c, i + 1);
      const stop = end < 0 ? command.length : end;
      add(command.slice(i + 1, stop), true, command.slice(i, stop + 1));
      i = stop;
    } else if (c === '"') {
      // Inside double quotes a backslash escapes `"`, `\`, `$`, a backtick and a newline, as in bash (T8: an escaped
      // quote does not end the string); before any other character it stays. v0.25.0 S10: a backslash-newline is
      // removed; T11: after an escaped backslash a newline stays.
      let text = "";
      let j = i + 1;
      for (; j < command.length && command[j] !== '"'; j++) {
        if (command[j] === "\\" && j + 1 < command.length && '"\\$`\n'.includes(command[j + 1])) {
          if (command[++j] !== "\n") text += command[j];
        } else text += command[j];
      }
      add(text, true, command.slice(i, j + 1));
      i = j;
    } else if (c === "\\" && command[i + 1] === "\n") {
      // v0.25.0 S10: a line continuation: bash removes it, so the words around it are one line (and one word when it
      // splits one).
      i++;
    } else if (c === "\\" && i + 1 < command.length) {
      add(command[++i], true, `\\${command[i]}`);
    } else if (c === "<" || c === ">") {
      if (!operatorSoFar()) endWord();
      add(c, false);
    } else if (c === "&" && inWord && operatorSoFar() && /[<>]$/.test(word)) {
      add(c, false); // `>&`, `<&`
    } else if (c === "&" && command[i + 1] === ">" && command[i - 1] !== "&") {
      endWord();
      add(c, false); // `&>`, `&>>`
    } else if (c === "|" && inWord && plain === word.length && /^\d*>$/.test(word)) {
      add(c, false); // `>|`
    } else if (
      ";&|\n()".includes(c) ||
      (c === "{" && !inWord && WORD_END.test(command[i + 1] ?? "")) ||
      (c === "}" && !inWord && (words.length === 0 || (words.length === 1 && CLOSERS.has(words[0]))) &&
        WORD_END.test(command[i + 1] ?? ""))
    ) {
      endSegment();
      operators += c;
    } else if (c === " " || c === "\t") {
      endWord();
      if (words.length === 0 && operators && !operators.endsWith(" ")) operators += " ";
    } else {
      add(c, false);
    }
  }
  endSegment();
  if (result.length) result[result.length - 1].after = operators;
  return result;
}

/** Split into simple commands (word lists), redirections included (see parseSegments). */
function segments(command: string): string[][] {
  return parseSegments(command).map((segment) => segment.words);
}

/** The indexes of a simple command's words that are not redirections or their targets. */
function commandIndexes(segment: Segment): number[] {
  const kept: number[] = [];
  for (let k = 0; k < segment.words.length; k++) {
    const word = segment.words[k];
    if (!segment.redirections.has(k)) kept.push(k);
    else if (OPERATOR.exec(word)![0].length === word.length) k++; // its target is the next word
  }
  return kept;
}

/** A simple command's words without its redirections and their targets: what bash passes to the command. */
function commandWords(segment: Segment): string[] {
  return commandIndexes(segment).map((k) => segment.words[k]);
}

/** The same words as written (Segment raws). */
function commandRaws(segment: Segment): string[] {
  return commandIndexes(segment).map((k) => segment.raws[k]);
}

function skipOptions(words: string[], index: number, valueOptions: Set<string>): number {
  while (index < words.length && words[index].startsWith("-")) {
    const option = words[index];
    index += valueOptions.has(option) && !option.includes("=") ? 2 : 1;
  }
  return index;
}

/**
 * Whether a word is the entry point's --project option without its value: argparse also takes an
 * unambiguous prefix of it (`--p` to `--project`; its other option is --help).
 */
function projectOption(word: string): boolean {
  return word.length >= 3 && "--project".startsWith(word);
}

/** Whether a word is the entry point's --help as argparse takes it: `-h`, or a prefix of `--help` from `--h`. */
function helpOption(word: string): boolean {
  return word === "-h" || (word.length >= 3 && "--help".startsWith(word));
}

/**
 * The entry point's options before its command: the index of the command (the first word after
 * them; --project and its prefixes take a value, `--project=<dir>` holds it), the --project value
 * argparse keeps (the last one given), undefined without one, and whether an option the entry point
 * does not have came before the command (`unknown`: argparse refuses that line, and which word it
 * would run is not known from the text).
 */
function entryPointOptions(
  words: string[], index: number,
): { command: number; project?: string; joined: boolean; unknown: boolean } {
  let i = index + 1;
  let project: string | undefined;
  let joined = false;
  let unknown = false;
  while (i < words.length && words[i].startsWith("-")) {
    const word = words[i];
    const equals = word.indexOf("=");
    if (equals > 0 && projectOption(word.slice(0, equals))) {
      project = word.slice(equals + 1);
      joined = true;
      i += 1;
    } else if (projectOption(word)) {
      project = words[i + 1];
      joined = false;
      i += 2;
    } else {
      if (word !== "--" && !helpOption(word)) unknown = true;
      i += 1;
    }
  }
  return { command: i, project, joined, unknown };
}

/**
 * The strictest row of any oasis command word among an entry point's words (its options and
 * arguments), or null without one: what a line runs when its command word is not known.
 */
function strictestPresent(words: string[]): PolicyEntry | null {
  let found: PolicyEntry | null = null;
  for (const word of words) {
    const entry = COMMANDS.has(word) ? operationOf(word, [], false) : null;
    if (entry) found = found ? stricter(found, entry) : entry;
  }
  return found;
}

/** Whether the arguments only ask for help: one help flag, redirections aside. */
function onlyHelp(args: string[]): boolean {
  const rest = args.filter((word) => !REDIRECTION.test(word));
  return rest.length === 1 && HELP_FLAGS.has(rest[0]);
}

/**
 * Whether every argument is literal: none can expand to another option. Redirections aside. A substitution inside
 * double quotes (`"$(...)"`, left as ` _ `) is not literal either (v0.24.0 S8 F4).
 */
function literalArguments(args: string[]): boolean {
  return args.filter((word) => !REDIRECTION.test(word)).every((word) => !SUBSTITUTED.test(word) && !NOT_LITERAL.test(word));
}

/**
 * How bash expands a word that is not literal, from the word as written (v0.24.0 S8 F4): `prefix` is its literal
 * text before the first expansion and `expanded` whether it has one. Null unless bash passes it as exactly one word
 * with no substitution, glob or other expansion: each `$` is a `$name` or `${name}` inside double quotes
 * (QUOTED_VARIABLE; not `$@`, `$1`, `${x:-y}` or `${a[@]}`), nothing unquoted may expand (`$`, a glob, braces, a
 * backslash) and no backslash or backtick is inside double quotes. Single-quoted text is literal.
 */
function quotedWord(raw: string, word: string): { prefix: string; expanded: boolean } | null {
  if (SUBSTITUTED.test(word)) return null;
  let prefix = "";
  let expanded = false;
  let quote = "";
  for (let i = 0; i < raw.length; i++) {
    const c = raw[i];
    if (quote === "'") {
      if (c === "'") quote = "";
      else if (!expanded) prefix += c;
    } else if (quote === '"') {
      if (c === '"') quote = "";
      else if (c === "\\" || c === "`") return null;
      else if (c === "$") {
        const variable = QUOTED_VARIABLE.exec(raw.slice(i));
        if (!variable) return null;
        expanded = true;
        i += variable[0].length - 1;
      } else if (!expanded) prefix += c;
    } else if (c === "'" || c === '"') {
      quote = c;
    } else if (NOT_LITERAL.test(c)) {
      return null;
    } else if (!expanded) {
      prefix += c;
    }
  }
  return quote ? null : { prefix, expanded };
}

/**
 * The words an oasis command reads as selectors (`raws` as written), when its arguments that are not literal cannot
 * change which row of the policy table it runs (v0.24.0 S8 F4); null otherwise. Each such argument is one word bash
 * passes as written (quotedWord), and the command cannot read it as an option: the value of the option before it
 * (VALUE_OPTIONS, each tool's parser takes the next word whatever it is), an option of VALUE_OPTIONS written with its
 * value (`--answers="$f"`), or a word that starts with a literal character other than `-` (`"cc_dev_$x"`). The rows
 * differ only by options, so such a word cannot select another one. The selectors are the other words, read as the
 * tool's parser reads them (review R3-001): without the values of VALUE_OPTIONS, whatever they look like (`--answer
 * --dry-run`: `--dry-run` is a value), and without a FIRST_ONLY word that is not first (`create-database library x
 * --plan`). Lines whose words bash reads again (eval, `sh -c`, a heredoc a shell reads, watch, xargs) never get here
 * (findingsIn `once`).
 */
function quietSelectors(tool: string, args: string[], raws: string[]): string[] | null {
  const values = VALUE_OPTIONS[tool] ?? new Set<string>();
  const first = FIRST_ONLY[tool] ?? new Set<string>();
  const selectors: string[] = [];
  let value = false;
  for (let k = 0; k < args.length; k++) {
    const word = args[k];
    const taken = value;
    value = false;
    const literal = !SUBSTITUTED.test(word) && !NOT_LITERAL.test(word);
    const shape = literal ? { prefix: word, expanded: false } : quotedWord(raws[k], word);
    if (shape === null) return null;
    // The option's value, whatever it is.
    if (taken) continue;
    if (!shape.expanded) {
      // Literal (single quotes keep `$` literal): what the command reads, as without quotes.
      if (values.has(word)) value = true;
      else if (k === 0 || !first.has(word)) selectors.push(word);
      continue;
    }
    if (shape.prefix === "") return null;
    // v0.25.0 S10: a word whose literal start may complete to a word of a row (`e"$x"` may be `empty`) may select it.
    if (rowWords(tool).some((row) => row.startsWith(shape.prefix))) return null;
    if (shape.prefix.startsWith("-")) {
      const equals = shape.prefix.indexOf("=");
      if (equals < 0 || !values.has(shape.prefix.slice(0, equals))) return null;
    }
  }
  return selectors;
}

/**
 * The oasis command a script word runs, or null: worktree-init's scripts anywhere, the menu's and
 * every other tool script's only when they are an oasis tree's or
 * spelled like the installed bundle (see oasisScript), since the names are common.
 */
function scriptCommand(word: string, where: Where | undefined): string | null {
  const name = basename(word);
  if (WORKTREE_INIT_SCRIPTS.has(name)) return WORKTREE_INIT;
  if (CREATE_DATABASE_SCRIPTS.has(name)) return CREATE_DATABASE;
  if (menuScript(word, where)) return MENU;
  if (oasisScript(word, SCRIPT_NAMES, where)) return name === "setup.py" ? "setup" : name;
  return null;
}

/**
 * An ask-tier command, a Tier B operation of the policy table (drop-database, trash empty --confirm,
 * worktree-init, ...; `command` is the operation, or UNNAMED_COMMAND): the user confirms it before it
 * runs (the extension's dialog), unless the project's `[tooling].agent_destructive` says otherwise. A Tier B command
 * whose line cannot carry its `--confirm` is no ask command (lib/policy.ts PLAN_WITHOUT_CONFIRM, v0.25.0 S10).
 * `database` is drop-database's first argument when it is a literal database name, else null (the
 * user could not confirm it).
 */
export type AskAction =
  | ({ command: "drop-database"; database: string | null } & Target)
  | ({ command: string } & Target)
  | { command: "edit"; file: string };

/**
 * The project an ask command names (see targetOf): an absolute path, null when the text does not
 * tell it (an expansion, an unknown directory), absent when the command names none or runs the
 * entry point without --project in the session's own directory (the session's project applies).
 */
export interface Target {
  project?: string | null;
}

// The variable a tool script reads its project root from (tools/oasis_env.sh oasis_variable), when it is not empty.
const ROOT_VARIABLE = "OASIS_PROJECT_ROOT";

/** A target path as written: absolute (normalized), or null when the text does not tell it. */
function targetPath(value: string, where: Where | undefined, tilde: boolean): string | null {
  // ` _ ` is what substitutions() leaves of `$(...)` inside quotes.
  if ((!tilde && value.startsWith("~")) || /(^|\s)_(\s|$)/.test(value)) return null;
  if (where) return literalPath(value, where);
  return LITERAL_PATH.test(value) ? posix.normalize(value) : null;
}

/**
 * The project the ask command at words[index] targets: the entry point's --project value, or the
 * root variable a tool script gets from the assignments before it (`VAR=<dir> tool`, `env VAR=<dir>
 * tool`; the last one counts). Bash expands `~` in an assignment, not in `--project=~`.
 * Without --project the entry point takes the git top level of the directory it runs in (v0.14.0
 * S8): that directory after a literal `cd` or `env -C`, null when it is not known, absent when it is
 * the session's own directory.
 */
function targetOf(words: string[], index: number, where: Where | undefined): Target {
  if (ENTRY_POINTS.has(basename(words[index]))) {
    const { project, joined } = entryPointOptions(words, index);
    if (project !== undefined) return { project: targetPath(project, where, !joined) };
    if (!where) return {};
    if (where.unsure || where.dir === null) return { project: null };
    return where.dir === posix.normalize(where.context.cwd) ? {} : { project: where.dir };
  }
  let value: string | undefined;
  for (const word of words.slice(0, index)) {
    const equals = word.indexOf("=");
    if (ASSIGNMENT.test(word) && word.slice(0, equals) === ROOT_VARIABLE) value = word.slice(equals + 1);
  }
  return value === undefined || value === "" ? {} : { project: targetPath(value, where, true) };
}

/** What a simple command runs: a denied program, or an ask command. */
type Finding = { program: string } | { ask: AskAction };

/**
 * The ask command of an entry point whose command word is not literal (`$C`, `"$C"`, `$(...)`), when no literal
 * command word of the line gives a Tier B or C row (v0.25.0 S10): the word may be any oasis command, so the line takes
 * the strictest row a person can confirm, and the dialog says the line does not name it.
 */
export const UNNAMED_COMMAND = "an oasis command the line does not name";

/**
 * What the oasis command words[index] runs (through an entry point or its tool script) is, by its
 * tier in the policy table (see operationOf): nothing (A), an ask command (B) or a denied program
 * (C, the operation). Asking only for help (`--help` or `-h` as the single argument) runs nothing.
 * `added` (v0.25.0 T11): xargs runs it with words the text does not show after its own (`--confirm`, a row's option or,
 * without a command word, the command itself, `--project` included): its arguments are not literal, help is no longer
 * the only argument, and an entry point without a command word may run any oasis command.
 * A command word that is not literal may expand to `--project <dir> ...` too, which the entry point reads before the
 * command (argparse keeps the last one): its ask names no project the text tells (project null, T11). A command word
 * xargs replaces (T8) is one argument: it is the one command its literal parts fit, no command when none fits (as a
 * literal word no command has), and may be any when several do (replacedCommands).
 */
function toolFinding(words: string[], index: number, where?: Where, raws?: string[], added = false): Finding[] {
  let tool: string | null | undefined;
  let args: string[];
  // The arguments as written, when bash passes them as written (findingsIn `once`).
  let written: string[] | undefined;
  // The entry point's command word is not known from the text: an option it does not have before it,
  // or a word that is not literal or not a command of the table. Then the strictest row of any
  // command word on the line applies (`oasis --x y worktree-init f b` asks), none without one.
  let undetermined = false;
  // The commands a command word xargs replaces may be (replacedCommands), null for any other word.
  let fits: string[] | null = null;
  if (ENTRY_POINTS.has(basename(words[index]))) {
    const { command, unknown } = entryPointOptions(words, index);
    tool = words[command];
    args = words.slice(command + 1);
    written = raws?.slice(command + 1);
    fits = tool?.includes(REPLACED) ? replacedCommands(tool) : null;
    if (fits?.length === 1) tool = fits[0];
    undetermined = tool !== undefined && (unknown || NOT_LITERAL.test(tool) || tool === "_" || !COMMANDS.has(tool));
    if (tool === undefined && added) return [{ ask: { command: UNNAMED_COMMAND, project: null } }];
  } else {
    tool = scriptCommand(words[index], where);
    args = words.slice(index + 1);
    written = raws?.slice(index + 1);
  }
  const rest = args.filter((arg) => !REDIRECTION.test(arg));
  const restWritten = written?.filter((_raw, k) => !REDIRECTION.test(args[k]));
  // create-database's Python scripts have no plan, dry run or help of their own: always its Tier B row.
  const creating = !ENTRY_POINTS.has(basename(words[index])) && CREATE_DATABASE_SCRIPTS.has(basename(words[index]));
  if (!tool || (!undetermined && !creating && !added && onlyHelp(rest))) return [];
  const literal = !added && literalArguments(rest);
  let entry = creating
    ? policyEntry(CREATE_DATABASE)
    : undetermined
    ? strictestPresent(words.slice(index + 1).filter((word) => !REDIRECTION.test(word)))
    : operationOf(tool, rest, literal);
  // v0.25.0 S10: a command word that is not literal may be any command: it asks unless a stricter row decided.
  const unnamed = undetermined && (fits === null || fits.length > 1) &&
    (NOT_LITERAL.test(tool) || SUBSTITUTED.test(tool) || tool === "_");
  if (unnamed && (entry === null || entry.tier === "A")) return [{ ask: { command: UNNAMED_COMMAND, project: null } }];
  // v0.24.0 S8 F4: a Tier A form (`create-database --plan`) with quoted variables the command cannot read as options
  // runs when both its words and the selectors its parser reads (quietSelectors) give a Tier A row; any other reading
  // keeps the strictest row, as before.
  const selectors = !creating && !undetermined && !literal && entry !== null && entry.tier !== "A" && restWritten
    ? quietSelectors(tool, rest, restWritten)
    : null;
  if (selectors) {
    const words = operationOf(tool, rest, true);
    // v0.25.0 S10: `--confirm` is looked for in every argument, also when it is an option the selectors leave out.
    const read = operationOf(tool, selectors, true, rest);
    if (words && read && stricter(words, read).tier === "A") entry = read;
  }
  if (entry === null || entry.tier === "A") return [];
  if (entry.tier === "C") return [{ program: entry.operation }];
  const target: Target = unnamed ? { project: null } : targetOf(words, index, where);
  if (entry.operation === "drop-database") {
    const database = undetermined ? undefined : rest[0];
    return [{ ask: { command: entry.operation, database: database !== undefined && DATABASE_NAME.test(database) ? database : null, ...target } }];
  }
  return [{ ask: { command: entry.operation, ...target } }];
}

// The policy table's operation of a write to a setting file (GuardContext.settingFile).
const EDIT_SETTING = "edit a setting file";

/**
 * The words a simple command writes through redirections (`>`, `>>`, `2>`, `&>`, `&>>`, `>|`, `>&<file>`), with
 * their target in the word or, when bare, in the next word, and the command's other words. `>&2`, `2>&1` and
 * `>&-` duplicate or close a descriptor instead; an input redirection (`<`, `<<`, `<<<`, `<&`, `<>`) reads its
 * target. A word that only looks like a redirection (quoted) counts as one here, which errs towards asking.
 */
function redirections(words: string[]): { targets: string[]; rest: string[] } {
  const targets: string[] = [];
  const rest: string[] = [];
  for (let k = 0; k < words.length; k++) {
    const operator = OPERATOR.exec(words[k]);
    if (!operator) {
      rest.push(words[k]);
      continue;
    }
    let target: string | undefined = words[k].slice(operator[0].length);
    if (target === "") target = words[++k];
    const kind = operator[0].replace(/^(?:\d*|&)/, "");
    if (target === undefined || kind.startsWith("<")) continue;
    if (kind === ">&" && /^(?:\d+-?|-)$/.test(target)) continue;
    targets.push(target);
  }
  return { targets, rest };
}

/** The operands of a command (its words that are not options; all of them after `--`). */
function operands(args: string[]): string[] {
  const end = args.indexOf("--");
  const before = (end < 0 ? args : args.slice(0, end)).filter((word) => !word.startsWith("-"));
  return end < 0 ? before : [...before, ...args.slice(end + 1)];
}

/** The files `tee`, `sed -i`, `mv` and `cp` at words[index] write (as words). */
function writtenFiles(words: string[], index: number): string[] {
  const name = basename(words[index]);
  const args = words.slice(index + 1);
  if (name === "tee") return operands(args);
  if (name === "sed") {
    const inPlace = args.some((word) => /^-[A-Za-z]*i/.test(word) || word.startsWith("--in-place"));
    return inPlace ? operands(args) : [];
  }
  if (name !== "mv" && name !== "cp") return [];
  let target: string | undefined;
  const rest: string[] = [];
  for (let k = 0; k < args.length; k++) {
    const word = args[k];
    if (word === "-t" || word === "--target-directory") target = args[++k];
    else if (word.startsWith("--target-directory=")) target = word.slice("--target-directory=".length);
    else if (/^-t./.test(word)) target = word.slice(2);
    else rest.push(word);
  }
  const files = operands(rest);
  const destination = target ?? files.pop();
  if (destination === undefined) return [];
  // Onto the destination, or into it when it is a directory.
  return [destination, ...files.map((source) => `${destination.replace(/\/+$/, "")}/${basename(source)}`)];
}

/**
 * The setting files (GuardContext.settingFile) one simple command writes: through its
 * redirections, or as `tee`, `sed -i`, `mv` or `cp`, also behind wrappers. `carried` is a target
 * the previous segment's bare redirection left (`>|`: segments() splits at the `|`).
 */
function settingWrites(words: string[], where: Where | undefined, carried: string | undefined): Finding[] {
  const settingFile = where?.context.settingFile;
  if (!where || !settingFile) return [];
  const { targets, rest } = redirections(words);
  if (carried !== undefined) targets.unshift(carried);
  let i = 0;
  for (;;) {
    while (i < rest.length && (ASSIGNMENT.test(rest[i]) || KEYWORDS.has(rest[i]))) i++;
    if (i >= rest.length) break;
    const next = unwrap(rest, i);
    if (next === undefined) targets.push(...writtenFiles(rest, i));
    if (typeof next !== "number") break;
    i = next;
  }
  const found: Finding[] = [];
  for (const word of targets) {
    const file = settingFile(literalPath(word, where), word);
    if (file === null) continue;
    // Tier B in the policy table: the dialog, which agent_destructive = allow never skips (lib/destructive.ts).
    const tier = tierOf(EDIT_SETTING);
    if (tier === "B") found.push({ ask: { command: "edit", file } });
    else if (tier === "C") found.push({ program: EDIT_SETTING });
  }
  return found;
}

/**
 * The index of the command a wrapper at words[index] runs (`sudo -u x cmd`, `docker exec db cmd`):
 * undefined when words[index] is not a wrapper, null when it runs no further command.
 */
function unwrap(words: string[], index: number): number | null | undefined {
  const name = basename(words[index]);
  const getopt = GETOPT_WRAPPERS[name];
  if (getopt) return getoptOptions(words, index, getopt).next;
  const wrapper = WRAPPERS[name];
  if (wrapper) {
    const next = skipOptions(words, index + 1, wrapper);
    return name === "timeout" && next < words.length ? next + 1 : next; // the duration
  }
  if (name !== "docker") return undefined;
  let i = skipOptions(words, index + 1, DOCKER_VALUE_OPTIONS);
  if (words[i] === "compose") i = skipOptions(words, i + 1, DOCKER_VALUE_OPTIONS);
  if (words[i] !== "exec" && words[i] !== "run") return null;
  return skipOptions(words, i + 1, DOCKER_VALUE_OPTIONS) + 1; // the service or container
}

/**
 * The directory the command after a wrapper's options (words[index + 1] to words[next - 1]) runs in:
 * the literal `env -C`/`--chdir` or `sudo -D`/`--chdir` value resolved from where, null when not
 * literal, undefined when the wrapper does not change it.
 */
function wrapperDirectory(words: string[], index: number, next: number, where: Where): string | null | undefined {
  const option = CHANGE_DIRECTORY_OPTIONS[basename(words[index])];
  if (!option) return undefined;
  let value: string | undefined;
  for (let k = index + 1; k < next; k++) {
    const word = words[k];
    if (word === option.short || word === option.long) value = words[++k] ?? "";
    else if (word.startsWith(`${option.long}=`)) value = word.slice(option.long.length + 1);
    else if (word.startsWith(option.short) && !word.startsWith("--")) value = word.slice(option.short.length);
  }
  return value === undefined ? undefined : literalPath(value, where);
}

/**
 * T8: what two readings of one command run, the stricter of each: every deny of either, every ask of either, and an ask
 * both give for the same command at the same place once, with what they disagree on (its database, its project) not
 * known (null).
 */
function bothReadings(first: Finding[], second: Finding[]): Finding[] {
  const same = (one: Finding, other: Finding) => "program" in one
    ? "program" in other && one.program === other.program
    : "ask" in other && one.ask.command === other.ask.command;
  if (first.length === second.length && first.every((found, k) => same(found, second[k]))) {
    return first.map((found, k) => {
      if (!("ask" in found)) return found;
      const one = found.ask as Record<string, unknown>;
      const other = (second[k] as { ask: AskAction }).ask as Record<string, unknown>;
      const ask: Record<string, unknown> = { ...one };
      for (const key of new Set([...Object.keys(one), ...Object.keys(other)])) if (one[key] !== other[key]) ask[key] = null;
      return { ask: ask as AskAction };
    });
  }
  const merged = [...first];
  for (const found of second) {
    if (!merged.some((known) => JSON.stringify(known) === JSON.stringify(found))) merged.push(found);
  }
  return merged;
}

/**
 * What one simple command runs: at most one finding, or the findings of a command it runs (eval, sh -c). `raws`: its
 * words as written, when bash passes them as written (see quietSelectors); text bash reads again (eval, sh -c, watch,
 * xargs, find -exec) goes without them. `added` and `from`: the command at words[from] runs under xargs (see the xargs
 * branch).
 */
function classifySegment(words: string[], start?: Where, raws?: string[], added = false, from = 0): Finding[] {
  let where = start;
  let written = raws;
  // `added` (v0.25.0 T11): xargs runs the command with words it reads elsewhere (see toolFinding `added`).
  let i = from;
  for (;;) {
    while (i < words.length && (ASSIGNMENT.test(words[i]) || KEYWORDS.has(words[i]))) i++;
    if (i >= words.length) return [];
    const name = basename(words[i]);
    // `command -v/-V` only looks the program up.
    if (name === "command" && words.slice(i + 1).some((w) => w === "-v" || w === "-V")) return [];
    if (name === "eval") return findingsIn(words.slice(i + 1).join(" "), where, false);
    if ((name === "source" || name === ".") && i + 1 < words.length) {
      const sourced = basename(words[i + 1]);
      return BLOCKED.has(sourced) ? [{ program: sourced }] : [];
    }
    if (name === "find") {
      const exec = words.findIndex((w, k) => k > i && (w === "-exec" || w === "-execdir" || w === "-ok"));
      return exec > 0 ? classifySegment(words.slice(exec + 1), where) : [];
    }
    const next = unwrap(words, i);
    if (next === null) return [];
    if (next !== undefined) {
      const moved = where ? wrapperDirectory(words, i, next, where) : undefined;
      if (where && moved !== undefined) where = { ...where, dir: moved };
      if (REREADING_WRAPPERS.has(name)) written = undefined;
      if (name === "watch") {
        // v0.25.0 T11: watch joins its command's words for `sh -c`, which reads them again as eval would; with -x it
        // runs them as they are.
        const exec = getoptOptions(words, i, WATCH).options.some(([option]) => option === "x" || option === "exec");
        if (!exec) return next < words.length ? findingsIn(words.slice(next).join(" "), where, false) : [];
      }
      if (name === "xargs") {
        // v0.25.0 T11: xargs adds the words it reads (standard input, -a <file>) after its command's, or puts them
        // where its replace string is written: such a word is not known from the text.
        added = true;
        const replace = replaceString(getoptOptions(words, i, XARGS).options);
        if (replace !== null && next < words.length) {
          // T8: it never replaces in its command word (GNU xargs runs `-I{} {}` as a program `{}`), and an input line
          // may equal the replace string, which runs the line as written: the command is judged as written and with
          // each later word that holds the replace string not known (`-I o` makes `--project` `--pr${xargs}ject`),
          // the stricter of each (bothReadings).
          const replaced = words.map((word, k) => (k > next ? word.split(replace).join(REPLACED) : word));
          return bothReadings(classifySegment(words, where, undefined, true, next),
            classifySegment(replaced, where, undefined, true, next));
        }
      }
      i = next;
      continue;
    }
    if (BLOCKED.has(name)) return [{ program: name }];
    const found = toolFinding(words, i, where, written, added);
    if (found.length) return found;
    if (/^python[\d.]*$/.test(name)) {
      const target = skipOptions(words, i + 1, PYTHON_VALUE_OPTIONS);
      if (words.slice(i + 1, target).some((w) => w === "-c" || w === "-m")) return [];
      if (target >= words.length) return [];
      if (basename(words[target]) === "odoo-bin") return [{ program: "odoo-bin" }];
      return toolFinding(words, target, where, written, added);
    }
    if (SHELLS.has(name)) {
      const flag = words.findIndex((w, k) => k > i && SHELL_COMMAND_FLAG.test(w));
      if (flag > 0) return flag + 1 < words.length ? findingsIn(words[flag + 1], where, false) : [];
      const script = skipOptions(words, i + 1, new Set());
      return script < words.length ? toolFinding(words, script, where, written, added) : [];
    }
    return [];
  }
}

/**
 * Whether a blocked program is the user's in every session (a Tier C oasis command, such as the
 * interactive menu); the programs outside oasis (odoo-bin, dropdb, psql) are blocked only in Odoo
 * projects, where they would bypass the database guards.
 */
export function blockedEverywhere(program: string): boolean {
  return !PROGRAMS.has(program);
}

/**
 * The tiers of a bash command: `programs` are the denied programs it runs, in order, and `program`
 * the first of them, or null; `asks` lists the ask commands it runs, in order, a
 * setting file once (see GuardContext.settingFile). Neither: allowed.
 */
export function classifyBash(
  command: string, context?: GuardContext,
): { program: string | null; programs: string[]; asks: AskAction[] } {
  const findings = findingsIn(command, context ? { context, dir: context.cwd } : undefined);
  const programs: string[] = [];
  const asks: AskAction[] = [];
  const edited = new Set<string>();
  for (const found of findings) {
    if (!("ask" in found)) programs.push(found.program);
    else if (found.ask.command !== "edit") asks.push(found.ask);
    else if (!edited.has(found.ask.file)) {
      edited.add(found.ask.file);
      asks.push(found.ask);
    }
  }
  return { program: programs[0] ?? null, programs, asks };
}

/** How a bash command changes the shell's directory from the session's, as classifyBash follows it (DirectoryChanges). */
export function directoryChanges(command: string, context: GuardContext): DirectoryChanges {
  const directories: DirectoryChanges = { followed: true, targets: [], searched: false };
  findingsIn(command, { context, dir: context.cwd, trace: directories });
  return directories;
}

/** The index of the command words[] runs, after its assignments and reserved words. */
function commandIndex(words: string[]): number {
  let i = 0;
  while (i < words.length && (ASSIGNMENT.test(words[i]) || KEYWORDS.has(words[i]))) i++;
  return i;
}

// Commands that run cd, pushd or popd in the shell itself: they change its directory too.
const BUILTIN_RUNNERS = new Set(["builtin", "command", "time"]);
// Commands that run text or a file in the shell itself: it may change the directory.
const SHELL_RUNNERS = new Set(["eval", "source", "."]);

/**
 * Whether a command word names no literal program: an expansion, a substitution, a glob or a brace expansion
 * (`{cd,/x}` runs `cd /x`).
 */
function unknownCommand(word: string): boolean {
  return /(^|\s)_(\s|$)/.test(word) || /[$`*?{}]/.test(word) || (word.includes("[") && word !== "[" && word !== "[[");
}

/**
 * Whether the simple command at words[index] may change the shell's directory in a way the text
 * does not tell, so later commands run in an unknown directory: `cd`, `pushd` or `popd` behind
 * `builtin`, `command` (not with its own `-v`/`-V`, which only look up) or `time`, with or
 * without `--`; `eval`, `source` and `.`, whatever they run; and a command word that is not
 * literal (`$CD /x`), which may be `cd`.
 */
function untrackedChange(words: string[], index: number): boolean {
  let i = index;
  let behind = false;
  while (i < words.length && BUILTIN_RUNNERS.has(words[i])) {
    const next = skipOptions(words, i + 1, new Set());
    // Its own options end at `--`; a -v after it, or after cd, is an argument (a directory `-v`).
    const options = words.slice(i + 1, next);
    const own = options.includes("--") ? options.slice(0, options.indexOf("--")) : options;
    if (words[i] === "command" && own.some((word) => /^-[A-Za-z]*[vV]/.test(word))) return false;
    i = next;
    behind = true;
  }
  const word = words[i];
  if (word === undefined) return false;
  if (behind && (CHANGE_DIRECTORY.has(word) || word === "popd")) return true;
  return SHELL_RUNNERS.has(word) || unknownCommand(word);
}

/**
 * Whether a line's directory changes run as findingsIn follows them (see DirectoryChanges): no subshell, group,
 * pipe, `||` or bare `&` anywhere on it, and each cd, pushd or popd its segment's first word, followed directly by
 * `&&` (a line break after it allowed) and a further command, so a change that fails stops what follows it.
 */
function followable(parsed: Segment[], lines: string[][]): boolean {
  const operators = [parsed[0]?.before ?? "", ...parsed.map((segment) => segment.after)];
  if (operators.some((text) => /[(){}|]/.test(text) || text.replace(/&&/g, "").includes("&"))) return false;
  return lines.every((words, k) => {
    const i = commandIndex(words);
    if (!CHANGE_DIRECTORY.has(words[i] ?? "") && words[i] !== "popd") return true;
    return i === 0 && /^&&\s*$/.test(parsed[k].after) && k + 1 < parsed.length;
  });
}

/**
 * Every finding of a command in the order bash would reach it: substitutions first, then the segments. `once`: bash
 * expands the command's words once, as written (false for text another command reads again: eval, `sh -c`, and a
 * heredoc body a shell reads, where an unquoted heredoc's expansions become code), so a quoted variable is one word
 * (see quietSelectors).
 */
function findingsIn(command: string, start: Where | undefined, once = true): Finding[] {
  const findings: Finding[] = [];
  const { text, data, read } = heredocs(command);
  const written = once && !read;
  const { outer, inner, processes } = substitutions(text);
  for (const body of data) inner.push(...substitutions(body, false).inner);
  const parsed = parseSegments(outer);
  // Each command is judged by what bash passes it, its redirections aside (v0.22.2 S3).
  const lines = parsed.map(commandWords);
  const raws = parsed.map(commandRaws);
  // A substitution runs where its segment runs; on a line that changes directory that is not known here.
  const moves = lines.some((words) => {
    const word = words[commandIndex(words)] ?? "";
    return CHANGE_DIRECTORY.has(word) || word === "popd" || untrackedChange(words, commandIndex(words));
  });
  // A process substitution counts as the subshell its parentheses made it before v0.25.0 T11 (DirectoryChanges).
  if (start?.trace && moves && (processes || !followable(parsed, lines))) start.trace.followed = false;
  const substituted = start && moves ? { ...start, unsure: true } : start;
  for (const body of inner) findings.push(...findingsIn(body, substituted, written));
  let where = start;
  let carried: string | undefined;
  for (const [index, words] of lines.entries()) {
    const all = parsed[index].words;
    // A bare `>` ending the previous segment writes to this one's first word (`>(`).
    const target = carried;
    carried = /^\d*>>?$/.test(all[all.length - 1]) ? "" : undefined;
    const own = target === undefined ? all : all.slice(1);
    // A literal `cd`/`pushd` moves the later segments; `popd` makes the directory unknown.
    const i = commandIndex(words);
    if (where && CHANGE_DIRECTORY.has(words[i] ?? "")) {
      const dir = changedDirectory(words.slice(i + 1), where);
      if (where.trace) {
        where.trace.targets.push(dir);
        if (searchedTarget(changeTarget(words.slice(i + 1)))) where.trace.searched = true;
      }
      where = { ...where, dir };
      continue;
    }
    if (where && words[i] === "popd") {
      where = { ...where, dir: null };
      continue;
    }
    // A segment of redirections alone (`> file`, `2>&1`) has no words: i is 0, words[i] undefined, it runs and moves
    // nothing (untrackedChange is false) and only its writes count.
    if (words.length) findings.push(...classifySegment(words, where, written ? raws[index] : undefined));
    findings.push(...settingWrites(own, where, target === undefined ? undefined : all[0]));
    // After a change the text does not tell (`builtin cd`, `eval`, `source`, `$CD`), the directory is unknown.
    if (where && untrackedChange(words, i)) where = { ...where, dir: null };
  }
  return findings;
}

export function blockReason(program: string, root: string): string {
  if (program === MENU) {
    return (
      "menu is the user's interactive action menu; ask the user to run `oasis --project <root> menu` in a " +
      "terminal or to open the oasis panel in Gentle Shell."
    );
  }
  if (!PROGRAMS.has(program)) {
    const entry = findEntry(program);
    if (!entry) return `${program} is not in the oasis policy table (oasis policy --json); only the user runs it.`;
    return `${program} is Tier C in the oasis policy (only the user does it): ${entry.reason}.`;
  }
  return (
    `Direct ${program} is blocked in this Odoo project: it bypasses the database prefix guards. ` +
    `Use the oasis tools (oasis_test_module, oasis_module_status) or ` +
    `\`oasis --project ${root} <command>\` (test-module, update-module, install-module, odoo-shell, ` +
    `create-database, drop-database). If the user explicitly needs raw access, ask them to run it.`
  );
}
