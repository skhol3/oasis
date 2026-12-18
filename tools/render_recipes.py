#!/usr/bin/env python3
"""Render the recipe sources under recipes/ into one file per supported Odoo series (v0.19.0 S2).

Each `recipes/<skill>/<recipe>.md` renders, for every series tools/odoo_versions.py supports with recipes
(recipe_series(); v0.27.0 S8: a series without recipes gets no directory), into
`<skill>/references/<series>/<recipe>.md`. recipes/README.md describes the source format: unmarked text
is shared; a fenced block (```python id=book since=<series>) or a prose block
(<!-- since=<series> id=book --> ... <!-- end -->) with an `id` applies from its `since` series (from the
oldest without one) until a later block of the same id replaces it; `Checked against:` and
`Official docs:` lines name the rendered series. Each rendered file ends with a generated
`## Changed from <previous series>` section that says, for each block whose content differs from that
series, where it is (its section, the file its example shows, or its Mistakes rule) and which names it
adds or drops (v0.26.0 S3); entries with the same place also name their block by its first words (v0.27.0 S4),
a fence's without its blank and closing lines, and a block without words by its place alone (v0.28.0 S2).

Usage: render_recipes.py [--check] [--root <repository>]
Without --check it writes the rendered files that differ. --check renders into a temporary directory
and exits 1 listing every stale file (differing, missing, or in a series directory with no source).
A source error exits 2 and writes nothing.
"""
import argparse
import difflib
import importlib.util
import re
import sys
import tempfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location('oasis_siblings', Path(__file__).with_name('siblings.py'))
_spec.loader.exec_module(siblings := importlib.util.module_from_spec(_spec))

ROOT = Path(__file__).resolve().parents[1]
SERIES = re.compile(r'\d+\.0')
ATTRIBUTES = ('id', 'since')
PROSE_OPEN = re.compile(r'<!--((?:\s+[\w-]+=\S+)+)\s+-->$')
PROSE_END = '<!-- end -->'
OLDEST_TITLE = 'earlier series'
OLDEST_TEXT = 'Oldest supported series.'
# The names the Changed from section compares (v0.26.0 S3). Prose: its code spans that are not a `path:line`
# citation, and its quoted messages. Code: a whole `<tag ...>text</tag>` element, an `attribute=value` or
# `'key': 'value'` pair, a tag, a quoted symbol, a def/class/function name, an unindented assignment target, a
# dotted, `_` or `@` name, and a whole import line; an XML declaration and a root tag say nothing.
HEADING = re.compile(r'(#{2,3}) (.+)$')
FILE_LABEL = re.compile(r'`(library/[^`\s]+)`')
SPAN = re.compile(r'``\s?(.+?)\s?``|`([^`]+)`')
CITATION = re.compile(r'^:\d|\.\w+:\d|^\w[\w/.-]*:\d')
MESSAGE = re.compile(r'"[^"]+"')
QUOTED = r'''"[^"\n]*"|'[^'\n]*\''''
ELEMENT = re.compile(r'<([\w.:-]+)\b[^<>]*>[^<>]*</\1>')
PAIR = re.compile(rf'''[\w:.@-]+=(?:{QUOTED}|[\w.]+)|(?:{QUOTED})\s*:\s*(?:{QUOTED})''')
VARIABLE_PAIR = re.compile(r'=(?!True$|False$|None$)[A-Za-z_][\w.]*$')
TAG = re.compile(r'</?([\w.:-]+)')
STRING = re.compile(QUOTED + r'|`[^`]*`')
SYMBOL = re.compile(r''''[\w.:/-]+'|"[\w.:/-]+"''')
COMMENT = re.compile(r'(?:#|//).*$|<!--.*?(?:-->|$)|/\*.*?(?:\*/|$)')
IMPORT = re.compile(r'(?:from\s+\S+\s+)?import\b')
ASSIGNED = re.compile(r'([A-Za-z_]\w*)\s*=(?!=)')
ROOT_TAGS = {'<odoo>', '<data>', '<templates>', 'xml:space="preserve"'}
DEFINED = re.compile(r'\b(?:def|class|function)\s+([A-Za-z_]\w*)')
NAME = re.compile(r'@?[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*')
# v0.27.0 S4: the first words that tell apart entries with one place. A word keeps a code span whole; a list marker,
# an XML declaration and a root tag line are no words, nor (v0.28.0 S2) a code line that only closes (CLOSING).
WORD = re.compile(r'(?:[^\s`]|`[^`]*`)+')
LIST_MARKER = re.compile(r'^(?:[-*]|\d+\.)\s+')
NOT_WORDS = re.compile(r'<\?xml\b|<(?:odoo|data|templates)\b[^>]*>$')
# A line that only closes: no letter, digit or underscore (`}`, `});`), or closing tags only (`</t>`). It is skipped
# wherever it falls in a fence's first words, not only at the start.
CLOSING = re.compile(r'\W*|(?:</[\w.:-]+>\s*)+')
# Five words carry the subject and verb of a sentence ("A list shows its records") or the opening of a statement
# ("from odoo import api, fields"), which tells most blocks of one place apart while the entry stays one short line;
# blocks that still read alike grow one word at a time (distinguish).
FIRST_WORDS = 5


