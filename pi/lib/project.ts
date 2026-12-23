// Odoo project detection. No Pi imports: tested directly with node:test.
import { existsSync, readFileSync, realpathSync, statSync } from "node:fs";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";

export const WORKSPACE_NAME = "oasis-workspace.toml";
/** A checkout's own file at its root (tools/config.py CHECKOUT_NAME): checkout_slug and environment. */
export const CHECKOUT_NAME = "oasis-checkout.toml";

/** Git top level of a directory, or null when git cannot tell (injected: this lib runs no commands). */
export type GitTopLevel = (start: string) => string | null;

function real(path: string): string {
  try {
    return realpathSync(path);
  } catch {
    return resolve(path);
  }
}

function ancestors(start: string): string[] {
  const directories: string[] = [];
  let current = resolve(start);
  for (;;) {
    directories.push(current);
    const parent = dirname(current);
    if (parent === current) return directories;
    current = parent;
  }
}

/** Nearest `oasis-workspace.toml` at or above `start`, else null (tools/config.py find_workspace). */
function nearestWorkspace(start: string): string | null {
  for (const directory of ancestors(start)) {
    const candidate = join(directory, WORKSPACE_NAME);
    if (existsSync(candidate)) return candidate;
  }
  return null;
}

/** A file's text, or null when it cannot be read. */
function readText(path: string): string | null {
  try {
    return readFileSync(path, "utf8");
  } catch {
    return null;
  }
}

/**
 * The linked git worktree holding `start`: its top level (the directory of the nearest `.git`, when
 * that is a file) and its main checkout (the parent of the common git directory), read as git reads
 * them: the `.git` file's `gitdir:` and that directory's `commondir`, each relative to where it is
 * written. Null in a main checkout, a submodule (no `commondir`), outside git, or when a file
 * cannot be read. tools/config.py asks git itself (`--git-common-dir`); both name the same main.
 */
export function linkedWorktree(start: string): { top: string; main: string } | null {
  let entry: string | null = null;
  for (const directory of ancestors(real(start))) {
    if (existsSync(join(directory, ".git"))) {
      entry = join(directory, ".git");
      break;
    }
  }
  if (entry === null) return null;
  try {
    if (!statSync(entry).isFile()) return null;
  } catch {
    return null;
  }
  const pointer = /^gitdir: (.+)$/m.exec(readText(entry) ?? "");
  if (!pointer) return null;
  const gitDir = resolve(dirname(entry), pointer[1].trim());
  const common = readText(join(gitDir, "commondir"));
  if (common === null || !common.trim()) return null;
  return { top: dirname(entry), main: real(dirname(resolve(gitDir, common.trim()))) };
}

/**
 * The workspace file a checkout at or below `start` reads, as tools/config.py workspace_file finds
 * it: the nearest `oasis-workspace.toml` at or above `start`, else, in a linked worktree, the one its
 * main checkout reads; else null.
 */
export function findWorkspaceFile(start: string): string | null {
  const nearest = nearestWorkspace(start);
  if (nearest) return nearest;
  const linked = linkedWorktree(start);
  return linked ? nearestWorkspace(linked.main) : null;
}

/** The machine file's path in the user's configuration directory, as tools/config.py machine_file
 * finds it: `$XDG_CONFIG_HOME/oasis/config.toml` when that variable is an absolute path, else
 * `<home>/.config/oasis/config.toml`. */
export function machineFile(environment: Record<string, string | undefined>, home: string): string {
  const configured = environment.XDG_CONFIG_HOME ?? "";
  return join(isAbsolute(configured) ? configured : join(home, ".config"), "oasis", "config.toml");
}

/** Why `cwd` is not an Odoo project (findProjectRoot returned null). */
export function notProject(cwd: string): string {
  return `no ${WORKSPACE_NAME} at or above ${cwd}`;
}

/** The nearest directory holding `name` at or above `start`, up to `last` included. */
function nearestHolding(name: string, start: string, last?: string): string | null {
  for (const directory of ancestors(start)) {
    if (existsSync(join(directory, name))) return directory;
    if (directory === last) break;
  }
  return null;
}

/**
 * Checkout root for `start`: the directory passed to tools/config.py as the project. Under a
 * workspace file: the real git top level of `start`; without git (or when the top level is not
 * inside the real workspace directory, where the workspace file would not be found again), the
 * directory git would report, the nearest one holding `.git` from `start` up to the workspace
 * directory, else `start` itself. A linked worktree with no workspace file at or above it, whose
 * main checkout reads one (findWorkspaceFile), is its own top level. Without a workspace file: null.
 */
