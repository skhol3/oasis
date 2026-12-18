"""v0.26.0 S3 (R2-001): each entry of a rendered `## Changed from <series>` section says what differs from the
previous series in words a reader can act on (where, and the names added or dropped), not a block id and a
truncated first line. tools/render_recipes.py on synthetic sources, and on the shipped recipes."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TWO = ['15.0', '19.0']


def load(name):
    spec = importlib.util.spec_from_file_location(f'render_test_{name}', ROOT / 'tools' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


renderer = load('render_recipes')
DOCS = ', '.join(f'{series}=https://www.odoo.com/documentation/{series}/a.html' for series in TWO)

# A synthetic source (recipes/README.md) with one case per kind of change.
SOURCE = '''# Recipe: a thing

Checked against: every series.

Official docs: ''' + DOCS + '''

## When to use

A thing.

<!-- since=19.0 id=intro -->
Only from 19.0, with `new_api`.
<!-- end -->

## Files

1. `library/__manifest__.py`

## Example

`library/__manifest__.py`, the manifest of
the module:

```python id=manifest since=15.0
{
    'name': 'Thing',
    'version': '15.0.1.0.0',
}
```

```python id=manifest since=19.0
{
    'name': 'Thing',
    'version': '19.0.1.0.0',
}
```

What each part does:

<!-- since=15.0 id=label -->
- The label is what `name_get` returns (`odoo/models.py:1845`), a
  `(id, label)` pair.
<!-- end -->

<!-- since=19.0 id=label -->
- The label is `display_name`, computed by `_compute_display_name` (`odoo/orm/models.py:1437-1452`); a
  `(id, label)` pair is gone.
<!-- end -->

<!-- since=15.0 id=cited -->
- Archived records are hidden (`odoo/models.py:4484`, `:4489`).
<!-- end -->

<!-- since=19.0 id=cited -->
- Archived records are hidden (`odoo/orm/models.py:5375`, `:5383`).
<!-- end -->

<!-- since=15.0 id=worded -->
- A list is shown as a tree.
<!-- end -->

<!-- since=19.0 id=worded -->
- A list shows its records in rows.
<!-- end -->

<!-- since=15.0 id=gone -->
- `old_helper` exists.
<!-- end -->

<!-- since=19.0 id=gone -->
<!-- end -->

## Mistakes

### Write the attribute of the series

Why: an attribute of another series is ignored.

Exceptions: none.

<!-- since=15.0 id=attribute-rule -->
```python
price = fields.Monetary(aggregator='avg')
```

```python
price = fields.Monetary(group_operator='avg')
```
<!-- end -->

<!-- since=19.0 id=attribute-rule -->
```python
price = fields.Monetary(group_operator='avg')
```

```python
price = fields.Monetary(aggregator='avg')
```
<!-- end -->

### Show the error of the series

<!-- since=15.0 id=error-why -->
Why: a missing inverse raises a `KeyError` (`odoo/fields.py:3381`).
<!-- end -->

<!-- since=19.0 id=error-why -->
Why: a missing inverse raises a `ValueError` (`odoo/orm/fields_relational.py:884`).
<!-- end -->

Exceptions: none.

```python
loan_ids = fields.One2many('library.loan', 'book')
```

```python
loan_ids = fields.One2many('library.loan', 'book_id')
```

### Avoid the form the series refuses

Why: the series refuses it.

Exceptions: none.

```xml id=refused-bad since=15.0
<odoo><list/></odoo>
```

```xml id=refused-bad since=19.0
<odoo><tree/></odoo>
```

```xml
<odoo><form/></odoo>
```

<!-- since=15.0 id=path-rule -->
### Leave `path` out of an action

Why: the field does not exist.

Exceptions: none.

```xml
<record id="a" model="ir.actions.act_window"><field name="path">books</field></record>
```

```xml
<record id="a" model="ir.actions.act_window"><field name="name">Books</field></record>
```
<!-- end -->

<!-- since=19.0 id=path-rule -->
### Write a `path` the action accepts

Why: a wrong path is refused.

Exceptions: none.

```xml
<record id="a" model="ir.actions.act_window"><field name="path">Books!</field></record>
```

```xml
<record id="a" model="ir.actions.act_window"><field name="path">library-books</field></record>
```
<!-- end -->

<!-- since=19.0 id=new-rule -->
### Name the new thing

Why: it is new.

Exceptions: none.

```python
x = 1
```

```python
thing = models.NewThing()
```
<!-- end -->

<!-- since=15.0 id=old-rule -->
### Write Python the old interpreter runs

Why: it is old.

Exceptions: none.

```python
match x:
    case 1:
        pass
```

```python
if x == 1:
    pass
```
<!-- end -->

<!-- since=19.0 id=old-rule -->
<!-- end -->

## Verify

`oasis test-module --compact library`
'''

EXPECTED = '''## Changed from 15.0

- When to use: new; adds `new_api`
- Example, `library/__manifest__.py`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`
- Example, "The label is `display_name`, computed...": adds `display_name`, `_compute_display_name`; drops `name_get`
- Example, "Archived records are hidden (`odoo/orm/models.py:5375`,...": only its `path:line` sources change
- Example, "A list shows its records...": reworded; no name added or dropped
- Example, "`old_helper` exists.": removed; drops `old_helper`
- Rule "Write the attribute of the series": good form adds `aggregator='avg'`; drops `group_operator='avg'`
- Rule "Show the error of the series": explanation adds `ValueError`; drops `KeyError`
- Rule "Avoid the form the series refuses": bad form adds `<tree>`; drops `<list>`
- Rule "Write a `path` the action accepts" (was "Leave `path` out of an action"): good form adds \
`<field name="path">library-books</field>`; drops `<field name="name">Books</field>`
- Rule "Name the new thing": new
- Rule "Write Python the old interpreter runs": removed
'''

ENTRY = re.compile(r'- (.+?): (\S.*)$')


def changed_from(text):
    return text[text.index('## Changed from'):]


class ChangedFromTests(unittest.TestCase):
    """S3 on a synthetic source: where each change is and which names it adds or drops."""

    def test_each_kind_of_change_is_said_where_it_is_and_what_it_adds_or_drops(self):
        self.maxDiff = None
        self.assertEqual(changed_from(renderer.render(SOURCE, '19.0', TWO)), EXPECTED)

    def test_no_entry_names_a_block_id(self):
        section = changed_from(renderer.render(SOURCE, '19.0', TWO))
        for block_id in ('intro', 'manifest', 'label', 'cited', 'worded', 'gone', 'attribute-rule', 'error-why',
                         'refused-bad', 'path-rule', 'new-rule', 'old-rule'):
            with self.subTest(block_id=block_id):
                self.assertNotIn(f'`{block_id}`', section)

    def test_a_quoted_message_is_a_name_unless_quotes_nest_in_it(self):
        source = ('# Recipe: quotes\n\nChecked against: every series.\n\nOfficial docs: ' + DOCS + '\n\n## Example\n\n'
                  '<!-- since=15.0 id=message -->\n- It logs "Field is gone".\n<!-- end -->\n\n'
                  '<!-- since=19.0 id=message -->\n- It fails with "Since 17.0, the "attrs" and "states" '
                  'attributes are no longer used." and "Invalid view".\n<!-- end -->\n')
        self.assertEqual(changed_from(renderer.render(source, '19.0', TWO)),
                         '## Changed from 15.0\n\n- Example: adds `"Invalid view"`; drops `"Field is gone"`\n')

    def test_a_reworded_block_whose_sources_change_says_both(self):
        # Only a block whose words are the same apart from its `path:line` sources says that only they change.
        source = ('# Recipe: sources\n\nChecked against: every series.\n\nOfficial docs: ' + DOCS + '\n\n## Example\n\n'
                  '<!-- since=15.0 id=cited -->\n- It warns on every call (`models.py:10`).\n<!-- end -->\n\n'
                  '<!-- since=19.0 id=cited -->\n- It emits a warning when called (`decorators.py:42`).\n<!-- end -->\n')
        self.assertEqual(changed_from(renderer.render(source, '19.0', TWO)),
                         '## Changed from 15.0\n\n- Example: reworded; its `path:line` sources change\n')

    def test_entries_with_one_place_name_their_block_by_its_first_words(self):
        # v0.27.0 S4: two entries with the same place name which block they are by its first words, as many as tell
        # them apart (a removed block by its old words, a fence by its code), else by their ordinal; never a block id.
        # An entry alone in its place keeps the place only.
        source = ('# Recipe: places\n\nChecked against: every series.\n\nOfficial docs: ' + DOCS + '\n\n'
                  '## When to use\n\n<!-- since=19.0 id=intro -->\nOnly from 19.0.\n<!-- end -->\n\n## Example\n\n'
                  '<!-- since=15.0 id=worded -->\n- A list is shown as a tree.\n<!-- end -->\n\n'
                  '<!-- since=19.0 id=worded -->\n- A list shows its records in rows.\n<!-- end -->\n\n'
                  '<!-- since=15.0 id=label -->\n- The label of a record is `name_get`.\n<!-- end -->\n\n'
                  '<!-- since=19.0 id=label -->\n- The label of a record is `display_name`.\n<!-- end -->\n\n'
                  '<!-- since=15.0 id=cached -->\n- The label of a record is computed.\n<!-- end -->\n\n'
                  '<!-- since=19.0 id=cached -->\n- The label of a record is cached once.\n<!-- end -->\n\n'
                  '<!-- since=15.0 id=gone -->\n- The label of a record is old.\n<!-- end -->\n\n'
                  '<!-- since=19.0 id=gone -->\n<!-- end -->\n\n'
                  "```python id=field since=15.0\nx = fields.Char(group_operator='avg')\n```\n\n"
                  "```python id=field since=19.0\nx = fields.Char(aggregator='avg')\n```\n\n"
                  '```python id=first since=15.0\nclass A:\n    x = 1\n```\n\n'
                  '```python id=first since=19.0\nclass A:\n    x = 2\n```\n\n'
                  '```python id=second since=15.0\nclass A:\n    x = 3\n```\n\n'
                  '```python id=second since=19.0\nclass A:\n    x = 2\n```\n')
        self.maxDiff = None
        self.assertEqual(changed_from(renderer.render(source, '19.0', TWO)), (
            '## Changed from 15.0\n\n'
            '- When to use: new\n'
            '- Example, "A list shows its records...": reworded; no name added or dropped\n'
            '- Example, "The label of a record is `display_name`.": adds `display_name`; drops `name_get`\n'
            '- Example, "The label of a record is cached...": reworded; no name added or dropped\n'
            '- Example, "The label of a record is old.": removed\n'
            "- Example, `x = fields.Char(aggregator='avg')`: adds `aggregator='avg'`; drops `group_operator='avg'`\n"
            '- Example, `class A: x = 2` (1 of 2): reworded; no name added or dropped\n'
            '- Example, `class A: x = 2` (2 of 2): reworded; no name added or dropped\n'))

    def test_an_entry_whose_block_has_no_words_never_renders_an_empty_name(self):
        # v0.28.0 S2: a block without words (a fence of closing lines only) keeps its place alone, or with its ordinal
        # when another such block shares the place; never `Example, :`.
        source = ('# Recipe: no words\n\nChecked against: every series.\n\nOfficial docs: ' + DOCS + '\n\n## Example\n\n'
                  '<!-- since=15.0 id=worded -->\n- A list is shown as a tree.\n<!-- end -->\n\n'
                  '<!-- since=19.0 id=worded -->\n- A list shows its records in rows.\n<!-- end -->\n\n'
                  '```js id=closing since=15.0\n}\n```\n\n```js id=closing since=19.0\n});\n```\n')
        section = changed_from(renderer.render(source, '19.0', TWO))
        self.assertNotIn(', :', section)
        self.assertEqual(section, (
            '## Changed from 15.0\n\n'
            '- Example, "A list shows its records...": reworded; no name added or dropped\n'
            '- Example: reworded; no name added or dropped\n'))
        both = source.replace('<!-- since=19.0 id=worded -->\n- A list shows its records in rows.\n<!-- end -->',
                              '```js id=worded since=19.0\n)\n```').replace(
            '<!-- since=15.0 id=worded -->\n- A list is shown as a tree.\n<!-- end -->', '```js id=worded since=15.0\n]\n```')
        self.assertEqual(changed_from(renderer.render(both, '19.0', TWO)), (
            '## Changed from 15.0\n\n'
            '- Example (1 of 2): reworded; no name added or dropped\n'
            '- Example (2 of 2): reworded; no name added or dropped\n'))

    def test_a_fence_is_named_by_the_words_that_start_it_without_blank_or_closing_lines(self):
        # v0.28.0 S2: blank lines and lines that only close (`}`, `});`, `</t>`, `</templates>`) are no words, so a
        # fence's first words read as the start of its block.
        source = ('# Recipe: fences\n\nChecked against: every series.\n\nOfficial docs: ' + DOCS + '\n\n## Example\n\n'
                  '```xml id=template since=15.0\n<?xml version="1.0" encoding="UTF-8"?>\n'
                  '<templates xml:space="preserve">\n    <t t-name="a.B" owl="1">\n        <span t-esc="x"/>\n'
                  '    </t>\n</templates>\n```\n\n'
                  '```xml id=template since=19.0\n<?xml version="1.0" encoding="UTF-8"?>\n'
                  '<templates xml:space="preserve">\n    <t t-name="a.B">\n        <span t-out="x"/>\n'
                  '    </t>\n</templates>\n```\n\n'
                  '```js id=script since=15.0\nsetup() {\n}\n\nstart() {\n    old();\n}\n```\n\n'
                  '```js id=script since=19.0\nsetup() {\n}\n\nstart() {\n    renamed();\n}\n```\n')
        self.maxDiff = None
        self.assertEqual(changed_from(renderer.render(source, '19.0', TWO)), (
            '## Changed from 15.0\n\n'
            '- Example, `<t t-name="a.B"> <span t-out="x"/>`: adds `t-out="x"`; drops `owl="1"`, `t-esc="x"`\n'
            '- Example, `setup() { start() { renamed();`: reworded; no name added or dropped\n'))

    def test_the_oldest_and_an_unchanged_series_keep_their_lines(self):
        self.assertTrue(renderer.render(SOURCE, '15.0', TWO).endswith(
            '## Changed from earlier series\n\nOldest supported series.\n'))
        unchanged = re.sub(r'<!-- since=19\.0 id=[\w-]+ -->.*?<!-- end -->\n|```\w+ id=[\w-]+ since=19\.0\n.*?```\n',
                           '', SOURCE, flags=re.S)
        self.assertTrue(renderer.render(unchanged, '19.0', TWO).endswith('## Changed from 15.0\n\nNo change from 15.0.\n'))

    def test_the_rendered_body_before_the_section_is_unchanged(self):
        # S3 changes the generated section only: the series' blocks render as before.
        text = renderer.render(SOURCE, '19.0', TWO)
        body = text[:text.index('## Changed from')]
        self.assertIn("'version': '19.0.1.0.0',", body)
        self.assertIn('### Write a `path` the action accepts\n', body)
        self.assertNotIn('old_helper', body)
        self.assertNotIn('<!--', body)


class ShippedChangedFromTests(unittest.TestCase):
    """S3 on the shipped recipes: no entry of a rendered Changed from section is a block id."""

    def test_every_entry_names_a_place_and_a_change_not_a_block_id(self):
        supported = sorted(load('odoo_versions').recipe_series(), key=renderer.series_key)
        for path in sorted((ROOT / 'recipes').glob('*/*.md')):
            ids = {item.id for item in renderer.parse(path.read_text(encoding='utf-8'), path.name)
                   if isinstance(item, renderer.Variant)}
            for series in supported[1:]:
                rendered = ROOT / path.parent.name / 'references' / series / path.name
                section = changed_from(rendered.read_text(encoding='utf-8'))
                for line in section.splitlines()[2:]:
                    if line.startswith('No change from'):
                        continue
                    with self.subTest(file=str(rendered.relative_to(ROOT)), line=line):
                        entry = ENTRY.match(line)
                        self.assertIsNotNone(entry)
                        self.assertNotIn(entry[1].strip('`'), ids)


if __name__ == '__main__':
    unittest.main()
