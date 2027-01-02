package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
	"time"
	"unicode"
)

// lane is how many commands run at the same time, and for how long each one may.
type lane struct {
	slots   chan struct{}
	timeout time.Duration
}

// runner runs the TUI's own reads, all ended when the TUI closes. What may wait for a database goes aside, so that the
// rounds never wait for it: module-state in its own lane, and list-databases, which may start the database service and
// take its time. What an action waits for, its native line, has a lane and a short time of its own.
type runner struct {
	oasis                 string
	ctx                   context.Context
	stop                  context.CancelFunc
	rounds, states, aside lane
	natives               lane
}

func newRunner(oasis string) *runner {
	ctx, stop := context.WithCancel(context.Background())
	wide := func(timeout time.Duration) lane { return lane{make(chan struct{}, 4), timeout} }
	return &runner{oasis, ctx, stop, wide(30 * time.Second), wide(30 * time.Second), wide(4 * time.Minute), wide(10 * time.Second)}
}

// close ends the commands still running and waits for them: owning every slot means none is left.
func (r *runner) close() {
	r.stop()
	for _, l := range []lane{r.rounds, r.states, r.aside, r.natives} {
		for range cap(l.slots) {
			l.slots <- struct{}{}
		}
		for range cap(l.slots) {
			<-l.slots
		}
	}
}

func (r *runner) run(ctx context.Context, l lane, name string, args ...string) (string, error) {
	select {
	case l.slots <- struct{}{}:
		defer func() { <-l.slots }()
	case <-ctx.Done():
		return "", ctx.Err()
	}
	ctx, cancel := context.WithTimeout(ctx, l.timeout)
	defer cancel()
	cmd := exec.CommandContext(ctx, name, args...)
	// Its own process group, so that ending it also ends what it started.
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	cmd.Cancel = func() error { return syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL) }
	cmd.WaitDelay = time.Second
	var stdout, stderr bytes.Buffer
	cmd.Stdout, cmd.Stderr = &stdout, &stderr
	err := cmd.Run()
	if err == nil {
		return stdout.String(), nil
	}
	reason := err.Error()
	if ctx.Err() == context.DeadlineExceeded {
		reason = fmt.Sprintf("no answer in %s", l.timeout)
	}
	reason += ": " + strings.Join(append([]string{filepath.Base(name)}, args...), " ")
	if said := strings.TrimSpace(stderr.String()); said != "" {
		reason = said + "\n\n" + reason
	}
	return "", errors.New(reason)
}

type worktree struct{ path, branch string }

// worktrees also returns the project's name: the directory of the repository's first worktree.
func (r *runner) worktrees(project string) (string, []worktree, error) {
	out, err := r.run(r.ctx, r.rounds, "git", "-C", project, "worktree", "list", "--porcelain")
	if err != nil {
		return "", nil, err
	}
	name, trees := "", []worktree{}
	for entry := range strings.SplitSeq(out, "\n\n") {
		tree, skip := worktree{}, false
		for line := range strings.SplitSeq(entry, "\n") {
			word, value, _ := strings.Cut(line, " ")
			switch word {
			case "worktree":
				tree.path = value
			case "branch":
				tree.branch = strings.TrimPrefix(value, "refs/heads/")
			case "detached":
				tree.branch = "detached"
			case "bare", "prunable":
				skip = true
			}
		}
		if tree.path == "" {
			continue
		}
		if name == "" {
			if name = filepath.Base(tree.path); strings.HasPrefix(name, ".") { // a bare .git or .bare
				name = filepath.Base(filepath.Dir(tree.path))
			}
		}
		if !skip {
			trees = append(trees, tree)
		}
	}
	return name, trees, nil
}

// catalog is what the TUI reads of `oasis menu --catalog`.
type catalog struct {
	Version   int    `json:"catalog_version"`
	ServerLog string `json:"server_log"`
	Sources   struct {
		Modules struct {
			Choices  []string           `json:"choices"`
			Versions map[string]*string `json:"versions"`
		} `json:"modules"`
		Databases struct {
			Argv    []string `json:"argv"`
			Waiting string   `json:"waiting"`
			Trash   string   `json:"trash"` // what the names of dropped databases match
		} `json:"databases"`
	} `json:"sources"`
	Actions  []action `json:"actions"`
	Checkout struct {
		Name   string `json:"name"`
		Server struct {
			State    string  `json:"state"`
			PID      *int    `json:"pid"`
			Port     *int    `json:"port"`
			Database *string `json:"database"`
			Dev      *string `json:"dev"`
			Error    *string `json:"error"`
		} `json:"server"`
		NoDatabase map[string]string `json:"no_database"` // the warning of each command without one
	} `json:"checkout"`
}

func (r *runner) catalog(checkout string) (*catalog, error) {
	out, err := r.run(r.ctx, r.rounds, r.oasis, "--project", checkout, "menu", "--catalog")
	if err != nil {
		return nil, err
	}
	c := &catalog{}
	if err := json.Unmarshal([]byte(out), c); err != nil {
		return nil, fmt.Errorf("the catalog is not readable: %w", err)
	}
	if c.Version != 1 {
		return nil, fmt.Errorf("catalog version %d is not known to this oasis tui", c.Version)
	}
	return c, nil
}

type installed struct{ state, version string }

var moduleLine = regexp.MustCompile(`(?m)^module=(\S+) module_state=(.*) installed_version=(\S*)$`)

// moduleStates returns either every module's state or the reason why they are not known.
func (r *runner) moduleStates(ctx context.Context, checkout, database string) (map[string]installed, string) {
	out, err := r.run(ctx, r.states, r.oasis, "--project", checkout, "module-state", "--all", database)
	if err != nil {
		return nil, "module-state failed: " + firstLine(err.Error())
	}
	_, state, _ := strings.Cut("\n"+out, "\ndatabase_state=")
	switch firstLine(state) {
	case "ready":
		mods := map[string]installed{}
		for _, m := range moduleLine.FindAllStringSubmatch(out, -1) {
			mods[m[1]] = installed{m[2], m[3]}
		}
		return mods, ""
	case "stopped":
		return nil, "the database service is stopped"
	case "missing":
		return nil, "the database is missing"
	case "uninitialized":
		return nil, "the database has no Odoo yet"
	}
	return nil, "module-state failed: its answer is not known"
}

func firstLine(text string) string {
	line, _, _ := strings.Cut(strings.TrimSpace(text), "\n")
	return line
}

var escapes = regexp.MustCompile(`\x1b\[[0-?]*[ -/]*[@-~]|\x1b[\]PX^_][^\x07\x1b]*(\x07|\x1b\\)|\x1b[ -/]*[0-~]`)

// clean makes outside text safe to draw: no escape sequences, control, direction or zero-width characters.
func clean(text string) string {
	if strings.IndexFunc(text, func(r rune) bool { return r < ' ' || r > '~' }) < 0 {
		return text
	}
	text = escapes.ReplaceAllString(strings.ToValidUTF8(text, "�"), "")
	text = strings.ReplaceAll(text, "\t", "    ")
	return strings.Map(func(r rune) rune {
		// Variation selectors change a character's width in some terminals only.
		if unicode.In(r, unicode.Cc, unicode.Cf, unicode.Zl, unicode.Zp, unicode.Variation_Selector) {
			return -1
		}
		return r
	}, text)
}
