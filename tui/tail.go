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
