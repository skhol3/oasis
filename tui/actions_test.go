package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"syscall"
	"testing"
	"time"
	"unsafe"

	tea "charm.land/bubbletea/v2"
)

// The test binary is also the program, for the test that closes its terminal.
func TestMain(m *testing.M) {
	if os.Getenv("OASIS_TUI_TEST_PROGRAM") != "" {
		os.Exit(run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr))
	}
	os.Exit(m.Run())
}

var actionVerbs = []string{"start", "restart", "stop", "install-module", "update-module", "test-module"}

// did are the actions the fake oasis was asked for, or to print, without its path.
func (f *fixture) did(print bool) (lines []string) {
	for line := range strings.SplitSeq(f.read("calls"), "\n") {
		if words := strings.Fields(line); len(words) > 2 && slices.Contains(actionVerbs, words[2]) &&
			print == slices.Contains(words, "--print-command") {
			lines = append(lines, strings.Join(words[2:], " "))
		}
	}
	return lines
}
func (f *fixture) ran() []string   { return f.did(false) }
func (f *fixture) asked() []string { return f.did(true) }

const odoo = "/env/python /src/odoo-bin " // how the fake's real commands start

func (f *fixture) count(call string) int { return strings.Count(f.read("calls"), " "+call) }

// waited lets time pass until ok, for what happens outside the model.
func waited(t *testing.T, what string, ok func() bool) {
	t.Helper()
	for limit := time.Now().Add(15 * time.Second); !ok(); time.Sleep(5 * time.Millisecond) {
		if time.Now().After(limit) {
			t.Fatal("never happened: " + what)
		}
	}
}

// shownCommand is the real command of the open dialog of a wide screen, once it is read, its drawn lines joined.
func (a *app) shownCommand() (shown string) {
	a.t.Helper()
	for line := range strings.SplitSeq(a.gone("reading the command"), "\n") {
		text := string([]rune(line)[min(railWidth+2, len([]rune(line))) : len([]rune(line))-1])
		if strings.HasPrefix(text, "$ ") || shown != "" {
			if strings.TrimSpace(text) == "" {
				break
			}
			shown += text
		}
	}
	return strings.TrimSpace(strings.TrimPrefix(shown, "$ "+odoo))
}

func TestFormFillsTheCatalogsTemplate(t *testing.T) {
	up := func(change object) object {
		server := running(8079, "corpus19_dev_x")
		for key, value := range change {
			server[key] = value
		}
		return server
	}
	erase := strings.Split(strings.Repeat("backspace ", 14), " ")[:14]
	for name, c := range map[string]struct {
		server object
		keys   []string
		want   string
		seen   string
	}{
		"start":                {stopped(), nil, "start --detach -d corpus19_dev", "default: corpus19_dev"},
		"start, all":           {stopped(), []string{"tab", "right"}, "start --detach -d corpus19_dev --dev all", "reload needs inotify or watchdog"},
		"start, port":          {stopped(), []string{"tab", "tab", "8", "0", "9", "0"}, "start --detach -d corpus19_dev --http-port 8090", "empty: 8069"},
		"start, no database":   {stopped(), []string{"up", "up", "up"}, "start --detach", "No database: Odoo starts without one."},
		"start, another":       {stopped(), []string{"down"}, "start --detach -d corpus19_test", "▸ corpus19_test"},
		"start, typed":         {stopped(), []string{"_", "y", "q", "s"}, "start --detach -d corpus19_dev_yqs", ""},
		"restart":              {up(nil), nil, "restart -d corpus19_dev_x --dev reload,xml", "● reload,xml"},
		"restart, off":         {up(nil), []string{"shift+tab", "shift+tab", "left", "left", "left", "left", "left", "left", "left", "left"}, "restart -d corpus19_dev_x --dev=", "running: reload,xml"},
		"restart, no database": {up(nil), erase, "restart --dev reload,xml", "No database: the running one stays."},
		"restart without one":  {up(object{"dev": ""}), nil, "restart -d corpus19_dev_x", "running: off"},
		"restart, by hand":     {up(object{"dev": "xml,qweb"}), nil, "restart -d corpus19_dev_x --dev xml,qweb", "● xml,qweb"},
		"restart, unknown":     {up(object{"dev": nil}), nil, "restart -d corpus19_dev_x", "running: unknown; nothing is passed until you choose"},
		"unknown, off":         {up(object{"dev": nil}), []string{"tab", "right"}, "restart -d corpus19_dev_x --dev=", "● off"},
		"database not known":   {up(object{"database": nil, "dev": ""}), nil, "restart", "running: unknown; nothing is passed until you choose"},
	} {
		t.Run(name, func(t *testing.T) {
			f := newFixture(t)
			f.catalog("corpus", c.server, nil)
			f.write("corpus.databases", "corpus19_dev\ncorpus19_test\n")
			a := open(f, f.main, 250, 50)
			a.settled()
			a.press("s")
			a.see("corpus19_test")
			a.press(c.keys...)
			contains(t, a.screen(), c.seen)
			if shown := a.shownCommand(); shown != c.want {
				t.Errorf("shown %q, not %q", shown, c.want)
			}
			if f.ran() != nil {
				t.Error("something ran before enter")
			}
			a.press("enter")
			a.see("✓ exit 0", "ended, exit 0")
			if ran := f.ran(); len(ran) != 1 || ran[0] != c.want {
				t.Errorf("ran %q, not %q", ran, c.want)
			}
		})
	}
}

