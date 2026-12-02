# Creating a module with Odoo's scaffold

`oasis scaffold` (since v0.24.0) creates a new module with Odoo's own template, inside one of the checkout's
addons paths:

```bash
~/.agents/skills/oasis/oasis --project /absolute/project scaffold <name> [--path <addons path>]
```

It runs `odoo-bin scaffold <name> <addons path>` with the environment's Python and the Odoo source of the
checkout's series section (`environment` and `community`, the same ones every command that runs Odoo uses), after
the runtime check those commands make (`odoo-bin --version` must report the series). Odoo writes the module from its
default template; oasis then sets `version` in the new `__manifest__.py` to `<series>.1.0.0` (`19.0.1.0.0`,
`15.0.1.0.0`; the template writes `'0.1'`) and changes nothing else: the name, author, category, depends, data
files and the rest of the template stay as Odoo wrote them. Odoo's output passes through, then oasis prints:

```text
Module created: <addons path>/<name> (version <series>.1.0.0)
```

It is Tier A in the [agent contract](agent-contract.md): the agent runs it alone.

## The addons path

The module goes to one of the checkout's `addons_paths` (the series section of the
[workspace file](workspace-file.md), resolved from the checkout). With a single addons path `--path` is optional;
with several it is required. `--path` must name one of them: an absolute path, or a path relative to the checkout
root (as `addons_paths` are written), whatever the current directory.

## Refusals

Each refusal exits 2 before anything is written and before Odoo runs (the paths are absolute):

| Case | Message |
| --- | --- |
| Wrong arguments | `Usage: <oasis> scaffold <name> [--path <addons path>]` |
| A name that does not match `^[a-z][a-z0-9_]*$` | `Invalid module name: <name>; use a lowercase letter, then lowercase letters, digits or underscores (^[a-z][a-z0-9_]*$).` |
| `--path` that is not an addons path of the checkout | `--path <given> is not an addons path of this checkout; use one of: <path>, <path>` |
| No `--path` with several addons paths | `This checkout has several addons paths; pass --path with one of: <path>, <path>` |
| The addons path is not a directory | `Addons path is not a directory: <path>` |
| `<addons path>/<name>` already exists (a directory, a file or a link) | `Module path already exists: <path>` |

A runtime that is not the checkout's series is refused as for the other commands (`Odoo runtime <series> is
required; ...`, exit 2), also before Odoo runs the scaffold.

## When odoo-bin fails

When `odoo-bin scaffold` exits with an error, oasis removes the module directory this run created (and nothing
else), prints `odoo-bin scaffold failed (exit <code>); removed <path>.` (or `nothing was created.` when Odoo wrote
nothing) and exits with odoo-bin's code. An interruption (Ctrl-C, SIGTERM, SIGHUP) removes it too: `Interrupted:
removed <path>.`, exit 130, 143 or 129. A generated manifest without a single plain `version` entry is removed as
well: `Cannot set the version in <path>/__manifest__.py: it has no single 'version' entry; removed <path>.`, exit 1.

## What it does not do

There are no project rules yet: oasis does not choose a name prefix, author, license or depends, and `setup` asks
nothing about the scaffold. Edit the new manifest as your project requires; development rules are a later design.
