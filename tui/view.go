package main

import (
	"fmt"
	"image/color"
	"regexp"
	"slices"
	"strings"
	"time"

	"charm.land/bubbles/v2/textinput"
	tea "charm.land/bubbletea/v2"
	"charm.land/lipgloss/v2"
	"github.com/charmbracelet/x/ansi"
)

const (
	minWidth, minHeight = 60, 16
	railWidth           = 56 // and its border
	serverRows          = 7
	commandRows         = 7
)

var (
	canvas   = lipgloss.Color("#16181d")
	railBack = lipgloss.Color("#1b1e25")
	selBack  = lipgloss.Color("#283852")

	plain  = lipgloss.NewStyle().Foreground(lipgloss.Color("#d6d9e0"))
	soft   = plain.Foreground(lipgloss.Color("#aab0bc"))
	dim    = plain.Foreground(lipgloss.Color("#8d93a0"))
	border = plain.Foreground(lipgloss.Color("#313646"))
	accent = plain.Foreground(lipgloss.Color("#7aa2f7"))
	title  = accent.Bold(true)
	good   = plain.Foreground(lipgloss.Color("#9ece6a"))
	warn   = plain.Foreground(lipgloss.Color("#e0af68"))
	bad    = plain.Foreground(lipgloss.Color("#f7768e"))
)

type span struct {
	text  string
	style lipgloss.Style
}

func width(spans []span) (cells int) {
	for _, s := range spans {
		cells += lipgloss.Width(clean(s.text))
	}
	return cells
}

// line draws spans in exactly w cells, one of margin at each side. Every text of the screen passes here, so nothing
// from outside reaches the terminal without clean, and no line is wider than its panel.
func line(w int, back color.Color, spans ...span) string {
	left, over := w-2, width(spans) > w-2
	if over {
		left-- // for the ellipsis
	}
	var b strings.Builder
	last := plain
	b.WriteString(plain.Background(back).Render(" "))
	for _, s := range spans {
		whole := clean(s.text)
		text := ansi.Truncate(whole, left, "")
		left -= lipgloss.Width(text)
		if text != "" {
			last = s.style
			b.WriteString(s.style.Background(back).Render(text))
		}
		if text != whole {
			break
		}
	}
	if over {
		b.WriteString(last.Background(back).Render("…"))
	}
	b.WriteString(plain.Background(back).Render(strings.Repeat(" ", max(0, left)+1)))
	return b.String()
}

// bar is a line with something at its right end.
func bar(w int, back color.Color, left, right []span) string {
	gap := max(2, w-2-width(left)-width(right))
	return line(w, back, append(append(left, span{strings.Repeat(" ", gap), plain}), right...)...)
}

func rule(w int, back color.Color) string {
	return border.Background(back).Render(strings.Repeat("─", w))
}

// fit makes a panel exactly h lines high.
func fit(lines []string, w, h int, back color.Color) []string {
	for len(lines) < h {
		lines = append(lines, line(w, back))
	}
	return lines[:h]
}

// layout is how many lines each panel has. Narrow screens show one of the first three panels at a time.
type layout struct {
	wide                              bool
	checkouts, modules, log, commands int
}

func (m *model) layout() layout {
	body := m.height - 2
	if m.full {
		return layout{false, 1, 1, body, body}
	}
	if m.width < 120 || m.height < 24 {
		rail := max(8, body/3)
		return layout{false, rail, rail - 1, body - rail, body - rail}
	}
	checkouts := max(3, min(len(m.checkouts)+2, body/2, body-serverRows-6))
	return layout{true, checkouts, body - checkouts - serverRows, body - commandRows, commandRows}
}

// rows is how many items a panel shows at once.
func (m *model) rows(panel int) int {
	l := m.layout()
	switch panel {
	case checkoutsPanel:
		return max(1, l.checkouts-2)
	case modulesPanel:
		return max(1, l.modules-1-len(m.moduleHead(railWidth, "")))
	case commandsPanel:
		return max(1, l.commands-2)
	}
	return max(1, l.log-2)
}