func TestModuleActions(t *testing.T) {
	live, unknown := running(8079, "corpus19_dev_x"), running(8079, nil)
	erase := strings.Split("i"+strings.Repeat(" backspace", 14), " ")
	for name, c := range map[string]struct {
		server object
		keys   []string
		want   string
		seen   []string
	}{
		"install": {stopped(), []string{"i"}, "install-module oa_base",
			[]string{"Install a module  oa_base · main · install-module", "Enter for corpus19_dev_<module>", "● No", "○ Yes"}},
		"install, listed":  {stopped(), []string{"i", "down"}, "install-module oa_base corpus19_dev", []string{"▸ corpus19_dev"}},
		"install, typed":   {stopped(), []string{"i", "i", "u", "t"}, "install-module oa_base iut", nil},
		"install, demo":    {stopped(), []string{"i", "tab", "right"}, "install-module --with-demo oa_base", []string{"Load demo data  ○ No   ● Yes"}},
		"install, no demo": {stopped(), []string{"i", "tab", "right", "left"}, "install-module oa_base", nil},
		"install, running": {live, []string{"i"}, "install-module oa_base corpus19_dev_x", []string{"running: corpus19_dev_x"}},
		"install, erased":  {live, erase, "install-module oa_base", []string{"Enter for corpus19_dev_<module>"}},
		"install, unknown": {unknown, []string{"i"}, "install-module oa_base", []string{"running: unknown", "Enter for corpus19_dev_<module>"}},
		"update": {live, []string{"u"}, "update-module --compact oa_base corpus19_dev_x",
			[]string{"Update a module  oa_base · main · update-module", "running: corpus19_dev_x"}},
		"update, listed":      {stopped(), []string{"u", "down", "down"}, "update-module --compact oa_base corpus19_test", nil},
		"test":                {live, []string{"t"}, "test-module --compact oa_base", []string{"Test a module  oa_base · main · test-module"}},
		"another module":      {stopped(), []string{"3", "down", "1", "t"}, "test-module --compact oa_mrp", nil},
		"the filter's":        {live, []string{"/", "q", "u", "enter", "u"}, "update-module --compact oa_quality corpus19_dev_x", []string{"/qu"}},
		"the filter's second": {stopped(), []string{"/", "a", "enter", "down", "5", "i"}, "install-module oa_mrp", nil},
	} {
		t.Run(name, func(t *testing.T) {
			f := newFixture(t)
			f.catalog("corpus", c.server, object{"oa_base": "19.0.1.0", "oa_mrp": "19.0.1.0", "oa_quality": "19.0.1.0"})
			f.write("corpus.state", "database_state=stopped\n")
			f.write("corpus.databases", "corpus19_dev\ncorpus19_test\n")
			a := open(f, f.main, 250, 50)
			a.settled()
			for _, key := range c.keys {
				form := a.m.form
				a.press(key)
				if form == nil && a.m.form != nil && !strings.Contains(c.want, "test-module") {
					a.see("corpus19_test")
				}
			}
			contains(t, a.screen(), c.seen...)
			if shown := a.shownCommand(); shown != c.want {
				t.Errorf("shown %q, not %q", shown, c.want)
			}
			if f.ran() != nil {
				t.Error("something ran before enter")
			}
			a.press("enter")
			a.see("✓ exit 0", "main: "+strings.Fields(c.want)[0]+" ended, exit 0")
			if ran := f.ran(); len(ran) != 1 || ran[0] != c.want {
				t.Errorf("ran %q, not %q", ran, c.want)
			}
		})
	}
}