class RecipeError(ValueError):
    """A recipe source that does not follow recipes/README.md: `<source>:<line>: <reason>`."""


def series_key(series):
    return tuple(int(part) for part in series.split('.'))


def supported_series():
    """The series recipes render for: the supported ones with recipes (v0.27.0 S8)."""
    return siblings.load('odoo_versions', 'render_recipes_odoo_versions').recipe_series()


class Variant:
    """One block of an id: its content lines (a fence with its plain info string, or prose) from since."""

    def __init__(self, block_id, since, kind, line):
        self.id, self.since, self.kind, self.line, self.lines = block_id, since, kind, line, []

    def key(self):
        return series_key(self.since) if self.since else (0,)

    def text(self):
        """The rendered content, or None for an empty prose block (the id is removed from its series)."""
        if self.kind == 'prose' and not any(line.strip() for line in self.lines):
            return None
        return ''.join(self.lines)


def attributes(tokens, where):
    found = {}
    for token in tokens:
        key, equals, value = token.partition('=')
        if not equals or key not in ATTRIBUTES:
            raise RecipeError(f'{where}: unknown attribute {key}')
        found[key] = value
    if 'since' in found and not SERIES.fullmatch(found['since']):
        raise RecipeError(f'{where}: since={found["since"]} is not a series')
    if 'since' in found and 'id' not in found:
        raise RecipeError(f'{where}: since= needs id=')
    return found


def parse(text, source):
    """The source as items: ('text' or 'code', line, number) for shared lines, Variant for marked blocks."""
    items, seen, current, fence, opened = [], set(), None, False, 0
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        where = f'{source}:{number}'
        bare = line.rstrip('\n')
        if fence:
            (current.lines if current else items).append(line if current else ('code', line, number))
            if bare.rstrip() == '```':
                fence = False
                if current and current.kind == 'fence':
                    current = None
            continue
        if current is not None and current.kind == 'prose':
            if bare.strip() == PROSE_END:
                current = None
            elif bare.startswith('```'):
                info = bare[3:].split()
                if [token for token in info if '=' in token]:
                    raise RecipeError(f'{where}: a fence inside the prose block of line {opened} takes no '
                                      f'attributes (is its {PROSE_END} missing?)')
                fence, opened = True, number
                current.lines.append(line)
            elif PROSE_OPEN.match(bare.strip()):
                raise RecipeError(f'{where}: a prose block inside the prose block of line {opened} '
                                  f'(is its {PROSE_END} missing?)')
            else:
                current.lines.append(line)
            continue
        variant = None
        if bare.startswith('```') and bare.rstrip() != '```':
            info = bare[3:].split()
            language = info.pop(0) if info and '=' not in info[0] else ''
            found = attributes(info, where)
            fence, opened = True, number
            if not found:
                items.append(('code', line, number))
                continue
            variant = Variant(found['id'], found.get('since'), 'fence', number)
            variant.lines.append(f'```{language}\n')
        elif match := PROSE_OPEN.match(bare.strip()):
            found = attributes(match[1].split(), where)
            if 'id' not in found:
                raise RecipeError(f'{where}: a prose block needs id=')
            variant = Variant(found['id'], found.get('since'), 'prose', number)
            opened = number
        elif bare.strip() == PROSE_END:
            raise RecipeError(f'{where}: {PROSE_END} without a block')
        elif re.match(r'## Changed from\b', bare):
            raise RecipeError(f'{where}: the renderer writes the Changed from section')
        else:
            items.append(('text', line, number))
            continue
        if (variant.id, variant.since) in seen:
            since = f'since={variant.since}' if variant.since else 'without since'
            raise RecipeError(f'{where}: id={variant.id} {since} twice')
        seen.add((variant.id, variant.since))
        items.append(variant)
        current = variant
    if fence:
        raise RecipeError(f'{source}:{opened}: unclosed fence')
    if current is not None:
        raise RecipeError(f'{source}:{opened}: unclosed block')
    return items


