# oasis — Odoo Agent Skills & Infrastructure Scripts

## Project

- This repository is the source of the global Odoo agent bundle: the `oasis` entry point, its
  guarded `tools/`, the `odoo-<topic>` skills (a reference per series), the Gentle Shell layer
  (`pi/`) and docs.
- oasis is a deterministic toolkit for coding agents, not a harness: a harness is the agent loop (model calls, tool
  execution, context, permissions, sessions, UI: Pi/Gentle Shell, Claude Code, Codex). oasis gives agents guarded
  commands, skills and an agent contract; the Gentle Shell layer (`pi/`) is an adapter of oasis into one harness.
- Agents never read this repository directly. `install.sh` copies the committed HEAD to
  `~/.agents/skills/oasis`; uncommitted edits are never installed.
- Code, comments, commit messages and documentation are in English.
- Plans: a `vX.Y.Z S#` (or `L#`) citation in code, tests or docs names `odd/tasks/vX.Y.Z.md` as it is at tag `vX.Y.Z`
  (`git show vX.Y.Z:odd/tasks/vX.Y.Z.md`). Main keeps only the plan of the release in progress: the release
  commit's cleanup removes the previous released plans, which stay in their tags.

## Boundaries

- Editable: everything in this repository.
- Read-only unless the user explicitly authorizes the exact path: `~/.agents/skills/oasis`
  (install target, changed only through `install.sh`), Odoo projects that use the bundle,
  Odoo source trees, environments and databases.
- Never print or copy credentials: project `.env` files and `odoo.conf` passwords stay where they are.
- Never unpack historical archives under a skill discovery directory.

## Compatibility

Several Odoo projects depend on the installed bundle. Treat as a contract: the one entry point
`oasis` (its command names, options, exit codes and output), the install directory
`~/.agents/skills/oasis` that project wrappers call, the Gentle Shell names (the `oasis_*` tools and
`/oasis`), the `oasis-workspace.toml` keys (with `oasis-checkout.toml`), database prefix guards and
the skill names. Changing or removing any of them needs an explicit decision, a `**Contract:**`
entry in the changelog and, when a project has to run something, a line in
[From an earlier version](docs/install.md#from-an-earlier-version).

## What gets in

- A new command, option, setting or guard rule names, in its plan, the real project case that needs it: something that
  happened, not something that could. Without one it is not built.
- When another tool already does it (`uv`, `pip`, git, Docker), oasis uses it or checks it and never replaces it.
- The plan writes the limit before the work starts: what it covers, what it leaves out and how much work it is worth.
- Work that reaches twice what its plan expected stops, and the user decides whether it goes on.
- A review finding is not an order: one that breaks a real use is fixed; a contrived one is written down as a known limit.
- The guard is a rail, not a sandbox, and is frozen since v0.36.0: a shell form it misses is written down as a known
  limit unless it caused damage in a real project.
- Each minor release looks at what no real project used in the last 60 days and proposes what to remove.
- A fact lives in one place (help text, one docs page or the changelog); the others link to it.

## Verification

Run before every commit:

```bash
python3 -B -m unittest discover -s tests
```

Tests use synthetic fixtures; they must never touch a real project, database or the install
target. Install only after the suite passes and the change is committed:

```bash
./install.sh            # or ./install.sh --target /absolute/scratch/oasis to try it
```

## Releases

Versions follow Semantic Versioning and are tagged on `main` only:

0. Run the agent field run of [docs/release-gate.md](docs/release-gate.md) and add its row: the
   release is blocked when the human handoffs grow over the previous release.
1. In the release pull request, move the `[Unreleased]` entries of `CHANGELOG.md` under the
   new version and set the same `version` in `package.json` and `.claude-plugin/plugin.json` (patch: fixes; minor: additions,
   or contract changes while `0.x`; major: contract changes after `1.0.0`). Commit as
   `chore(release): vX.Y.Z`. Update the compare links at the bottom of the changelog:
   `[Unreleased]` compares `vX.Y.Z...HEAD` and the new `[X.Y.Z]` points to its release.
2. Merge the pull request to `main`.
3. On the updated `main`, run the test suite, then tag: `git tag -a vX.Y.Z -m "oasis vX.Y.Z"` and push the tag.
4. Publish the GitHub release with the changelog section as notes.
5. Move the Gentle Shell package to the new tag: `gentle-shell remove git:github.com/skhol3/oasis@<old tag>`,
   then `gentle-shell install git:github.com/skhol3/oasis@vX.Y.Z` and `/reload` open sessions. Sessions load
   that fixed copy, so work in this checkout never changes what they run.

`install.sh` records the installed `version` and commit in `.oasis-install.json`.