func TestModuleActionsThatCannotRun(t *testing.T) {
	f := newFixture(t, "empty")
	f.catalog("corpus", stopped(), object{"oa_base": "19.0.1.0"})
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("u")
	contains(t, a.screen(), "a value is required")
	a.press("enter")
	contains(t, a.screen(), "✗ a value is required", "enter run")
	a.press("esc", "/", "z", "enter")
	lacks(t, a.screen(), "i install")
	for _, key := range []string{"i", "u", "t"} {
		a.press(key)
		contains(t, a.screen(), "main: no module passes the filter")
		lacks(t, a.screen(), "enter run")
	}
	a.press("esc", "1", "down")
	for _, key := range []string{"i", "u", "t"} {
		a.press(key)
		contains(t, a.screen(), "empty: the checkout has no modules")
		lacks(t, a.screen(), "enter run")
	}
	if f.ran() != nil {
		t.Errorf("ran %q", f.ran())
	}
}

// The actions tools/actions.py really gives, not the fixture's copy of them.
func TestTheRealCatalogsActions(t *testing.T) {
	python, err := exec.LookPath("python3")
	if err != nil {
		t.Skip("no python3")
	}
	const script = `import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("oasis_actions", "../tools/actions.py")
spec.loader.exec_module(real := importlib.util.module_from_spec(spec))
oasis, root, running = sys.argv[1:]
dev = [{"value": value, "label": value or "off", "warning": None} for value in ("", "all", "xml")]
run = real.run_action(running == "yes", "corpus19_dev", dev, 8069, "--dev", "xml")
listed = real.actions({"PROJECT_ROOT": root, "DEV_PREFIX": "corpus19_dev_"}, True, run)
for item in listed:
    if item["command"]:
        item["argv"] = [oasis, "--project", root, item["command"], *item["argv"]]
print(json.dumps(listed))`
	for _, c := range []struct {
		running string
		keys    []string
		want    string
	}{
		{"no", []string{"s"}, "start --detach -d corpus19_dev"},
		{"yes", []string{"s"}, "restart -d corpus19_x --dev xml"},
		{"yes", []string{"s", "tab", "left", "left"}, "restart -d corpus19_x --dev="},
		{"yes", []string{"x"}, "stop"},
		{"no", []string{"i"}, "install-module oa_base"},
		{"yes", []string{"i"}, "install-module oa_base corpus19_x"},
		{"yes", []string{"i", "tab", "right"}, "install-module --with-demo oa_base corpus19_x"},
		{"yes", []string{"u"}, "update-module --compact oa_base corpus19_x"},
		{"no", []string{"t"}, "test-module --compact oa_base"},
	} {
		f := newFixture(t)
		server := stopped()
		if c.running == "yes" {
			server = running(8069, "corpus19_x")
			server["dev"] = "xml"
		}
		f.catalog("corpus", server, object{"oa_base": "19.0.1.0"})
		f.write("corpus.state", "database_state=stopped\n")
		out, err := exec.Command(python, "-I", "-B", "-c", script, f.path("oasis"), f.main, c.running).Output()
		f.must(err)
		whole := map[string]json.RawMessage{}
		f.must(json.Unmarshal([]byte(f.read("corpus.catalog")), &whole))
		whole["actions"] = out
		data, err := json.Marshal(whole)
		f.must(err)
		f.write("corpus.catalog", string(data))
		a := open(f, f.main, 180, 50)
		a.settled()
		a.press(append(c.keys, "enter")...)
		a.see("ended, exit 0")
		if ran := f.ran(); len(ran) != 1 || ran[0] != c.want {
			t.Errorf("%s %q ran %q, not %q", c.running, c.keys, ran, c.want)
		}
	}
}

