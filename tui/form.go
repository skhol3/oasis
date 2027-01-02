package main

import (
	"context"
	"regexp"
	"slices"
	"strings"

	"charm.land/bubbles/v2/textinput"
	tea "charm.land/bubbletea/v2"
	"charm.land/lipgloss/v2"
	"github.com/charmbracelet/x/ansi"
)

// form is the dialog of one action of the selected checkout: its inputs, if any, and the real command they make.
type form struct {
	path, name          string
	action              *action
	module              string // the selected one when the dialog opened, for an action that takes one
	fields              []field
	at                  int    // the field that gets the keyboard
	waiting, noDatabase string // what the catalog says while the databases are listed, and when none is chosen
	labels              int    // the width of the fields' labels
	// The real commands of the answers so far by their oasis command, the one wanted now, and the one being read.
	natives         map[string]*native
	wanted, reading *native
	seq             int
	cancel          context.CancelFunc
	rows            int // what the last line read took, kept while the next one is read
}

type field struct {
	input
	text textinput.Model
	pick int    // the chosen one of its choices, -1 for none; only when it has them
	note string // the running server's value, or the default
}

type databasesMsg struct {
	path, out string
	err       error
}

func newText() textinput.Model {
	text := textinput.New()
	text.KeyMap.Paste.SetEnabled(false) // it would run a clipboard program; the terminal's own paste works
	return text
}

// openForm shows the dialog of an action, or says why it cannot.
func (m *model) openForm(id string) tea.Cmd {
	c := m.current()
	shown, all := m.modules()
	switch {
	case c == nil || c.cat == nil || c.cat.action(id) == nil:
		m.notice = "✗ the checkout's catalog does not give this action"
	case m.busy(c.path) != nil:
		m.notice = c.name() + ": " + m.busy(c.path).verb + " still runs; one action at a time"
	case id == stopAction && !c.running():
		m.notice = c.name() + ": no server runs"
	case c.cat.action(id).takes("modules") && all == 0:
		m.notice = c.name() + ": the checkout has no modules"
	case c.cat.action(id).takes("modules") && len(shown) == 0:
		m.notice = c.name() + ": no module passes the filter"
	}
	if m.notice != "" {
		return nil
	}
	a := c.cat.action(id)
	m.form = &form{path: c.path, name: c.name(), action: a, waiting: c.cat.Sources.Databases.Waiting,
		noDatabase: c.cat.Checkout.NoDatabase[a.Command], labels: 9, natives: map[string]*native{}}
	var cmd tea.Cmd
	for _, in := range a.Inputs {
		if in.Source == "modules" { // chosen in its panel, and no field
			m.form.module = shown[m.moduleIndex(shown)]
			continue
		}
		m.form.fields = append(m.form.fields, newField(in, c))
		m.form.labels = max(m.form.labels, lipgloss.Width(clean(in.Label)))
		if in.Source == "databases" {
			cmd = m.askDatabases(c)
			if m.form.noDatabase == "" {
				m.form.noDatabase = in.Hint // the command's own default
			}
		}
	}
	m.form.focus(0)
	return cmd
}

// newField starts with the running server's value, so that a restart changes only what the person changes; otherwise
// with the catalog's default, which for a text is only told.
func newField(in input, c *checkout) field {
	value, _ := in.Default.(string)
	server, note, unknown := c.cat.Checkout.Server, "", false
	live, known := map[string]*string{"database": server.Database, "dev": server.Dev}[in.ID]
	switch {
	case known && c.running() && live != nil:
		value, note = *live, "running: "+*live
		if value == "" {
			note += "off"
		}
	case known && c.running():
		value, note, unknown = "", "running: unknown", true
		if !in.Required {
			note += "; nothing is passed until you choose"
		}
	case in.Kind == "boolean":
		value, in.Choices = "false", []choice{{Value: "false", Label: "No"}, {Value: "true", Label: "Yes"}}
	case in.Kind == "text" && value != "":
		value, note = "", "empty: "+value
	case in.Source != "" && value != "":
		note = "default: " + value
	}
	fl := field{input: in, text: newText(), note: note}
	fl.text.SetValue(value)
	fl.pick = slices.IndexFunc(in.Choices, func(c choice) bool { return c.Value == value })
	if in.Choices != nil && unknown {
		fl.pick = -1
	} else if in.Choices != nil && fl.pick < 0 && value != "" { // given by hand to start, and not in the list
		fl.Choices = append(slices.Clone(in.Choices), choice{Value: value, Label: value})
		fl.pick = len(in.Choices)
	}
	return fl
}

