// oasis-tui is the screen of `oasis tui`: every checkout of a project, its server, its modules and its live log.
// It holds no rule of oasis: `git worktree list` gives the checkouts and the oasis entry point tells the rest.
package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"syscall"

	tea "charm.land/bubbletea/v2"
	"github.com/charmbracelet/x/term"
)

func main() { os.Exit(run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr)) }

func run(args []string, stdin, stdout *os.File, stderr io.Writer) int {
	flags := flag.NewFlagSet("oasis-tui", flag.ContinueOnError)
	flags.SetOutput(stderr)
	flags.Usage = func() {
		fmt.Fprintln(stderr, "usage: oasis-tui --oasis <path of the oasis entry point> --project <checkout root>")
	}
	oasis, project := flags.String("oasis", "", ""), flags.String("project", "", "")
	if err := flags.Parse(args); err != nil {
		return 2
	}
	if *oasis == "" || *project == "" || flags.NArg() > 0 {
		flags.Usage()
		return 2
	}
	if !term.IsTerminal(stdin.Fd()) || !term.IsTerminal(stdout.Fd()) {
		fmt.Fprintln(stderr, "oasis tui: needs a terminal on stdin and stdout")
		return 2
	}
	// Bubble Tea handles INT and TERM; a closed terminal window sends HUP, and must end the children too.
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGHUP)
	defer stop()
	r := newRunner(*oasis)
	defer r.close()
	m := newModel(r, *project)
	_, err := tea.NewProgram(m, tea.WithContext(ctx), tea.WithInput(stdin), tea.WithOutput(stdout)).Run()
	m.beginWaiting()
	if err != nil && ctx.Err() == nil {
		fmt.Fprintln(stderr, "oasis tui:", err)
		return 1
	}
	if left := m.stillRunning(); left != "" && ctx.Err() == nil {
		fmt.Fprintln(stdout, left)
	}
	return 0
}