func TestFormRefusesAndCancels(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.databases", "corpus19_dev\nodd-name\n")
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("s", "-", "x")
	contains(t, a.screen(), "corpus19_dev-x", "Only letters, numbers, and underscores.")
	a.press("tab", "y", "enter") // both go back to the field with the problem
	contains(t, a.screen(), "✗ Only letters, numbers, and underscores.", "$ it is shown when the answers can be passed")
	a.see("odd-name") // a listed name is taken as it is
	a.press("down", "down", "down", "tab")
	a.see(odoo + "start --detach -d odd-name")
	a.press("y")
	contains(t, a.screen(), "✓ copied to the terminal's clipboard")
	a.until("the copy", func(string) bool { return a.copied == odoo+"start --detach -d odd-name" })
	a.press("tab", "q", "enter")
	contains(t, a.screen(), "✗ Port must be a number.")
	a.press("esc")
	lacks(t, a.screen(), "Start / restart the server", "✗")
	if f.ran() != nil || a.quit || len(a.m.commands) > 0 {
		t.Error("something ran or the TUI ended")
	}
}

func TestFormWhileAndWithoutDatabases(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.databases.hang", "")
	a := open(f, f.main, 80, 24)
	a.settled()
	a.press("s")
	contains(t, a.screen(), "Listing databases (this may start the service)...", "corpus19_dev")
	a.press("esc", "s", "esc")
	waited(t, "the listing", func() bool { a.drain(); return f.count("list-databases") > 0 })
	a.press("r") // the rounds go on meanwhile
	a.until("another round", func(string) bool { return a.m.round == 2 && !a.m.running })
	if asked := f.count("list-databases"); asked != 1 {
		t.Errorf("asked %d times at once", asked)
	}
	f = newFixture(t)
	f.write("corpus.databases.err", "docker is not running\nmore\n")
	a = open(f, f.main, 80, 24)
	a.settled()
	a.press("s", "_", "a")
	a.see("the databases cannot be listed: docker is not running", "corpus19_dev_a")
	a.press("enter")
	a.see("ended, exit 0")
	if ran := f.ran(); len(ran) != 1 || ran[0] != "start --detach -d corpus19_dev_a" {
		t.Errorf("ran %q", ran)
	}
}

func TestCopyWhileTyping(t *testing.T) {
	f := newFixture(t)
	f.catalog("corpus", stopped(), object{"oa_base": "19.0.1.0"})
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("u", "ctrl+y")
	contains(t, a.screen(), "✗ a value is required", "ctrl+y copy")
	a.press("d", "b", "y", "ctrl+y")
	contains(t, a.screen(), "✗ the command is still being read")
	a.see(odoo + "update-module --compact oa_base dby")
	a.press("ctrl+y")
	contains(t, a.screen(), "✓ copied to the terminal's clipboard")
	a.until("the copy", func(string) bool { return a.copied == odoo+"update-module --compact oa_base dby" })
	if f.ran() != nil || a.m.form == nil {
		t.Error("something ran or the dialog closed")
	}
}

func TestDroppedDatabasesAreNotOffered(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.databases", "corpus19_dev_a\ncorpus19_dev_a_trash_20261228_212039\ncorpus19_dev_trash_notes\n")
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("s")
	lacks(t, a.see("corpus19_dev_a", "corpus19_dev_trash_notes"), "20261228")
}

func TestDatabasesAreListedAheadOnlyWhileTheServerRuns(t *testing.T) {
	f := newFixture(t, "beta")
	f.catalog("beta", running(8079, "db"), nil)
	f.write("beta.databases", "db\nanother\n")
	a := open(f, f.main, 180, 50)
	a.settled()
	if asked := f.count("list-databases"); asked != 0 {
		t.Errorf("a stopped checkout was asked %d times", asked)
	}
	a.press("down")
	a.until("the list", func(string) bool { return len(a.m.current().databases) == 2 })
	a.exec(a.m.refresh())
	a.until("another round", func(string) bool { return a.m.round == 2 && !a.m.running })
	if asked := f.count("list-databases"); asked != 1 {
		t.Errorf("asked %d times", asked)
	}
	a.press("s")
	contains(t, a.screen(), "▸ db", "another")
}

func TestPasteGoesToTheTextOnly(t *testing.T) {
	f := newFixture(t)
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("s")
	a.send(tea.PasteMsg{Content: "_pasted"})
	a.see("-d corpus19_dev_pasted")
	a.press("tab")
	a.send(tea.PasteMsg{Content: "y"})
	contains(t, a.screen(), "-d corpus19_dev_pasted")
	if a.press("esc"); a.m.input.Value() != "" || a.copied != "" {
		t.Error("the paste went elsewhere")
	}
}

