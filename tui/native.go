package main

import (
	"context"
	"errors"
	"os"
	"regexp"
	"slices"
	"strings"
	"time"

	tea "charm.land/bubbletea/v2"
)

// native is the real command behind one of oasis: its odoo-bin line, or the kill of stop, as --print-command tells it.
type native struct {
	argv    []string // the oasis command
	done    bool
	line    string // exactly as it was told
	problem string // why there is no line
}

type (
	// pausedMsg comes a moment after the last change of the answers.
	pausedMsg struct {
		form *form
		of   *native
	}
	nativeMsg struct {
		form *form
		seq  int
		of   *native
		line string
		err  error
	}
)

// native is the one of the form's answers, or nil while one of them cannot be passed.
func (m *model) native() *native {
	f := m.form
	for i := range f.fields {
		if m.problem(&f.fields[i]) != "" {
			return nil
		}
	}
	argv := f.argv()
	key := quote(argv)
	if f.natives[key] == nil {
		f.natives[key] = &native{argv: argv}
	}
	return f.natives[key]
}

// followAnswers asks for the line of the open form's answers once they stay the same for a moment.
func (m *model) followAnswers() tea.Cmd {
	if m.form == nil {
		return nil
	}
	f, n := m.form, m.native()
	if n == f.wanted {
		return nil
	}
	if f.wanted = n; n == nil || n.done {
		return nil
	}
	return tea.Tick(m.nativeWait, func(time.Time) tea.Msg { return pausedMsg{f, n} })
}

// readNative runs a form's command with --print-command, and ends the read of its earlier answers.
func (m *model) readNative(f *form, n *native) tea.Cmd {
	if n.done || n == f.reading {
		return nil
	}
	f.stopReading()
	ctx, cancel := context.WithCancel(m.runner.ctx)
	f.seq++
	f.reading, f.cancel = n, cancel
	// The command word comes after `<oasis> --project <path>`.
	argv, seq := slices.Clone(n.argv), f.seq
	at := 3 + slices.Index(argv[min(3, len(argv)):], f.action.Command)
	if at < 3 { // without the option this would run the action
		cancel()
		return func() tea.Msg { return nativeMsg{f, seq, n, "", errors.New("the catalog's command is not known")} }
	}
	argv = slices.Insert(argv, at+1, "--print-command")
	return func() tea.Msg {
		defer cancel()
		line, err := m.runner.run(ctx, m.runner.natives, argv[0], argv[1:]...)
		return nativeMsg{f, seq, n, strings.TrimSuffix(line, "\n"), err}
	}
}

func (f *form) stopReading() {
	if f.reading != nil {
		f.cancel()
		f.reading = nil
	}
}

// toldNative keeps the line and starts the action that waits for it, also without a line.
func (m *model) toldNative(msg nativeMsg) tea.Cmd {
	if msg.form.reading != msg.of || msg.form.seq != msg.seq {
		return nil // ended for a later one
	}
	msg.form.reading = nil
	n := msg.of
	n.done, n.line = true, msg.line
	if msg.err != nil {
		n.problem = firstLine(msg.err.Error())
	} else if n.line == "" || strings.Contains(n.line, "\n") {
		n.problem = "its answer is not one line"
	}
	for _, c := range m.commands {
		if c.native == n && c.waiting {
			return m.begin(c)
		}
	}
	return nil
}

// beginWaiting starts, when the TUI ends, the actions whose line is still being read.
func (m *model) beginWaiting() {
	for _, c := range m.commands {
		if c.waiting {
			m.begin(c)
		}
	}
}

// whole is what y copies; without a line, the oasis command.
func (n *native) whole() string {
	if n.problem != "" {
		return quote(n.argv)
	}
	return n.line
}

func (n *native) shown() string {
	switch {
	case !n.done:
		return "reading the command…"
	case n.problem != "":
		return quote(n.argv)
	}
	return abbreviate(n.line)
}

func (m *model) copy(n *native) tea.Cmd {
	if !n.done {
		m.notice = "✗ the command is still being read"
		return nil
	}
	m.notice = "✓ copied to the terminal's clipboard"
	return tea.SetClipboard(n.whole())
}

var (
	shellWord  = regexp.MustCompile(`(?:[^\s'"]|'[^']*'|"[^"]*")+`)
	shellQuote = regexp.MustCompile(`'([^']*)'|"([^"]*)"`)
	optionName = regexp.MustCompile(`^--?[A-Za-z][\w-]*=`)
)

// abbreviate shows a line of shlex.join with the home directory as ~ and only the ends of a value of more than 40
// characters.
func abbreviate(line string) string {
	home, _ := os.UserHomeDir()
	inHome := regexp.MustCompile(`(^|[=,:])` + regexp.QuoteMeta(strings.TrimRight(home, "/")) + `(/|$|[,:])`)
	words := shellWord.FindAllString(line, -1)
	for i, word := range words {
		word = shellQuote.ReplaceAllString(word, "$1$2")
		if len(home) > 1 {
			word = inHome.ReplaceAllString(word, "${1}~${2}")
		}
		name := optionName.FindString(word)
		if value := []rune(word[len(name):]); len(value) > 40 {
			word = name + string(value[:20]) + "…" + string(value[len(value)-19:])
		}
		if words[i] = word; !safeWord.MatchString(strings.NewReplacer("~", "", "…", "").Replace(word)) {
			words[i] = quote([]string{word})
		}
	}
	return strings.Join(words, " ")
}
