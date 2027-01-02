package main

import (
	"context"
	"fmt"
	"path/filepath"
	"strings"
	"time"

	"charm.land/bubbles/v2/textinput"
	tea "charm.land/bubbletea/v2"
)

const (
	checkoutsPanel = iota + 1
	serverPanel
	modulesPanel
	logPanel
	commandsPanel
)

type checkout struct {
	worktree
	cat     *catalog // nil until it is read, or when it cannot be
	problem string   // why the catalog cannot be read
	// What module-state told of the running server's database: the states, or why there are none.
	database string
	mods     map[string]installed
	note     string
	asked    string // the server and database they were asked for; empty asks again
	// What list-databases told for the form.
	listing     bool
	databases   []string
	listProblem string
}

func (c *checkout) name() string {
	if c.cat != nil {
		return c.cat.Checkout.Name
	}
	return filepath.Base(c.path)
}

func (c *checkout) running() bool { return c.cat != nil && c.cat.Checkout.Server.State == "running" }

// stillRunning names the servers that go on when the TUI ends, or is empty.
func (m *model) stillRunning() string {
	servers := []string{}
	for i := range m.checkouts {
		if c := &m.checkouts[i]; c.running() {
			name := clean(c.name())
			if port := c.cat.Checkout.Server.Port; port != nil {
				name += fmt.Sprintf(" :%d", *port)
			}
			servers = append(servers, name)
		}
	}
	if len(servers) == 0 {
		return ""
	}
	return "Still running: " + strings.Join(servers, ", ")
}

// liveDatabase is the running server's database, or empty.
func (c *checkout) liveDatabase() string {
	if c.running() && c.cat.Checkout.Server.Database != nil {
		return *c.cat.Checkout.Server.Database
	}
	return ""
}

type (
	listMsg struct {
		round int
		name  string
		trees []worktree
		err   error
	}
	catalogMsg struct {
		round int
		path  string
		cat   *catalog
		err   error
	}
	stateMsg struct {
		seq  int
		path string
		key  string
		mods map[string]installed
		note string
	}
	refreshMsg struct{ round int }
)

type model struct {
	runner                  *runner
	project, name           string
	refreshEvery, pollEvery time.Duration
	nativeWait              time.Duration // how long the answers stay the same before their command is read
	width, height           int

	checkouts []checkout
	selected  string // the selected checkout's path
	listErr   error

	// A round reads the list and every catalog; the next one waits for its end.
	round, pending int
	running, again bool
	refreshed      time.Time

	// The module states are asked for the selected checkout only, and again only when its server or database is another
	// one, after an action or with r; an answer counts when its seq is the last one.
	stateSeq    int
	stateBusy   bool
	stateOf     string // the checkout asked about
	stateCancel context.CancelFunc

	focus, rail int // the panel that gets the keyboard, and the last one of the first three
	low         int // the last one of the other two; narrow screens show only that one
	help        bool
	input       textinput.Model
	module      string // the selected module's name
	checkoutOff int
	moduleOff   int

	log, out   *pager // the selected checkout's log, and the picked command's output
	showOut    bool   // the output is shown in the log's place
	full       bool   // the log or the output has the whole screen, its lines complete
	errorTop   int
	commands   []*command // newest first
	picked     *command
	commandOff int

	form    *form  // the open dialog, or nil
	notice  string // one line until the next key
	leaving bool   // q was pressed while an action runs
}

func newModel(r *runner, project string) *model {
	return &model{runner: r, project: project, refreshEvery: 5 * time.Second, pollEvery: 400 * time.Millisecond,
		focus: checkoutsPanel, rail: checkoutsPanel, low: logPanel, input: newText(),
		log: &pager{}, out: &pager{}, nativeWait: 150 * time.Millisecond}
}

func (m *model) Init() tea.Cmd { return m.startRound() }