func (m *model) View() tea.View {
	view := tea.NewView("")
	view.AltScreen, view.WindowTitle = true, "oasis tui"
	w, h := m.width, m.height
	if w < minWidth || h < minHeight {
		text := fmt.Sprintf("oasis tui needs %dx%d or more; this terminal is %dx%d. q quits.", minWidth, minHeight, w, h)
		if m.notice != "" {
			text = m.notice
		}
		lines := strings.Split(ansi.Hardwrap(text, max(1, w), true), "\n")
		view.SetContent(strings.Join(lines[:min(len(lines), max(1, h))], "\n"))
		return view
	}
	l := m.layout()
	var body []string
	switch {
	case m.help:
		body = fit(helpLines(w), w, h-2, canvas)
	case m.full:
		body = m.mainView(w, l.log)
		if m.form != nil {
			dialog := m.formView(w, h-2)
			copy(body[h-2-len(dialog):], dialog)
		}
	case l.wide:
		rail := append(m.checkoutsView(railWidth, l.checkouts, true), rule(railWidth, railBack))
		rail = append(rail, fit(m.serverView(railWidth, true), railWidth, serverRows-1, railBack)...)
		rail = append(rail, rule(railWidth, railBack))
		rail = fit(append(rail, m.modulesView(railWidth, true)...), railWidth, h-2, railBack)
		main := append(m.mainView(w-railWidth-1, l.log), m.commandsView(w-railWidth-1, l.commands, true)...)
		if m.form != nil {
			dialog := m.formView(w-railWidth-1, h-2)
			copy(main[(h-2-len(dialog))/2:], dialog)
		}
		for i := range rail {
			body = append(body, rail[i]+border.Background(railBack).Render("│")+main[i])
		}
	default:
		var panel []string
		switch m.rail {
		case checkoutsPanel:
			panel = m.checkoutsView(w, l.checkouts, false)
		case serverPanel:
			panel = m.serverView(w, false)
		case modulesPanel:
			panel = m.modulesView(w, false)
		}
		body = append(fit(panel, w, l.checkouts-1, railBack), rule(w, railBack))
		if m.low == commandsPanel {
			body = append(body, m.commandsView(w, l.commands, false)...)
		} else {
			body = append(body, m.mainView(w, l.log)...)
		}
		if m.form != nil {
			dialog := m.formView(w, h-2)
			copy(body[h-2-len(dialog):], dialog)
		}
	}
	view.SetContent(strings.Join(append(append([]string{m.header(w)}, body...), m.footer(w)), "\n"))
	return view
}

func (m *model) header(w int) string {
	running, plural := 0, "s"
	for i := range m.checkouts {
		if m.checkouts[i].running() {
			running++
		}
	}
	if len(m.checkouts) == 1 {
		plural = ""
	}
	left := []span{{"oasis", title}, {"  " + m.name + " ", plain},
		{fmt.Sprintf("· %d checkout%s, %d running", len(m.checkouts), plural, running), dim}}
	right := []span{{"reading…", dim}}
	if m.listErr != nil {
		right = []span{{"git worktree list failed: " + firstLine(m.listErr.Error()), bad}}
	} else if !m.refreshed.IsZero() {
		right = []span{{"refreshed " + m.refreshed.Format("15:04:05"), dim}}
	}
	return bar(w, railBack, left, right)
}

func keySpans(pairs []string) (spans []span) {
	for i := 0; i < len(pairs); i += 2 {
		spans = append(spans, span{pairs[i], accent}, span{" " + pairs[i+1] + "  ", dim})
	}
	return spans
}