func TestStop(t *testing.T) {
	f := newFixture(t, "beta")
	f.catalog("beta", running(8079, "db"), nil)
	a := open(f, f.main, 180, 50)
	a.settled()
	lacks(t, a.screen(), "x stop")
	a.press("x")
	contains(t, a.screen(), "main: no server runs")
	a.press("down")
	contains(t, a.screen(), "x stop", "s restart")
	a.press("x")
	contains(t, a.screen(), "Stop the server  beta · stop")
	f.write("beta.native", "kill -TERM 48211\n")
	a.press("q", "esc", "x")
	a.see("$ kill -TERM 48211")
	a.press("y")
	a.until("the copy", func(string) bool { return a.copied == "kill -TERM 48211" })
	f.catalog("beta", stopped(), nil)
	a.press("enter")
	a.see("beta: stop ended, exit 0")
	a.gone("● :8079") // refreshed at once: the next round is an hour away
	if ran := f.ran(); len(ran) != 1 || ran[0] != "stop" {
		t.Errorf("ran %q", ran)
	}
}

func TestOneActionAtATimePerCheckout(t *testing.T) {
	f := newFixture(t, "beta")
	f.catalog("corpus", running(8069, nil), object{"oa_base": "19.0.1.0"})
	f.write("corpus.wait", "")
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("x", "enter")
	a.see("main: stop runs", "running")
	lacks(t, a.screen(), "x stop", "s restart", "i install")
	for _, key := range []string{"s", "x", "i", "u", "t"} {
		a.press(key)
		contains(t, a.screen(), "main: stop still runs; one action at a time")
		lacks(t, a.screen(), "enter run")
	}
	f.write("corpus.log", "the log goes on\n")
	a.see("the log goes on")
	a.press("down", "s", "enter")
	a.see("✓ beta: start ended, exit 0")
	contains(t, a.screen(), "running")
	f.write("corpus.exit", "2")
	f.remove("corpus.wait")
	a.see("✗ main: stop failed, exit 2", "✗ exit 2", "✓ exit 0")
	if ran := f.ran(); len(ran) != 2 {
		t.Errorf("ran %q", ran)
	}
}

func TestCommandsAndTheirOutput(t *testing.T) {
	t.Setenv("TMPDIR", t.TempDir())
	f := newFixture(t)
	f.catalog("corpus", running(8069, "db"), nil)
	f.write("corpus.exit", "3")
	f.write("corpus.log", "a line of the log\n")
	a := open(f, f.main, 80, 24)
	a.settled()
	a.press("x", "enter")
	a.see("✗ main: stop failed, exit 3; 5 and enter show its output")
	f.remove("corpus.exit")
	f.write("corpus.wait", "")
	a.press("s", "enter", "5")
	screen := a.see("running", "restart -d db")
	contains(t, screen, "[4] Log  Last output  [5] Commands", time.Now().Format("15:"), "restart -d db")
	if strings.Index(screen, " running") > strings.Index(screen, "✗ exit 3") {
		t.Errorf("the newest is not first:\n%s", screen)
	}
	if !regexp.MustCompile(`✗ exit 3 +\S+m?s `).MatchString(screen) {
		t.Errorf("no duration:\n%s", screen)
	}
	a.press("enter") // readable while it runs, both streams
	lacks(t, a.see("main · restart · following", "restart begins", "said on stderr"), "restart ends", "a line of the log")
	f.remove("corpus.wait")
	a.see("restart ends")
	a.press("4")
	a.see("a line of the log")
	a.press("4")
	a.see("restart ends")
	a.press("5", "down", "y")
	a.until("the copy", func(string) bool { return a.copied == odoo+"stop" })
	a.press("enter")
	a.see("main · stop", "stop begins")
	if left, _ := filepath.Glob(filepath.Join(os.TempDir(), "oasis-tui-*")); len(left) > 0 {
		t.Errorf("files are left: %q", left)
	}
}

// known is a command whose line is known.
func known(argv ...string) *native { return &native{argv: argv, line: quote(argv), done: true} }

func TestTheLastOutputOnTheWholeScreen(t *testing.T) {
	f := newFixture(t)
	a := open(f, f.main, 80, 24)
	a.settled()
	script := `echo "` + strings.Repeat("word ", 50) + `the-end"`
	n := &native{argv: []string{"sh", "-c", script}, done: true, line: "noise"}
	a.exec(a.m.launch(&form{path: "x", name: "x", action: &action{Command: "noise"}}, n))
	a.see("ended, exit 0")
	a.press("5", "enter", "f")
	a.see("the-end", "x · noise")
}

