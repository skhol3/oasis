# Install or update

One install is enough to start: `install.sh`, for the terminal and any agent. The other two are optional adapters, each
for its own harness: the package for Gentle Shell and the plugin for Claude Code. If you only use Claude Code, the plugin
is enough by itself (since v0.36.0); the terminal and every other agent use `install.sh`.

| Install | What you get | Where it works |
| --- | --- | --- |
| [`./install.sh`](#installing-the-skills-and-the-cli-with-installsh) from this repository | The `oasis` CLI in `~/.agents/skills/oasis` and the six `odoo-<topic>` skills beside it in `~/.agents/skills/odoo-<topic>` (with `--claude`, copies in `~/.claude/skills` too) | Any agent that reads `~/.agents/skills` (Codex, OpenCode, Gemini CLI, Gentle Shell), Claude Code with `--claude`, and the terminal |
| [The package](#installing-the-package) from a release tag | The `oasis_*` agent tools, `/oasis` and the bash guard | Gentle Shell |
| [The plugin](claude-code.md) from a release tag | The six skills (`oasis:odoo-<topic>`), the oasis guard as a PreToolUse hook and its own `oasis` on the PATH of the Bash tool ([The oasis command](claude-code.md#the-oasis-command)) | Claude Code |

- The package does not bring the skills: Gentle Shell finds them in `~/.agents/skills`,
  where `install.sh` puts them. It carries its own copy of the CLI for its tools; the
  `~/.agents/skills/oasis/oasis` path that the skills and docs name comes from `install.sh`.
- The plugin's `oasis` (its `bin/oasis`, a link to its own entry point) is on the PATH of Claude Code's Bash tool
  only. When `~/.local/bin/oasis` is on your PATH too, that `install.sh` copy comes first there, and the two can be at
  different versions.
- `install.sh` copies the package files too, but does not add the tools or `/oasis` to
  Gentle Shell; only the package install does.
- One name serves every Odoo series: the install directory is `~/.agents/skills/oasis`
  and `oasis` is the one entry point.

## Released versions

Releases follow Semantic Versioning and are tagged `vX.Y.Z`; the [changelog](../CHANGELOG.md)
lists them. Below, `<tag>` is one of those tags, for example `v0.14.0`.

## Installing the skills and the CLI with install.sh

With owner authorization, commit the change, run the test suite, then run `install.sh` from this repository:

```bash
python3 -B -m unittest discover -s tests
./install.sh                                 # ~/.agents/skills/oasis and ~/.agents/skills/odoo-*
./install.sh --claude                        # the same, and copies of the skills in ~/.claude/skills
./install.sh --target /absolute/scratch/oasis # try it somewhere else first: /absolute/scratch/odoo-* beside it
```

### The installed layout

Since v0.33.0 the skills are not inside the bundle: each harness then sees each skill once, at the depth where it
looks for skills.

```text
~/.agents/skills/
├── oasis/                  the bundle: the oasis entry point, tools/, docs/, recipes/, pi/, README.md, .oasis-install.json
├── odoo-backend/           a skill: SKILL.md and references/
├── odoo-environment/
├── odoo-module-lifecycle/
├── odoo-security/
├── odoo-testing/
└── odoo-views-frontend/
```

The skill directories go beside the target, in its parent: `--target /absolute/x/oasis` puts them in
`/absolute/x/odoo-*` and writes nothing in `$HOME`. They are real directories, not links. The links between the
bundle and the skills are rewritten while installing so they resolve there: a skill reaches the bundle's docs through
`../oasis/docs/...` (the target's name), the bundle's docs reach a skill through `../../odoo-<topic>/...`, and the
links between skills stay as written. In this repository the same links are written for its own layout (the skills
at the top level, beside `docs/`).

`.oasis-install.json` in the target records what was installed:

```json
{"commit": "<sha>", "version": "X.Y.Z", "installed_at": "<UTC stamp>", "source": "<repository>",
 "skills": ["odoo-backend", "odoo-environment", "odoo-module-lifecycle", "odoo-security", "odoo-testing",
            "odoo-views-frontend"],
 "claude": {"dir": "/home/<user>/.claude/skills", "skills": ["odoo-backend", "..."]}}
```

`claude` is there once an install has run with `--claude`; an install without it keeps that entry as it was.

### Claude Code: --claude

For Claude Code the [plugin](claude-code.md) is the recommended way: it brings the skills and the guard. Use the
plugin or `--claude`, not both, or Claude Code lists each skill twice (`odoo-backend` and `oasis:odoo-backend`); with
the plugin, run `./install.sh` without `--claude` when you need the CLI outside Claude Code.

Claude Code reads its own skills from `~/.claude/skills` (a plugin's from its plugin cache). `./install.sh --claude` also copies the six skills there
(`~/.claude/skills/odoo-*`, real copies, recorded in `claude`) and prints `skills copied to <dir>: <names>`; their
links to the bundle's docs are the absolute path of the target. Without `--claude` nothing is written under
`~/.claude`. `OASIS_CLAUDE_SKILLS_DIR` (an absolute path) names another directory for the copies, for example to try
it; it cannot be the target's parent. Run `./install.sh --claude` again after each update, or the copies stay at the
version they were copied from.

When `--claude` copies to another directory than the one recorded (`OASIS_CLAUDE_SKILLS_DIR` changed, or set and
then unset), the copies the record names in the previous directory are moved to
`backups/oasis-claude-skills-<stamp>/` with `Claude Code skills directory changed: <dir> moved to <backup>`, and
the record names only the new directory; anything else in the previous directory is left.

### Upgrade and uninstall

Run `./install.sh` (with `--claude` when you use it) again to update. What it replaces is moved, never deleted, to
the state directory's `backups/` (see below): the bundle to `backups/oasis-<stamp>` (`previous install kept in
<dir>`), the skill directories it replaces to `backups/oasis-skills-<stamp>/` and the Claude Code copies to
`backups/oasis-claude-skills-<stamp>/` (`previous skills kept in <dir>`). A skill the previous install recorded and
this one no longer ships is moved there too, with `skill no longer shipped: <dir> moved to <backup>`. A directory
with the name of a skill this install ships is replaced, moved to those backups, even when no record names it (a
skill of yours called `odoo-backend`). Any other directory the record does not name (a skill of yours with another
name, `~/.agents/skills/odoo19` of an install before 0.17.0) is never touched.

An install is all or nothing: when a move fails after the bundle was replaced (a skill directory or a Claude Code
copy that cannot be installed), every move is undone, the previous bundle and the skill directories put back from
the backups, and it exits 1 with `install.sh: could not install the skill <dir>; previous install restored: <paths>`
(`nothing to restore: the new install is taken back` when nothing was there before). Its other output is printed
only once it has succeeded.

Upgrading from v0.32.0 or earlier, whose skills were inside `~/.agents/skills/oasis`: the first install moves that
whole directory to the backups as before and puts the skills beside it; project wrappers that call
`~/.agents/skills/oasis/oasis` or `~/.agents/skills/oasis/tools/...` keep working. Restart or `/reload` the agent
sessions.

To uninstall, remove the skill directories the record names, then the target `~/.agents/skills/oasis` and the
`~/.local/bin/oasis` link. This lists those skill directories (the Claude Code copies included):

```bash
python3 -c 'import json, os; r = json.load(open(os.path.expanduser("~/.agents/skills/oasis/.oasis-install.json")))
c = r.get("claude", {}); print("\n".join([os.path.expanduser("~/.agents/skills/" + n) for n in r["skills"]]
                                        + [c["dir"] + "/" + n for n in c.get("skills", [])]))'
```

### What install.sh copies

The installer copies the committed HEAD only (uncommitted edits are never installed), drops repository-only files (`AGENTS.md`, `.gitignore`, `install.sh`, the plans in `odd/`, the designs in `design/` and the test suites in `tests/` and `pi/tests/`), records the installed version (from `package.json`), commit and skills in `.oasis-install.json`, and moves the previous install to the `backups/` of a state directory, outside any skill discovery directory. The default install uses `${XDG_STATE_HOME:-~/.local/state}/oasis` (it follows `XDG_STATE_HOME`, not `HOME`). An install with `--target` naming another directory uses `.oasis-state` in the parent of the target's skills directory, beside it rather than in it (`./install.sh --target /tmp/try/skills/oasis` keeps its backups in `/tmp/try/.oasis-state/backups/`), so a scratch install keeps no staging or backups in `HOME` or `XDG_STATE_HOME` (since v0.34.0; before, it used the default's state directory). `OASIS_STATE_DIR` overrides both (backups then go to `$OASIS_STATE_DIR/backups/`). The copy is staged in the `staging/` directory of the same state directory. Run it again to update.

It also builds the program of `oasis tui` when Go is present, and only that program is installed in `tui/`. Go is
optional: see [How it is built](tui.md#how-it-is-built).

The default target creates its parent `~/.agents/skills` when it is missing (a new machine). `--target <dir>` still needs its parent: `install.sh: target parent does not exist: <parent>`.

### The oasis link on the PATH

The default target also gets a link, so `oasis` runs from the PATH: `./install.sh` creates
`~/.local/bin/oasis`, a symbolic link to `~/.agents/skills/oasis/oasis` (and `~/.local/bin` when it is missing),
and prints `linked <link> -> <entry point>`. It never replaces anything there:

- A link that already points at the entry point is left, with no line (every later install).
- Any other file, or a link elsewhere, is left as it is, with `install.sh: warning: <link> exists and is not a link
  to <entry point>: left as it is; run <entry point>, or replace it: ln -sfn <entry point> <link>` on stderr.
- When `~/.local/bin` is not on the PATH it says so on stderr: `install.sh: warning: <dir> is not on PATH: add it to
  your shell profile (for example ~/.bashrc): export PATH="$HOME/.local/bin:$PATH", or run <entry point>`.

`--target <dir>` with another directory never touches `~/.local/bin`, so a trial install changes nothing of the
installed one. Without the link (an install before v0.22.1, or a file of yours at `~/.local/bin/oasis`), run
`~/.agents/skills/oasis/oasis` wherever the docs say `oasis`.

### From an earlier version

What a project configured with an older version still runs, once:

- A workspace file older than `workspace_version = 3` (before v0.22.0): install v0.36.0 (`git checkout v0.36.0 &&
  ./install.sh` in this repository), run `oasis setup --plan`, then `oasis setup --apply`, in one of its checkouts,
  then install this version again; see [workspace_version 1 and 2](setup.md#workspace_version-1-and-2).
- A checkout that still has `.odoo19-agent.toml`: install v0.20.0 (`git checkout v0.20.0 && ./install.sh` in this
  repository), run `oasis --project <checkout> migrate --plan` and the `migrate --apply --confirm <workspace file>`
  it names, then install this version again; or create the workspace file with `oasis setup` and delete the old file.
- Project wrappers in `dev/scripts/` that call `~/.agents/skills/odoo19/tools`: replace `.agents/skills/odoo19/`
  with `.agents/skills/oasis/` in each, or call `oasis --project <checkout> <command>` and delete them. An install
  before 0.17.0 still in `~/.agents/skills/odoo19` is never read: move it out of `~/.agents/skills` yourself.
- Anything else that names `odoo19`: the skills are `odoo-<topic>`, the Gentle Shell tools `oasis_*`, the command
  `/oasis` and the variables `OASIS_*`; the old names, and logs left in `dev/logs/odoo19/`, are not read.
- Scripts that use the command names before v0.25.0: `module-status` is `module-state`, `setup-postgres` is
  `start-postgres`, `gc` is `prune-test-databases`, `stop --database` is `stop --postgres`, and the removed `gc --trash` is
  `trash empty`; an overlay or allowlist naming `oasis_module_status` or `oasis_check_environment` needs
  `oasis_module_state` and `oasis_doctor_environment` (`/oasis setup` updates an outdated oasis overlay).
- The Gentle Shell panel (`alt+o`, `/oasis menu`) is gone: use `oasis tui`, or `oasis menu`, in a terminal, and remove
  `OASIS_MENU_KEY` from your environment.

## Running the CLI

`--project` is optional and takes an absolute path only (a relative one is refused, exit 2; since v0.36.0 a relative
path to an existing directory adds `fix: oasis --project <absolute path> <command> ...`, the same command with the
absolute path). Without it the project is
the git top level of the current directory (the current directory itself outside git), so these two run the same
command (`oasis` in place of `~/.agents/skills/oasis/oasis` once [the link](#the-oasis-link-on-the-path) is on the
PATH):

```bash
~/.agents/skills/oasis/oasis --project /absolute/project doctor --environment --quick
cd /absolute/project/addons && ~/.agents/skills/oasis/oasis doctor --environment --quick
```

A directory with no `oasis-workspace.toml` at or above its checkout (or, for a linked worktree,
through git) gets the same refusal as `--project` to it, except for `doctor` and `setup`, which
run without a workspace file: [`setup`](setup.md) creates one, and `doctor` reports
`FAIL configuration=Missing tooling configuration: ...` with `fix: oasis setup --apply`.
`--project` keeps working as before.

## Where the Odoo source is declared

Each series section of the workspace file declares its Odoo source: `community`, and `enterprise` when the
project uses it. `oasis setup` asks both when it writes the section, recommending a source it finds
near the checkout; projects of one series may point at the same folder. No command reads the machine file of
earlier releases (`~/.config/oasis/config.toml`) since v0.37.0; remove it once no old workspace file is left to
convert (see [Machine file](workspace-file.md#machine-file)).

```toml
# Excerpt of a section of oasis-workspace.toml: its other keys left out.
[series."19.0"]
community = '/srv/odoo/19.0/source/odoo'
enterprise = '/srv/odoo/19.0/source/enterprise'
```

## Installing the package

From a release tag, so sessions load a fixed copy that work in a local checkout cannot change:

```bash
gentle-shell install git:github.com/skhol3/oasis@<tag>
```

Then `/reload` open sessions, and run `/oasis setup` once for the subagent overlay (see
[Subagents](subagents.md)).

## Moving the package to another release

Remove the installed tag and install the new one, then `/reload` open sessions. `gentle-shell list`
shows the installed entry.

```bash
gentle-shell remove git:github.com/skhol3/oasis@<installed tag>
gentle-shell install git:github.com/skhol3/oasis@<new tag>
```

Installing a local checkout (`gentle-shell install /absolute/path/to/oasis`) loads whatever that
directory holds, including a branch under development; use it only to try changes.

## What gets installed

The `install.sh` target contains `tools/`, `docs/`, `tui/oasis-tui` ([when Go built it](tui.md#how-it-is-built)), `recipes/`, the `oasis` entry point, the Gentle Shell layer (`package.json` and `pi/` without its tests), the Claude Code plugin's files (`.claude-plugin/`,
`hooks/`, `claude/`, `bin/`: copied, not installed into Claude Code; see [Claude Code plugin](claude-code.md)), and the
[README](../README.md); the six `odoo-<topic>` skill directories go beside it ([the installed layout](#the-installed-layout)). Restart the agent session or use `/reload` where supported, then check that exactly six skills are discovered. The skill entrypoints are [backend](../odoo-backend/SKILL.md), [security](../odoo-security/SKILL.md), [views/frontend](../odoo-views-frontend/SKILL.md), [testing](../odoo-testing/SKILL.md), [environment](../odoo-environment/SKILL.md), and [module lifecycle](../odoo-module-lifecycle/SKILL.md). Each SKILL.md is common to every series. The backend, security, views/frontend and testing skills send the agent to the task recipes of its series in `references/<series>/` (since 0.19.0; one recipe per task and series, rendered from `recipes/`); the environment and module lifecycle skills send it to their `references/<series>.md`. The series is the one `oasis doctor` prints (`series=`, else `odoo_release=`). The skills are named `odoo-<topic>`; installing never touches a previous `~/.agents/skills/odoo19` install (see [From an earlier version](#from-an-earlier-version)). See the [project capability contract](../odoo-environment/references/project-contract.md).