func (m *model) footer(w int) string {
	switch {
	case m.notice != "":
		return line(w, railBack, span{m.notice, warn})
	case m.form != nil: // the dialog shows its keys
		return line(w, railBack)
	case m.input.Focused():
		return line(w, railBack, keySpans([]string{"type", "to filter", "enter", "keep it", "esc", "clear it", "ctrl+c", "quit"})...)
	case m.help:
		return line(w, railBack, keySpans([]string{"esc", "close", "q", "quit"})...)
	}
	pairs := []string{"1-5", "panel"}
	if m.focus != serverPanel {
		pairs = append(pairs, "↑↓", "move")
	}
	if c := m.current(); c != nil && c.cat != nil && m.busy(c.path) == nil {
		if run := c.cat.action(runAction); run != nil {
			pairs = append(pairs, "s", run.Command)
		}
		if c.running() && c.cat.action(stopAction) != nil {
			pairs = append(pairs, "x", "stop")
		}
		shown, _ := m.modules()
		for _, k := range [][3]string{{"i", "install", installAction}, {"u", "update", updateAction}, {"t", "test", testAction}} {
			if len(shown) > 0 && c.cat.action(k[2]) != nil {
				pairs = append(pairs, k[0], k[1])
			}
		}
	}
	if m.picked != nil && m.focus == commandsPanel {
		pairs = append(pairs, "y", "copy", "enter", "output")
	} else if m.picked != nil && m.focus == logPanel {
		pairs = append(pairs, "4", map[bool]string{true: "log", false: "last output"}[m.showOut])
	}
	if m.full {
		pairs = append(pairs, "f", "back")
	} else if m.focus == logPanel {
		pairs = append(pairs, "f", "full screen")
	}
	pairs = append(pairs, "/", "filter")
	if m.input.Value() != "" {
		pairs = append(pairs, "esc", "clear filter")
	}
	pairs = append(pairs, "r", "refresh", "?", "help", "q", "quit")
	for _, key := range []string{"r", "/", "↑↓", "1-5", "t", "u", "i"} { // what a narrow screen leaves to the help
		if at := slices.Index(pairs, key); at >= 0 && width(keySpans(pairs)) > w-2 {
			pairs = slices.Delete(pairs, at, at+2)
		}
	}
	return line(w, railBack, keySpans(pairs)...)
}

func helpLines(w int) []string {
	lines := []string{line(w, canvas, span{"Keys", title})}
	for _, item := range [][2]string{{"1-5, tab", "go to a panel, to the next one; shift+tab to the previous"},
		{"↑ ↓, k j", "move; pgup pgdown by page, home end first and last"},
		{"s", "start or restart the checkout's server"}, {"x", "stop its server"},
		{"i, u, t", "install, update or test the selected module"},
		{"4", "in the log: the last output, and back; end follows again"},
		{"f", "the log or the last output on the whole screen, its lines complete; f or esc goes back"},
		{"y", "in the commands: copy the selected one"}, {"enter", "in the commands: show its output"},
		{"/", "filter the modules; enter keeps the filter, esc clears it"},
		{"r", "refresh now, the modules' state too"}, {"?", "this help"},
		{"q, ctrl+c", "quit; no server and no running action is stopped"}} {
		lines = append(lines, line(w, canvas, span{pad(item[0], 10), accent}, span{item[1], plain}))
	}
	return lines
}

// heading is a panel's title; a narrow screen names the three panels that share the place.
func (m *model) heading(w, panel int, wide bool, extra string) string {
	spans := []span{}
	for i, name := range []string{"[1] Checkouts", "[2] Server", "[3] Modules"} {
		if wide && i+1 != panel {
			continue
		}
		style := dim
		if i+1 == m.focus {
			style = title
		} else if i+1 == panel && !wide {
			style = soft.Bold(true)
		}
		spans = append(spans, span{name + "  ", style})
	}
	return line(w, railBack, append(spans, span{extra, dim})...)
}

func pointer(selected bool) (span, color.Color) {
	if selected {
		return span{"▸ ", accent}, selBack
	}
	return span{"  ", plain}, railBack
}

func pad(text string, cells int) string {
	text = ansi.Truncate(clean(text), cells, "…")
	return text + strings.Repeat(" ", max(0, cells-lipgloss.Width(text)))
}

