package main

import (
	"context"
	"os"
	"os/exec"
	"slices"
	"strings"
	"syscall"
	"testing"
	"time"

	tea "charm.land/bubbletea/v2"
)

func TestTheRealCommandIsShortInTheDialogAndCopiedWhole(t *testing.T) {
	t.Setenv("HOME", "/home/someone")
	f := newFixture(t)
	f.catalog("corpus", running(8079, "db"), object{"oa_base": "19.0.1.0"})
	line := `/home/someone/env/bin/python '/home/someone/a b/odoo-bin' -c /home/someone/p/odoo.conf ` +
		`--addons-path=/home/someone/p/enterprise,/home/someone/p/corpus,/srv/odoo/addons --x='it'"'"'s' ` +
		`-d db -u oa_base --stop-after-init`
	f.write("corpus.native", line+"\n")
	a := open(f, f.main, 250, 50)
	a.settled()
	a.press("u")
	want := `~/env/bin/python '~/a b/odoo-bin' -c ~/p/odoo.conf --addons-path=~/p/enterprise,~/p/c…us,/srv/odoo/addons ` +
		`'--x=it'"'"'s' -d db -u oa_base --stop-after-init`
	if shown := a.shownCommand(); shown != "$ "+want {
		t.Errorf("shown %q\nnot   %q", shown, want)
	}
	copied := func() {
		t.Helper()
		a.until("the copy", func(string) bool { return a.copied == line })
		a.copied = ""
	}
	a.press("ctrl+y")
	copied()
	a.press("enter")
	a.see("✓ exit 0")
	contains(t, row(a.screen(), "✓ exit 0"), "$ ~/env/bin/python", "-d db -u oa_base …")
	a.press("5", "y")
	copied()
	a.send(tea.WindowSizeMsg{Width: 80, Height: 24})
	contains(t, row(a.screen(), "✓ exit 0"), "$ …", "-u oa_base …")
}

func TestWithoutItsLineAnActionShowsOasisCommandAndRuns(t *testing.T) {
	for name, c := range map[string]struct{ file, text, why string }{
		"refused":   {".native.err", "Port 8069 is in use.\nmore\n", "Port 8069 is in use."},
		"two lines": {".native", "a\nb\n", "its answer is not one line"},
		"nothing":   {".native", "", "its answer is not one line"},
	} {
		t.Run(name, func(t *testing.T) {
			f := newFixture(t)
			f.write("corpus"+c.file, c.text)
			a := open(f, f.main, 250, 50)
			a.settled()
			a.press("s")
			oasis := f.path("oasis") + " --project " + f.main + " start --detach -d corpus19_dev"
			a.see("the real command cannot be read: " + c.why)
			contains(t, a.shownCommand(), "start --detach -d corpus19_dev") // wherever its path makes it wrap
			lacks(t, a.screen(), "more")
			a.press("tab", "y")
			a.until("the copy", func(string) bool { return a.copied == oasis })
			a.press("enter")
			a.see("✓ exit 0")
			contains(t, row(a.screen(), "✓ exit 0"), "start --detach -d corpus19_dev")
			if ran := f.ran(); len(ran) != 1 {
				t.Errorf("ran %q", ran)
			}
		})
	}
}

func TestTheLineIsReadBeforeTheActionStarts(t *testing.T) {
	f := newFixture(t)
	f.catalog("corpus", running(8079, "db"), nil)
	f.write("corpus.native.wait", "")
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("s", "enter") // before the line is even asked for
	a.see("main: restart runs")
	contains(t, row(a.screen(), "$ "), "reading the command…", "running")
	a.press("s")
	contains(t, a.screen(), "main: restart still runs; one action at a time")
	a.press("5", "y")
	contains(t, a.screen(), "✗ the command is still being read")
	waited(t, "the read", func() bool { a.drain(); return len(f.asked()) == 1 })
	if ran := f.ran(); ran != nil {
		t.Errorf("ran %q before the line was read", ran)
	}
	f.remove("corpus.native.wait")
	a.see("main: restart ended, exit 0", "restart -d db --dev reload,xml")
	want := []string{"restart --print-command -d db --dev reload,xml"}
	if asked, ran := f.asked(), f.ran(); !slices.Equal(asked, want) || len(ran) != 1 {
		t.Errorf("asked %q, ran %q", asked, ran)
	}
	a.press("y")
	a.until("the copy", func(string) bool { return a.copied == odoo+"restart -d db --dev reload,xml" })
}