export function findProjectRoot(start: string, gitTopLevel?: GitTopLevel): string | null {
  // Real paths, as tools/config.py resolves the checkout and git reports its top level: a
  // symlinked session directory still finds its workspace and resolves to the checkout root.
  const fallback = real(start);
  const workspace = nearestWorkspace(fallback);
  if (!workspace) {
    const linked = linkedWorktree(fallback);
    return linked && nearestWorkspace(linked.main) ? linked.top : null;
  }
  const base = real(dirname(workspace));
  const top = gitTopLevel?.(fallback);
  const withoutGit = () => nearestHolding(".git", fallback, base) ?? fallback;
  if (!top) return withoutGit();
  const checkout = real(top);
  const inside = relative(base, checkout);
  const outside = inside === ".." || inside.startsWith(`..${sep}`) || isAbsolute(inside);
  return outside ? withoutGit() : checkout;
}

/**
 * findProjectRoot with an asynchronous git lookup. A found top level is kept per directory;
 * a failed lookup is not, so the next call asks git again.
 */
export function projectRootResolver(
  gitTopLevel: (start: string) => Promise<string | null>,
): (cwd: string) => Promise<string | null> {
  const topLevels = new Map<string, string>();
  return async (cwd) => {
    let missing: string | null = null;
    const root = findProjectRoot(cwd, (start) => {
      const known = topLevels.get(start);
      if (known === undefined) missing = start;
      return known ?? null;
    });
    if (missing === null) return root;
    const asked: string = missing;
    const top = await gitTopLevel(asked);
    if (top) topLevels.set(asked, top);
    return findProjectRoot(cwd, (start) => (start === asked ? top : topLevels.get(start) ?? null));
  };
}

/**
 * `<community>/skills`, the skills an Odoo source ships (Odoo 20's odoo-security, odoo-guidelines, ...), when
 * `community` (the configured community source: ODOO_SOURCE of tools/config.py) is an absolute path and that
 * directory exists; else null, so no path is made up (v0.28.0 S4). Read in place: oasis never copies them.
 */
export function odooSkillsDirectory(community: string | undefined): string | null {
  if (!community || !isAbsolute(community)) return null;
  const skills = join(community, "skills");
  try {
    return statSync(skills).isDirectory() ? skills : null;
  } catch {
    return null;
  }
}

const TOOL_LINES: Record<string, string> = {
  oasis_test_module: "run a module's tests; only result and failures, full logs stay on disk.",
  oasis_test_summary: "the same for a background run; pass what test-module --compact printed.",
  oasis_update_module: "update a module in a database; errors/warnings only.",
  oasis_module_state: "a module's state in a database.",
  oasis_doctor_environment: "environment checks, quick by default.",
  oasis_lint_module: "Pylint a module without starting Odoo.",
  oasis_find_module: "module names from a functional name; no ls/grep.",
  oasis_model_info: "a model's definition, extensions, fields, methods; before reading Odoo files.",
  oasis_view_info: "a model's views and extensions; no XML search.",
  oasis_xmlid_info: "an XML id's definition, extensions, references.",
  oasis_module_info: "a module's models, views, menus, security, data, tests.",
  oasis_export_translations: "export .pot/.po.",
};

/**
 * Compact system-prompt section for a detected project; `workspace` names its workspace file.
 * `tools` are the session's tools: only the oasis tools among them are named, and a session with
 * none (a subagent without the overlay) is pointed to the CLI. Omitted: every oasis tool.
 * `version` is the configured Odoo series ("19.0"); it names the project, the series the odoo-<topic>
 * skills are read for and the recipe directories of that series beside the install directory
 * (~/.agents/skills/odoo-<topic>/references/<series>/, v0.19.0 S5, v0.33.0 S2), so the route is visible before any
 * skill is opened.
 * `recipes` false (a supported series without recipes yet, such as 20.0: the `recipes` key of
 * tools/odoo_versions.py, v0.27.0 S8) says so instead of naming a recipe directory that does not exist;
 * with `odooSkills` (odooSkillsDirectory: the Odoo source's own skills, v0.28.0 S4) it also sends the agent
 * there, read in place (oasis never installs them). A series with recipes never names it. The last
 * line names the commands the bash guard asks the user about (docs/bash-guard.md).
 */