func (m *model) checkoutsView(w, h int, wide bool) []string {
	names := 0
	for i := range m.checkouts {
		names = max(names, min(lipgloss.Width(clean(m.checkouts[i].name())), w-38))
	}
	lines := []string{m.heading(w, checkoutsPanel, wide, fmt.Sprint(len(m.checkouts)))}
	for i := m.checkoutOff; i < min(len(m.checkouts), m.checkoutOff+h-2); i++ {
		c := &m.checkouts[i]
		mark, back := pointer(c.path == m.selected)
		spans := []span{mark, {pad(c.name(), names) + " ", plain}}
		switch {
		case c.problem != "":
			spans = append(spans, span{"✗ " + firstLine(c.problem), bad})
		case c.cat == nil:
			spans = append(spans, span{"reading…", dim})
		case c.running():
			port := "running"
			if c.cat.Checkout.Server.Port != nil {
				port = fmt.Sprintf(":%d", *c.cat.Checkout.Server.Port)
			}
			spans = append(spans, span{"● ", good}, span{pad(port, 8) + " ", plain})
		case c.cat.Checkout.Server.State == "stopped":
			spans = append(spans, span{"○ stopped  ", dim})
		default:
			spans = append(spans, span{"? unknown  ", warn})
		}
		if c.cat != nil && c.problem == "" {
			branch := clean(c.branch)
			if over := lipgloss.Width(branch) - (w - 2 - width(spans)); over > 0 { // its end tells branches apart
				branch = ansi.TruncateLeft(branch, over+1, "…")
			}
			spans = append(spans, span{branch, soft})
		}
		lines = append(lines, line(w, back, spans...))
	}
	return fit(lines, w, h-1, railBack)
}

func told[T any](value *T) string {
	if value == nil {
		return "unknown"
	}
	return fmt.Sprint(*value)
}

func (m *model) serverView(w int, wide bool) []string {
	c, name := m.current(), ""
	if c != nil {
		name = c.name()
	}
	lines := []string{m.heading(w, serverPanel, wide, name)}
	if c == nil {
		return lines
	}
	field := func(label, value string) {
		lines = append(lines, line(w, railBack, span{pad(label, 10), dim}, span{value, plain}))
	}
	switch {
	case c.problem != "":
		field("state", "unknown: the catalog cannot be read")
	case c.cat == nil:
		field("state", "reading…")
	case c.running():
		server := c.cat.Checkout.Server
		url, dev := "unknown", told(server.Dev)
		if server.Port != nil {
			url = fmt.Sprintf("http://localhost:%d", *server.Port)
		}
		if dev == "" {
			dev = "off"
		}
		field("database", told(server.Database))
		field("url", url)
		field("pid", told(server.PID))
		field("dev", dev)
	default:
		field("state", c.cat.Checkout.Server.State)
		if reason := c.cat.Checkout.Server.Error; reason != nil {
			field("error", *reason)
		}
	}
	field("branch", c.branch)
	return lines
}

// moduleHead is what stands between the panel's title and the modules: the filter, and why no state is shown.
func (m *model) moduleHead(w int, count string) (lines []string) {
	if m.input.Focused() || m.input.Value() != "" {
		filter := append([]span{{"/", accent}}, textSpans(&m.input)...)
		lines = append(lines, bar(w, railBack, filter, []span{{count, dim}}))
	}
	if note := m.moduleNote(); note != "" {
		lines = append(lines, line(w, railBack, span{note, dim}))
	}
	return lines
}

func (m *model) moduleNote() string {
	c := m.current()
	switch {
	case c == nil || c.cat == nil || c.mods != nil:
		return ""
	case c.note != "":
		return c.note
	case c.database != "":
		return "reading the database…"
	case c.running():
		return "the server's database is not known"
	}
	return "server " + c.cat.Checkout.Server.State + ": names and code versions only"
}

func (m *model) modulesView(w int, wide bool) []string {
	shown, all := m.modules()
	extra := fmt.Sprint(all)
	c := m.current()
	if c != nil && c.mods != nil {
		extra += " · ✓ installed, database → code version"
	}
	lines := []string{m.heading(w, modulesPanel, wide, extra)}
	lines = append(lines, m.moduleHead(w, fmt.Sprintf("%d of %d", len(shown), all))...)
	if len(shown) == 0 && all > 0 {
		return append(lines, line(w, railBack, span{"  no module matches", dim}))
	}
	names := 0
	for _, name := range shown {
		names = max(names, min(lipgloss.Width(clean(name)), w-24))
	}
	for i := m.moduleOff; i < min(len(shown), m.moduleOff+m.rows(modulesPanel)); i++ {
		mark, back := pointer(i == m.moduleIndex(shown))
		spans := append([]span{mark, {pad(shown[i], names) + " ", plain}}, moduleSpans(c, shown[i])...)
		lines = append(lines, line(w, back, spans...))
	}
	return lines
}

