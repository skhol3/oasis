# Install or update

oasis has two installs, each with its own job. Install both to get everything; neither brings what
the other does.

| Install | What you get | Where it works |
| --- | --- | --- |
| [`./install.sh`](#installing-the-skills-and-the-cli-with-installsh) from this repository | The six `odoo-<topic>` skills and the `oasis` CLI in `~/.agents/skills/oasis` | Any agent (Claude Code, Codex, Gentle Shell) and the terminal |
| [The package](#installing-the-package) from a release tag | The `oasis_*` agent tools, `/oasis`, the `alt+o` panel and the bash guard | Gentle Shell |

- The package does not bring the skills: Gentle Shell finds them in `~/.agents/skills`,
  where `install.sh` puts them. It carries its own copy of the CLI for its tools; the
  `~/.agents/skills/oasis/oasis` path that the skills and docs name comes from `install.sh`.
- `install.sh` copies the package files too, but does not add the tools, `/oasis` or the panel to
  Gentle Shell; only the package install does.
- Since 0.17.0 one name serves every Odoo series: the install directory is `~/.agents/skills/oasis`
  and `oasis` is the one entry point (see [From an earlier version](#from-an-earlier-version)).

## Released versions

Releases follow Semantic Versioning and are tagged `vX.Y.Z`; the [changelog](../CHANGELOG.md)
lists them. Below, `<tag>` is one of those tags, for example `v0.14.0`.

## Installing the skills and the CLI with install.sh

With owner authorization, commit the change, run the test suite, then run `install.sh` from this repository:

```bash
python3 -B -m unittest discover -s tests
./install.sh                                 # installs HEAD into ~/.agents/skills/oasis
./install.sh --target /absolute/scratch/oasis # try it somewhere else first
```

The installer copies the committed HEAD only (uncommitted edits are never installed), drops repository-only files (`AGENTS.md`, `.gitignore`, `install.sh`, and since v0.21.0 the plans in `odd/` and the test suites in `tests/` and `pi/tests/`), records the installed version (from `package.json`) and commit in `.oasis-install.json`, and moves the previous install to `${XDG_STATE_HOME:-~/.local/state}/oasis/backups/`, outside any skill discovery directory. `OASIS_STATE_DIR` overrides that state directory (backups then go to `$OASIS_STATE_DIR/backups/`). The copy is staged in the `staging/` directory of the same state directory. Both follow `XDG_STATE_HOME`, not `HOME`: an install with a scratch `HOME` (to try it) still keeps its backups in the real `$XDG_STATE_HOME/oasis` when that variable is set, so set `OASIS_STATE_DIR` too. Run it again to update.

Since v0.22.2 the default target creates its parent `~/.agents/skills` when it is missing (a new machine). `--target <dir>` still needs its parent: `install.sh: target parent does not exist: <parent>`.

### The oasis link on the PATH

Since v0.22.1 the default target also gets a link, so `oasis` runs from the PATH: `./install.sh` creates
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

Since v0.21.0 nothing of an install before 0.17.0 (`~/.agents/skills/odoo19`) is moved, read or reported: the
[README](../README.md) contract note of v0.21.0 says what a project from an earlier version runs (its
`.odoo19-agent.toml`, project wrappers that call `~/.agents/skills/odoo19/tools`, an old `lock.sha256`). Only the
`OASIS_*` variables are read; the entry point sets no `ODOO19_*` one (v0.21.0 removed the project wrapper templates).
A project configured before v0.22.0 converts its workspace file with `oasis setup`, run in one of its checkouts (not
in the folder that holds the workspace file): `cd /path/to/a/checkout && oasis setup --plan`, then `oasis setup
--apply` there. The README contract note of v0.22.0 says what else it runs.

## Running the CLI

`--project` is optional and takes an absolute path only (a relative one is refused). Without it the project is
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
project uses it (v0.22.0). `oasis setup` asks both when it writes the section, recommending a source it finds
near the checkout; projects of one series may point at the same folder. The machine file of earlier
releases (`~/.config/oasis/config.toml`) is read only by setup's conversion of a `workspace_version` 1 or 2
file, which copies its sources into each section; remove it once no old workspace file is left to convert
(see [Machine file](workspace-file.md#machine-file)).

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

The `install.sh` target contains the six `odoo-<topic>` skill directories, `tools/`, `docs/`, the `oasis` entry point, the Gentle Shell layer (`package.json` and `pi/` without its tests), and the [README](../README.md). Restart the agent session or use `/reload` where supported, then check that exactly six skills are discovered. The skill entrypoints are [backend](../odoo-backend/SKILL.md), [security](../odoo-security/SKILL.md), [views/frontend](../odoo-views-frontend/SKILL.md), [testing](../odoo-testing/SKILL.md), [environment](../odoo-environment/SKILL.md), and [module lifecycle](../odoo-module-lifecycle/SKILL.md). Each SKILL.md is common to every series. The backend, security, views/frontend and testing skills send the agent to the task recipes of its series in `references/<series>/` (since 0.19.0; one recipe per task and series, rendered from `recipes/`); the environment and module lifecycle skills send it to their `references/<series>.md`. The series is the one `oasis doctor` prints (`series=`, else `odoo_release=`). Since 0.17.0 the skills are named `odoo-<topic>`; the `odoo19-*` skills of earlier versions are gone: installing replaces the whole target (since v0.21.0 it leaves a previous `~/.agents/skills/odoo19` install where it is: see [From an earlier version](#from-an-earlier-version)). See the [project capability contract](../odoo-environment/references/project-contract.md).