func TestOutputIsCleanedAndBounded(t *testing.T) {
	f := newFixture(t)
	a := open(f, f.main, 180, 50)
	a.settled()
	noise := &action{Command: "noise"}
	a.exec(a.m.launch(&form{path: "x", name: "x", action: noise},
		known("sh", "-c", `seq 1 400000; printf '\033[31mred\033[0m \033]0;t\007bell\n'; kill -TERM $$`)))
	a.see("✗ x: noise failed, exit 143")
	a.press("5", "enter")
	a.see("400000", "red bell")
	if view := a.m.View().Content; strings.Contains(view, "\x1b]") || strings.Contains(view, "\x07") {
		t.Error("control characters reached the screen")
	}
	if len(a.m.out.lines) > maxLines {
		t.Errorf("%d lines are kept", len(a.m.out.lines))
	}
	a.exec(a.m.launch(&form{path: "x", name: "x", action: noise}, known(f.path("nothing-here"))))
	a.see("failed, exit 127", "nothing-here: no such file")
}

func TestQuote(t *testing.T) {
	argv := []string{"/opt/a b/oasis", "--dev=", "reload,xml", "", "it's", "$(x)", "ñ", "a\nb"}
	out, err := exec.Command("sh", "-c", `printf '%s\0' `+quote(argv)).Output()
	if err != nil || string(out) != strings.Join(argv, "\x00")+"\x00" {
		t.Errorf("%s: %q %v", quote(argv), out, err)
	}
	if got := quote(argv[:3]); got != "'/opt/a b/oasis' --dev= reload,xml" {
		t.Error(got)
	}
}

func TestTemplateTokens(t *testing.T) {
	var a action
	err := json.Unmarshal([]byte(`{"argv": ["oasis", {"compact": "--compact"}, {"input": "demo", "flag": "--with-demo"},
		{"input": "module"}, {"input": "dev", "option": "--dev", "empty": "--dev="}]}`), &a)
	if err != nil {
		t.Fatal(err)
	}
	for want, answers := range map[string]map[string]string{
		"oasis --compact":                            {},
		"oasis --compact --dev=":                     {"demo": "false", "module": "", "dev": ""},
		"oasis --compact --with-demo oa_x --dev xml": {"demo": "true", "module": "oa_x", "dev": "xml"},
	} {
		if got := quote(a.build(answers)); got != want {
			t.Errorf("%q, not %q", got, want)
		}
	}
}

func TestQuittingDuringAnAction(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.wait", "")
	a := open(f, f.main, 80, 24)
	a.settled()
	a.press("s", "enter")
	a.see("main: start runs")
	a.until("the action", func(string) bool { return len(f.ran()) == 1 })
	a.press("q")
	contains(t, a.screen(), "main: start runs; q again quits, and it goes on by itself")
	a.press("down", "q")
	if a.quit {
		t.Fatal("another key between them does not count")
	}
	if a.press("q"); !a.quit {
		t.Fatal("the second q did not quit")
	}
	a.m.runner.close()
	f.remove("corpus.wait")
	waited(t, "the end of the action", func() bool { return f.read("ended") == "start corpus\n" })
}

func TestModuleStatesAreAskedOnlyWhenTheyMayChange(t *testing.T) {
	f := newFixture(t, "beta")
	server := running(8069, "db")
	f.catalog("corpus", server, object{"oa_base": "19.0.1.0"})
	f.write("corpus.state", "database_state=ready\nmodule=oa_base module_state=installed installed_version=19.0.1.0\n")
	a := open(f, f.main, 180, 50)
	round := func(want int, why string) {
		t.Helper()
		a.see("✓ 1.0")
		a.settled()
		if asked := f.count("module-state"); asked != want {
			t.Errorf("%s: asked %d times, not %d", why, asked, want)
		}
	}
	round(1, "at the start")
	a.exec(a.m.refresh()) // as the timer does
	a.until("another round", func(string) bool { return a.m.round == 2 && !a.m.running })
	a.press("down", "up")
	round(1, "nothing changed")
	a.press("r")
	a.until("r", func(string) bool { return a.m.round == 3 && !a.m.running })
	round(2, "r")
	server["pid"] = 5
	f.catalog("corpus", server, object{"oa_base": "19.0.1.0"})
	a.exec(a.m.refresh())
	a.until("another pid", func(string) bool { return a.m.round == 4 && !a.m.running })
	round(3, "another server")
	a.press("x", "enter")
	a.see("stop ended")
	a.until("the round after it", func(string) bool { return a.m.round == 5 && !a.m.running })
	round(4, "after an action")
}

