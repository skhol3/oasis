# Recipe sources

One source per recipe: `recipes/<skill>/<recipe>.md` renders into `<skill>/references/<series>/<recipe>.md`
for every series `tools/odoo_versions.py` supports with recipes (`recipes` true in its row, `recipe_series()`):
20.0 has none yet (since 0.27.0), so nothing renders for it and `references/20.0/` does not exist. For a
series without recipes, the code skills, the Gentle Shell context and the refusal of `recipe_module.py` and
`recipe_evals.py` send the agent to the Odoo source's own skills, read in place at `<community>/skills/` (the
workspace's community source) when that directory exists (since 0.28.0); oasis never copies or installs them,
so their `odoo-security` never clashes with oasis's. These
files are not skills (no `SKILL.md`); agents read the rendered files, which are committed because
`install.sh` installs the committed HEAD.

```bash
python3 tools/render_recipes.py           # write the rendered files that differ
python3 tools/render_recipes.py --check   # exit 1 listing stale files; the suite runs it
```

Edit the source, never a rendered file. A source error (`<source>:<line>: <reason>`) exits 2 and writes
nothing.

## Format

- Unmarked text and unmarked fences are shared by every series.
- A fence with an `id` is one variant of that block: ` ```python id=book since=19.0 `. It applies from
  its `since` series (from the oldest supported series without `since`) until a later `since` block with
  the same `id` replaces it. Attributes are `id=` and `since=` only, in any order; `since` needs `id`.
  The rendered fence keeps the language only (` ```python `).
- Prose that differs per series is a prose block, marked the same way:

  ```markdown
  <!-- since=19.0 id=display-name -->
  Override `_compute_display_name`.
  <!-- end -->
  ```

  An empty prose block removes its id from that series on. Fences inside a prose block take no
  attributes; a fence and a prose block may share an id.
- A block applies to no series older than its first `since`. Adding a series means adding only the
  blocks where it differs, and its `Official docs:` entry.
- `Checked against: <anything>` renders as `Checked against: <series>.`
- `Official docs: 15.0=<url>, 19.0=<url>` maps each series to its page; it needs an entry for every
  supported series and renders as `Official docs: [<series>](<url>)`.
- Do not write `## Changed from`: the renderer appends it. The oldest series gets
  `## Changed from earlier series` with `Oldest supported series.`; a later one gets
  `## Changed from <previous supported series>` with one `- <place>: <change>` entry per block whose
  content differs from that series, else `No change from <previous>.` Ids never show there:
  - The place is the block's section (`Example`, or `Introduction` before the first one), with the
    `` `library/<path>` `` that opens the paragraph before a fence; a block in a Mistakes rule makes one
    entry for the whole rule, `Rule "<title>"`, with `(was "<old title>")` when its title changed.
  - The change lists the names the block adds and drops, `adds <names>; drops <names>`: in prose its
    code spans and quoted messages, but not a `path:line` citation; in code, from the changed lines, a
    whole `<tag ...>text</tag>` element, an `attribute=value` or `'key': 'value'` pair, a tag, a quoted
    symbol, a defined name and a dotted, `_` or `@` name. A rule compares its good form (its last fence),
    else its bad forms, else its explanation: `good form adds ...`, `bad form ...`, `explanation ...`.
  - Otherwise the change is `new` or `removed` (with the names of a block outside a rule),
    `` only its `path:line` sources change ``, or `reworded; no name added or dropped`.
  - Entries with the same place name their block after the place by its first words, as many as tell
    them apart (five at least): `Example, "A list shows its records..."` for prose (without its list
    marker), `` Example, `class Book(models.Model): ...` `` for a fence (its code, without an XML
    declaration, a root tag line, a blank line or a line that only closes, such as `}` or `</t>`); a
    removed block by its words on the previous series. Entries still alike add their ordinal,
    `(1 of 2)`. An entry alone in its place, or a block without words, keeps the place only:
    `Example: ...`, or `Example (1 of 2): ...` when other blocks without words share it.

  Choose ids that name the change (`display-name`, `list-tag`); they stay in the source only.
- Links are relative to the rendered file: `[model](model.md)` is the same series' recipe,
  `../../SKILL.md` the skill.

## Sections

A rendered recipe has `## When to use`, `## Files`, `## Example`, `## Mistakes`, `## Verify` and the
generated `## Changed from ...`, in that order (`tests/test_skill_recipes.py`). Each mistake is a rule:

````markdown
### <rule>

Why: <what breaks>.

Exceptions: <when the rule does not apply, or none>.

```python
<the bad form>
```

```python
<the good form>
```
````

### Hybrid format

The recipes in the `HYBRID` set of `tests/test_skill_recipes.py` (`odoo-backend/controllers.md` so far) keep
this skeleton and write each rule the way the Odoo 20 guidelines do; the others move to it later (recipes-v2
T7), and then the set covers every recipe. In a hybrid recipe:

- A rule is, in this order: a `Rule:` line as its first prose line, a statement a reviewer answers yes or no
  that names what to write instead; `Why:` without `path:line` citations; `Exceptions:`; the bad and the good
  snippet, only the lines that matter and still valid Python or XML; and a one-line `Source:` that holds every
  `path:line` citation of the rule in the rendered series only: a rule whose sources differ per series gives
  one `Source:` prose block per series (`<!-- since=19.0 id=<rule>-source -->`), and a rendered `Source:`
  names no series.

  ````markdown
  ### <rule>

  Rule: <checkable statement, naming the alternative>.

  Why: <what breaks>.

  Exceptions: <when it does not apply, or none>.

  ```python
  <the bad form>
  ```

  ```python
  <the good form>
  ```

  <!-- since=15.0 id=<rule>-source -->
  Source: `<path>:<line>`.
  <!-- end -->

  <!-- since=19.0 id=<rule>-source -->
  Source: `<path>:<line>`.
  <!-- end -->
  ````

  What differs per series goes in `since=` blocks, as anywhere else.
- A fact that fits one line and needs no explanation is a bullet of an optional `## Conventions` section,
  right before `## Mistakes`; the section holds bullets only.
- The Odoo 20 skills (`odoo/skills/` of the Odoo master source) are a reference only: no text is copied, and
  a rule taken from them is checked in the source of each supported series before it is written, since many
  do not hold as written on an older series.

A `SKILL.md` names no series: each Decision Gates row names its recipe as `` `references/<series>/<recipe>.md` ``
(not a link), and the body says to run `oasis doctor` and open `references/<series>/` for its `series=`.