export function projectContext(
  root: string,
  workspace: string,
  tools?: readonly string[],
  version?: string,
  recipes = true,
  odooSkills?: string | null,
): string {
  // The series comes from the project's configuration; without it no number is made up.
  const odoo = version ? `Odoo ${version}` : "Odoo";
  const skills = version ? `odoo-* skill for series ${version}` : "odoo-* skill";
  const names = Object.keys(TOOL_LINES).filter((name) => !tools || tools.includes(name));
  const routing = names.length > 0
    ? [
        "Prefer oasis tools to raw shell (guarded, compact):",
        ...names.map((name) => `- ${name}: ${TOOL_LINES[name]}`),
        "Read logs only if a summary falls short. Do not browse Odoo source for",
      ]
    : [
        "This session has no oasis tools. Instead of raw odoo-bin, psql or dropdb, run the guarded CLI:",
        `\`oasis --project ${root} <command>\` (test-module --compact, module-state, doctor --environment --quick,`,
        "lint-module, model-info). Do not browse Odoo source for",
      ];
  return [
    `${odoo} project root: ${root} (workspace ${workspace}).`,
    ...routing,
    !version
      ? `framework APIs; load the ${skills} first.`
      : recipes
        ? `framework APIs; load the ${skills} first (recipes: ~/.agents/skills/odoo-*/references/${version}/).`
        : odooSkills
          ? `framework APIs; load the ${skills} first (Odoo ${version} has no recipe yet; `
            + `read its own skills in place: ${odooSkills}/).`
          : `framework APIs; load the ${skills} first (Odoo ${version} has no recipe yet).`,
    // v0.25.0: only [tooling].agent_destructive = ask (the default) waits for the user; deny refuses, allow runs.
    "Tier B (oasis policy --json) waits for the user if agent_destructive=ask; never bypass a refusal.",
  ].join("\n");
}

/**
 * The --confirm value of create-worktree from its dry-run plan (v0.16.0 S1): its `worktree: <path>`
 * line; null when absent.
 */
export function planConfirmation(plan: string): string | null {
  for (const line of plan.split("\n")) {
    if (line.startsWith("worktree: ")) return line.slice("worktree: ".length);
  }
  return null;
}

/**
 * What the user's /oasis create-worktree needs: `run` runs the oasis CLI in the project
 * root with these arguments (after `--project <root>`), `ui` the session's dialogs.
 */
export interface PlanFlow {
  run(args: string[]): Promise<{ code: number; stdout: string; stderr: string }>;
  ui: {
    notify(message: string, level?: "info" | "warning" | "error"): void;
    confirm(title: string, message: string): Promise<boolean>;
  };
}

/** A run's stdout and stderr, trimmed, else its exit status. */
function shown(result: { code: number; stdout: string; stderr: string }): string {
  return [result.stdout.trim(), result.stderr.trim()].filter(Boolean).join("\n") || `exit ${result.code}`;
}

/**
 * The user's /oasis create-worktree (and /oasis worktree, its old name): the dry-run plan in a dialog, then, on yes,
 * `create-worktree <feature> <branch> --confirm <the worktree path the plan names>` (Tier B, see planConfirmation).
 * A plan without that line runs unconfirmed, so the CLI's own refusal names the command.
 */
export async function worktreeFlow(flow: PlanFlow, feature: string, branch: string): Promise<void> {
  const args = ["create-worktree", feature, branch];
  try {
    const plan = await flow.run([...args, "--dry-run"]);
    if (plan.code !== 0) {
      flow.ui.notify(`oasis create-worktree: ${plan.stderr.trim() || `exit ${plan.code}`}`, "error");
      return;
    }
    const steps = plan.stdout.trim().split("\n").filter((line) => line !== "dry run: nothing changed");
    if (!(await flow.ui.confirm("oasis create-worktree", `${steps.join("\n")}\n\nCreate this worktree?`))) {
      flow.ui.notify("oasis create-worktree: nothing changed.", "info");
      return;
    }
    const path = planConfirmation(plan.stdout);
    const result = await flow.run(path === null ? args : [...args, "--confirm", path]);
    flow.ui.notify(`oasis create-worktree:\n${shown(result)}`, result.code === 0 ? "info" : "error");
  } catch (error) {
    flow.ui.notify(`oasis create-worktree failed: ${error instanceof Error ? error.message : String(error)}`, "error");
  }
}