func moduleSpans(c *checkout, name string) []span {
	code := ""
	if version := c.cat.Sources.Modules.Versions[name]; version != nil {
		code = *version
	}
	mod := c.mods[name]
	database, short := versions(mod.version, code)
	if code == "" {
		short = "code version unknown"
	}
	if c.mods == nil {
		return []span{{short, dim}}
	}
	switch mod.state {
	case "installed", "to upgrade", "to remove":
	case "":
		return []span{{"? state unknown · " + short, dim}}
	case "not_found", "uninstalled":
		return []span{{"○ not installed · " + short, dim}}
	default: // to install, uninstallable
		return []span{{"○ " + mod.state + " · " + short, dim}}
	}
	spans := []span{{"✓ ", good}, {database, dim}}
	if code == "" {
		spans = append(spans, span{" · " + short, dim})
	} else if database != short {
		spans = []span{{"✓ ", good}, {database, plain}, {" → " + short, warn}}
	}
	if mod.state != "installed" {
		spans = append(spans, span{" · " + mod.state, warn})
	}
	return spans
}

var series = regexp.MustCompile(`^((?:saas~)?\d\d\.\d)\.(.+)$`)

// versions drops the Odoo series, except when the database's is another one: then it is the difference to see.
func versions(database, code string) (string, string) {
	d, c := series.FindStringSubmatch(database), series.FindStringSubmatch(code)
	switch {
	case c != nil && database == "":
		return "version unknown", c[2]
	case c != nil && d != nil && c[1] == d[1]:
		return d[2], c[2]
	case c == nil && d != nil: // no code version, or one without a series
		return d[2], code
	case database == "":
		return "version unknown", code
	}
	return database, code
}

func (m *model) problemLines(w int) []string {
	text := ""
	if c := m.current(); c != nil {
		text = c.problem
	} else if m.listErr != nil {
		text = m.listErr.Error()
	}
	if text == "" {
		return nil
	}
	lines := []string{}
	for part := range strings.SplitSeq(text, "\n") {
		lines = append(lines, strings.Split(ansi.Wrap(clean(part), w-2, ""), "\n")...)
	}
	return lines
}

// errorLast is the furthest the error in the main panel scrolls.
func (m *model) errorLast() int {
	w := m.width
	if m.layout().wide {
		w -= railWidth + 1
	}
	return max(0, len(m.problemLines(w))-m.rows(logPanel))
}

func (m *model) mainView(w, h int) []string {
	c, name, about := m.current(), "[4] Log", ""
	rows, lines := h-2, []string{}
	if problem := m.problemLines(w); problem != nil {
		name, about = "[4] Error", "git worktree list"
		if c != nil {
			about = c.name() + " · its catalog cannot be read"
		}
		top := min(m.errorTop, m.errorLast())
		for _, text := range problem[top:min(len(problem), top+rows)] {
			lines = append(lines, line(w, canvas, span{text, bad}))
		}
	} else if c != nil {
		about = c.name() + "/server.log · " + m.log.state()
		lines = m.log.view(w, rows)
	}
	if m.showOut {
		about = fmt.Sprintf("%s · %s · %s", m.picked.name, m.picked.verb, m.out.state())
		lines = m.out.view(w, rows)
	}
	return fit(append([]string{m.tabs(w, name, about), rule(w, canvas)}, lines...), w, h, canvas)
}

// tabs is the heading of the log, the last output and, where they share the place, the commands.
func (m *model) tabs(w int, name, about string) string {
	wide := m.layout().wide
	above := wide || m.low == logPanel
	spans := []span{tab(name, above && !m.showOut, m.focus == logPanel), tab("Last output", above && m.showOut, m.focus == logPanel)}
	if !wide && !m.full {
		spans = append(spans, tab("[5] Commands", !above, m.focus == commandsPanel))
	}
	return line(w, canvas, append(spans, span{"  " + about, dim})...)
}

func tab(name string, shown, focused bool) span {
	switch {
	case shown && focused:
		return span{name + "  ", title}
	case shown:
		return span{name + "  ", soft.Bold(true)}
	}
	return span{name + "  ", dim}
}

func (p *pager) state() string {
	switch {
	case p.problem != "":
		return "not read"
	case p.paused:
		return "paused, end follows"
	}
	return "following"
}