func (m *model) askDatabases(c *checkout) tea.Cmd {
	argv, path := c.cat.Sources.Databases.Argv, c.path
	if c.listing || len(argv) == 0 {
		return nil
	}
	c.listing = true
	return func() tea.Msg {
		out, err := m.runner.run(m.runner.ctx, m.runner.aside, argv[0], argv[1:]...)
		return databasesMsg{path, out, err}
	}
}

func (m *model) listedDatabases(msg databasesMsg) {
	if i := m.index(msg.path); i >= 0 {
		c := &m.checkouts[i]
		c.listing, c.databases, c.listProblem = false, strings.Fields(msg.out), ""
		if trash, err := regexp.Compile(c.cat.Sources.Databases.Trash); err == nil && trash.String() != "" {
			c.databases = slices.DeleteFunc(c.databases, trash.MatchString)
		}
		if msg.err != nil {
			c.listProblem = "the databases cannot be listed: " + firstLine(msg.err.Error())
		}
	}
}

func (f *form) focus(at int) {
	if len(f.fields) > 0 {
		f.fields[f.at].text.Blur()
		f.at = (at + len(f.fields)) % len(f.fields)
		if f.fields[f.at].Choices == nil {
			f.fields[f.at].text.Focus()
		}
	}
}

// typing is the text that gets the letters, or nil when they are keys.
func (m *model) typing() *textinput.Model {
	text := &m.input
	if m.form != nil && len(m.form.fields) > 0 {
		text = &m.form.fields[m.form.at].text
	}
	if text.Focused() {
		return text
	}
	return nil
}

func (fl *field) value() string { return strings.TrimSpace(fl.text.Value()) }

// offered are the values the arrows go through in a text field.
func (m *model) offered(fl *field) (values []string) {
	if c := m.current(); c != nil && fl.Source == "databases" {
		if !fl.Required {
			values = append(values, "")
		}
		values = append(values, c.databases...)
	}
	return values
}

// problem is why a field's value cannot be passed, or empty.
func (m *model) problem(fl *field) string {
	value := fl.value()
	switch {
	case fl.Choices != nil || slices.Contains(m.offered(fl), value) || value == "" && !fl.Required:
		return ""
	case value == "":
		return "a value is required"
	}
	if ok, err := regexp.MatchString(fl.Pattern, value); !ok || err != nil {
		return fl.Error
	}
	return ""
}

func (f *form) argv() []string {
	answers := map[string]string{}
	for _, in := range f.action.Inputs {
		if in.Source == "modules" {
			answers[in.ID] = f.module
		}
	}
	for i := range f.fields {
		if fl := &f.fields[i]; fl.Choices == nil {
			answers[fl.ID] = fl.value()
		} else if fl.pick >= 0 {
			answers[fl.ID] = fl.Choices[fl.pick].Value
		}
	}
	return f.action.build(answers)
}

// ready goes to the first field that has a problem, if any.
func (m *model) ready() bool {
	for i := range m.form.fields {
		if problem := m.problem(&m.form.fields[i]); problem != "" {
			m.form.focus(i)
			m.notice = "✗ " + problem
			return false
		}
	}
	return true
}

func (m *model) formKey(msg tea.KeyPressMsg) (cmd tea.Cmd) {
	f, key, text := m.form, msg.String(), m.typing()
	step := map[string]int{"up": -1, "left": -1, "down": 1, "right": 1}[key]
	switch {
	case key == "esc":
		f.stopReading()
		m.form = nil
	case key == "tab":
		f.focus(f.at + 1)
	case key == "shift+tab":
		f.focus(f.at - 1)
	case key == "enter":
		if m.ready() {
			n := m.native()
			m.form = nil
			return m.launch(f, n)
		}
	case key == "ctrl+y" || key == "y" && text == nil: // ctrl+y also while a text gets the letters
		if m.ready() {
			return m.copy(m.native())
		}
	case text != nil && (key == "up" || key == "down"):
		if values := m.offered(&f.fields[f.at]); len(values) > 0 {
			at := slices.Index(values, f.fields[f.at].value()) + step
			text.SetValue(values[max(0, min(at, len(values)-1))])
			text.CursorEnd()
		}
	case text != nil:
		*text, cmd = text.Update(msg)
	case step != 0 && len(f.fields) > 0:
		fl := &f.fields[f.at]
		fl.pick = max(0, min(fl.pick+step, len(fl.Choices)-1))
	}
	return cmd
}