func TestASlowDatabaseDoesNotDelayTheRounds(t *testing.T) {
	f := newFixture(t, "beta")
	f.catalog("corpus", running(8069, "db"), object{"oa_base": "19.0.1.0"})
	f.write("corpus.state.hang", "")
	a := open(f, f.main, 180, 50)
	a.see("reading the database…")
	a.until("the end of the round", func(string) bool { return !a.m.running })
	f.catalog("beta", running(8071, nil), nil)
	a.exec(a.m.refresh())
	a.see("● :8071", "reading the database…")
	if asked := f.count("module-state"); asked > 1 {
		t.Errorf("asked %d times", asked)
	}
}

func TestHungListingsDoNotDelayTheModuleStates(t *testing.T) {
	names := []string{"a", "b", "c", "d"}
	f := newFixture(t, names...)
	f.catalog("corpus", running(8069, "db"), object{"oa_base": "19.0.1.0"})
	f.write("corpus.state", "database_state=ready\nmodule=oa_base module_state=installed installed_version=19.0.1.0\n")
	for _, name := range names {
		f.write(name+".databases.hang", "")
	}
	a := open(f, f.checkout("a"), 180, 50)
	a.settled()
	for range names {
		a.press("s", "esc", "down")
	}
	waited(t, "the listings", func() bool { a.drain(); return f.count("list-databases") == len(names) })
	a.press("home")
	a.see("▸ main", "✓ 1.0")
	if limit := a.m.runner.states.timeout; limit != 30*time.Second {
		t.Errorf("module-state may take %s", limit)
	}
}

func TestDialogsFitEverySize(t *testing.T) {
	f := newFixture(t, strings.Repeat("long-", 30))
	for i := range 30 {
		f.write("corpus.databases", f.read("corpus.databases")+fmt.Sprintf("corpus19_%d_%s\n", i, strings.Repeat("x", 40)))
	}
	modules := object{"oa_" + strings.Repeat("long_", 30): "19.0.1.0"}
	f.catalog("corpus", running(8069, "db"), modules)
	f.catalog(strings.Repeat("long-", 30), running(8070, "db"), modules)
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("s")
	a.see("corpus19_1_")
	a.press("esc")
	f.write("corpus.native", odoo+strings.Repeat("--an-option=日本語 ", 150)+"--stop-after-init\n")
	f.write(strings.Repeat("long-", 30)+".native.err", strings.Repeat("a long reason ", 30))
	for _, size := range [][2]int{{180, 50}, {80, 24}, {120, 24}, {60, 16}, {61, 17}, {300, 90}} {
		a.send(tea.WindowSizeMsg{Width: size[0], Height: size[1]})
		for _, keys := range [][]string{{"s"}, {"down", "s"}, {"x"}, {"i"}, {"down", "i"}, {"u"}, {"t"}, {"4"}, {"5"}, {"?"}} {
			a.press("1", "home")
			for _, key := range append(keys, "", "tab", "right", "tab", "9", "x", "shift+tab", "shift+tab", "down", "down", "down") {
				if key != "" {
					a.press(key)
				}
				if a.m.form != nil && (key == "" || key == "shift+tab") {
					a.gone("reading the command")
				}
				screen := a.screen()
				if lines := strings.Count(screen, "\n") + 1; lines != size[1] {
					t.Fatalf("%v %v: %d lines", size, keys, lines)
				}
				if a.m.form != nil && key != keys[0] {
					contains(t, screen, "enter run", "esc cancel", " $ ")
				}
				if f := a.m.form; f != nil && len(f.fields) > 0 && key != "" && key != keys[0] {
					contains(t, screen, f.fields[f.at].Label)
				}
			}
			a.press("esc")
		}
	}
}