func TestAHungReadDelaysAnActionOnlyForItsTime(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.native.hang", "")
	a := open(f, f.main, 180, 50)
	if limit := a.m.runner.natives.timeout; limit != 10*time.Second {
		t.Errorf("a read may take %s", limit)
	}
	a.m.runner.natives.timeout = 200 * time.Millisecond
	a.settled()
	a.press("s")
	a.see("the real command cannot be read: no answer in 200ms")
	a.press("tab", "right", "enter", "?")
	contains(t, a.screen(), "Keys")
	a.press("esc")
	a.see("✓ exit 0")
	if ran := f.ran(); len(ran) != 1 || ran[0] != "start --detach -d corpus19_dev --dev all" {
		t.Errorf("ran %q", ran)
	}
}

func TestOnlyTheLastAnswersAreAskedAndOnlyOnce(t *testing.T) {
	f := newFixture(t)
	a := open(f, f.main, 180, 50)
	a.settled()
	a.press("s", "_", "a", "b")
	a.see(odoo + "start --detach -d corpus19_dev_ab")
	a.press("-") // nothing to pass
	contains(t, a.screen(), "$ it is shown when the answers can be passed")
	a.press("backspace")
	contains(t, a.screen(), odoo+"start --detach -d corpus19_dev_ab") // at once
	a.press("c")
	a.see(odoo + "start --detach -d corpus19_dev_abc")
	want := []string{"start --print-command --detach -d corpus19_dev_ab", "start --print-command --detach -d corpus19_dev_abc"}
	if asked := f.asked(); !slices.Equal(asked, want) {
		t.Errorf("asked %q", asked)
	}
	// A read whose answers changed ends, and its answer is asked for again when they come back.
	f.write("corpus.native.hang", "")
	a.press("d")
	waited(t, "the read", func() bool { a.drain(); return len(f.asked()) == 3 })
	f.remove("corpus.native.hang")
	a.press("e")
	a.see(odoo + "start --detach -d corpus19_dev_abcde")
	a.press("backspace")
	a.see(odoo + "start --detach -d corpus19_dev_abcd")
	if f.ran() != nil {
		t.Errorf("ran %q", f.ran())
	}
}

// drain gives the model what already came.
func (a *app) drain() {
	for range len(a.msgs) {
		a.send(<-a.msgs)
	}
}

// The program ends while it reads the line of an action that was confirmed: the action still runs.
func TestEndingWhileTheLineIsReadStillRunsTheAction(t *testing.T) {
	f := newFixture(t)
	f.write("corpus.native.hang", "")
	master, slave := openTerminal(t)
	ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
	defer cancel()
	program := exec.CommandContext(ctx, os.Args[0], "--oasis", f.path("oasis"), "--project", f.main)
	program.Env = append(os.Environ(), "OASIS_TUI_TEST_PROGRAM=1", "TERM=xterm-256color")
	program.Stdin, program.Stdout, program.Stderr = slave, slave, slave
	program.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true}
	f.must(program.Start())
	slave.Close()
	seen := make(chan string, 1000)
	go func() {
		defer close(seen)
		for buffer := make([]byte, 4096); ; {
			n, err := master.Read(buffer)
			if err != nil {
				return
			}
			seen <- string(buffer[:n])
		}
	}()
	for text := range seen {
		if strings.Contains(text, "refreshed ") {
			break
		}
	}
	master.WriteString("s")
	waited(t, "the read", func() bool { return len(f.asked()) == 1 })
	master.WriteString("\r")
	time.Sleep(200 * time.Millisecond)
	if ran := f.ran(); ran != nil {
		t.Errorf("ran %q before the line was read", ran)
	}
	master.WriteString("qq")
	program.Wait()
	if ctx.Err() != nil {
		t.Fatal("the program did not end")
	}
	master.Close()
	waited(t, "the action", func() bool { return f.read("ended") == "start corpus\n" })
}

// A command word that is not where the catalog puts it must never run the action as a read.
func TestAnUnknownCommandIsNotRunToReadIt(t *testing.T) {
	f := newFixture(t)
	a := open(f, f.main, 180, 50)
	a.settled()
	n := &native{argv: []string{f.path("oasis"), "--project", f.main, "stop"}}
	a.exec(a.m.readNative(&form{action: &action{Command: "restart"}}, n))
	a.until("its answer", func(string) bool { return n.done })
	if n.problem == "" || f.count("stop") != 0 {
		t.Errorf("problem %q, %d runs", n.problem, f.count("stop"))
	}
}