func (p *pager) view(w, rows int) (lines []string) {
	if p.problem != "" {
		return []string{line(w, canvas, span{p.problem, dim})}
	}
	all := p.all()
	first, _ := p.first(all, rows)
	for i := first.line; i < len(all) && len(lines) < rows; i++ {
		if p.wrap == 0 {
			lines = append(lines, line(w, canvas, logSpans(all[i], w >= 100)...))
			continue
		}
		whole := wrapped(logSpans(all[i], true), p.wrap)
		if i == first.line {
			whole = whole[first.row:]
		}
		for _, spans := range whole[:min(len(whole), rows-len(lines))] {
			lines = append(lines, line(w, canvas, spans...))
		}
	}
	return lines
}

// wrapped cuts spans into rows of so many cells and loses nothing; there is always a row.
func wrapped(spans []span, cells int) [][]span {
	rows, left := [][]span{nil}, cells
	for _, s := range spans {
		for text := clean(s.text); text != ""; {
			part := ansi.Truncate(text, left, "")
			if part == "" && left == cells { // one character wider than a row
				break
			}
			if last := len(rows) - 1; part != "" {
				rows[last] = append(rows[last], span{part, s.style})
				left -= lipgloss.Width(part)
			}
			if text = text[len(part):]; text != "" {
				rows, left = append(rows, nil), cells
			}
		}
	}
	return rows
}

func (m *model) commandsView(w, h int, wide bool) []string {
	lines := []string{m.tabs(w, "[4] Log", ""), rule(w, canvas)}
	if wide {
		lines = []string{rule(w, canvas), line(w, canvas, tab("[5] Commands", true, m.focus == commandsPanel),
			span{"what the TUI ran in this session", dim})}
	}
	if len(m.commands) == 0 {
		lines = append(lines, line(w, canvas, span{"nothing yet", dim}))
	}
	for i := m.commandOff; i < min(len(m.commands), m.commandOff+h-2); i++ {
		c, back := m.commands[i], canvas
		if c == m.picked {
			back = selBack
		}
		left := []span{{c.started.Format("15:04:05") + "  ", dim}, {pad(c.name, 16) + "  ", soft}, {"$ ", dim}}
		result := c.result()
		text, room := clean(c.native.shown()), w-4-width(left)-width(result)
		if lipgloss.Width(text) > room { // its end tells more, but for the last option of every install, update and test
			if short, ok := strings.CutSuffix(text, " --stop-after-init"); ok {
				text = short + " …"
			}
			if over := lipgloss.Width(text) - room; over > 0 {
				text = ansi.TruncateLeft(text, over+1, "…")
			}
		}
		lines = append(lines, bar(w, back, append(left, span{text, plain}), result))
	}
	return fit(lines, w, h, canvas)
}

func (c *command) result() []span {
	took, state := c.took, span{fmt.Sprintf("✗ exit %d", c.code), bad}
	if !c.done {
		took, state = time.Since(c.started), span{"running", warn}
	} else if c.code == 0 {
		state = span{"✓ exit 0", good}
	}
	return []span{state, {fmt.Sprintf(" %7s", took.Round(100*time.Millisecond)), dim}}
}

// textSpans draws a text being written, with its cursor.
func textSpans(input *textinput.Model) []span {
	text, at, cursor := []rune(input.Value()+" "), 0, plain
	if input.Focused() {
		at, cursor = input.Position(), plain.Reverse(true)
	}
	return []span{{string(text[:at]), plain}, {string(text[at : at+1]), cursor}, {string(text[at+1:]), plain}}
}

func logSpans(l logLine, wide bool) []span {
	level, text := dim, plain
	switch l.class {
	case "WARNING":
		level, text = warn, warn
	case "ERROR", "CRITICAL":
		level, text = bad.Bold(true), bad
	}
	if l.level == "" {
		return []span{{l.text, text}}
	}
	if !wide {
		return []span{{l.clock + " ", dim}, {l.level + " ", level}, {l.logger + " ", dim}, {l.message, plain}}
	}
	return []span{{l.clock + l.millis + " ", dim}, {pad(l.level, 7) + " ", level}, {l.database + " ", soft},
		{l.logger + " ", dim}, {l.message, plain}}
}
