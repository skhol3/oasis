package main

import (
	"fmt"
	"image/color"
	"regexp"
	"strings"

	tea "charm.land/bubbletea/v2"
	"charm.land/lipgloss/v2"
	"github.com/charmbracelet/x/ansi"
)

const (
	minWidth, minHeight = 60, 16
	railWidth           = 56 // and its border
	serverRows          = 7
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
	wide                    bool
	checkouts, modules, log int
}

func (m *model) layout() layout {
	body := m.height - 2
	if m.width < 120 || m.height < 24 {
		rail := max(8, body/3)
		return layout{false, rail, rail - 1, body - rail}
	}
	// A later [5] Commands panel takes its lines from log.
	checkouts := max(3, min(len(m.checkouts)+2, body/2, body-serverRows-6))
	return layout{true, checkouts, body - checkouts - serverRows, body}
}

// rows is how many items a panel shows at once.
func (m *model) rows(panel int) int {
	l := m.layout()
	switch panel {
	case checkoutsPanel:
		return max(1, l.checkouts-2)
	case modulesPanel:
		return max(1, l.modules-1-len(m.moduleHead(railWidth, "")))
	}
	return max(1, l.log-2)
}

func (m *model) View() tea.View {
	view := tea.NewView("")
	view.AltScreen, view.WindowTitle = true, "oasis tui"
	w, h := m.width, m.height
	if w < minWidth || h < minHeight {
		text := fmt.Sprintf("oasis tui needs %dx%d or more; this terminal is %dx%d. q quits.", minWidth, minHeight, w, h)
		lines := strings.Split(ansi.Hardwrap(text, max(1, w), true), "\n")
		view.SetContent(strings.Join(lines[:min(len(lines), max(1, h))], "\n"))
		return view
	}
	l := m.layout()
	var body []string
	switch {
	case m.help:
		body = fit(helpLines(w), w, h-2, canvas)
	case l.wide:
		rail := append(m.checkoutsView(railWidth, l.checkouts, true), rule(railWidth, railBack))
		rail = append(rail, fit(m.serverView(railWidth, true), railWidth, serverRows-1, railBack)...)
		rail = append(rail, rule(railWidth, railBack))
		rail = fit(append(rail, m.modulesView(railWidth, true)...), railWidth, h-2, railBack)
		main := m.mainView(w-railWidth-1, l.log)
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
		body = append(body, m.mainView(w, l.log)...)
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

func (m *model) footer(w int) string {
	pairs := []string{"1-4", "panel"}
	switch {
	case m.input.Focused():
		pairs = []string{"type", "to filter", "enter", "keep it", "esc", "clear it", "ctrl+c", "quit"}
	case m.help:
		pairs = []string{"esc", "close", "q", "quit"}
	default:
		if m.focus != serverPanel {
			pairs = append(pairs, "↑↓", "move")
		}
		pairs = append(pairs, "/", "filter")
		if m.input.Value() != "" {
			pairs = append(pairs, "esc", "clear filter")
		}
		pairs = append(pairs, "r", "refresh", "?", "help", "q", "quit")
	}
	spans := []span{}
	for i := 0; i < len(pairs); i += 2 {
		spans = append(spans, span{pairs[i], accent}, span{" " + pairs[i+1] + "  ", dim})
	}
	return line(w, railBack, spans...)
}

func helpLines(w int) []string {
	lines := []string{line(w, canvas, span{"Keys", title}), line(w, canvas)}
	for _, item := range [][2]string{{"1 2 3 4", "go to a panel"}, {"tab, shift+tab", "next, previous panel"},
		{"↑ ↓, k j", "move in the panel"}, {"pgup pgdown", "move a page"},
		{"home end", "first, last; in the log, end follows it again"},
		{"/", "filter the modules by name; enter keeps the filter, esc clears it"}, {"r", "refresh now"},
		{"?", "this help"}, {"q, ctrl+c", "quit; no server is stopped"}} {
		lines = append(lines, line(w, canvas, span{pad(item[0], 16), accent}, span{item[1], plain}))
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
	names := 17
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
			database, room := clean(c.liveDatabase()), w-2-width(spans)-11
			if over := lipgloss.Width(database) - room; over > 0 { // its end tells databases apart
				database = ansi.TruncateLeft(database, over+1, "…")
			}
			spans = append(spans, span{"● ", good}, span{pad(port, 8) + " ", plain}, span{database, dim})
		case c.cat.Checkout.Server.State == "stopped":
			spans = append(spans, span{"○ stopped", dim})
		default:
			spans = append(spans, span{"? unknown", warn})
		}
		lines = append(lines, line(w, back, spans...))
	}
	return fit(lines, w, h-1, railBack)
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
		database, url, pid, dev := "unknown", "unknown", "unknown", "unknown"
		if server.Database != nil {
			database = *server.Database
		}
		if server.Port != nil {
			url = fmt.Sprintf("http://localhost:%d", *server.Port)
		}
		if server.PID != nil {
			pid = fmt.Sprint(*server.PID)
		}
		if server.Dev != nil {
			if dev = *server.Dev; dev == "" {
				dev = "off"
			}
		}
		field("database", database)
		field("url", url)
		field("pid", pid)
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
		text, at, cursor := []rune(m.input.Value()+" "), 0, plain
		if m.input.Focused() {
			at, cursor = m.input.Position(), plain.Reverse(true)
		}
		lines = append(lines, bar(w, railBack, []span{{"/", accent}, {string(text[:at]), plain},
			{string(text[at : at+1]), cursor}, {string(text[at+1:]), plain}}, []span{{count, dim}}))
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
	} else if c != nil && m.logProblem != "" {
		about = c.name()
		lines = append(lines, line(w, canvas, span{m.logProblem, dim}))
	} else if c != nil {
		about = c.name() + "/server.log · following"
		if !m.follow {
			about = c.name() + "/server.log · paused, end follows"
		}
		log, top := m.logLines(), m.logTop(rows)
		for _, entry := range log[top:min(len(log), top+rows)] {
			lines = append(lines, line(w, canvas, logSpans(entry, w >= 100)...))
		}
	}
	style := dim
	if m.focus == logPanel {
		style = title
	}
	head := []string{line(w, canvas, span{name, style}, span{"   " + about, dim}), rule(w, canvas)}
	return fit(append(head, lines...), w, h, canvas)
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