func (m *model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	var cmd tea.Cmd
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width, m.height = msg.Width, msg.Height
	case tea.KeyPressMsg:
		cmd = m.pressed(msg)
	case listMsg:
		if msg.round == m.round {
			cmd = m.listed(msg)
		}
	case catalogMsg:
		if msg.round == m.round {
			cmd = m.catalogued(msg)
		}
	case stateMsg:
		if msg.seq == m.stateSeq {
			m.stateBusy = false
			if i := m.index(msg.path); i >= 0 && m.checkouts[i].asked == msg.key {
				m.checkouts[i].mods, m.checkouts[i].note = msg.mods, msg.note
			}
		}
	case refreshMsg:
		if msg.round == m.round && !m.running {
			cmd = m.startRound()
		}
	case linesMsg:
		if msg.seq == msg.pager.seq {
			msg.pager.add(msg.chunk)
			cmd = tea.Tick(m.pollEvery, func(time.Time) tea.Msg { return pollMsg{msg.pager, msg.seq} })
		}
	case pollMsg:
		if msg.seq == msg.pager.seq {
			cmd = msg.pager.read()
		}
	case databasesMsg:
		m.listedDatabases(msg)
	case pausedMsg:
		if msg.form == m.form && msg.of == msg.form.wanted {
			cmd = m.readNative(msg.form, msg.of)
		}
	case nativeMsg:
		cmd = m.toldNative(msg)
	case endedMsg:
		cmd = m.ended(msg)
	default:
		if text := m.typing(); text != nil { // paste
			*text, cmd = text.Update(msg)
		}
	}
	cmd = tea.Batch(cmd, m.followAnswers(), m.endRound())
	m.keepInView()
	return m, cmd
}

func (m *model) startRound() tea.Cmd {
	m.round++
	m.running, m.again = true, false
	m.pending = 1 // the list itself
	round := m.round
	return func() tea.Msg {
		name, trees, err := m.runner.worktrees(m.project)
		return listMsg{round, name, trees, err}
	}
}

// refresh starts a round now, or right after the one that runs.
func (m *model) refresh() tea.Cmd {
	if m.running {
		m.again = true
		return nil
	}
	return m.startRound()
}

func (m *model) endRound() tea.Cmd {
	if !m.running || m.pending > 0 {
		return nil
	}
	m.running = false
	if m.listErr == nil {
		m.refreshed = time.Now()
	}
	if m.again {
		return m.startRound()
	}
	round := m.round
	return tea.Tick(m.refreshEvery, func(time.Time) tea.Msg { return refreshMsg{round} })
}

func (m *model) listed(msg listMsg) tea.Cmd {
	m.pending--
	m.listErr = msg.err
	cmds := []tea.Cmd{}
	if msg.err == nil { // otherwise the checkouts known so far are still worth reading
		m.name = msg.name
		before, near := m.selected, max(0, m.index(m.selected))
		checkouts := make([]checkout, len(msg.trees))
		for i, tree := range msg.trees {
			if old := m.index(tree.path); old >= 0 {
				checkouts[i] = m.checkouts[old]
			}
			checkouts[i].worktree = tree
			if m.selected == "" && samePath(tree.path, m.project) {
				m.selected = tree.path
			}
		}
		m.checkouts = checkouts
		if m.index(m.selected) < 0 && len(checkouts) > 0 {
			m.selected = checkouts[min(near, len(checkouts)-1)].path
		}
		if m.selected != before {
			cmds = append(cmds, m.selectionChanged())
		}
	}
	if m.form != nil && m.index(m.form.path) < 0 {
		m.form, m.notice = nil, "✗ the checkout is gone"
	}
	for _, c := range m.checkouts {
		m.pending++
		round, path := m.round, c.path
		cmds = append(cmds, func() tea.Msg {
			cat, err := m.runner.catalog(path)
			return catalogMsg{round, path, cat, err}
		})
	}
	return tea.Batch(cmds...)
}

func samePath(a, b string) bool {
	realA, errA := filepath.EvalSymlinks(a)
	realB, errB := filepath.EvalSymlinks(b)
	return errA == nil && errB == nil && realA == realB
}