def chosen(items, series):
    """For each id, the variant that applies on series: the latest since at or before it."""
    best = {}
    for item in items:
        if isinstance(item, Variant) and item.key() <= series_key(series):
            if item.id not in best or item.key() > best[item.id].key():
                best[item.id] = item
    return best


def series_lines(line, number, series, supported, source):
    """A shared `Checked against:` or `Official docs:` line, for series."""
    if line.startswith('Checked against:'):
        return f'Checked against: {series}.\n'
    if not line.startswith('Official docs:'):
        return line
    pages = {}
    for entry in line[len('Official docs:'):].strip().split(','):
        match = re.fullmatch(r'(\d+\.0)=(https?://\S+)', entry.strip())
        if not match:
            raise RecipeError(f'{source}:{number}: Official docs entry {entry.strip()!r} is not <series>=<url>')
        pages[match[1]] = match[2]
    for item in supported:
        if item not in pages:
            raise RecipeError(f'{source}:{number}: no Official docs page for {item}')
    return f'Official docs: [{series}]({pages[series]})\n'


def tidy(lines):
    """One blank line at most between blocks outside fences (a block absent from a series leaves two)."""
    out, fence = [], False
    for line in lines:
        blank = not line.strip()
        if not fence and blank and (not out or not out[-1].strip()):
            continue
        if line.startswith('```'):
            fence = not fence
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return ''.join(out)


class Section:
    """A `##` or `###` section of a rendered series: its headings and its lines."""

    def __init__(self, h2, h3):
        self.h2, self.h3, self.lines = h2, h3, []

    def rule(self):
        """True for a rule of the Mistakes section, compared as a whole."""
        return self.h2 == 'Mistakes' and self.h3 is not None


def layout(items, series):
    """({id: (variant, section, file label)} of the blocks rendered on series, {rule title: section}). A block
    sits in the section of its first line (its own heading when it starts with one); a fence's file label is
    the `library/<path>` that opens the paragraph right before it (tools/recipe_module.py label_of)."""
    best, placed, rules = chosen(items, series), {}, {}
    state = {'section': Section(None, None), 'fence': False, 'paragraph': None, 'blank': True}

    def walk(line):
        bare = line.rstrip('\n')
        if bare.startswith('```'):
            state['fence'], state['paragraph'] = not state['fence'], None
        elif not state['fence'] and (heading := HEADING.match(bare)):
            current = state['section']
            state['section'] = Section(heading[2], None) if heading[1] == '##' else Section(current.h2, heading[2])
            if state['section'].rule():
                rules[heading[2]] = state['section']
            state['paragraph'], state['blank'] = None, False
            return
        elif not state['fence'] and not bare.strip():
            state['blank'] = True
        elif not state['fence']:
            if state['blank']:
                state['paragraph'] = bare
            state['blank'] = False
        state['section'].lines.append(line)

    for item in items:
        if not isinstance(item, Variant):
            walk(item[1])
            continue
        if best.get(item.id) is not item or item.text() is None:
            continue
        lines = item.lines
        first = next((index for index, line in enumerate(lines) if line.strip()), 0)
        if item.kind == 'prose' and HEADING.match(lines[first].rstrip('\n')):
            walk(lines[first])
            lines = lines[first + 1:]
        label = FILE_LABEL.match(state['paragraph'] or '') if item.kind == 'fence' else None
        placed[item.id] = (item, state['section'], label[1] if label else None)
        for line in lines:
            walk(line)
    return placed, rules


