package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"maps"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"syscall"
	"testing"
	"time"

	tea "charm.land/bubbletea/v2"
	"charm.land/lipgloss/v2"
	"github.com/charmbracelet/x/ansi"
)

type object = map[string]any

// fixture is a scratch project: a git repository with worktrees and a fake oasis that answers from files.
type fixture struct {
	t    *testing.T
	dir  string // the fake's answers, `calls` and `pid`
	main string
}

func newFixture(t *testing.T, worktrees ...string) *fixture {
	t.Helper()
	t.Setenv("GIT_CONFIG_GLOBAL", "/dev/null")
	t.Setenv("GIT_CONFIG_NOSYSTEM", "1")
	base := t.TempDir()
	f := &fixture{t, filepath.Join(base, "fake"), filepath.Join(base, "corpus")}
	f.must(os.Mkdir(f.dir, 0o755))
	f.write("oasis", `#!/bin/sh
D='`+f.dir+`'
echo "$*" >> "$D/calls"
name=$(basename "$2")
# The real command is /env/python /src/odoo-bin <verb> <arguments>, or what <name>.native holds.
if [ "$4" = --print-command ]; then
  while [ -f "$D/$name.native.wait" ]; do sleep 0.02; done
  verb=$3; shift 4
  name=$name.native
  if [ -z "$(ls "$D" | grep "^$name")" ]; then echo /env/python /src/odoo-bin "$verb" "$@"; exit; fi
fi
case "$3" in menu) name=$name.catalog ;; module-state) name=$name.state ;; list-databases) name=$name.databases ;;
start|restart|stop|install-module|update-module|test-module)
  echo "$3 begins"; echo "said on stderr" >&2
  tries=0
  while [ -f "$D/$name.wait" ] && [ $tries -lt 1000 ]; do tries=$((tries + 1)); sleep 0.02; done
  echo "$3 ends"; echo "$3 $name" >> "$D/ended"
  exit "$(cat "$D/$name.exit" 2>/dev/null || echo 0)" ;;
esac
if [ -f "$D/$name.hang" ]; then sleep 60 & echo $! > "$D/pid"; wait; fi
if [ -f "$D/$name.err" ]; then cat "$D/$name.err" >&2; exit 3; fi
cat "$D/$name"
`)
	f.must(os.Chmod(f.path("oasis"), 0o755))
	f.git(base, "init", "-q", "-b", "trunk", f.main)
	f.git(f.main, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x")
	f.catalog("corpus", stopped(), nil)
	for _, name := range worktrees {
		f.git(f.main, "worktree", "add", "-q", "-b", "feat/"+name, f.checkout(name))
		f.catalog(name, stopped(), nil)
	}
	return f
}

func (f *fixture) must(err error) {
	f.t.Helper()
	if err != nil {
		f.t.Fatal(err)
	}
}
func (f *fixture) path(name string) string     { return filepath.Join(f.dir, name) }
func (f *fixture) checkout(name string) string { return filepath.Join(filepath.Dir(f.main), name) }
func (f *fixture) write(name, text string) {
	f.t.Helper()
	f.must(os.WriteFile(f.path(name), []byte(text), 0o644))
}
func (f *fixture) remove(name string) { f.t.Helper(); f.must(os.Remove(f.path(name))) }
func (f *fixture) read(name string) string {
	data, _ := os.ReadFile(f.path(name))
	return string(data)
}
func (f *fixture) git(dir string, args ...string) {
	f.t.Helper()
	if out, err := exec.Command("git", append([]string{"-C", dir}, args...)...).CombinedOutput(); err != nil {
		f.t.Fatalf("git %v: %v\n%s", args, err, out)
	}
}

func stopped() object {
	return object{"state": "stopped", "pid": nil, "port": nil, "database": nil, "dev": nil, "error": nil}
}
func running(port int, database any) object {
	return object{"state": "running", "pid": 48211, "port": port, "database": database, "dev": "reload,xml", "error": nil}
}

// actions are the catalog's that the TUI runs, as tools/actions.py gives them.
func (f *fixture) actions(checkout string, server object) []object {
	verb, words := "start", []any{"--detach"}
	dev := object{"input": "dev", "option": "--dev"}
	if server["state"] == "running" {
		verb, words = "restart", nil
		if server["dev"] != "" {
			dev["empty"] = "--dev="
		}
	}
	argv := append([]any{f.path("oasis"), "--project", checkout, verb}, words...)
	argv = append(argv, object{"input": "database", "option": "-d"}, dev, object{"input": "port", "option": "--http-port"})
	choices := []object{{"value": "", "label": "off", "warning": nil},
		{"value": "all", "label": "all (access, qweb, reload, xml)", "warning": "reload needs inotify or watchdog"}}
	for _, name := range []string{"access", "qweb", "reload", "replica", "xml", "reload,xml"} {
		choices = append(choices, object{"value": name, "label": name, "warning": nil})
	}
	command := func(words ...any) []any { return append([]any{f.path("oasis"), "--project", checkout}, words...) }
	module := object{"id": "module", "label": "Module", "kind": "choice", "source": "modules", "required": true,
		"allow_new": false, "pattern": nil, "error": nil, "default": nil, "hint": nil, "choices": nil}
	database := func(required bool, hint any) object {
		return object{"id": "database", "label": "Database", "kind": "choice", "source": "databases", "required": required,
			"allow_new": true, "pattern": "^[A-Za-z0-9_]+$", "error": "Only letters, numbers, and underscores.",
			"default": nil, "hint": hint, "choices": nil}
	}
	return []object{
		{"id": "modules.install", "label": "Install a module", "command": "install-module",
			"argv": command("install-module", object{"input": "demo", "flag": "--with-demo"}, object{"input": "module"},
				object{"input": "database"}),
			"inputs": []object{module, database(false, "Enter for corpus19_dev_<module>"),
				{"id": "demo", "label": "Load demo data", "kind": "boolean", "source": nil, "required": false,
					"allow_new": false, "pattern": nil, "error": nil, "default": false, "hint": nil, "choices": nil}}},
		{"id": "modules.update", "label": "Update a module", "command": "update-module",
			"argv": command("update-module", object{"compact": "--compact"}, object{"input": "module"},
				object{"input": "database"}), "inputs": []object{module, database(true, nil)}},
		{"id": "tests.module", "label": "Test a module", "command": "test-module",
			"argv":   command("test-module", object{"compact": "--compact"}, object{"input": "module"}),
			"inputs": []object{module}},
		{"id": "server.run", "label": "Start / restart the server", "command": verb, "argv": argv, "inputs": []object{
			{"id": "database", "label": "Database", "kind": "choice", "source": "databases", "required": false,
				"allow_new": true, "pattern": "^[A-Za-z0-9_]+$", "error": "Only letters, numbers, and underscores.",
				"default": "corpus19_dev", "hint": "Enter for corpus19_dev", "choices": nil},
			{"id": "dev", "label": "Dev mode", "kind": "choice", "source": nil, "required": false, "allow_new": false,
				"pattern": nil, "error": nil, "default": "", "hint": "Enter for off", "choices": choices},
			{"id": "port", "label": "HTTP port", "kind": "text", "source": nil, "required": false, "allow_new": false,
				"pattern": "^[1-9][0-9]{0,4}$", "error": "Port must be a number.", "default": "8069", "choices": nil}}},
		{"id": "server.stop", "label": "Stop the server", "command": "stop",
			"argv": []any{f.path("oasis"), "--project", checkout, "stop"}, "inputs": []object{}},
		{"id": "server.logs", "label": "Show the log", "command": nil, "argv": []any{"tail"}, "inputs": []object{}},
	}
}

func (f *fixture) catalog(name string, server object, versions object) {
	f.t.Helper()
	modules := slices.Sorted(maps.Keys(versions))
	shown, checkout := name, f.checkout(name)
	if name == "corpus" {
		shown = "main"
	}
	data, err := json.Marshal(object{"catalog_version": 1, "server_log": f.path(name + ".log"),
		"sources": object{"modules": object{"choices": modules, "versions": versions},
			"databases": object{"argv": []string{f.path("oasis"), "--project", checkout, "list-databases"},
				"waiting": "Listing databases (this may start the service)...",
				"trash":   `^[A-Za-z0-9_]+_trash_(\d{8}_\d{6})$`}},
		"actions": f.actions(checkout, server),
		"checkout": object{"name": shown, "server": server, "default_database": "corpus19_dev",
			"no_database": object{"start": "No database: Odoo starts without one.", "restart": "No database: the running one stays."}}})
	f.must(err)
	f.write(name+".catalog", string(data))
}

// app drives the model as the program does, running its commands for real, and checks every screen's size.
type app struct {
	t    *testing.T
	m    *model
	msgs chan tea.Msg
	quit bool
	// What was sent to the terminal's clipboard last.
	copied string
}

func open(f *fixture, project string, width, height int) *app {
	f.t.Helper()
	r := newRunner(f.path("oasis"))
	f.t.Cleanup(r.close)
	a := &app{t: f.t, m: newModel(r, project), msgs: make(chan tea.Msg, 1000)}
	a.m.refreshEvery, a.m.pollEvery, a.m.nativeWait = time.Hour, 5*time.Millisecond, 5*time.Millisecond
	a.send(tea.WindowSizeMsg{Width: width, Height: height})
	a.exec(a.m.Init())
	return a
}

func (a *app) exec(cmd tea.Cmd) {
	if cmd != nil {
		go func() { a.msgs <- cmd() }()
	}
}

func (a *app) send(msg tea.Msg) {
	a.t.Helper()
	switch msg := msg.(type) {
	case nil:
		return
	case tea.BatchMsg:
		for _, cmd := range msg {
			a.exec(cmd)
		}
		return
	case tea.QuitMsg:
		a.quit = true
		return
	}
	if fmt.Sprintf("%T", msg) == "tea.setClipboardMsg" {
		a.copied = fmt.Sprint(msg)
	}
	_, cmd := a.m.Update(msg)
	a.exec(cmd)
	a.screen()
}

func (a *app) screen() string {
	a.t.Helper()
	view := a.m.View().Content
	lines := strings.Split(view, "\n")
	if len(lines) > a.m.height {
		a.t.Fatalf("%d lines in a height of %d:\n%s", len(lines), a.m.height, ansi.Strip(view))
	}
	for _, line := range lines {
		if lipgloss.Width(line) > a.m.width {
			a.t.Fatalf("a line of %d cells in a width of %d: %q", lipgloss.Width(line), a.m.width, ansi.Strip(line))
		}
	}
	return ansi.Strip(view)
}

func (a *app) until(what string, ok func(string) bool) string {
	a.t.Helper()
	limit := time.After(15 * time.Second)
	for {
		if screen := a.screen(); ok(screen) {
			return screen
		}
		select {
		case msg := <-a.msgs:
			a.send(msg)
		case <-limit:
			a.t.Fatalf("never seen: %s\n%s", what, a.screen())
		}
	}
}
func (a *app) see(texts ...string) string {
	a.t.Helper()
	return a.until(strings.Join(texts, " | "), func(screen string) bool {
		for _, text := range texts {
			if !strings.Contains(screen, text) {
				return false
			}
		}
		return true
	})
}
func (a *app) gone(text string) string {
	a.t.Helper()
	return a.until("without "+text, func(screen string) bool { return !strings.Contains(screen, text) })
}

// settled waits for the first or the next round to end.
func (a *app) settled() string {
	a.t.Helper()
	return a.until("the end of the round", func(string) bool { return !a.m.running && !a.m.stateBusy })
}

func (a *app) press(keys ...string) {
	a.t.Helper()
	special := map[string]tea.Key{"tab": {Code: tea.KeyTab}, "shift+tab": {Code: tea.KeyTab, Mod: tea.ModShift},
		"esc": {Code: tea.KeyEscape}, "enter": {Code: tea.KeyEnter}, "up": {Code: tea.KeyUp}, "down": {Code: tea.KeyDown},
		"pgup": {Code: tea.KeyPgUp}, "pgdown": {Code: tea.KeyPgDown}, "home": {Code: tea.KeyHome}, "end": {Code: tea.KeyEnd},
		"left": {Code: tea.KeyLeft}, "right": {Code: tea.KeyRight}, "backspace": {Code: tea.KeyBackspace}, "ctrl+c": {Code: 'c', Mod: tea.ModCtrl},
		"ctrl+y": {Code: 'y', Mod: tea.ModCtrl}}
	for _, name := range keys {
		key, ok := special[name]
		if !ok {
			key = tea.Key{Text: name, Code: []rune(name)[0]}
		}
		_, cmd := a.m.Update(tea.KeyPressMsg(key))
		if cmd != nil && (name == "ctrl+c" || name == "q" && a.m.typing() == nil) {
			a.send(cmd())
		} else {
			a.exec(cmd)
		}
		a.screen()
	}
}

func row(screen, text string) string {
	for line := range strings.SplitSeq(screen, "\n") {
		if strings.Contains(line, text) {
			return line
		}
	}
	return ""
}

func contains(t *testing.T, text string, wanted ...string) {
	t.Helper()
	for _, want := range wanted {
		if !strings.Contains(text, want) {
			t.Errorf("%q is missing in:\n%s", want, text)
		}
	}
}
func lacks(t *testing.T, text string, unwanted ...string) {
	t.Helper()
	for _, word := range unwanted {
		if strings.Contains(text, word) {
			t.Errorf("%q should not be in:\n%s", word, text)
		}
	}
}

func TestCheckoutsOpenOnTheirOwn(t *testing.T) {
	f := newFixture(t, "beta", "lost", "loose")
	f.catalog("beta", running(8079, "corpus19_dev_beta"), nil)
	f.git(f.checkout("loose"), "checkout", "-q", "--detach")
	f.must(os.RemoveAll(f.checkout("lost")))
	f.write("beta.state", "database=x\ndatabase_state=ready\n")
	a := open(f, f.checkout("beta"), 180, 50)
	a.settled()
	screen := a.screen()
	contains(t, screen, "corpus · 3 checkouts, 1 running", "refreshed "+time.Now().Format("15:"), "http://localhost:8079",
		"48211", "reload,xml", "feat/beta", "[2] Server  beta")
	contains(t, row(screen, "▸ beta"), "● :8079", "feat/beta")
	contains(t, row(screen, "  main "), "○ stopped", "trunk")
	contains(t, row(screen, "  loose "), "○ stopped", "detached")
	contains(t, row(screen, "database "), "corpus19_dev_beta")
	lacks(t, screen, "lost")
	a.press("down")
	contains(t, a.see("▸ loose"), "detached")
}

func TestALongBranchKeepsItsEnd(t *testing.T) {
	f := newFixture(t, "beta")
	f.git(f.checkout("beta"), "branch", "-m", "feature/"+strings.Repeat("long-", 12)+"the-end")
	a := open(f, f.main, 180, 50)
	line := row(a.settled(), "  beta ")
	contains(t, line, "○ stopped", "…", "-the-end │")
	lacks(t, line, "feature/")
}

func TestBareRepositoryIsSkipped(t *testing.T) {
	f := newFixture(t)
	f.git(f.main, "clone", "-q", "--bare", f.main, f.checkout("store.git"))
	f.git(f.checkout("store.git"), "worktree", "add", "-q", f.checkout("only"), "trunk")
	f.catalog("only", stopped(), nil)
	a := open(f, f.checkout("only"), 180, 50)
	contains(t, a.settled(), "1 checkout, 0 running", "▸ only")
}

func TestServerPanel(t *testing.T) {
	for name, c := range map[string]struct {
		change object
		wanted []string
	}{
		"dev off":     {object{"dev": ""}, []string{"dev       off"}},
		"dev unknown": {object{"dev": nil}, []string{"dev       unknown"}},
		"no database": {object{"database": nil}, []string{"database  unknown", "server's database is not known"}},
		"unknown":     {object{"state": "unknown", "error": "server.json is damaged"}, []string{"? unknown", "server.json is damaged"}},
	} {
		t.Run(name, func(t *testing.T) {
			f := newFixture(t)
			server := running(8069, "corpus19_dev")
			for key, value := range c.change {
				server[key] = value
			}
			f.catalog("corpus", server, object{"oa_base": "19.0.1.4.0"})
			f.write("corpus.state", "database_state=stopped\n")
			contains(t, open(f, f.main, 180, 50).settled(), c.wanted...)
		})
	}
}

func TestFailingCatalogBesideWorkingOnes(t *testing.T) {
	f := newFixture(t, "bad", "text")
	f.write("bad.catalog.err", "oasis: no odoo.conf here\nsecond line of the reason\n")
	f.write("text.catalog", "not json")
	f.catalog("corpus", running(8069, nil), nil)
	a := open(f, f.main, 180, 50)
	screen := a.settled()
	contains(t, row(screen, "  bad "), "✗ oasis: no odoo.conf here")
	contains(t, row(screen, "  text "), "✗ ")
	contains(t, row(screen, "▸ main"), "● :8069")
	lacks(t, screen, "second line of the reason")
	a.press("down")
	contains(t, a.screen(), "second line of the reason", "exit status 3: oasis --project", " menu", "--catalog") // it wraps
	f.remove("bad.catalog.err")                                                                                  // the next round recovers by itself
	a.press("r")
	contains(t, row(a.gone("second line of the reason"), "▸ bad"), "○ stopped")
}

func TestFailedWorktreeListIsShown(t *testing.T) {
	f := newFixture(t, "beta")
	a := open(f, f.dir, 80, 24)
	contains(t, a.see("not a git repository"), "git worktree list")
	a = open(f, f.main, 80, 24)
	a.settled()
	f.must(os.Rename(filepath.Join(f.main, ".git"), filepath.Join(f.main, "gone")))
	a.press("r")
	contains(t, a.see("git worktree list failed"), "▸ main", "beta")
}

func TestRefreshKeepsTheUsersPlace(t *testing.T) {
	f := newFixture(t, "beta", "gamma")
	f.catalog("beta", stopped(), object{"oa_base": "19.0.1.0", "oa_mrp": "19.0.1.0", "oa_new": "19.0.1.0"})
	f.write("beta.log", numbered(1, 200))
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("down", "/", "m", "r", "p", "enter", "4")
	a.see("line 200")
	a.press("pgup")
	before := a.see("paused")
	f.git(f.main, "worktree", "add", "-q", "-b", "feat/aaa", f.checkout("aaa"))
	f.catalog("aaa", running(8070, nil), nil)
	f.catalog("beta", running(8071, nil), object{"oa_base": "19.0.1.0", "oa_mrp": "19.0.2.0", "oa_new": "19.0.1.0"})
	a.press("r")
	after := a.see("● :8071", "● :8070")
	contains(t, after, "▸ beta", "1 of 3", "/mrp", "▸ oa_mrp", "paused")
	log := regexp.MustCompile(`line \d+`)
	if fmt.Sprint(log.FindAllString(before, -1)) != fmt.Sprint(log.FindAllString(after, -1)) {
		t.Errorf("the log moved:\n%s\n%s", before, after)
	}
}

func TestRoundsNeverOverlapAndOldAnswersAreDropped(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.catalog.hang", "")
	a := open(f, f.main, 180, 50)
	a.until("the first command", func(string) bool {
		time.Sleep(time.Millisecond)
		return a.m.pending > 0
	})
	a.press("r", "r")
	if a.m.round != 1 {
		t.Fatalf("round %d started over the first one", a.m.round)
	}
	f = newFixture(t)
	f.catalog("corpus", running(8069, "db"), object{"oa_base": "19.0.1.0"})
	f.write("corpus.state", "database_state=missing\n")
	a = open(f, f.main, 180, 50)
	a.settled()
	a.press("r")
	a.see("● :8069", "database is missing")
	a.settled()
	old := &catalog{}
	old.Checkout.Name = "older"
	a.send(catalogMsg{round: 1, path: a.m.checkouts[0].path, cat: old})
	a.send(stateMsg{seq: 1, path: a.m.checkouts[0].path, mods: map[string]installed{"oa_base": {state: "installed"}}})
	a.send(refreshMsg{round: 1})
	lacks(t, a.screen(), "older", "✓")
	if a.m.running {
		t.Error("an old timer started a round")
	}
}

func TestRefreshesByItself(t *testing.T) {
	f := newFixture(t)
	a := open(f, f.main, 80, 24)
	a.m.refreshEvery = 5 * time.Millisecond
	a.see("○ stopped")
	f.catalog("corpus", running(8069, nil), nil)
	a.see("● :8069")
}

func TestModuleStates(t *testing.T) {
	versions := object{"oa_base": "19.0.1.4.0", "oa_l10n_ec": "19.0.2.0.1", "oa_mrp": "19.0.1.2.0", "oa_new": "19.0.1.0.0",
		"oa_plan": "19.0.1.0.3", "oa_quality": nil, "oa_series": "19.0.1.0.0"}
	f := newFixture(t)
	f.catalog("corpus", running(8069, "corpus19_dev"), versions)
	f.write("corpus.state", `database=corpus19_dev
database_state=ready
module=oa_base module_state=installed installed_version=19.0.1.4.0
module=oa_l10n_ec module_state=to remove installed_version=19.0.2.0.1
module=oa_mrp module_state=to upgrade installed_version=19.0.1.1.0
module=oa_new module_state=not_found installed_version=
module=oa_plan module_state=uninstalled installed_version=
module=oa_quality module_state=installed installed_version=19.0.3.0.0
module=oa_series module_state=installed installed_version=18.0.1.0.0
`)
	screen := open(f, f.main, 180, 50).settled()
	for name, want := range map[string]string{"oa_base": "✓ 1.4.0", "oa_l10n_ec": "✓ 2.0.1 · to remove",
		"oa_mrp": "✓ 1.1.0 → 1.2.0 · to upgrade", "oa_new": "○ not installed · 1.0.0", "oa_plan": "○ not installed · 1.0.3",
		"oa_quality": "✓ 3.0.0 · code version unknown", "oa_series": "✓ 18.0.1.0.0 → 19.0.1.0.0"} {
		line := strings.TrimSpace(strings.Split(row(screen, name+" "), "│")[0])
		if !strings.HasSuffix(line, want) {
			t.Errorf("%s: %q does not end with %q", name, line, want)
		}
	}
	contains(t, screen, "7 · ✓ installed, database → code version")
	lacks(t, screen, "up to date")
	contains(t, f.read("calls"), "--project "+f.main+" module-state --all corpus19_dev\n")
}

// The catalog puts the series first; a version without one is still shown whole and never as a difference.
func TestVersionsWithoutASeries(t *testing.T) {
	for _, c := range [][4]string{{"", "1.0.0", "version unknown", "1.0.0"}, {"19.0.1.0.0", "1.0.0", "1.0.0", "1.0.0"},
		{"19.0.0.1", "0.1", "0.1", "0.1"}, {"19.0.1.0.0", "1.1.0", "1.0.0", "1.1.0"}} {
		if database, code := versions(c[0], c[1]); database != c[2] || code != c[3] {
			t.Errorf("versions(%q, %q) = %q, %q", c[0], c[1], database, code)
		}
	}
	f := newFixture(t)
	f.catalog("corpus", running(8069, "corpus19_dev"), object{"oa_base": "1.0.0"})
	f.write("corpus.state", "database_state=ready\nmodule=oa_base module_state=installed installed_version=19.0.1.0.0\n")
	contains(t, row(open(f, f.main, 180, 50).settled(), "oa_base"), "✓ 1.0.0 ")
	lacks(t, row(open(f, f.main, 180, 50).settled(), "oa_base"), "→")
}

func TestModuleStatesThatCannotBeKnown(t *testing.T) {
	for name, c := range map[string]struct {
		server      object
		state, fail string
		note        string
		asked       bool
	}{
		"service stopped": {running(1, "db"), "database_state=stopped\n", "", "the database service is stopped", true},
		"missing":         {running(1, "db"), "database_state=missing\n", "", "the database is missing", true},
		"uninitialized":   {running(1, "db"), "database_state=uninitialized\n", "", "the database has no Odoo yet", true},
		"failure":         {running(1, "db"), "", "oasis: not a managed name\nmore\n", "module-state failed: oasis: not a managed name", true},
		"no answer":       {running(1, "db"), "hello\n", "", "module-state failed", true},
		"server stopped":  {stopped(), "", "", "server stopped", false},
		"no database":     {running(1, nil), "", "", "the server's database is not known", false},
	} {
		t.Run(name, func(t *testing.T) {
			f := newFixture(t)
			f.catalog("corpus", c.server, object{"oa_base": "19.0.1.4.0"})
			f.write("corpus.state", c.state)
			if c.fail != "" {
				f.write("corpus.state.err", c.fail)
			}
			screen := open(f, f.main, 180, 50).settled()
			contains(t, screen, c.note)
			contains(t, row(screen, "oa_base"), "1.4.0")
			lacks(t, row(screen, "oa_base"), "✓", "○", "installed")
			if asked := strings.Contains(f.read("calls"), "module-state"); asked != c.asked {
				t.Errorf("module-state asked: %v", asked)
			}
		})
	}
}

func TestFilter(t *testing.T) {
	f := newFixture(t)
	f.catalog("corpus", stopped(), object{"oa_base": "19.0.1.0", "oa_mrp": "19.0.1.0", "oa_quality": "19.0.1.0"})
	a := open(f, f.main, 80, 24)
	a.settled()
	a.press("/", "Q")
	contains(t, a.screen(), "/Q", "1 of 3", "oa_quality")
	lacks(t, a.screen(), "oa_base")
	a.press("r", "2", "?", "q", "j", "i", "u", "t") // text here, never keys
	contains(t, a.screen(), "/Qr2?qjiut", "0 of 3", "no module matches")
	if a.quit || a.m.round != 1 {
		t.Error("a letter of the filter ran a key")
	}
	a.press("esc")
	contains(t, a.screen(), "oa_base", "oa_mrp", "oa_quality")
	lacks(t, a.screen(), " of 3")
	a.press("/", "a", "_", "m", "enter", "j")
	contains(t, a.screen(), "/a_m", "1 of 3", "▸ oa_mrp")
	a.press("esc")
	contains(t, a.screen(), "oa_base")
	a.press("/")
	if a.press("ctrl+c"); !a.quit {
		t.Error("ctrl+c did not quit")
	}
}

func numbered(from, to int) string {
	var b strings.Builder
	for i := from; i <= to; i++ {
		fmt.Fprintf(&b, "line %d\n", i)
	}
	return b.String()
}

func TestLogTail(t *testing.T) {
	f := newFixture(t)
	a := open(f, f.main, 80, 24)
	a.see("no log yet")
	add := func(text string) {
		t.Helper()
		file, err := os.OpenFile(f.path("corpus.log"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
		f.must(err)
		_, err = file.WriteString(text)
		f.must(err)
		f.must(file.Close())
	}
	add(numbered(1, 100))
	lacks(t, a.see("line 100", "following"), "line 10 ")
	add("half")
	a.see("half")
	add(" whole\n\x1b[1;31mred\x1b[0m \x1b]0;title\x07bell\x07 \u202eturn\n")
	screen := a.see("half whole", "red bell turn")
	if strings.Count(screen, "half") != 1 {
		t.Errorf("the partial line stayed:\n%s", screen)
	}
	if view := a.m.View().Content; strings.ContainsAny(view, "\x07\u202e") || strings.Contains(view, "\x1b]") {
		t.Error("control characters reached the screen")
	}
	// Truncated and written again past the old end, in one step between two looks.
	f.write("corpus.log", strings.Repeat("new start\n", 300))
	a.gone("half")
	f.write("other", "replaced\n")
	f.must(os.Rename(f.path("other"), f.path("corpus.log")))
	lacks(t, a.see("replaced"), "new start")
	f.remove("corpus.log")
	lacks(t, a.see("no log yet"), "replaced")
	add("back\n")
	a.see("back")
}

func TestLogFollowAndBounds(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.log", numbered(1, 300_000))
	a := open(f, f.main, 80, 24)
	a.see("line 300000", "following")
	a.press("4", "home")
	first := regexp.MustCompile(`line \d+`).FindString(a.screen())
	file, err := os.OpenFile(f.path("corpus.log"), os.O_APPEND|os.O_WRONLY, 0o644)
	f.must(err)
	defer file.Close()
	a.press("end", "up")
	held := row(a.see("paused"), "line ")
	_, err = file.WriteString(numbered(300_001, 300_100))
	f.must(err)
	a.until("the new lines", func(string) bool { return a.m.log.lines[len(a.m.log.lines)-1].text == "line 300100" })
	if row(a.screen(), "line ") != held {
		t.Errorf("the paused log moved from %q (first %s):\n%s", held, first, a.screen())
	}
	a.press("end")
	a.see("line 300100", "following")
	for i := range 10 {
		_, err = file.WriteString(numbered(i*2000, i*2000+1999))
		f.must(err)
		a.see(fmt.Sprintf("line %d ", i*2000+1999))
	}
	if len(a.m.log.lines) > maxLines {
		t.Errorf("%d lines are kept", len(a.m.log.lines))
	}
	_, err = file.WriteString(strings.Repeat("x", 3*maxRead))
	f.must(err)
	a.see("xxxxxx")
	size := 0
	for _, line := range a.m.log.lines {
		size += len(line.text)
	}
	if size > 2*maxRead {
		t.Errorf("%d bytes are kept", size)
	}
}

func TestTheLogOnTheWholeScreen(t *testing.T) {
	f := newFixture(t)
	long := "2026-11-20 21:04:21,733 48211 WARNING corpus19_dev odoo.views: " + strings.Repeat("word ", 60) + "the-end"
	f.write("corpus.log", strings.Repeat("an older line\n", 100)+long+"\n")
	a := open(f, f.main, 180, 50)
	a.settled()
	lacks(t, a.see("WARNING", "…"), "the-end")
	a.press("f")
	screen := a.screen()
	contains(t, screen, "the-end", "21:04:21,733 WARNING corpus19_dev odoo.views: word", "[4] Log", "following", "f back")
	lacks(t, screen, "[1] Checkouts", "[3] Modules", "[5] Commands", "…")
	joined := ""
	for line := range strings.SplitSeq(screen[strings.Index(screen, "word "):], "\n") {
		joined += strings.TrimPrefix(strings.TrimSuffix(line, " "), " ")
	}
	if words := strings.Count(joined, "word"); words != 60 {
		t.Errorf("%d words, not 60:\n%s", words, screen)
	}
	f.write("corpus.log", f.read("corpus.log")+"a newer line\n")
	a.see("a newer line") // it follows
	a.press("f")
	contains(t, a.screen(), "[1] Checkouts", "[5] Commands", "a newer line")
	for _, key := range []string{"esc", "1", "tab", "/"} { // each one leaves it
		if a.press("esc", "1", "f"); !a.m.full {
			t.Fatal("f did not open it")
		}
		a.press(key)
		contains(t, a.screen(), "[1] Checkouts")
	}
	a.press("x", "f") // f is a letter while something is typed
	lacks(t, a.screen(), "f back")
}

func TestEveryRowOfAHugeLineIsReached(t *testing.T) {
	f := newFixture(t)
	numbers := ""
	for i := range 600 {
		numbers += fmt.Sprintf("n%03d ", i)
	}
	f.write("corpus.log", "first line\n"+numbers+"\nlast line\n")
	a := open(f, f.main, 60, 16)
	a.settled()
	a.press("4", "f")
	a.see("last line", "n599")
	seen := a.screen()
	for range 80 {
		a.press("up")
		seen += a.screen()
	}
	contains(t, a.screen(), "first line", "n000", "paused")
	flat := strings.NewReplacer(" ", "", "\n", "").Replace(seen)
	for i := range 600 {
		if !strings.Contains(flat, fmt.Sprintf("n%03d", i)) {
			t.Fatalf("n%03d is never seen", i)
		}
	}
	a.press("pgdown")
	lacks(t, a.screen(), "first line")
	contains(t, a.screen(), "paused")
	a.press("end")
	contains(t, a.screen(), "last line", "following")
	a.press("home", "f") // the place is kept in the normal view
	contains(t, a.screen(), "first line")
}

func TestLogColoursAndFormat(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.log", `2026-11-20 21:03:59,102 48211 INFO ? odoo: Odoo version 19.0
2026-11-20 21:04:21,733 48211 WARNING corpus19_dev odoo.views: no string
2026-11-20 21:05:58,640 48211 ERROR corpus19_dev odoo.http: Exception
Traceback (most recent call last):
ZeroDivisionError: float division by zero
2026-11-20 21:06:12,004 48211 INFO corpus19_dev werkzeug: after
`)
	a := open(f, f.main, 180, 50)
	contains(t, a.see("werkzeug: after"), "21:04:21,733 WARNING corpus19_dev odoo.views: no string")
	colour := func(text string) string {
		line := row(a.m.View().Content, text)
		before := line[:strings.Index(line, text)]
		return before[strings.LastIndex(before, "\x1b["):]
	}
	red, yellow, plain := colour("ERROR"), colour("WARNING"), colour("Odoo version")
	if red == yellow || red == plain || yellow == plain {
		t.Errorf("levels look the same: %q %q %q", red, yellow, plain)
	}
	if colour("ZeroDivision") != colour("Traceback") || colour("Traceback") == plain || colour("after") != plain {
		t.Error("a traceback is red until the next record")
	}
	a.send(tea.WindowSizeMsg{Width: 80, Height: 24})
	contains(t, a.screen(), "21:04:21 WARNING odoo.views: no string")
}

func TestEverySizeAndPanel(t *testing.T) {
	names := []string{"cost-deviation-with-a-very-long-name", "日本語のチェックアウト"}
	for i := range 20 {
		names = append(names, fmt.Sprintf("w%d", i))
	}
	f := newFixture(t, names...)
	f.write("corpus.log", strings.Repeat("2026-11-20 21:05:58,640 1 ERROR db odoo.http: 日本語 "+strings.Repeat("é long ", 60)+"\n", 90))
	f.catalog("corpus", running(8069, "corpus19_dev_"+strings.Repeat("long", 30)),
		object{"oa_base": "19.0.1.4.0", "oa_mrp": "19.0." + strings.Repeat("1.", 80) + "1"})
	f.write("corpus.state", "database_state=ready\nmodule=oa_mrp module_state=to upgrade installed_version=19.0.1.0\n")
	f.write(names[0]+".catalog.err", strings.Repeat("a long reason ", 200))
	a := open(f, f.main, 180, 50)
	a.settled()
	a.see("odoo.http")
	for _, size := range [][2]int{{180, 50}, {80, 24}, {120, 24}, {119, 40}, {121, 30}, {60, 16}, {300, 90}, {59, 24}, {80, 15}, {12, 3}, {1, 1}} {
		a.send(tea.WindowSizeMsg{Width: size[0], Height: size[1]})
		if size[0] < 60 || size[1] < 16 {
			if size[0] > 40 {
				contains(t, a.screen(), "60x16")
			}
			continue
		}
		if lines := strings.Count(a.screen(), "\n") + 1; lines != size[1] {
			t.Errorf("%v: %d lines", size, lines)
		}
		a.press("1", "end", "home", "down", "4", "pgdown", "home", "end", "1", "home", "tab", "tab", "/", "m", "esc", "?", "?", "shift+tab",
			"f", "up", "pgup", "home", "pgdown", "end", "?", "?", "x", "esc", "4", "s", "esc", "f")
	}
	a.send(tea.WindowSizeMsg{Width: 80, Height: 24})
	a.press("1", "end")
	contains(t, a.screen(), "▸ "+filepath.Base(a.m.checkouts[len(names)].path)) // git's order, main first
}

func TestPanelsAndHelp(t *testing.T) {
	f := newFixture(t)
	f.catalog("corpus", stopped(), object{"oa_base": "19.0.1.4.0"})
	a := open(f, f.main, 80, 24)
	contains(t, a.settled(), "▸ main", "[1] Checkouts  [2] Server  [3] Modules")
	a.press("2")
	contains(t, a.screen(), "branch    trunk")
	a.press("tab")
	contains(t, a.screen(), "oa_base")
	a.press("tab", "tab")
	contains(t, a.screen(), "[5] Commands", "nothing yet")
	a.press("tab")
	contains(t, a.screen(), "▸ main")
	a.press("shift+tab", "shift+tab", "shift+tab", "?")
	contains(t, a.screen(), "Keys")
	a.press("esc")
	contains(t, a.screen(), "oa_base")
	contains(t, a.screen(), "i install  u update  t test")
	lacks(t, a.screen(), "x stop")
	if a.press("q"); !a.quit {
		t.Error("q did not quit")
	}
}

func TestClosingKillsOnlyItsOwnCommands(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.catalog.hang", "")
	a := open(f, f.main, 80, 24)
	limit := time.Now().Add(10 * time.Second)
	for !strings.HasSuffix(f.read("pid"), "\n") && time.Now().Before(limit) {
		select {
		case msg := <-a.msgs:
			a.send(msg)
		case <-time.After(5 * time.Millisecond):
		}
	}
	var pid int
	if _, err := fmt.Sscan(f.read("pid"), &pid); err != nil {
		t.Fatal(err)
	}
	a.m.runner.close()
	for syscall.Kill(pid, 0) == nil && time.Now().Before(limit) {
		if stat, _ := os.ReadFile(fmt.Sprintf("/proc/%d/stat", pid)); strings.Contains(string(stat), ") Z ") {
			break // killed; only waiting for its new parent to collect it
		}
		time.Sleep(5 * time.Millisecond)
	}
	if time.Now().After(limit) {
		t.Error("the command's child is still alive")
	}
	if calls := f.read("calls"); calls != "--project "+f.main+" menu --catalog\n" {
		t.Errorf("commands run: %q", calls)
	}
}

func TestCommandLineRefusals(t *testing.T) {
	f := newFixture(t)
	null, err := os.Open(os.DevNull)
	f.must(err)
	defer null.Close()
	for name, c := range map[string]struct {
		args []string
		want string
	}{
		"nothing":     {nil, "usage: oasis-tui --oasis"},
		"no project":  {[]string{"--oasis", f.path("oasis")}, "usage: oasis-tui --oasis"},
		"extra":       {[]string{"--oasis", f.path("oasis"), "--project", f.main, "x"}, "usage: oasis-tui --oasis"},
		"unknown":     {[]string{"--what"}, "usage: oasis-tui --oasis"},
		"no terminal": {[]string{"--oasis", f.path("oasis"), "--project", f.main}, "oasis tui: needs a terminal on stdin and stdout\n"},
	} {
		var stderr bytes.Buffer
		if code := run(c.args, null, null, &stderr); code != 2 {
			t.Errorf("%s: exit %d", name, code)
		}
		contains(t, stderr.String(), c.want)
		if name == "no terminal" && stderr.String() != c.want {
			t.Errorf("not one line: %q", stderr.String())
		}
	}
	if f.read("calls") != "" {
		t.Error("something ran")
	}
}