func (m *model) catalogued(msg catalogMsg) tea.Cmd {
	m.pending--
	i := m.index(msg.path)
	if i < 0 {
		return nil
	}
	c := &m.checkouts[i]
	c.cat, c.problem = msg.cat, ""
	if msg.err != nil {
		c.problem = msg.err.Error()
	}
	if database := c.liveDatabase(); database != c.database {
		c.database, c.mods, c.note = database, nil, ""
	}
	if c.path != m.selected {
		return nil
	}
	return m.selectionChanged()
}

func (m *model) index(path string) int {
	for i := range m.checkouts {
		if m.checkouts[i].path == path {
			return i
		}
	}
	return -1
}

// current is the selected checkout, or nil before the first list.
func (m *model) current() *checkout {
	if i := m.index(m.selected); i >= 0 {
		return &m.checkouts[i]
	}
	return nil
}

// selectionChanged follows the selected checkout: another one, or new facts about the same one.
func (m *model) selectionChanged() tea.Cmd {
	var list tea.Cmd
	// Ahead of the dialogs, once, and only where a server already keeps the database service running.
	if c := m.current(); c != nil && c.running() && c.databases == nil {
		list = m.askDatabases(c)
	}
	return tea.Batch(m.askStates(), m.openLog(), list)
}

// askStates reads the module states of the selected checkout, only when its server runs with a known database.
func (m *model) askStates() tea.Cmd {
	c, key := m.current(), ""
	if c == nil {
		return nil
	}
	if c.database != "" {
		key = told(c.cat.Checkout.Server.PID) + " " + c.database
	}
	if c.asked == key {
		return nil
	}
	if m.stateBusy { // one question at a time; the other checkout is asked again when it is selected
		m.stateCancel()
		if i := m.index(m.stateOf); i >= 0 {
			m.checkouts[i].asked = ""
		}
	}
	m.stateSeq++
	m.stateBusy, m.stateOf, c.asked = key != "", c.path, key
	if key == "" {
		return nil
	}
	ctx, cancel := context.WithCancel(m.runner.ctx)
	m.stateCancel = cancel
	seq, path, database := m.stateSeq, c.path, c.database
	return func() tea.Msg {
		defer cancel()
		mods, note := m.runner.moduleStates(ctx, path, database)
		return stateMsg{seq, path, key, mods, note}
	}
}

// openLog starts reading the selected checkout's log, unless it is already the one being read.
func (m *model) openLog() tea.Cmd {
	c, path := m.current(), ""
	if c != nil && c.cat != nil {
		path = c.cat.ServerLog
	}
	if c == nil || c.path == m.log.of && (path == "" || path == m.log.tail.path) {
		return nil
	}
	m.errorTop = 0
	return m.log.open(c.path, path)
}

// modules are the selected checkout's modules that pass the filter, and how many there are without it.
func (m *model) modules() ([]string, int) {
	c := m.current()
	if c == nil || c.cat == nil {
		return nil, 0
	}
	all, shown := c.cat.Sources.Modules.Choices, []string{}
	for _, name := range all {
		if strings.Contains(strings.ToLower(name), strings.ToLower(m.input.Value())) {
			shown = append(shown, name)
		}
	}
	return shown, len(all)
}

// moduleIndex is the selected module's place; the first one when the filter hides it.
func (m *model) moduleIndex(shown []string) int {
	for i, name := range shown {
		if name == m.module {
			return i
		}
	}
	return 0
}

func (m *model) setFocus(panel int) {
	if m.focus = panel; panel < logPanel {
		m.rail = panel
	} else {
		m.low = panel
	}
	m.full = m.full && panel == logPanel
}