def split(lines):
    """(prose text, [fence content lines]) of rendered lines, headings left out."""
    prose, fences, inside = [], [], None
    for line in lines:
        if line.startswith('```'):
            if inside is None:
                inside = []
            else:
                fences.append(inside)
                inside = None
        elif inside is not None:
            inside.append(line)
        elif not HEADING.match(line.rstrip('\n')):
            prose.append(line)
    return ' '.join(''.join(prose).split()), fences


def prose_terms(text):
    spans = [(match[1] or match[2]).strip() for match in SPAN.finditer(text)]
    messages = MESSAGE.findall(SPAN.sub(lambda match: match[0].replace('"', "'"), text))
    # A message that starts or ends inside with a space is a piece of one with quotes nested in it.
    return [span for span in spans if not CITATION.search(span)] + [
        message for message in messages if message[1] != ' ' and message[-2] != ' ']


def citations(text):
    return {span for span in ((match[1] or match[2]).strip() for match in SPAN.finditer(text)) if CITATION.search(span)}


def code_terms(lines):
    found = []
    for line in lines:
        if IMPORT.match(line.strip()):
            found.append(line.strip())
            continue
        if line.lstrip().startswith('<?xml'):
            continue
        found += DEFINED.findall(line) + [match[1] for match in [ASSIGNED.match(line)] if match]
        cut = COMMENT.search(STRING.sub(lambda match: ' ' * len(match[0]), line))
        rest = line[:cut.start()] if cut else line
        found += [match[0] for match in ELEMENT.finditer(rest)]
        rest = ELEMENT.sub(' ', rest)
        found += [match[0] for match in PAIR.finditer(rest) if not VARIABLE_PAIR.search(match[0])]
        rest = PAIR.sub(' ', rest)
        found += [f'<{name}>' for name in TAG.findall(rest)]
        rest = TAG.sub(' ', rest)
        found += SYMBOL.findall(rest)
        found += [name for name in NAME.findall(STRING.sub(' ', rest)) if '.' in name or name[0] in '_@']
    return [term for term in found if term not in ROOT_TAGS]


