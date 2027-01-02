package main

import (
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"regexp"
	"slices"
	"strings"
	"syscall"
	"time"

	tea "charm.land/bubbletea/v2"
)

// The ids of the catalog's actions that have a key here.
const (
	runAction     = "server.run"
	stopAction    = "server.stop"
	installAction = "modules.install"
	updateAction  = "modules.update"
	testAction    = "tests.module"
)

// action is one of the catalog's: the template of a command and the inputs that fill it.
type action struct {
	ID, Label, Command string
	Argv               []token
	Inputs             []input
}

// token is a word, or an object that says how an answer becomes words (the docstring of tools/actions.py).
type token struct{ Word, Input, Option, Flag, Empty, Compact string }

func (t *token) UnmarshalJSON(data []byte) error {
	if data[0] == '"' {
		return json.Unmarshal(data, &t.Word)
	}
	type object token
	return json.Unmarshal(data, (*object)(t))
}

type input struct {
	ID, Label, Kind, Source, Pattern, Error, Hint string
	Required                                      bool
	AllowNew                                      bool `json:"allow_new"`
	Default                                       any
	Choices                                       []choice
}

type choice struct{ Value, Label, Warning string }

func (c *catalog) action(id string) *action {
	for i := range c.Actions {
		if a := &c.Actions[i]; a.ID == id && len(a.Argv) > 0 {
			return a
		}
	}
	return nil
}

// takes tells whether one of the inputs is chosen from a source.
func (a *action) takes(source string) bool {
	return slices.ContainsFunc(a.Inputs, func(in input) bool { return in.Source == source })
}

// build fills the template. An input without an answer passes nothing; an empty answer passes what the token says.
func (a *action) build(answers map[string]string) []string {
	argv := []string{}
	for _, t := range a.Argv {
		value, answered := answers[t.Input]
		switch {
		case t.Compact != "":
			argv = append(argv, t.Compact)
		case t.Input == "":
			argv = append(argv, t.Word)
		case !answered:
		case t.Flag != "":
			if value == "true" {
				argv = append(argv, t.Flag)
			}
		case value != "" && t.Option != "":
			argv = append(argv, t.Option, value)
		case value != "":
			argv = append(argv, value)
		case t.Empty != "":
			argv = append(argv, t.Empty)
		}
	}
	return argv
}

var safeWord = regexp.MustCompile(`^[A-Za-z0-9_@%+=:,./-]+$`)

// quote writes argv as one line for a POSIX shell, like Python's shlex.join.
func quote(argv []string) string {
	words := make([]string, len(argv))
	for i, word := range argv {
		if words[i] = word; !safeWord.MatchString(word) {
			words[i] = "'" + strings.ReplaceAll(word, "'", `'"'"'`) + "'"
		}
	}
	return strings.Join(words, " ")
}

const maxCommands = 100 // kept in the list; each one holds its output file open

// command is an action that ran, or runs, in this session.
type command struct {
	path, name, verb string // the checkout's path and name, and the oasis command
	native           *native
	output           *os.File
	started          time.Time
	waiting          bool // for its native line, which is read before anything changes
	done             bool
	code             int
	took             time.Duration
}

type endedMsg struct {
	ran  *command
	code int
	took time.Duration
}

// launch runs a command on its own, once its native line is read: a session of its own, so that closing the terminal
// does not reach it, and a file without a name for its output, so that it needs nothing of the TUI and leaves nothing
// behind.
func (m *model) launch(f *form, n *native) tea.Cmd {
	output, err := os.CreateTemp("", "oasis-tui-")
	if err != nil {
		m.notice = "✗ nothing ran: " + err.Error()
		return nil
	}
	os.Remove(output.Name())
	ran := &command{path: f.path, name: f.name, verb: f.action.Command, native: n, output: output,
		started: time.Now(), waiting: true}
	m.commands = append([]*command{ran}, m.commands...)
	if last := len(m.commands) - 1; last >= maxCommands && m.commands[last].done {
		m.commands[last].output.Close()
		m.commands = m.commands[:last]
	}
	m.notice = ran.name + ": " + ran.verb + " runs"
	if n.done {
		return tea.Batch(m.pick(ran), m.begin(ran))
	}
	return tea.Batch(m.pick(ran), m.readNative(f, n))
}

func (m *model) begin(ran *command) tea.Cmd {
	argv, output := ran.native.argv, ran.output
	ran.waiting, ran.started = false, time.Now()
	cmd := exec.Command(argv[0], argv[1:]...)
	cmd.Stdout, cmd.Stderr = output, output
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
	err := cmd.Start()
	return func() tea.Msg {
		code := 127
		if err != nil {
			fmt.Fprintln(output, err)
		} else {
			cmd.Wait()
			status := cmd.ProcessState.Sys().(syscall.WaitStatus)
			if code = status.ExitStatus(); status.Signaled() {
				code = 128 + int(status.Signal())
			}
		}
		return endedMsg{ran, code, time.Since(ran.started)}
	}
}

func (m *model) ended(msg endedMsg) tea.Cmd {
	msg.ran.done, msg.ran.code, msg.ran.took = true, msg.code, msg.took
	m.notice = fmt.Sprintf("✓ %s: %s ended, exit 0", msg.ran.name, msg.ran.verb)
	if msg.code != 0 {
		m.notice = fmt.Sprintf("✗ %s: %s failed, exit %d; 5 and enter show its output", msg.ran.name, msg.ran.verb, msg.code)
	}
	if i := m.index(msg.ran.path); i >= 0 {
		m.checkouts[i].asked = ""
	}
	return m.refresh()
}

// pick selects a command of the list: its output is the last output.
func (m *model) pick(c *command) tea.Cmd {
	m.picked = c
	// The file has no name; its descriptor gives it back.
	return m.out.open(fmt.Sprint(c.started), fmt.Sprintf("/proc/self/fd/%d", c.output.Fd()))
}

func (m *model) pickedIndex() int { return max(0, slices.Index(m.commands, m.picked)) }

// busy is the command that runs in a checkout, or in any of them without a path.
func (m *model) busy(path string) *command {
	for _, c := range m.commands {
		if !c.done && (path == "" || c.path == path) {
			return c
		}
	}
	return nil
}
