# oasis documentation

oasis is a deterministic toolkit for coding agents, not a harness: the harness (Pi with Gentle Shell, Claude Code,
Codex) runs the agent loop, and oasis gives its agent guarded commands, skills and an
[agent contract](agent-contract.md); the [Gentle Shell layer](gentle-shell-layer.md) is an adapter of oasis into
one harness.

One topic per file. Start from the group that matches what you are doing; the
[project README](../README.md) gives the overview.

## New user

| Documentation | Purpose |
| --- | --- |
| [Install or update](install.md) | `install.sh` (the CLI and the skills, all you need) and the optional adapters |
| [Setting up a new workspace](new-workspace.md) | Start here: from a clone to `doctor` and a database with `oasis setup`; where each value lives, an example tree, the steps by hand |
| [Setting up a checkout with oasis setup](setup.md) | `oasis setup` reference: the plan, then `--apply` creates only what is missing |
| [New project: deliberate setup](project-setup.md) | Workspace file and the entry point |
| [Checking the environment](checking-environment.md) | `doctor` and `doctor --environment`: the environment and the dependencies it is missing |
| [Workspace file](workspace-file.md) | One `oasis-workspace.toml` for every checkout |
| [Gentle Shell layer](gentle-shell-layer.md) | Optional adapter: installing the package, the agent tools and `/oasis` |

## Daily user

| Documentation | Purpose |
| --- | --- |
| [Action menu](action-menu.md) | `oasis menu`, the everyday operations of a checkout in a terminal |
| [The terminal interface](tui.md) | `oasis tui`: every checkout of the project in one screen; what it shows, its keys, how it is built |
| [Servers and ports per checkout](servers-and-ports.md) | `start`, `restart`, `stop`, `status`, ports, the database service (`start-postgres`) and `odoo-shell` (`--script`) |
| [Debugging Odoo with an editor](debugging.md) | `start --debug[=port]` runs Odoo under debugpy; `restart` keeps it; attaching from VS Code and Zed |
| [Tests and test databases](testing.md) | `test-module`, `verify-module`, `--only`, `--reuse` and compact evidence |
| [Disposable test databases](disposable-test-databases.md) | Per-run databases and `prune-test-databases` after interrupted runs |
| [Module translations](translations.md) | `export-translations` writes a module's `.pot` or `.po` files from a database; `load-translations` loads a `.po` file into one |
| [Database trash](trash.md) | `drop-database` moves to the trash; `trash`, `trash restore` and `trash empty` |
| [Fresh development database with role accounts](dev-database.md) | `create-database`, demo data and credentials; development users per series; `adopt-database` for a database made before oasis; `copy-database` copies a database with its filestore |
| [Checkouts and worktrees](checkouts-and-worktrees.md) | Checkout identity, databases per checkout and `create-worktree` |
| [Path-free odoo.conf](path-free-odoo-conf.md) | `--addons-path` and `--data-dir` on the command line |
| [Troubleshooting](troubleshooting.md) | Tool-manager shims and known failures |

## Agent and skill author

| Documentation | Purpose |
| --- | --- |
| [Agent contract](agent-contract.md) | The policy table (`oasis policy --json`): each operation's tier and why; `--confirm` for Tier B |
| [Claude Code plugin](claude-code.md) | The Claude Code adapter: install, update and turn off the plugin; what its guard denies, asks and leaves to Claude Code |
| [Release gate](release-gate.md) | The agent field run before each release and its handoff count |
| [Recipe evals](recipe-evals.md) | `tools/recipe_evals.py`: whether an agent wrote its series' forms, and the release gate tasks |
| [Gentle Shell layer](gentle-shell-layer.md) | Agent tools, their output and the prompt context |
| [Bash guard](bash-guard.md) | Which agent bash commands run, wait for the user's confirmation or are blocked; `agent_destructive` |
| [Subagents](subagents.md) | The overlay that gives Gentle Shell subagents the `oasis_*` tools |
| [Static inspection without starting Odoo](static-inspection.md) | `find-module`, `model-info`, `view-info`, `xmlid-info` and `module-info` |
| [Lint one module without starting Odoo](lint-module.md) | `lint-module` with the project's Pylint rcfile |
| [Creating a module with Odoo's scaffold](scaffold.md) | `scaffold <name> [--path <addons path>]`: Odoo's template, version `<series>.1.0.0` |
| [Project capability contract](../odoo-environment/references/project-contract.md) | What the tools read from `[tooling]` |

## Contributor

| Documentation | Purpose |
| --- | --- |
| [How oasis is built](architecture.md) | The layers and who calls whom, the commands by job, the shared modules, where the policy lives, how to add a command and the known growth problems |
| [Changelog](../CHANGELOG.md) | Releases and contract changes |

Contributor rules are in `AGENTS.md` in the source repository; it is not installed.