def delta(old, new):
    """(added, dropped) names between two (prose, [fence lines]) pairs, in order. A fence contributes the
    names of its changed lines only; a name still present anywhere on the other side is not listed."""
    old_code = [line.rstrip('\n') for fence in old[1] for line in fence]
    new_code = [line.rstrip('\n') for fence in new[1] for line in fence]
    gone, came = [], []
    matcher = difflib.SequenceMatcher(None, [line.strip() for line in old_code], [line.strip() for line in new_code],
                                      autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag != 'equal':
            gone += old_code[old_start:old_end]
            came += new_code[new_start:new_end]
    before = set(prose_terms(old[0]) + code_terms(old_code))
    after = set(prose_terms(new[0]) + code_terms(new_code))
    added = [term for term in dict.fromkeys(prose_terms(new[0]) + code_terms(came)) if term not in before]
    dropped = [term for term in dict.fromkeys(prose_terms(old[0]) + code_terms(gone)) if term not in after]
    return added, dropped


def names(terms):
    return ', '.join(f'`` {term} ``' if '`' in term else f'`{term}`' for term in terms)


def change(old, new, prefix=''):
    """`<prefix>adds ...; drops ...` between two (prose, [fence lines]) pairs, or '' when no name differs."""
    added, dropped = delta(old, new)
    parts = ([f'adds {names(added)}'] if added else []) + ([f'drops {names(dropped)}'] if dropped else [])
    return prefix + '; '.join(parts) if parts else ''


def rule_change(old_lines, new_lines):
    """What differs in a rule: its good form (the last fence), else its bad forms, else its explanation."""
    old_prose, old_fences = split(old_lines)
    new_prose, new_fences = split(new_lines)
    return (change(('', old_fences[-1:]), ('', new_fences[-1:]), 'good form ')
            or change(('', old_fences[:-1]), ('', new_fences[:-1]), 'bad form ')
            or change((old_prose, []), (new_prose, []), 'explanation '))


def describe(old, new, rule):
    """The words after the place of one entry; old or new is None when the block is new or removed."""
    if rule and (old is None or new is None):
        return 'new' if old is None else 'removed'
    if rule:
        found = rule_change(old, new)
    else:
        found = change(split(old or []), split(new or []))
    if old is None or new is None:
        return ('new' if old is None else 'removed') + (f'; {found}' if found else '')
    if found:
        return found
    old_prose, new_prose = split(old)[0], split(new)[0]
    if citations(old_prose) != citations(new_prose):
        if without_citations(old_prose) == without_citations(new_prose):
            return 'only its `path:line` sources change'
        return 'reworded; its `path:line` sources change'
    return 'reworded; no name added or dropped'


def without_citations(text):
    """The words of a prose block with its `path:line` spans and the punctuation around them left out."""
    kept = SPAN.sub(lambda match: '' if CITATION.search((match[1] or match[2]).strip()) else match[0], text)
    return ' '.join(re.sub(r'[(),;]+', ' ', kept).split())


def place(section, label):
    if section.rule():
        return f'Rule "{section.h3}"'
    return ', '.join(part for part in (section.h2 or 'Introduction', section.h3, label and f'`{label}`') if part)


def opening(lines):
    """(words, code) a block starts with: its prose without a list marker, else the code of its first fence."""
    prose, fences = split(lines)
    if prose:
        return WORD.findall(LIST_MARKER.sub('', prose)), False
    code = [line.strip() for fence in fences[:1] for line in fence]
    code = [line for line in code if not CLOSING.fullmatch(line) and not NOT_WORDS.match(line)]
    return WORD.findall(' '.join(code)), True


def quoted(words, code, count):
    text = ' '.join(words[:count]) + ('...' if count < len(words) else '')
    if not code:
        return f'"{text}"'
    return f'`` {text} ``' if '`' in text else f'`{text}`'


def first_words(openings):
    """The quoted first words of each (words, code) opening of one place, '' for one without words. Each starts at
    FIRST_WORDS and grows by one word while it reads like another opening and has words left; it stops when every
    opening reads apart or has no word left."""
    counts = [FIRST_WORDS] * len(openings)
    while True:
        told = [quoted(words, code, count) if words else '' for (words, code), count in zip(openings, counts)]
        growing = [index for index, (words, _) in enumerate(openings)
                   if told.count(told[index]) > 1 and counts[index] < len(words)]
        if not growing:
            return told
        for index in growing:
            counts[index] += 1


def block_names(told):
    """The words after the place of each entry of one place: `, <first words>`, then ` (<n> of <m>)` among the
    entries still alike; nothing for an entry without words alone in that (v0.28.0 S2: never `, :`)."""
    found = []
    for index, text in enumerate(told):
        same = [other for other, other_text in enumerate(told) if other_text == text]
        ordinal = f' ({same.index(index) + 1} of {len(same)})' if len(same) > 1 else ''
        found.append((f', {text}' if text else '') + ordinal)
    return found


def distinguish(entries):
    """v0.27.0 S4: [(place, (words, code), what)] as entry lines. Entries that share a place name their block by
    its first words, as many as tell them apart, then by their ordinal among those still alike; never by an id."""
    shared = {}
    for index, (where, _, _) in enumerate(entries):
        shared.setdefault(where, []).append(index)
    names = {}
    for indexes in shared.values():
        if len(indexes) > 1:
            names.update(zip(indexes, block_names(first_words([entries[index][1] for index in indexes]))))
    return [f'- {where}{names.get(index, "")}: {what}\n' for index, (where, _, what) in enumerate(entries)]


def changed_section(items, series, previous):
    """v0.26.0 S3: one entry per changed block, or per changed Mistakes rule, saying where it is and which
    names it adds or drops, instead of the block id and its first line; v0.27.0 S4: entries with one place name
    their block by its first words."""
    if previous is None:
        return f'## Changed from {OLDEST_TITLE}\n\n{OLDEST_TEXT}\n'
    (now, now_rules), (before, before_rules) = layout(items, series), layout(items, previous)
    order = list(dict.fromkeys(item.id for item in items if isinstance(item, Variant)))
    groups = {}
    for block_id in order:
        new, old = now.get(block_id), before.get(block_id)
        if (new[0].text() if new else None) == (old[0].text() if old else None):
            continue
        section = (new or old)[1]
        key = ('rule', section.h3) if section.rule() else ('block', block_id)
        groups.setdefault(key, []).append((new, old))
    entries = []
    for (kind, title), pairs in groups.items():
        new = next((pair[0] for pair in pairs if pair[0]), None)
        old = next((pair[1] for pair in pairs if pair[1]), None)
        if kind == 'block':
            what = describe(old and old[0].lines, new and new[0].lines, False)
            entries.append((place((new or old)[1], (new or old)[2]), opening((new or old)[0].lines), what))
            continue
        # A rule is compared as a whole: its section on each side, found by a changed block or by its title.
        new_rule = new[1] if new else now_rules.get(title)
        old_rule = old[1] if old else before_rules.get(title)
        where = place(new_rule or old_rule, None)
        if new_rule and old_rule and old_rule.h3 != new_rule.h3:
            where += f' (was "{old_rule.h3}")'
        what = describe(old_rule and old_rule.lines, new_rule and new_rule.lines, True)
        entries.append((where, ([], False), what))
    return f'## Changed from {previous}\n\n' + (''.join(distinguish(entries)) or f'No change from {previous}.\n')


def render(text, series, supported, source='<source>'):
    """The recipe source text rendered for series, one of supported."""
    ordered = sorted(supported, key=series_key)
    if series not in ordered:
        raise ValueError(f'{series} is not among {ordered}')
    items = parse(text, source)
    best = chosen(items, series)
    lines = []
    for item in items:
        if isinstance(item, Variant):
            if best.get(item.id) is item and item.text() is not None:
                lines += item.lines
        elif item[0] == 'code':
            lines.append(item[1])
        else:
            lines.append(series_lines(item[1], item[2], series, ordered, source))
    index = ordered.index(series)
    previous = ordered[index - 1] if index else None
    return tidy(lines) + '\n' + changed_section(items, series, previous)


def render_tree(root, supported):
    """{repository-relative path: text} of every source rendered for every series, in source order."""
    rendered = {}
    for path in sorted((root / 'recipes').glob('*/*.md')):
        source = path.relative_to(root).as_posix()
        text = path.read_text(encoding='utf-8')
        for series in sorted(supported, key=series_key):
            rendered[f'{path.parent.name}/references/{series}/{path.name}'] = render(text, series, supported, source)
    return rendered


def without_source(root, rendered):
    """Files in a series directory of a skill with sources that no source renders."""
    skills = {path.split('/')[0] for path in rendered}
    found = []
    for skill in sorted(skills):
        for path in sorted((root / skill / 'references').glob('*/*.md')):
            relative = path.relative_to(root).as_posix()
            if SERIES.fullmatch(path.parent.name) and relative not in rendered:
                found.append(relative)
    return found


def write(base, path, text):
    target = base / path
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)


