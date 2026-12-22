# Recipe: form, list and search views

Checked against: 19.0.

Official docs: [19.0](https://www.odoo.com/documentation/19.0/developer/reference/user_interface/view_architectures.html)

Part of the [views and frontend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source
root of the series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series
when none is written. The example follows `addons/website/views/website_rewrite.xml` and
`addons/point_of_sale/views/pos_payment_views.xml`, which have the same shape in both.

## When to use

A model that has no views yet, or a new form, list or search view of an existing model. For a change to a view
another module owns, use [view inheritance](view-inheritance.md); to open the views from a menu, add a
[window action and menu](actions-menus.md).

## Files

1. `library/models/library_book.py`: the model, from the `model` recipe of `odoo-backend`. Every field a view
   names must exist on it.
2. `library/models/library_author.py`: the author model with `mail.thread`, the same copy as the `inheritance`
   recipe of `odoo-backend`, shown here; only the author form needs it.
3. `library/views/library_book_views.xml`: the form, list and search views of the book, one `ir.ui.view`
   record each.
4. `library/views/library_author_views.xml`: the author form with the chatter (the same copy as the
   `inheritance` recipe of `odoo-backend`).
5. `library/__manifest__.py` `data`: the security files first, then both view files, then the file of the
   actions and menus (the `module` recipe of `odoo-backend` gives the manifest). A view needs only its model;
   the action and menu that open it come after it.

## Example

The book views name these fields of `library.book` (the `model` recipe of `odoo-backend`): `name`, `isbn`,
`author_id`, `date_published`, `pages`, `copies`, `state`, `borrower_id`, `user_id`, `company_id` and
`active`. The form and the list show `copies` with the `library_copies` widget of the [Owl recipe](owl-component.md);
building the views without that widget, drop `widget="library_copies"`: an unknown widget only logs "Missing
widget" in the browser console and falls back to the default widget of the type (15.0
`addons/web/static/src/legacy/js/views/basic/basic_view.js:87-90`, `:97-99`; 19.0
`addons/web/static/src/views/fields/field.js:140`).

`library/views/library_book_views.xml`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_book_view_form" model="ir.ui.view">
        <field name="name">library.book.form</field>
        <field name="model">library.book</field>
        <field name="arch" type="xml">
            <form string="Book">
                <header>
                    <field name="state" widget="statusbar" options="{'clickable': '1'}"/>
                </header>
                <sheet>
                    <widget name="web_ribbon" title="Archived" bg_color="text-bg-danger" invisible="active"/>
                    <div class="oe_title">
                        <h1><field name="name" placeholder="e.g. The Odyssey"/></h1>
                    </div>
                    <group>
                        <group>
                            <field name="author_id"/>
                            <field name="isbn"/>
                            <field name="date_published"/>
                            <field name="pages"/>
                        </group>
                        <group>
                            <field name="copies" widget="library_copies"/>
                            <field name="borrower_id" invisible="state != 'borrowed'" required="state == 'borrowed'"/>
                            <field name="user_id"/>
                            <field name="company_id" groups="base.group_multi_company"/>
                            <field name="active" invisible="1"/>
                        </group>
                    </group>
                </sheet>
            </form>
        </field>
    </record>

    <record id="library_book_view_list" model="ir.ui.view">
        <field name="name">library.book.list</field>
        <field name="model">library.book</field>
        <field name="arch" type="xml">
            <list string="Books" decoration-muted="state == 'lost'">
                <field name="name"/>
                <field name="author_id"/>
                <field name="isbn" optional="show"/>
                <field name="date_published" optional="hide"/>
                <field name="copies" widget="library_copies"/>
                <field name="borrower_id" column_invisible="context.get('hide_borrower')"/>
                <field name="state" widget="badge"/>
            </list>
        </field>
    </record>

    <record id="library_book_view_search" model="ir.ui.view">
        <field name="name">library.book.search</field>
        <field name="model">library.book</field>
        <field name="arch" type="xml">
            <search string="Books">
                <field name="name"/>
                <field name="isbn"/>
                <field name="author_id"/>
                <separator/>
                <filter string="Available" name="available" domain="[('state', '=', 'available')]"/>
                <filter string="Borrowed" name="borrowed" domain="[('state', '=', 'borrowed')]"/>
                <separator/>
                <filter string="Archived" name="inactive" domain="[('active', '=', False)]"/>
                <group>
                    <filter string="Author" name="group_by_author" domain="[]" context="{'group_by': 'author_id'}"/>
                    <filter string="Status" name="group_by_state" domain="[]" context="{'group_by': 'state'}"/>
                </group>
            </search>
        </field>
    </record>
</odoo>
```

`library/models/library_author.py`, the same copy as the `inheritance` recipe of `odoo-backend` (it needs `mail`
in `depends`, as the manifest has):

```python
from odoo import fields, models


class LibraryAuthor(models.Model):
    _name = 'library.author'
    _description = 'Library Author'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _inherits = {'res.partner': 'partner_id'}

    partner_id = fields.Many2one('res.partner', required=True, ondelete='cascade', index=True)
    genre = fields.Selection(
        [('fiction', 'Fiction'), ('non_fiction', 'Non-fiction'), ('poetry', 'Poetry')],
        default='fiction', tracking=True,
    )
```

`library/views/library_author_views.xml`: `name`, `email` and `phone` are the partner's the author delegates
to, `genre` the author's own:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_author_view_form" model="ir.ui.view">
        <field name="name">library.author.form</field>
        <field name="model">library.author</field>
        <field name="arch" type="xml">
            <form>
                <sheet>
                    <group>
                        <field name="name"/>
                        <field name="email"/>
                        <field name="phone"/>
                        <field name="genre"/>
                    </group>
                </sheet>
                <chatter/>
            </form>
        </field>
    </record>
</odoo>
```

How it behaves:

- The list view is `<list>` and its type is `list` (`odoo/addons/base/models/ir_ui_view.py:149`,
  `odoo/addons/base/rng/list_view.rng:24`); `tree` is not a view type any more.

- `invisible`, `readonly`, `required` and `column_invisible` hold a Python expression on the record's values,
  such as `invisible="state != 'borrowed'"` (`odoo/addons/base/models/ir_ui_view.py:34`). A view that still
  holds `attrs` or `states` is refused with "Since 17.0, the "attrs" and "states" attributes are no longer
  used." (`:495-497`).

- In a `<list>`, `column_invisible` drops the column (`addons/web/static/src/views/list/list_renderer.js:331`,
  as `addons/point_of_sale/views/pos_payment_views.xml:35` writes it); `invisible` only empties the cell of
  each record it is true for (`addons/web/static/src/views/list/list_renderer.xml:288`).

- A field an expression names is added to the view by itself when it is missing
  (`odoo/addons/base/models/ir_ui_view.py:1547-1548`).

- A model with an `active` field hides its archived records from every search, so from the list, the kanban and
  the many2one inputs, unless the domain names `active` or the context sets `active_test=False` (15.0
  `odoo/models.py:4484-4489`; 19.0 `odoo/orm/models.py:5377-5385`): a list that hides inactive records needs no
  domain, and the `Archived` filter shows them because its domain names `active`.

- The ribbon of an archived record is the `web_ribbon` widget, first inside `<sheet>`, with
  `invisible="active"` and the Bootstrap class `text-bg-danger` (`addons/lunch/views/lunch_supplier_views.xml:21`,
  `addons/web/static/src/views/widgets/ribbon/ribbon.js:71`).

- `<separator/>` splits the filters into blocks: the active filters of one block are OR-ed, the blocks AND-ed
  (15.0 `addons/web/static/src/legacy/js/control_panel/control_panel_model_extension.js:1075`, `:1140`; 19.0
  `addons/web/static/src/search/search_model.js:1627-1637`). A `group_by` filter has `domain="[]"` and the
  field in its `context`. A window action turns a filter on with
  `{'search_default_<filter name>': 1}` in its `context`, as `addons/point_of_sale/views/pos_payment_views.xml`
  does (15.0 line 62, 19.0 line 67).
- The search root takes `string` in both series (`odoo/addons/base/rng/search_view.rng:24`), although the
  19.0 view architectures page says it "takes no attributes": the source wins.

- The chatter of a `mail.thread` form is `<chatter/>` after `</sheet>`; the form compiler builds it only from
  that tag (`addons/mail/static/src/chatter/web/form_compiler.js:46-49`).

## Conventions

- Put a model's views in `views/<model>_views.xml`, one `ir.ui.view` record per view.
- Give a view the id `<model>_view_<type>` and the name `<model>.<type>`, as `library_book_view_form` and
  `library.book.form`.
- List the view files in `data` after the security files and before the file of the actions and menus.

## Mistakes

### Write the list tag of the checkout's series

Rule: a list view's root tag is `<list>`, never `<tree>`.

Why: `tree` is not a view type on this series, so a `<tree>` view is refused when the module loads.

Exceptions: none.

```xml
<tree string="Books">
    <field name="name"/>
</tree>
```

```xml
<list string="Books">
    <field name="name"/>
</list>
```

Source: `odoo/addons/base/models/ir_ui_view.py:149-156`, `:610-611`.

### Write a condition on record values the series' way

Rule: a condition on record values is a Python expression in `invisible`, `readonly`, `required` or
`column_invisible` (`invisible="state != 'borrowed'"`), never `attrs` or `states`.

Why: a view that holds `attrs` or `states` is refused since 17.0, so the module update stops.

Exceptions: none.

```xml
<field name="borrower_id" attrs="{'invisible': [('state', '!=', 'borrowed')]}"/>
```

```xml
<field name="borrower_id" invisible="state != 'borrowed'"/>
```

Source: `odoo/addons/base/models/ir_ui_view.py:495-499`.

### Hide a list column the series' way

Rule: a list column is hidden with `column_invisible`; `invisible` in a list hides the value of some records only.

Why: `invisible` in a list hides the value per record and keeps an empty column; only `column_invisible`
removes the column.

Exceptions: hiding the value of some records while keeping the column is the point.

```xml
<field name="borrower_id" invisible="context.get('hide_borrower')"/>
```

```xml
<field name="borrower_id" column_invisible="context.get('hide_borrower')"/>
```

Source: `addons/web/static/src/views/list/list_renderer.js:326-336`, `addons/web/static/src/views/list/list_renderer.xml:288`.

### Name only fields the model has

Rule: every `<field name="...">` of a view names a field of the view's model, checked with
`model-info <model> --field <name>` first.

Why: a field name that is not on the model, or a typo in one, stops the module update with "Field ... does not
exist in model".

Exceptions: none.

```xml
<field name="author"/>
```

```xml
<field name="author_id"/>
```

Source: `odoo/addons/base/models/ir_ui_view.py:1986-1988`.

### Give each filter its own name and match `search_default_` to it

Rule: every `<filter>` of a search view has a `name` no other filter of the view has, and each
`search_default_<name>` key names one of them.

Why: a `search_default_<name>` key turns on every filter whose `name` it matches, so a key that names no filter
turns nothing on, and two filters with one `name` both turn on.

Exceptions: none.

```xml
<search>
    <filter string="Available" name="state" domain="[('state', '=', 'available')]"/>
    <filter string="Borrowed" name="state" domain="[('state', '=', 'borrowed')]"/>
</search>
```

```xml
<search>
    <filter string="Available" name="available" domain="[('state', '=', 'available')]"/>
    <filter string="Borrowed" name="borrowed" domain="[('state', '=', 'borrowed')]"/>
</search>
```

Source: `addons/web/static/src/search/search_model.js:1416-1419`, `addons/web/static/src/search/search_arch_parser.js:274-279`.

### Let `active` hide archived records, not a domain

Rule: a list that hides archived records adds no `[('active', '=', True)]` to its window action or its view; the
`active` field hides them by itself.

Why: the web client joins the action's domain to the search's with AND, so the `Archived` filter
(`[('active', '=', False)]`) then finds nothing and archived books can no longer be found or restored.

Exceptions: a list that must never show archived records, such as a selection for a new loan, keeps the domain
and has no `Archived` filter.

```xml
<record id="library_book_action" model="ir.actions.act_window">
    <field name="name">Books</field>
    <field name="res_model">library.book</field>
    <field name="domain">[('active', '=', True)]</field>
</record>
```

```xml
<record id="library_book_action" model="ir.actions.act_window">
    <field name="name">Books</field>
    <field name="res_model">library.book</field>
</record>
```

Source: `odoo/orm/models.py:5377-5385`, `addons/web/static/src/search/search_model.js:1616-1618`.

## Verify

- `oasis --project <root> model-info library.book --field <name>` for each field the views name.
- `oasis --project <root> update-module --compact library <database>` loads the views; a view error stops the
  update with the view name and line.
- `oasis --project <root> view-info library.book` lists the new form, list and search views with their XML
  ids; `oasis --project <root> view-info library.author` the author form.
- `oasis --project <root> test-module --compact library` runs the module's tests, including a tour that opens
  the views (the `tours` recipe of `odoo-testing`).

## Changed from 15.0

- Example, `library/views/library_book_views.xml`: adds `bg_color="text-bg-danger"`, `invisible="active"`, `invisible="state != 'borrowed'"`, `required="state == 'borrowed'"`, `<list>`, `column_invisible="context.get('hide_borrower')"`; drops `bg_color="bg-danger"`, `attrs="{'invisible': [('active', '=', True)]}"`, `attrs="{'invisible': [('state', '!=', 'borrowed')], 'required': [('state', '=', 'borrowed')]}"`, `<tree>`, `invisible="context.get('hide_borrower')"`
- Example, `library/views/library_author_views.xml`: adds `<chatter>`; drops `class="oe_chatter"`, `<div>`, `name="message_follower_ids"`, `name="activity_ids"`, `name="message_ids"`
- Example, "The list view is `<list>`...": adds `<list>`; drops `<tree>`, `string`
- Example, "`invisible`, `readonly`, `required` and `column_invisible`...": adds `column_invisible`, `invisible="state != 'borrowed'"`, `states`; drops `states="borrowed,lost"`, `context`, `invisible="1"`
- Example, "In a `<list>`, `column_invisible` drops...": adds `<list>`; drops `<tree>`
- Example, "A field an expression names...": drops `attrs`, `state`, `active`, `"Field ... used in ... must be present in view but is missing."`
- Example, "The ribbon of an archived...": adds `invisible="active"`, `text-bg-danger`; drops `attrs`, `active`
- Example, "The chatter of a `mail.thread`...": adds `<chatter/>`; drops `<div class="oe_chatter">`, `message_follower_ids`, `activity_ids`, `message_ids`, `div`
- Rule "Write the list tag of the checkout's series": good form adds `<list>`; drops `<tree>`
- Rule "Write a condition on record values the series' way": good form adds `invisible="state != 'borrowed'"`; drops `attrs="{'invisible': [('state', '!=', 'borrowed')]}"`
- Rule "Hide a list column the series' way": good form adds `column_invisible="context.get('hide_borrower')"`; drops `invisible="context.get('hide_borrower')"`
- Rule "Name only fields the model has": only its `path:line` sources change
- Rule "Give each filter its own name and match `search_default_` to it": only its `path:line` sources change
- Rule "Let `active` hide archived records, not a domain": only its `path:line` sources change