var formBack = lipgloss.Color("#242834")

// formView draws the dialog in at most h lines: the command and the keys always, the focused field when not all fit.
func (m *model) formView(w, h int) []string {
	f, end := m.form, []string{line(w, formBack)}
	keys := []string{"enter", "run", "esc", "cancel", "y", "copy"}
	if m.typing() != nil {
		keys[4] = "ctrl+y"
	}
	n, text, why := m.native(), "it is shown when the answers can be passed", ""
	if n != nil {
		text, why = n.shown(), n.problem
	}
	command, most := strings.Split(ansi.Hardwrap("$ "+clean(text), w-2, true), "\n"), h/2
	if why != "" {
		most--
	}
	if len(command) > most {
		command = append(command[:most-1], "… "+keys[4]+" copies all of it")
	}
	if n != nil && n.done {
		f.rows = len(command)
	}
	for len(command) < min(f.rows, most) { // so that the dialog does not jump at every letter
		command = append(command, "")
	}
	for _, part := range command {
		end = append(end, line(w, formBack, span{part, plain}))
	}
	if why != "" {
		end = append(end, line(w, formBack, span{"the real command cannot be read: " + why, warn}))
	}
	if len(f.fields) > 0 {
		keys = append(keys, "tab", "next field", "↑↓", "choose")
	}
	end = append(end, line(w, formBack), line(w, formBack, keySpans(keys)...))

	room := h - 1 - len(end)
	fields, at := m.fieldLines(w, 0)
	fields, at = m.fieldLines(w, max(0, min(5, room-len(fields))))
	if len(fields) > room {
		at = min(at, len(fields)-room)
		fields = fields[at : at+room]
	}
	about := f.name + " · " + f.action.Command
	if f.module != "" {
		about = f.module + " · " + about
	}
	head := line(w, formBack, span{f.action.Label, title}, span{"  " + about, dim})
	return append(append([]string{head}, fields...), end...)
}

// fieldLines also returns the focused field's first line; list is how many databases are shown under their field.
func (m *model) fieldLines(w, list int) (lines []string, at int) {
	margin := span{strings.Repeat(" ", m.form.labels+2), dim}
	say := func(text string, style lipgloss.Style) {
		if text != "" {
			for part := range strings.SplitSeq(ansi.Wrap(clean(text), w-4-m.form.labels, ""), "\n") {
				lines = append(lines, line(w, formBack, margin, span{part, style}))
			}
		}
	}
	for i := range m.form.fields {
		fl, back, label := &m.form.fields[i], formBack, dim
		if i == m.form.at {
			at, back, label = len(lines), selBack, accent
		}
		row := []span{{pad(fl.Label, m.form.labels) + "  ", label}}
		for j, c := range fl.Choices {
			mark := span{"○ " + c.Label + "   ", soft}
			if j == fl.pick {
				mark = span{"● " + c.Label + "   ", accent}
			}
			if width(row)+width([]span{mark}) > w {
				lines, row = append(lines, line(w, back, row...)), []span{margin}
			}
			row = append(row, mark)
		}
		if fl.Choices != nil {
			lines = append(lines, line(w, back, row...))
			say(fl.note, dim)
			if fl.pick >= 0 {
				say(fl.Choices[fl.pick].Warning, warn)
			}
			continue
		}
		lines = append(lines, line(w, back, append(append(row, textSpans(&fl.text)...), span{"  " + fl.note, dim})...))
		say(m.problem(fl), bad)
		if c := m.current(); c != nil && fl.Source == "databases" {
			if fl.value() == "" {
				say(m.form.noDatabase, warn)
			}
			if c.listing {
				say(m.form.waiting, dim)
			}
			say(c.listProblem, warn)
		}
		values := m.offered(fl)
		chosen := slices.Index(values, fl.value())
		from := max(0, min(chosen-list/2, len(values)-list))
		for j, name := range values[from:min(len(values), from+list)] {
			mark, style := "  ", soft
			if from+j == chosen {
				mark, style = "▸ ", accent
			}
			if name == "" {
				name = "none"
			}
			lines = append(lines, line(w, formBack, margin, span{mark + name, style}))
		}
	}
	return lines, at
}