def check(root, rendered):
    with tempfile.TemporaryDirectory(prefix='oasis-render-recipes-') as scratch:
        for path, text in rendered.items():
            write(Path(scratch), path, text)
        stale = [path for path in rendered if not (root / path).is_file()
                 or (root / path).read_bytes() != (Path(scratch) / path).read_bytes()]
    stale = sorted(stale + without_source(root, rendered))
    for path in stale:
        print(f'render_recipes: stale {path}')
    if stale:
        files = 'file' if len(stale) == 1 else 'files'
        print(f'render_recipes: {len(stale)} stale {files}; run python3 tools/render_recipes.py.')
        return 1
    print(f'render_recipes: {len(rendered)} files fresh.')
    return 0


def update(root, rendered):
    written = 0
    for path, text in rendered.items():
        target = root / path
        if target.is_file() and target.read_text(encoding='utf-8') == text:
            continue
        write(root, path, text)
        written += 1
        print(f'render_recipes: wrote {path}')
    print(f'render_recipes: {len(rendered)} files, {written} written.')
    orphans = without_source(root, rendered)
    for path in orphans:
        print(f'render_recipes: no source renders {path}; remove it.')
    return 1 if orphans else 0


def main(arguments=None):
    parser = argparse.ArgumentParser(description='Render recipes/ into <skill>/references/<series>/.')
    parser.add_argument('--check', action='store_true', help='exit 1 listing stale rendered files')
    parser.add_argument('--root', type=Path, default=ROOT, help='repository root (default: this checkout)')
    options = parser.parse_args(arguments)
    root = options.root.resolve()
    try:
        rendered = render_tree(root, supported_series())
    except RecipeError as error:
        print(f'render_recipes: {error}', file=sys.stderr)
        return 2
    return check(root, rendered) if options.check else update(root, rendered)


if __name__ == '__main__':
    raise SystemExit(main())
