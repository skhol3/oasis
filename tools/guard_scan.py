"""The strict scanner of the oasis guard (v0.36.0 S1, S2): the first construct of a shell line it does not read with
certainty, and the pieces of bash quoting the classifier (tools/guard_bash.py) reads through it.

The classifier reads a subset of bash. Where its reading and bash's could differ, the guard refuses instead of
guessing (tools/guard.py check: a line it cannot read with certainty that names something the guard protects). This
module says where that is: first_unreadable(text) walks the line with bash's quoting rules (single and double quotes
with their escapes, `$'...'`, `$"..."`, `$(...)` with its own quoting, `${...}`, `$((...))`, backquotes, comments and
here-documents) and returns the first construct outside them, or None. It also gives the classifier the end of a
`$(...)` (substitution_end) and the text of a `$'...'` (ansi_end, ansi_c), so both read them alike.

Standard library only, no import beyond `re`: the guard runs on every agent shell call. It names no harness.
"""
import re

BLANKS = ' \t'
WORD_END = ' \t\n;&|()<>'
CASE = re.compile(r'case(?=[ \t\n;&|()<>]|\Z)')
IN = re.compile(r'in(?=[ \t\n;&|()<>]|\Z)')
ESAC = re.compile(r'esac(?=[ \t\n;&|()<>]|\Z)')
# Words after which the next word is a command word too.
RESERVED = re.compile(r'(?:if|then|else|elif|while|until|do|time|!|\{|\}|done|fi|esac)(?=[ \t\n;&|()<>]|\Z)')
SUBSCRIPT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\[')
# The here-document delimiters the classifier reads (tools/guard_bash.py HEREDOC): a name, quoted whole or escaped.
DELIMITER = re.compile(r'(?:\\?([\'"]?))[A-Za-z_][A-Za-z0-9_]*\1')
# $'...' escapes (bash's ANSI-C quoting).
SIMPLE_ESCAPES = {'a': '\a', 'b': '\b', 'e': '\x1b', 'E': '\x1b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t',
                  'v': '\v', '\\': '\\', "'": "'", '"': '"', '?': '?'}
HEX = {'x': 2, 'u': 4, 'U': 8}


class Unreadable(Exception):
    """A construct the scanner does not read with certainty; `construct` says which, as a reason shows it."""

    def __init__(self, construct: str):
        super().__init__(construct)
        self.construct = construct


def ansi_end(text: str, start: int) -> int:
    """The index of the quote that closes a `$'...'` whose text starts at start, or -1 when it does not close."""
    i = start
    while i < len(text):
        if text[i] == '\\':
            i += 2
        elif text[i] == "'":
            return i
        else:
            i += 1
    return -1


def ansi_c(body: str) -> str:
    """The text of `$'<body>'`, as bash decodes it (an unknown escape keeps its backslash)."""
    out = []
    i = 0
    while i < len(body):
        c = body[i]
        if c != '\\' or i + 1 >= len(body):
            out.append(c)
            i += 1
            continue
        escape = body[i + 1]
        if escape in SIMPLE_ESCAPES:
            out.append(SIMPLE_ESCAPES[escape])
            i += 2
        elif escape in '01234567':
            digits = re.match(r'[0-7]{1,3}', body[i + 1:]).group(0)
            out.append(chr(int(digits, 8) & 0xff))
            i += 1 + len(digits)
        elif escape in HEX:
            digits = re.match(f'[0-9A-Fa-f]{{1,{HEX[escape]}}}', body[i + 2:])
            if digits is None:
                out.append('\\' + escape)
                i += 2
            else:
                value = int(digits.group(0), 16)
                out.append(chr(value) if value <= 0x10ffff else '�')
                i += 2 + len(digits.group(0))
        elif escape == 'c' and i + 2 < len(body):
            out.append(chr(ord(body[i + 2]) & 0x1f))
            i += 3
        else:
            out.append('\\' + escape)
            i += 2
    return ''.join(out)


def _single(text: str, i: int) -> int:
    end = text.find("'", i)
    if end < 0:
        raise Unreadable('an unterminated single quote')
    return end + 1


def _double(text: str, i: int) -> int:
    """From inside a double quote: the index after its closing quote."""
    n = len(text)
    while i < n:
        c = text[i]
        if c == '"':
            return i + 1
        if c == '\\':
            i += 2
        elif c == '`':
            i = _backquote(text, i + 1)
        elif c == '$':
            i = _dollar(text, i)
        else:
            i += 1
    raise Unreadable('an unterminated double quote')


def _backquote(text: str, i: int) -> int:
    """From inside a backquote: the index after its closing one. A backslash inside changes how bash reads it."""
    end = text.find('`', i)
    if end < 0:
        raise Unreadable('an unterminated backquote')
    if '\\' in text[i:end]:
        raise Unreadable('a backslash inside backquotes')
    _code(text[i:end], 0, None)
    return end + 1


def _brace(text: str, i: int) -> int:
    """From inside `${`: the index after its `}`."""
    n = len(text)
    while i < n:
        c = text[i]
        if c == '}':
            return i + 1
        if c == '\\':
            i += 2
        elif c == "'":
            i = _single(text, i + 1)
        elif c == '"':
            i = _double(text, i + 1)
        elif c == '`':
            i = _backquote(text, i + 1)
        elif c == '$':
            i = _dollar(text, i)
        else:
            i += 1
    raise Unreadable('an unterminated ${...}')


def _arithmetic(text: str, i: int) -> int:
    """From inside `$((`: the index after its `))`."""
    depth = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == '(':
            depth += 1
        elif c == ')':
            if depth:
                depth -= 1
            elif text.startswith('))', i):
                return i + 2
            else:
                raise Unreadable('a $(( that is not an arithmetic expansion')
        elif c == '$':
            i = _dollar(text, i)
            continue
        elif c == '`':
            i = _backquote(text, i + 1)
            continue
        i += 1
    raise Unreadable('an unterminated $((...))')


def _dollar(text: str, i: int) -> int:
    """From a `$`: the index after what it starts."""
    following = text[i + 1:i + 2]
    if following == "'":
        end = ansi_end(text, i + 2)
        if end < 0:
            raise Unreadable("an unterminated $'...'")
        return end + 1
    if following == '"':
        return _double(text, i + 2)
    if following == '(':
        if text.startswith('((', i + 1):
            return _arithmetic(text, i + 3)
        return _code(text, i + 2, ')')
    if following == '{':
        return _brace(text, i + 2)
    return i + 1


def _pattern(text: str, i: int) -> int:
    """From a case pattern's start: the index after the `)` that ends it."""
    n = len(text)
    while i < n:
        c = text[i]
        if c == ')':
            return i + 1
        if c == '\\':
            i += 2
        elif c == "'":
            i = _single(text, i + 1)
        elif c == '"':
            i = _double(text, i + 1)
        else:
            i += 1
    raise Unreadable('an unterminated case pattern')


def _heredoc_text(body: str) -> None:
    """An unquoted here-document's body: its expansions (quotes are text there)."""
    i = 0
    while i < len(body):
        c = body[i]
        if c == '\\':
            i += 2
        elif c == '$':
            i = _dollar(body, i)
        elif c == '`':
            i = _backquote(body, i + 1)
        else:
            i += 1


def _delimiter(text: str, i: int, pending: list) -> int:
    """From `<<`: the index after the delimiter word; the here-document goes to pending."""
    n = len(text)
    j = i + 2
    strip = text[j:j + 1] == '-'
    if strip:
        j += 1
    while j < n and text[j] in BLANKS:
        j += 1
    k = j
    word = []
    quoted = False
    while k < n and text[k] not in WORD_END:
        c = text[k]
        if c in '\'"':
            end = text.find(c, k + 1)
            if end < 0:
                raise Unreadable('an unterminated quote in a here-document delimiter')
            word.append(text[k + 1:end])
            quoted = True
            k = end + 1
        elif c == '\\':
            word.append(text[k + 1:k + 2])
            quoted = True
            k += 2
        elif c in '$`':
            raise Unreadable('an expansion in a here-document delimiter')
        else:
            word.append(c)
            k += 1
    if not DELIMITER.fullmatch(text[j:k]):
        raise Unreadable('a here-document delimiter in a form it does not read (write it as EOF or \'EOF\')')
    pending.append((''.join(word), strip, quoted))
    return k


def _bodies(text: str, i: int, pending: list, code: bool) -> int:
    """From the line after an opener: skip its here-document bodies (their expansions read); the index after them."""
    for delimiter, strip, quoted in pending:
        start = i
        end = len(text)
        while i < len(text):
            stop = text.find('\n', i)
            line = text[i:] if stop < 0 else text[i:stop]
            after = len(text) if stop < 0 else stop + 1
            if (line.lstrip('\t') if strip else line) == delimiter:
                end = i
                i = after
                break
            i = after
        else:
            end = len(text)
        body = text[start:end]
        if code:
            _code(body, 0, None, code)
        elif not quoted:
            _heredoc_text(body)
    return i


def _code(text: str, i: int, stop, code: bool = False) -> int:
    """Shell code from i: to the end (stop None) or the `)` that closes a `$(` (stop ')'); the index after it."""
    n = len(text)
    word_start = True
    pending: list = []
    depth = 0
    cases: list = []  # open case commands: [state, words read]; state 'word', 'pattern' or 'body' (v0.36.0 L9)
    command = True  # the next word is a command word (a case command starts only there)
    while i < n:
        c = text[i]
        if cases and word_start and c not in BLANKS and c != '\n':
            state = cases[-1]
            if state[0] == 'word':
                state[1] += 1
                if state[1] == 2 and IN.match(text, i):
                    state[0] = 'pattern'
                    i += 2
                    continue
            elif state[0] == 'pattern':
                if ESAC.match(text, i):
                    cases.pop()
                    i += 4
                    continue
                i = _pattern(text, i + 1 if c == '(' else i)
                state[0] = 'body'
                continue
            elif text.startswith((';;', ';&'), i):
                i += 3 if text.startswith(';;&', i) else 2
                state[0] = 'pattern'
                continue
            elif ESAC.match(text, i):
                cases.pop()
                i += 4
                continue
        if c == '\n':
            command = True
            i += 1
            if pending:
                i = _bodies(text, i, pending, code)
                pending = []
            word_start = True
            continue
        if cases and cases[-1][0] == 'body' and text.startswith((';;', ';&'), i):
            i += 3 if text.startswith(';;&', i) else 2
            cases[-1][0] = 'pattern'
            word_start = True
            continue
        if c in BLANKS or c in ';&|':
            command = command or c in ';&|'
            i += 1
            word_start = True
            continue
        if c == '#' and word_start:
            end = text.find('\n', i)
            i = n if end < 0 else end
            continue
        if word_start and SUBSCRIPT.match(text, i):
            close = text.find(']', i)
            subscript = text[text.index('[', i) + 1:close] if close >= 0 else text[i:]
            if close < 0 or any(mark in subscript for mark in '\'"$`\\\n'):
                raise Unreadable('an array subscript with quotes, an expansion or no closing bracket')
        if word_start and c not in '()<>':
            if command and CASE.match(text, i):
                cases.append(['word', 0])
            command = RESERVED.match(text, i) is not None
        word_start = False
        if c == '\\':
            i += 2
        elif c == "'":
            i = _single(text, i + 1)
        elif c == '"':
            i = _double(text, i + 1)
        elif c == '`':
            i = _backquote(text, i + 1)
        elif c == '$':
            i = _dollar(text, i)
        elif text.startswith('<<<', i):
            i += 3  # a here-string: its word follows
            word_start = True
        elif text.startswith('<<', i):
            i = _delimiter(text, i, pending)
            word_start = True
        elif c in '()<>':
            if c == '(':
                depth += 1
            command = command or c in '()'
            if c == ')' and stop == ')':
                if depth == 0:
                    return i + 1
                depth -= 1
            i += 1
            word_start = True
        else:
            i += 1
    if stop == ')':
        raise Unreadable('an unterminated $(...)')
    return n


def substitution_end(text: str, start: int) -> int:
    """The index after the `)` that closes the `$(` at start, or -1 when the scanner cannot tell (first_unreadable says
    why)."""
    try:
        return _code(text, start + 2, ')')
    except Unreadable:
        return -1


def first_unreadable(text: str, code_bodies: bool = False) -> str | None:
    """The first construct of a shell line the scanner does not read with certainty, or None. code_bodies: the line's
    here-document bodies are commands (a shell reads them), so they are read as code."""
    try:
        _code(text, 0, None, code_bodies)
    except Unreadable as unread:
        return unread.construct
    return None


# Where words split, for the names a line holds (tokens): blanks, quotes, operators and expansion marks.
TOKEN_BREAK = re.compile(r'[\s\'"`;&|()<>{}$=,]+')
ANSI_QUOTED = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)


def tokens(text: str) -> list[str]:
    """The word-like pieces of a line, after what bash removes before it reads a name: a backslash-newline, the
    backslash of an escape, and `$'...'` quoting (decoded)."""
    plain = ANSI_QUOTED.sub(lambda match: ' ' + ansi_c(match.group(1)) + ' ', text.replace('\\\n', ''))
    return [token for token in TOKEN_BREAK.split(plain.replace('\\', '')) if token]
