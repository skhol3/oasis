package main

import (
	"context"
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
)

type checkout struct {
	worktree
	cat     *catalog // nil until it is read, or when it cannot be
	problem string   // why the catalog cannot be read
	// What module-state told of the running server's database: the states, or why there are none.
	database string
	mods     map[string]installed
	note     string
}

func (c *checkout) name() string {
	if c.cat != nil {
		return c.cat.Checkout.Name
	}
	return filepath.Base(c.path)
}

func (c *checkout) running() bool { return c.cat != nil && c.cat.Checkout.Server.State == "running" }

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
		mods map[string]installed
		note string
	}
	refreshMsg struct{ round int }
	logMsg     struct {
		seq int
		chunk
	}
	pollMsg struct{ seq int }
)

type model struct {
	runner                  *runner
	project, name           string
	refreshEvery, pollEvery time.Duration
	width, height           int

	checkouts []checkout
	selected  string // the selected checkout's path
	listErr   error

	// A round reads the list, every catalog and the selected checkout's module states; the next one waits for its end.
	round, pending int
	running, again bool
	refreshed      time.Time

	// The module states are asked for the selected checkout only; an answer counts when its seq is the last one.
	stateSeq    int
	stateBusy   bool
	stateFor    string
	stateCancel context.CancelFunc

	focus, rail int // the panel that gets the keyboard, and the last one of the first three
	help        bool
	input       textinput.Model
	module      string // the selected module's name
	checkoutOff int
	moduleOff   int

	logSeq     int
	logOf      string // the checkout whose log is shown
	tail       tail
	log        []logLine
	partial    string
	logProblem string
	dropped    int // lines no longer in log, so that a paused view stays on its lines
	follow     bool
	top        int // the first line shown when not following, counting the dropped ones
	errorTop   int
}

func newModel(r *runner, project string) *model {
	input := textinput.New()
	input.KeyMap.Paste.SetEnabled(false) // it would run a clipboard program; the terminal's own paste works
	return &model{runner: r, project: project, refreshEvery: 5 * time.Second, pollEvery: 400 * time.Millisecond,
		focus: checkoutsPanel, rail: checkoutsPanel, input: input, follow: true}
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
			if i := m.index(msg.path); i >= 0 {
				m.checkouts[i].mods, m.checkouts[i].note = msg.mods, msg.note
			}
		}
	case refreshMsg:
		if msg.round == m.round && !m.running {
			cmd = m.startRound()
		}
	case logMsg:
		if msg.seq == m.logSeq {
			m.logged(msg.chunk)
			cmd = tea.Tick(m.pollEvery, func(time.Time) tea.Msg { return pollMsg{msg.seq} })
		}
	case pollMsg:
		if msg.seq == m.logSeq {
			cmd = m.readLog()
		}
	default:
		if m.input.Focused() { // paste
			m.input, cmd = m.input.Update(msg)
		}
	}
	cmd = tea.Batch(cmd, m.endRound())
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

func (m *model) endRound() tea.Cmd {
	if !m.running || m.pending > 0 || m.stateBusy {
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
func (m *model) selectionChanged() tea.Cmd { return tea.Batch(m.askStates(), m.openLog()) }

// askStates reads the module states of the selected checkout, only when its server runs with a known database.
func (m *model) askStates() tea.Cmd {
	c, wanted := m.current(), ""
	if c != nil && c.database != "" {
		wanted = c.path + "\n" + c.database
	}
	if m.stateBusy && m.stateFor == wanted {
		return nil
	}
	if m.stateCancel != nil {
		m.stateCancel()
	}
	m.stateSeq++
	m.stateBusy, m.stateFor = wanted != "", wanted
	if wanted == "" {
		return nil
	}
	ctx, cancel := context.WithCancel(m.runner.ctx)
	m.stateCancel = cancel
	seq, path, database := m.stateSeq, c.path, c.database
	return func() tea.Msg {
		defer cancel()
		mods, note := m.runner.moduleStates(ctx, path, database)
		return stateMsg{seq, path, mods, note}
	}
}

// openLog starts reading the selected checkout's log, unless it is already the one being read.
func (m *model) openLog() tea.Cmd {
	c, path := m.current(), ""
	if c != nil && c.cat != nil {
		path = c.cat.ServerLog
	}
	if c == nil || c.path == m.logOf && (path == "" || path == m.tail.path) {
		return nil
	}
	m.logSeq++
	m.logOf, m.errorTop = c.path, 0
	m.logged(chunk{next: tail{path: path}, fresh: true})
	if path == "" {
		return nil
	}
	return m.readLog()
}

func (m *model) readLog() tea.Cmd {
	seq, from := m.logSeq, m.tail
	return func() tea.Msg { return logMsg{seq, from.read()} }
}

func (m *model) logged(c chunk) {
	if c.fresh {
		m.log, m.dropped, m.follow = nil, 0, true
	}
	m.tail, m.partial, m.logProblem = c.next, c.partial, c.problem
	for _, text := range c.lines {
		m.log = append(m.log, parseLine(text, m.lastClass()))
	}
	if extra := len(m.log) - maxLines; extra > 0 {
		m.log = append([]logLine(nil), m.log[extra:]...)
		m.dropped += extra
	}
}

func (m *model) lastClass() string {
	if len(m.log) == 0 {
		return ""
	}
	return m.log[len(m.log)-1].class
}

// logLines is the log with its unfinished last line.
func (m *model) logLines() []logLine {
	if m.partial == "" {
		return m.log
	}
	return append(m.log[:len(m.log):len(m.log)], parseLine(m.partial, m.lastClass()))
}

// logTop is the first line of the log shown in a panel of so many rows.
func (m *model) logTop(rows int) int {
	last := max(0, len(m.logLines())-rows)
	if m.follow {
		return last
	}
	return min(max(0, m.top-m.dropped), last)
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
	if m.focus = panel; panel != logPanel {
		m.rail = panel
	}
}

func (m *model) pressed(msg tea.KeyPressMsg) tea.Cmd {
	key := msg.String()
	if key == "ctrl+c" {
		return tea.Quit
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
		return tea.Quit
	case "?":
		m.help = true
	case "1", "2", "3", "4":
		m.setFocus(int(key[0] - '0'))
	case "tab":
		m.setFocus(m.focus%logPanel + 1)
	case "shift+tab":
		m.setFocus((m.focus+logPanel-2)%logPanel + 1)
	case "/":
		m.setFocus(modulesPanel)
		return m.input.Focus()
	case "esc":
		m.input.Reset()
	case "r":
		if m.running {
			m.again = true
			return nil
		}
		return m.startRound()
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
	case m.focus == logPanel && m.problemLines(m.width) != nil:
		m.errorTop = to(m.errorTop, m.errorLast()+1)
	case m.focus == logPanel:
		rows := m.rows(logPanel)
		last := max(0, len(m.logLines())-rows)
		top := to(m.logTop(rows), last+1)
		m.top, m.follow = top+m.dropped, top == last
	}
	return nil
}

// keepInView scrolls the two lists just enough to show what is selected.
func (m *model) keepInView() {
	window := func(offset *int, index, count, rows int) {
		*offset = max(0, min(max(*offset, index-rows+1), index, count-rows))
	}
	shown, _ := m.modules()
	window(&m.checkoutOff, m.index(m.selected), len(m.checkouts), m.rows(checkoutsPanel))
	window(&m.moduleOff, m.moduleIndex(shown), len(shown), m.rows(modulesPanel))
}
