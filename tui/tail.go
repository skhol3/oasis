package main

import (
	"bytes"
	"errors"
	"io"
	"io/fs"
	"os"
	"regexp"
	"strings"
	"syscall"

	tea "charm.land/bubbletea/v2"
)

const (
	maxRead  = 512 << 10 // bytes read at once; what is older is skipped
	maxLines = 5000      // lines kept
	maxLine  = 4 << 10   // bytes kept of one line
)

// tail is a position in a log file; read returns what follows it and never changes it.
type tail struct {
	path   string
	info   os.FileInfo
	offset int64
	mark   []byte // the bytes before offset: when they differ, the file was written again from its start
}

type chunk struct {
	next    tail
	fresh   bool // the lines replace the earlier ones
	lines   []string
	partial string // a last line without its end yet; it is read again
	problem string
}

func (t tail) read() chunk {
	c, err := t.advance()
	if err != nil {
		c = chunk{next: tail{path: t.path}, fresh: true, problem: "cannot read the log: " + err.Error()}
		if errors.Is(err, fs.ErrNotExist) {
			c.problem = "no log yet: " + t.path
		}
	}
	return c
}

func (t tail) advance() (chunk, error) {
	file, err := os.OpenFile(t.path, os.O_RDONLY|syscall.O_NONBLOCK, 0) // a named pipe must not block
	if err != nil {
		return chunk{}, err
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil {
		return chunk{}, err
	}
	if !info.Mode().IsRegular() {
		return chunk{}, errors.New("not a regular file")
	}
	size, start := info.Size(), t.offset
	fresh := t.info == nil || !os.SameFile(t.info, info) || size < start || size-start > maxRead || !t.marked(file)
	if fresh {
		start, t.mark = max(0, size-maxRead), nil
	}
	data, err := io.ReadAll(io.NewSectionReader(file, start, size-start))
	if err != nil {
		return chunk{}, err
	}
	if fresh && start > 0 { // the first line is cut
		skip := bytes.IndexByte(data, '\n') + 1
		data, start = data[skip:], start+int64(skip)
	}
	whole := bytes.LastIndexByte(data, '\n') + 1
	c := chunk{fresh: fresh}
	if whole > 0 {
		for line := range bytes.SplitSeq(data[:whole-1], []byte("\n")) {
			c.lines = append(c.lines, shorten(line))
		}
		c.lines = c.lines[max(0, len(c.lines)-maxLines):]
	}
	c.partial = shorten(data[whole:])
	mark := append(bytes.Clone(t.mark), data[:whole]...)
	c.next = tail{t.path, info, start + int64(whole), bytes.Clone(mark[max(0, len(mark)-64):])}
	return c, nil
}

func (t tail) marked(file *os.File) bool {
	now := make([]byte, len(t.mark))
	_, err := file.ReadAt(now, t.offset-int64(len(now)))
	return err == nil && bytes.Equal(now, t.mark)
}

func shorten(line []byte) string { return clean(string(line[:min(len(line), maxLine)])) }

// logLine is a line of the log; the parts are empty when it is not the first line of an Odoo record.
type logLine struct {
	text, clock, millis, level, database, logger, message string
	class                                                 string // the level it is coloured as
}

var record = regexp.MustCompile(`^\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d)(,\d+) \d+ ([A-Z]+) (\S+) (\S+:) ?(.*)$`)

func parseLine(text, before string) logLine {
	if m := record.FindStringSubmatch(text); m != nil {
		return logLine{text, m[1], m[2], m[3], m[4], m[5], m[6], m[3]}
	}
	if strings.HasPrefix(text, "Traceback (most recent call last)") {
		before = "ERROR"
	}
	return logLine{text: text, class: before} // the rest of a record looks like its start
}

// place is a row of the screen: a line, and a row of that line.
type place struct{ line, row int }

func (a place) before(b place) bool { return a.line < b.line || a.line == b.line && a.row < b.row }

// pager is a file followed on the screen: a checkout's log, or a command's output.
type pager struct {
	of      string // whose file it is
	seq     int    // an answer counts when it is of the last file opened
	tail    tail
	lines   []logLine
	partial string
	problem string
	dropped int // lines no longer kept, so that a paused view stays on its lines
	paused  bool
	top     place // the first row shown when paused, its line counting the dropped ones
	wrap    int   // the cells of a row when lines are shown whole; 0 gives each line one row, cut
}

type (
	linesMsg struct {
		pager *pager
		seq   int
		chunk
	}
	pollMsg struct {
		pager *pager
		seq   int
	}
)

func (p *pager) open(of, path string) tea.Cmd {
	p.seq++
	p.of = of
	p.add(chunk{next: tail{path: path}, fresh: true})
	if path == "" {
		return nil
	}
	return p.read()
}

func (p *pager) read() tea.Cmd {
	seq, from := p.seq, p.tail
	return func() tea.Msg { return linesMsg{p, seq, from.read()} }
}

func (p *pager) add(c chunk) {
	if c.fresh {
		p.lines, p.dropped, p.paused = nil, 0, false
	}
	p.tail, p.partial, p.problem = c.next, c.partial, c.problem
	for _, text := range c.lines {
		p.lines = append(p.lines, parseLine(text, p.lastClass()))
	}
	if extra := len(p.lines) - maxLines; extra > 0 {
		p.lines = append([]logLine(nil), p.lines[extra:]...)
		p.dropped += extra
	}
}

func (p *pager) lastClass() string {
	if len(p.lines) == 0 {
		return ""
	}
	return p.lines[len(p.lines)-1].class
}

// all is every line, with the unfinished last one.
func (p *pager) all() []logLine {
	if p.partial == "" {
		return p.lines
	}
	return append(p.lines[:len(p.lines):len(p.lines)], parseLine(p.partial, p.lastClass()))
}

func (p *pager) height(line logLine) int {
	if p.wrap == 0 {
		return 1
	}
	return len(wrapped(logSpans(line, true), p.wrap))
}

// step is the place so many rows further, or back; it stops at the first and at the last row.
func (p *pager) step(all []logLine, at place, by int) place {
	for by > 0 {
		left := p.height(all[at.line]) - 1 - at.row
		if by <= left || at.line == len(all)-1 {
			return place{at.line, at.row + min(by, left)}
		}
		by, at = by-left-1, place{at.line + 1, 0}
	}
	for by < 0 {
		if -by <= at.row || at.line == 0 {
			return place{at.line, max(0, at.row+by)}
		}
		by += at.row + 1
		at = place{at.line - 1, p.height(all[at.line-1]) - 1}
	}
	return at
}

// first is the first row shown in a panel of so many rows, and the one it has when it follows the file.
func (p *pager) first(all []logLine, rows int) (at, last place) {
	if len(all) == 0 {
		return
	}
	end := len(all) - 1
	last = p.step(all, place{end, p.height(all[end]) - 1}, 1-rows)
	if at = (place{p.top.line - p.dropped, p.top.row}); at.line < 0 {
		at = place{}
	}
	if !p.paused || last.before(at) {
		at = last
	}
	return at, last
}

// move scrolls; the end follows the file again.
func (p *pager) move(by, rows int) {
	all := p.all()
	if len(all) == 0 {
		return
	}
	at, last := p.first(all, rows)
	if at = p.step(all, at, by); last.before(at) {
		at = last
	}
	p.top, p.paused = place{at.line + p.dropped, at.row}, at.before(last)
}

// setWrap changes how lines are shown; a paused view stays on its line.
func (p *pager) setWrap(cells int) {
	if p.wrap != cells {
		p.wrap, p.top.row = cells, 0
	}
}
