# Debugging Odoo with an editor

`oasis start --debug` runs this checkout's Odoo server under [debugpy](https://github.com/microsoft/debugpy), so an
editor (VS Code, Zed or any other client of the Debug Adapter Protocol) can attach to it, stop at breakpoints and step
through the checkout's modules and Odoo itself (v0.23.0).

## Start Odoo under debugpy

```bash
oasis start --debug -d <database>            # debugpy on 127.0.0.1:5678
oasis start --debug=5690 -d <database>       # another port
oasis start --detach --debug -d <database>   # in the background
```

- `--debug` (port 5678) or `--debug=<port>` goes before the Odoo options, after `--print-command` and before or after
  `--detach`. Anywhere else before `--` it is refused: `--debug must come before the Odoo options.` (exit 2). There is no
  `--debug <port>` form: the next word would be an Odoo option.
- The environment's Python runs `-m debugpy --listen 127.0.0.1:<port> --wait-for-client <odoo-bin>` followed by the
  options start passes without `--debug` (the same `-c`, `--addons-path`, `--data-dir`, ports and your options). The
  environment is the same too: the database account still reaches Odoo as `PGUSER` and `PGPASSWORD`, never on the
  command line. Odoo starts only once an editor attaches.
- debugpy listens on `127.0.0.1` only: an editor on the same machine attaches. To debug from another machine, forward
  the port over SSH (`ssh -L 5678:127.0.0.1:5678 <host>`) instead of opening it.
- A foreground server prints, after its usual line, `oasis start: debugpy listens on 127.0.0.1:<port>; Odoo starts once
  your editor attaches (docs/debugging.md).` on stderr.
- With `--detach`, start returns as soon as debugpy listens (not Odoo, which waits for the editor) and prints
  `pid=<pid> port=<port> log=<path> debug=127.0.0.1:<port>`. When debugpy does not listen in time the server is stopped:
  `debugpy did not listen on 127.0.0.1:<port> within <s> s and Odoo was stopped; the end of <log>:` and its last lines
  (exit 1).
- A batch run may be debugged too (`oasis start --debug -d <database> -u <module> --stop-after-init`); `--version` and
  `--help` with other options may not (`--debug starts Odoo; it cannot be combined with --help or --version.`, exit 2).
- `oasis start --print-command --debug ...` prints the debug command line and runs nothing.
- After the port options `--debug` adds `--workers=0 --limit-time-real=0 --limit-time-real-cron=0`, which turn off
  Odoo's time limits ([Time limits](#time-limits)); `--print-command` shows them.
- The server record, `status` and `stop` are the same as without `--debug` ([Servers and ports](servers-and-ports.md)).
  debugpy's adapter is a process of its own; it ends once the server has stopped and the editor has disconnected.

Refusals, all with exit 2 and nothing started:

