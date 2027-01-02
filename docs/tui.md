# The terminal interface

`oasis tui` shows every worktree of a project in one screen, for the daily work: see what runs, start, restart and stop a
server, install, update and test a module, and follow the log. Run it yourself in a terminal; agents cannot
([policy](agent-contract.md)). `oasis tui --help` says where it opens from.

## What it shows

| Panel | Content |
| --- | --- |
| 1 Checkouts | Each worktree, its server's state and port, and its git branch; one that cannot be read shows its error |
| 2 Server | The selected checkout's database, address, process, dev mode and whole git branch |
| 3 Modules | Its modules with the version in the code and, while its server runs, whether each is installed there and in which version |
| 4 Log | The live server log, or the output of the last command |
| 5 Commands | Every command it ran, with its exit code and time |

- What it shows and copies is the real command: the odoo-bin line of a start, restart, install, update or test, and the
  `kill` of a stop. oasis still runs the action, with its guards. A dialog shows the home directory as `~` and only the
  ends of a value over 40 characters; `y` copies the whole line.
- The line is read in the background before the action starts, for 10 seconds at most. When it cannot be read, the
  dialog shows the `oasis` command and the reason, and the action still runs.
- To run a copied line by hand, set [`PGUSER` and `PGPASSWORD`](servers-and-ports.md#printing-the-native-command). The
  database and ports of a test are [an example](testing.md#printing-the-test-command).
- It never says that a module is up to date: code can change without its version changing.
- Looking at the modules never starts the database service.
- On a narrow terminal (80x24) panels 1 to 3 share one place, and so do 4 and 5.

## Keys

`?` lists them all. The ones to start with: `1` to `5` or `tab` choose a panel, the arrows move, `s` starts or restarts
the server and `x` stops it; `i`, `u` and `t` install, update and test the selected module; `f` shows the log or the last output on the whole
screen with its lines complete; `/` filters the modules and
`esc` clears the filter; `y` copies the command of the dialog or of the selected row (`ctrl+y` while typing); `q` quits,
stops no server and names the ones still running.

## How it is built

Go is optional. When it is present, [`install.sh`](install.md#installing-the-skills-and-the-cli-with-installsh) builds the
program, and Go may download the modules it needs. Without Go, or when the build fails (an older Go than the program asks
for, no network), everything else is installed and works, and a warning says why:

```text
install.sh: warning: oasis tui is not built (Go is not installed); every other command works without it
```

Install or update Go and run `install.sh` again. An install never keeps the program of the previous one.