// openTerminal is a pseudo-terminal, without a library.
func openTerminal(t *testing.T) (master, slave *os.File) {
	t.Helper()
	master, err := os.OpenFile("/dev/ptmx", os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		t.Skip("no pseudo-terminal: ", err)
	}
	control := func(file *os.File, request uintptr, value unsafe.Pointer) {
		if _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, file.Fd(), request, uintptr(value)); errno != 0 {
			t.Fatal(errno)
		}
	}
	unlock, number := int32(0), uint32(0)
	control(master, syscall.TIOCSPTLCK, unsafe.Pointer(&unlock))
	control(master, syscall.TIOCGPTN, unsafe.Pointer(&number))
	slave, err = os.OpenFile(fmt.Sprintf("/dev/pts/%d", number), os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		t.Fatal(err)
	}
	size := [4]uint16{24, 80}
	control(slave, syscall.TIOCSWINSZ, unsafe.Pointer(&size))
	return master, slave
}

// What the program leaves in the terminal when it ends: the servers that go on.
func TestQuittingNamesTheRunningServers(t *testing.T) {
	for want, servers := range map[string][]object{
		"Still running: main :8069, beta :8079\r\n": {running(8069, nil), running(8079, "db")},
		"Still running: beta :8079\r\n":             {stopped(), running(8079, "db")},
		"":                                          {stopped(), stopped()},
	} {
		f := newFixture(t, "beta")
		f.catalog("corpus", servers[0], nil)
		f.catalog("beta", servers[1], nil)
		master, slave := openTerminal(t)
		ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
		defer cancel()
		program := exec.CommandContext(ctx, os.Args[0], "--oasis", f.path("oasis"), "--project", f.main)
		program.Env = append(os.Environ(), "OASIS_TUI_TEST_PROGRAM=1", "TERM=xterm-256color")
		program.Stdin, program.Stdout, program.Stderr = slave, slave, slave
		program.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true}
		f.must(program.Start())
		slave.Close()
		seen, quit := "", false
		for buffer := make([]byte, 4096); ; {
			n, err := master.Read(buffer)
			if seen += string(buffer[:n]); err != nil {
				break
			}
			if !quit && strings.Contains(seen, "refreshed ") {
				master.WriteString("q")
				quit = true
			}
		}
		if err := program.Wait(); err != nil {
			t.Error(err)
		}
		master.Close()
		_, after, left := strings.Cut(seen, "\x1b[?1049l") // the alternate screen ends
		if !left || !strings.HasSuffix(after, want) || want == "" && strings.Contains(after, "Still running") {
			t.Errorf("%q does not end with %q", after, want)
		}
	}
}

// The program itself in a terminal whose window is closed while an action and a read run.
func TestClosedTerminalKillsNoAction(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.wait", "")
	f.write("corpus.databases.hang", "")
	master, slave := openTerminal(t)
	ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
	defer cancel()
	program := exec.CommandContext(ctx, os.Args[0], "--oasis", f.path("oasis"), "--project", f.main)
	program.Env = append(os.Environ(), "OASIS_TUI_TEST_PROGRAM=1", "TERM=xterm-256color")
	program.Stdin, program.Stdout, program.Stderr = slave, slave, slave
	program.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true}
	f.must(program.Start())
	slave.Close()
	drained := make(chan struct{})
	go func() {
		defer close(drained)
		for buffer := make([]byte, 4096); ; {
			if _, err := master.Read(buffer); err != nil {
				return
			}
		}
	}()
	waited(t, "the first catalog", func() bool { return f.count("menu --catalog") > 0 })
	waited(t, "the form", func() bool {
		master.WriteString("s")
		time.Sleep(50 * time.Millisecond)
		return strings.HasSuffix(f.read("pid"), "\n")
	})
	master.WriteString("\x15\r") // the letters typed meanwhile are erased
	waited(t, "the action", func() bool { return len(f.ran()) == 1 })
	syscall.Kill(-program.Process.Pid, syscall.SIGHUP) // what the kernel does when the window closes
	program.Wait()
	if ctx.Err() != nil {
		t.Fatal("the program did not end")
	}
	master.Close()
	f.remove("corpus.wait")
	waited(t, "the end of the action", func() bool { return f.read("ended") == "start corpus\n" })
	var pid int
	fmt.Sscan(f.read("pid"), &pid)
	waited(t, "the end of the read", func() bool {
		stat, err := os.ReadFile(fmt.Sprintf("/proc/%d/stat", pid))
		return err != nil || strings.Contains(string(stat), ") Z ")
	})
}