| Refusal | When |
| --- | --- |
| `Invalid debug port: <value>; pass --debug or --debug=<port> (1-65535).` | the value is not a port number |
| `Debug port <port> is in use on 127.0.0.1; pass another --debug=<port> or stop what uses it.` | another process (another checkout's debugged server, say) listens on it |
| `Debug port <port> is also a port of the Odoo server; pass another --debug=<port>.` | it is the server's HTTP or second (gevent, longpolling) port |
| `debugpy is not installed in the environment <environment>; --debug runs Odoo under it and oasis installs nothing: install it with your own tool, for example uv pip install --python <python> debugpy or <python> -m pip install debugpy.` | the environment's Python cannot import debugpy |

## Time limits

Odoo limits how long a request may run: `limit_time_real`, 120 s by default, and for a cron job
`limit_time_real_cron` when it is above 0. When a request held at a breakpoint stays past that limit, Odoo's threaded
server logs `virtual real time limit (120/120s) reached` and `Initiating server reload`, then re-executes itself. The
new process cannot reach the debugger again, so the server ends and the debug session is lost (found in a field run).

To prevent it, `start --debug` (and `restart` keeping it) adds these three options to the Odoo command line:

| Option | Why |
| --- | --- |
| `--workers=0` | Odoo runs threaded. In that mode `0` turns the limits off; it is also oasis's mode without `--debug` unless `odoo.conf` sets `workers`. |
| `--limit-time-real=0` | no real-time limit per request |
| `--limit-time-real-cron=0` | cron jobs use the request limit, so no limit for them either |

An option you pass yourself is not added, and your value wins. This also covers an abbreviation Odoo accepts,
such as `--limit-time-real-c=60`. To keep a limit while you debug, pass it:

```bash
oasis start --debug -d <database> --limit-time-real=600   # a request still ends after 600 s
```

The limits on the command line win over `odoo.conf`, so an `odoo.conf` limit does not apply under `--debug` unless you
pass it too. Without `--debug` nothing is added.

`--debug` is for the threaded server. Prefork mode (`--workers` other than 0) is not debugged this way: there `0`
would make Odoo's main process kill every worker at once. When you pass `--workers=<n>` other than 0, `--debug` adds
none of the three options and the server keeps its own limits. When start runs Odoo (not with `--print-command`), it
prints `oasis start: --workers=<n> runs Odoo in prefork mode: --debug adds no --workers=0, --limit-time-real=0 or
--limit-time-real-cron=0 and its time limits stay (docs/debugging.md).` on stderr.

An `odoo.conf` that sets `workers` is overridden by the added `--workers=0`; pass `--workers=<n>` to keep prefork.

## Install debugpy

debugpy belongs in the project's environment, which is yours: oasis never installs it. Install it with your own tool:

```bash
uv pip install --python <environment>/bin/python debugpy
# or
<environment>/bin/python -m pip install debugpy
```

`oasis doctor --environment` says whether it is there: `PASS debugpy=<version>`, or `WARN debugpy=missing` with the
same command; the warning never counts as a failure, since only `start --debug` needs debugpy
([Checking the environment](checking-environment.md)).

## Restart

`oasis restart` keeps `--debug` the way it keeps `--dev`: a server that runs under debugpy restarts under it, on the
same port, read from the running server's command line, with the [time limit options](#time-limits) added again
(unless you pass them). `oasis restart --debug[=<port>]` (before the Odoo options)
restarts it under debugpy on that port, also one that ran without it. A server that ran without `--debug` restarts
without it unless you pass it; to drop it, run `oasis stop`, then `oasis start` without `--debug`. Its refusals (the
port, debugpy missing) come before the server is stopped. After each restart the editor attaches again: Odoo waits
for it.

## Attach from VS Code

With the Python Debugger extension (`ms-python.debugpy`), add an attach configuration to `.vscode/launch.json`:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Attach to Odoo (oasis start --debug)",
      "type": "debugpy",
      "request": "attach",
      "connect": { "host": "127.0.0.1", "port": 5678 },
      "justMyCode": false
    }
  ]
}
```

- `port` is the one you gave `--debug` (5678 by default).
- `justMyCode: false` lets you stop in Odoo's own source and in the modules outside the opened folder.
- No `pathMappings` are needed: Odoo runs on the same machine, with the same paths the editor opens. Add them only when
  the paths differ, for example over an SSH tunnel to a checkout at another path:
  `"pathMappings": [{ "localRoot": "${workspaceFolder}", "remoteRoot": "/home/you/odoo/acme" }]`.

Start Odoo with `oasis start --debug ...`, then run the configuration (F5): Odoo starts and stops at your breakpoints.

## Attach from Zed

Add an attach configuration to `.zed/debug.json` in the checkout:

```json
[
  {
    "label": "Attach to Odoo (oasis start --debug)",
    "adapter": "Debugpy",
    "request": "attach",
    "connect": { "host": "127.0.0.1", "port": 5678 },
    "justMyCode": false
  }
]
```

The fields are debugpy's attach settings, the same as VS Code's: the port you gave `--debug`, and `pathMappings` only
when the paths differ. Start Odoo with `oasis start --debug ...`, then pick the configuration from the debugger
(F4).

## Several checkouts

Each debugged server needs its own debug port: give a second checkout's server another one, for example
`oasis start --debug=5679` in a linked worktree, and a configuration with that port.
