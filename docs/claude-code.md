# Claude Code plugin

The oasis plugin is the Claude Code adapter of oasis (since v0.35.0): it brings the six `odoo-<topic>` skills and the
oasis guard into Claude Code, the way the [Gentle Shell layer](gentle-shell-layer.md) brings oasis into Gentle Shell.
With it, Claude Code is a harness with an oasis adapter ([guarantee level 2](agent-contract.md#guarantee-levels)).
The guard has no rules of its own: it asks the core, [`oasis guard check`](agent-contract.md#oasis-guard-check), and
passes its decision to Claude Code.

This repository is the plugin marketplace (`.claude-plugin/marketplace.json`, marketplace `oasis`) and the plugin
(`.claude-plugin/plugin.json`, plugin `oasis`, its version the one of `package.json`). The plugin holds the whole
bundle at a commit: the skills, `hooks/hooks.json`, the adapter `claude/hook.py` and the `oasis` entry point the hook
runs. oasis writes no Claude Code settings file: Claude Code's own plugin commands install, update, disable and remove
it.

## Install

```bash
claude plugin marketplace add skhol3/oasis#<tag>   # <tag>: a release, for example v0.35.0
claude plugin install oasis@oasis
```

`oasis@oasis` is the plugin `oasis` of the marketplace `oasis`. It installs for your user (every project); run
`/reload-plugins` in an open session, or start a new one. The skills appear as `oasis:odoo-backend`,
`oasis:odoo-environment` and the others. Claude Code keeps its copy in its plugin cache, not in `~/.claude/skills`.

Before it installs, Claude Code shows the plugin's details (its **Will install** list names the six skills and the two
PreToolUse hooks) and its trust warning: a plugin runs code on your machine. The hooks run `python3 -I -B
<plugin>/claude/hook.py`, which runs `python3 -B <plugin>/oasis guard check`; read those two files in the tag you
install. The hook needs `python3` (3.11 or later, as the CLI) on the PATH Claude Code starts it with.

The plugin brings no CLI on the PATH: the skills run `oasis` (or `~/.agents/skills/oasis/oasis`), which
[`./install.sh`](install.md#installing-the-skills-and-the-cli-with-installsh) installs. Use the plugin or
`./install.sh --claude`, not both: `--claude` copies the same six skills into `~/.claude/skills`, and with the plugin
Claude Code would list each skill twice (`odoo-backend` and `oasis:odoo-backend`). For Claude Code the plugin is the
recommended way, since only it brings the guard: run `./install.sh` without `--claude` for the CLI.

## Pin and update

`#<tag>` pins the marketplace to that release; without it the marketplace follows the repository's default branch.
Claude Code takes a new copy of the plugin only when its `version` changes (`claude plugin marketplace update oasis`
refreshes the pinned ref, `claude plugin update oasis@oasis` takes the new version). To move to another release,
remove the marketplace, which also uninstalls the plugin, and add it again at the new tag:

```bash
claude plugin marketplace remove oasis
claude plugin marketplace add skhol3/oasis#<new tag>
claude plugin install oasis@oasis
```

Then `/reload-plugins` in open sessions: until then their hooks keep running the previous copy.

## Turn it off or remove it

```bash
claude plugin disable oasis@oasis     # the guard and the skills stop; claude plugin enable oasis@oasis turns them on
claude plugin uninstall oasis@oasis
claude plugin marketplace remove oasis
```

With the plugin disabled, Claude Code is a harness without an adapter again ([level 3](agent-contract.md#guarantee-levels)).

## What the guard does

Before a Bash call (and a Monitor command, which Claude Code sends to the same hook) the hook asks
`oasis guard check --cwd <session directory> -` with the command on standard input; before an Edit, Write, MultiEdit
or NotebookEdit call it asks `oasis guard check --cwd <session directory> --edit <path>` (`file_path`, NotebookEdit's
`notebook_path`). The rules are those of the [Bash guard](bash-guard.md) and the
[setting files](bash-guard.md#the-setting-files):

| Core decision | What the hook answers | What happens |
| --- | --- | --- |
| `deny` | `permissionDecision: "deny"` with the core's reason | The call does not run; Claude reads the reason. In an Odoo project: raw `odoo-bin`, `psql`, `dropdb`, `oasis menu`; a Tier B command or a setting-file edit under `[tooling].agent_destructive = "deny"` |
| `ask` | `permissionDecision: "ask"` with what the confirmation asks: `oasis policy, Tier B (<operation>): a person confirms it first: <label>` | Claude Code's permission prompt asks you, in every permission mode: a Tier B oasis command (`drop-database`, `copy-database`, ...), with or without its `--confirm`, and an edit of a setting file. Where nobody can answer (a `-p` run), Claude Code refuses it |
| `allow` | Nothing (exit 0) | Claude Code's own permission flow applies, as with no hook |

An `allow` is never passed as `permissionDecision: "allow"`: that would skip Claude Code's own permission prompt and
grant more than Claude Code would. The guard only takes permissions away. An `ask` stays an `ask` whatever the
permission mode, `bypassPermissions` included: Claude Code's mode decides who answers it. `--confirm` still applies in
the CLI. `[tooling].agent_destructive = "allow"` lets a Tier B command run with no prompt from the guard (a
setting-file edit still asks). `OASIS_SCRATCH_ALLOW` is not read: the hook passes no `--scratch-dir`.

The guard fails closed. When it cannot decide (an input it cannot read, a tool it does not check, a relative or
missing path, a core that exits non-zero, prints anything but a decision, more than 1 MiB, or does not answer within
10 s) the hook exits 2 with `oasis guard: Claude Code's call was not checked: <why>. ...` on standard error, which
blocks the call. Each hook entry also sets `"onFailure": "block"` and a 30 s timeout, so a hook that cannot start
(no `python3`) or hangs blocks the call too.

It is a guard rail, not a sandbox ([What it does not catch](bash-guard.md#what-it-does-not-catch)), and it sees only
the tools its matchers name: an MCP tool or another tool that runs commands is not checked.