func (m *model) pressed(msg tea.KeyPressMsg) tea.Cmd {
	key := msg.String()
	if key == "ctrl+c" {
		return tea.Quit
	}
	leaving := m.leaving
	m.leaving, m.notice = false, ""
	if m.form != nil {
		return m.formKey(msg)
	}
	if m.input.Focused() {
		switch key {
		case "esc":
			m.input.Reset()
			m.input.Blur()
		case "enter":
			m.input.Blur()
		default:
			var cmd tea.Cmd
			m.input, cmd = m.input.Update(msg)
			return cmd
		}
		return nil
	}
	if m.help && key != "q" {
		m.help = key != "?" && key != "esc"
		return nil
	}
	switch key {
	case "q":
		if ran := m.busy(""); ran != nil && !leaving {
			m.leaving, m.notice = true, ran.name+": "+ran.verb+" runs; q again quits, and it goes on by itself"
			return nil
		}
		return tea.Quit
	case "?":
		m.help = true
	case "1", "2", "3", "4", "5":
		if key == "4" && m.focus == logPanel && m.picked != nil {
			m.showOut = !m.showOut
		}
		m.setFocus(int(key[0] - '0'))
	case "tab":
		m.setFocus(m.focus%commandsPanel + 1)
	case "shift+tab":
		m.setFocus((m.focus+commandsPanel-2)%commandsPanel + 1)
	case "/":
		m.setFocus(modulesPanel)
		return m.input.Focus()
	case "f":
		m.full = !m.full
		m.setFocus(logPanel)
	case "esc":
		if m.full {
			m.full = false
		} else {
			m.input.Reset()
		}
	case "r":
		for i := range m.checkouts {
			m.checkouts[i].asked = ""
		}
		return m.refresh()
	case "s":
		return m.openForm(runAction)
	case "x":
		return m.openForm(stopAction)
	case "i":
		return m.openForm(installAction)
	case "u":
		return m.openForm(updateAction)
	case "t":
		return m.openForm(testAction)
	case "y":
		if m.focus == commandsPanel && m.picked != nil {
			return m.copy(m.picked.native)
		}
	case "enter":
		if m.focus == commandsPanel && m.picked != nil {
			m.showOut = true
			m.setFocus(logPanel)
		}
	case "up", "k":
		return m.move(-1)
	case "down", "j":
		return m.move(1)
	case "pgup":
		return m.move(-m.rows(m.focus))
	case "pgdown":
		return m.move(m.rows(m.focus))
	case "home":
		return m.move(-1 << 30)
	case "end":
		return m.move(1 << 30)
	}
	return nil
}

func (m *model) move(by int) tea.Cmd {
	to := func(from, count int) int { return max(0, min(from+by, count-1)) }
	switch c := m.current(); {
	case m.focus == checkoutsPanel && c != nil:
		m.selected = m.checkouts[to(m.index(m.selected), len(m.checkouts))].path
		if m.selected != c.path {
			return m.selectionChanged()
		}
	case m.focus == modulesPanel:
		if shown, _ := m.modules(); len(shown) > 0 {
			m.module = shown[to(m.moduleIndex(shown), len(shown))]
		}
	case m.focus == commandsPanel:
		if len(m.commands) > 0 {
			if next := m.commands[to(m.pickedIndex(), len(m.commands))]; next != m.picked {
				return m.pick(next)
			}
		}
	case m.focus == logPanel && m.showOut:
		m.out.move(by, m.rows(logPanel))
	case m.focus == logPanel && m.problemLines(m.width) != nil:
		m.errorTop = to(m.errorTop, m.errorLast()+1)
	case m.focus == logPanel:
		m.log.move(by, m.rows(logPanel))
	}
	return nil
}

// keepInView scrolls the lists just enough to show what is selected.
func (m *model) keepInView() {
	cells := 0
	if m.full {
		cells = max(1, m.width-2)
	}
	m.log.setWrap(cells)
	m.out.setWrap(cells)
	window := func(offset *int, index, count, rows int) {
		*offset = max(0, min(max(*offset, index-rows+1), index, count-rows))
	}
	shown, _ := m.modules()
	window(&m.checkoutOff, m.index(m.selected), len(m.checkouts), m.rows(checkoutsPanel))
	window(&m.moduleOff, m.moduleIndex(shown), len(shown), m.rows(modulesPanel))
	window(&m.commandOff, m.pickedIndex(), len(m.commands), m.rows(commandsPanel))
}
