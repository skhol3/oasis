# Recipe: Owl field widget

Checked against: 19.0.

Official docs: [19.0](https://www.odoo.com/documentation/19.0/developer/reference/frontend/owl_components.html)

Part of the [views and frontend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source
root of the series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series
when none is written.

The example follows `addons/web/static/src/views/fields/badge/badge_field.js` and
`addons/web/static/src/views/fields/boolean_toggle/boolean_toggle_field.js`: an Owl 2 component and its entry
in `registry.category("fields")`, where the form, list and kanban views look a widget up
(`addons/web/static/src/views/fields/field.js:122-142`).

## When to use

A field needs a display or an input no core widget gives. The view then names it with `widget="<key>"`. Check
first that a core widget does not already do it (15.0 `addons/web/static/src/legacy/js/fields/`; 19.0
`addons/web/static/src/views/fields/`).

## Files

1. `library/models/library_book.py`: the integer `copies` the widget shows, from the `model` recipe of
   `odoo-backend`.
2. `library/static/src/copies_field/copies_field.js`: the component and its registration.
3. `library/static/src/copies_field/copies_field.xml`: its Owl template.
4. `library/__manifest__.py` `assets`: both files in the bundles of the series. `assets` is a manifest key of
   its own, not a `data` file.
5. `library/views/library_book_views.xml`, the same copy as the [views recipe](views.md): the form and the list
   name the widget, `<field name="copies" widget="library_copies"/>`. Building the widget alone, put that line
   in the views of `library.book` the task names; when it names none, in the one its words point to: a count
   shown in a list goes in the list, a value changed on one record in the form.
6. An add-on that shows an existing field of `library` with a new widget (here `library_member`, with
   `'depends': ['library']`): its own widget files, a view that inherits the `library` view and sets the
   field's `widget` attribute, and a model test that the inherited view sets it, the last examples below.

## Example

`library/static/src/copies_field/copies_field.js`:

```javascript
import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class CopiesField extends Component {
    static template = "library.CopiesField";
    static props = { ...standardFieldProps };

    get value() {
        return this.props.record.data[this.props.name] || 0;
    }

    async increment(delta) {
        await this.props.record.update({ [this.props.name]: Math.max(0, this.value + delta) });
    }
}

export const copiesField = {
    component: CopiesField,
    displayName: _t("Copies counter"),
    supportedTypes: ["integer"],
};

registry.category("fields").add("library_copies", copiesField);
```

`library/static/src/copies_field/copies_field.xml`, an Owl template file (root `<templates>`):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<templates xml:space="preserve">
    <t t-name="library.CopiesField">
        <div class="d-flex align-items-center gap-2">
            <button t-if="!props.readonly" type="button" class="btn btn-sm btn-secondary"
                    t-on-click="() => this.increment(-1)">-</button>
            <span t-out="value"/>
            <button t-if="!props.readonly" type="button" class="btn btn-sm btn-secondary"
                    t-on-click="() => this.increment(1)">+</button>
        </div>
    </t>
</templates>
```

`library/__manifest__.py`, the manifest of the `module` recipe of `odoo-backend` (building only this piece,
keep `assets` and drop the `data` files you do not build):

```python
{
    'name': 'Library',
    'version': '19.0.1.0.0',
    'summary': 'Books, authors and loans',
    'category': 'Services',
    'author': 'Your Company',
    'license': 'LGPL-3',
    'depends': ['mail', 'web'],
    'data': [
        'security/library_groups.xml',
        'security/ir.model.access.csv',
        'security/library_rules.xml',
        'report/library_book_templates.xml',
        'report/library_book_reports.xml',
        'wizard/library_book_borrow_wizard_views.xml',
        'views/library_book_views.xml',
        'views/library_author_views.xml',
        'views/res_partner_views.xml',
        'views/library_menus.xml',
        'data/ir_cron_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'library/static/src/**/*',
        ],
        'web.assets_tests': [
            'library/static/tests/tours/**/*',
        ],
    },
    'application': True,
    'installable': True,
}
```

`library/views/library_book_views.xml`, the same copy as the [views recipe](views.md):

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

How it behaves:

- Owl is version 2.8.4 (`addons/web/static/lib/owl/owl.js:5869`), imported from `@odoo/owl`, with
  `static template` and `static props` on the class (`addons/web/static/src/views/fields/integer/integer_field.js:9-13`).

- Registration: `registry.category("fields")` holds entries `{ component, displayName, supportedTypes,
  extractProps, ... }`, checked when they are added (`addons/web/static/src/views/fields/field.js:65-76`,
  `addons/web/static/src/core/registry.js:100-101`). An `extractProps(fieldInfo, dynamicInfo)` function in the
  entry turns view `options` into more props (`field.js:450`, as `badge_field.js:58-63` does).

- The value: the field component passes `name`, `record`, `id` and `readonly`
  (`addons/web/static/src/views/fields/standard_field_props.js:9-14`); read with
  `this.props.record.data[this.props.name]`, write with `await this.props.record.update({...})`
  (`boolean_toggle_field.js:15`). `readonly` is true when the view's modifier says so or the record is not in
  edition (`field.js:464`).

- Every file under `<module>/static/src` or `static/tests` is an ES module, with no header needed;
  `/** @odoo-module ignore **/` opts out (`odoo/tools/js_transpiler.py:713-728`).

- Templates: the XML goes in `web.assets_backend` with the JavaScript (`addons/fleet/__manifest__.py:52-55`);
  any `t-name` of the bundle is an Owl template. `t-out` escapes unless the value is `markup`.

- In a list the same component renders every cell, with `readonly` true unless the row is in edition
  (`addons/web/static/src/views/fields/field.js:464`), so the buttons stay hidden.

- A display-only widget is this component without the buttons and the method they call; a view can also set
  `readonly="1"` on the field.

- A widget of a module that extends `library` (say `library_member`) takes names of its own: its registry key
  (`library_member_badge`; `add` throws on an existing key) and its template (`library_member.MemberBadge`; a
  second template of one name throws "Template ... already exists", `addons/web/static/src/core/templates.js:166-167`).
  Its own manifest lists its files with its own paths, `'web.assets_backend': ['library_member/static/src/**/*']`;
  it imports from `library` as `@library/copies_field/copies_field` (`odoo/tools/js_transpiler.py:68-81`), and its
  view inherits the `library` one (`inherit_id` `library.library_book_view_form`, the
  [view inheritance recipe](view-inheritance.md)).

- Besides paths and globs, a bundle list takes the directives `prepend`, `before`, `after`, `replace`, `remove`
  and `include` (15.0 `odoo/addons/base/models/ir_asset.py:24-30`; 19.0 `odoo/addons/base/models/ir_asset.py:17-23`).
- The official Owl pages of both series say every Odoo version since 14 ships the same Owl; the sources do
  not (1.4.11 on 15.0, 2.8.4 on 19.0), and this recipe follows the sources.

An add-on that switches an existing field to a new widget: `library_member` shows the list's `copies` as
"1 copy" or "3 copies". First read the widgets the modules of its `depends` register, `library` included:
`grep -rnE "\.add\(['\"]" <addons path>/<module>/static/src` for each `<module>` of them.

- When one already shows what the task asks (the counter with buttons of `library_copies`, here), reuse its key:
  only the view changes, an inherited view that sets `widget` to that key, with no JavaScript, as for a core
  widget. The field registry is one for the whole web client, so a key of `library` is found from a view of
  `library_member` (15.0 `addons/web/static/src/legacy/js/views/basic/basic_view.js:87-88`; 19.0
  `addons/web/static/src/views/fields/field.js:122-142`).
- A task that says "add a widget" follows the same rule: the words ask for what the field shows, and setting
  `widget` in the view adds that widget there. Reuse the key when a registered widget shows what the task
  describes and the view the task points to does not use it yet; write a new one when none does, when the task
  names a key or a behaviour the existing one lacks, or when that view already uses it. A second registration of
  the same display is a second component to keep in step with the first, which the view would reach under
  another key of the same registry.
- First read the view the add-on would change (`grep -n 'name="copies"' <addons path>/library/views/*.xml`).
  When it already sets the widget that shows what the task asks (`library` puts `library_copies` on `copies` in
  its list and its form), an inherited view that sets the same key changes nothing: its tests pass without the
  module and no run fails before it, so the task is not done. "Add a widget" then asks for a display the field
  does not have yet. Unless the task names one, choose the plain one: the count as text, "1 copy" or
  "3 copies" (the add-on below), registered under a new key; say in your answer that you chose it because the
  view already uses `library_copies`.
- When none does (the count as text, here), the add-on registers its own widget under a key no module registers,
  `library_member_copies` (search every addons path of the checkout for it:
  `grep -rnE "\.add\(['\"]library_member_copies['\"]" <addons path>/*/static/src`; the key rule below), and leaves
  the base module's widget and its registration as they are.
- Either way, the inherited view changes only the views the task names: the task names the list, so the add-on
  inherits `library.library_book_view_list` only and the form keeps `library_copies`. An inherited view applies
  only to the view of its `inherit_id` and the views that inherit it (15.0
  `odoo/addons/base/models/ir_ui_view.py:647`; 19.0 `odoo/addons/base/models/ir_ui_view.py:756`); a second view
  takes a record of its own.
- When the task names no view, put the widget where its words point and nowhere else: "show the count in the
  list", or a value read across many records, means the list, so the add-on inherits
  `library.library_book_view_list` only; a value changed on one record means the form. The inherited view
  still changes only that view.

`addons/base_iban` does the same for `acc_number`: it registers `iban`
(`addons/base_iban/static/src/components/iban_widget/iban_widget.js:33`) and sets it from an inherited view
(`addons/base_iban/views/partner_view.xml:8-10`).

The add-on's component, `library_member/static/src/copies_text_field/copies_text_field.js`, with the singular
and the plural as two terms (a rule below):

```javascript
import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class CopiesTextField extends Component {
    static template = "library_member.CopiesTextField";
    static props = { ...standardFieldProps };

    get copiesText() {
        const copies = this.props.record.data[this.props.name] || 0;
        return copies === 1 ? _t("1 copy") : _t("%s copies", copies);
    }
}

registry.category("fields").add("library_member_copies", {
    component: CopiesTextField,
    displayName: _t("Copies as text"),
    supportedTypes: ["integer"],
});
```

Its template, `library_member/static/src/copies_text_field/copies_text_field.xml`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<templates xml:space="preserve">
    <t t-name="library_member.CopiesTextField">
        <span t-out="copiesText"/>
    </t>
</templates>
```

Its view, `library_member/views/library_book_views.xml`, listed in the add-on's `data`, with the assets of the
add-on module bullet above:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_book_view_list_library_member" model="ir.ui.view">
        <field name="name">library.book.list.library_member</field>
        <field name="model">library.book</field>
        <field name="inherit_id" ref="library.library_book_view_list"/>
        <field name="arch" type="xml">
            <xpath expr="//field[@name='copies']" position="attributes">
                <attribute name="widget">library_member_copies</attribute>
            </xpath>
        </field>
    </record>
</odoo>
```

- `position="attributes"` sets each `<attribute>` to its text, so `widget="library_member_copies"` replaces the
  parent's `library_copies` and keeps the field's other attributes (`odoo/tools/template_inheritance.py:305-311`;
  the view inheritance recipe's rule "Change attributes instead of replacing a node"). Without
  `library_member` installed, the list keeps `library_copies`.

- The `_t` of this series has no plural form; `addons/mail/static/src/discuss/core/common/thread_model_patch.js:325`
  picks one of two terms by the count the same way. Both literals reach the translation files, since every
  `_t("...")` of a `.js` file under `static/src` is extracted (`odoo/tools/translate.py:1495-1500`).

Its model test, `library_member/tests/test_library_member_views.py` (imported by `library_member/tests/__init__.py`),
reads the list of `library` as the web client gets it, with the inherited views applied, and checks the widget,
without a browser:

```python
from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryMemberViews(TransactionCase):

    def test_list_shows_copies_as_text(self):
        view = self.env.ref('library.library_book_view_list')
        arch = self.env['library.book'].get_views([(view.id, 'list')])['views']['list']['arch']
        field = etree.fromstring(arch).xpath("//field[@name='copies']")[0]
        self.assertEqual(field.get('widget'), 'library_member_copies')
```

- `get_views` returns each view with its inherited views applied under `['views'][<type>]`
  (`odoo/addons/base/models/ir_ui_view.py:2926`, `:2954-2960`, `:3051`); the list type is `list`.
  `fields_view_get` no longer exists on this series.

## Conventions

- Check that no core widget already gives the display or the input before writing one.
- Keep a widget's JavaScript and its template side by side in `static/src/<widget>/`, named after the widget.
- Name the template `<module>.<Component>`, as `library.CopiesField`.
- Reuse the widget a dependency registers when it already shows what the task asks and the view does not use it
  yet, even when the task says "add a widget"; then only the view changes. When the view already uses it, an
  add-on that sets the same key changes nothing: write a widget with a display the field lacks, the count as
  text ("1 copy", "3 copies") unless the task names another.
- Inherit only the views the task names (when it names none, the one its words point to), one inherited record
  per view.

## Mistakes

### Register an entry object, not the component class

Rule: `registry.category("fields").add` receives an object whose `component` is the class, never the class
itself.

Why: the views read the entry's `component`, which a class lacks, so every view that names the widget fails to
render; in debug mode the registry already refuses the class when the bundle loads.

Exceptions: none.

```javascript
registry.category("fields").add("library_copies", CopiesField);
```

```javascript
registry.category("fields").add("library_copies", {
    component: CopiesField,
    supportedTypes: ["integer"],
});
```

Source: `addons/web/static/src/views/fields/field.js:65-66`, `:122-142`, `:231`, `addons/web/static/src/views/fields/field.xml:6`, `addons/web/static/src/core/registry.js:14-22`.

### Prefix the widget key with the module name

Rule: a widget key starts with the name of the module that registers it (`library_copies` in `library`,
`library_member_copies` in the add-on `library_member`), never a core key such as `integer` nor a key under the
name of a module it depends on (`library_copies_text` in `library_member`), and no module of the checkout registers
it yet: search every addons path for the key before writing it,
`grep -rnE "\.add\(['\"]<key>['\"]" <addons path>/*/static/src` for each addons path of the checkout, which
must print nothing.

Why: `add` throws "Cannot add key ... it already exists" for a key such as a core widget's, unless
`{ force: true }`, which replaces it for every view; a key under `library_` from `library_member` throws the same
once `library` adds that key in a later version. The registry is one for the whole web client, so a module of the
checkout that does not depend on the add-on but registers the same key (an earlier attempt, a sibling add-on)
throws the same once both are installed: the file that registers it second fails to load, so its widget is
missing, and the web client logs "The following modules failed to load because of an error".

Exceptions: replacing the core widget is the point, with `{ force: true }`.

```javascript
registry.category("fields").add("integer", copiesField);
```

```javascript
registry.category("fields").add("library_copies", copiesField);
```

Source: `addons/web/static/src/core/registry.js:103-107`, `addons/web/static/src/module_loader.js:160`, `:227-228`.

### Load the template where the series' Owl reads it

Rule: an Owl template goes in the same bundle as its component, `web.assets_backend`, never in
`web.assets_qweb`.

Why: no bundle named `web.assets_qweb` is loaded on this series, and a bundle registers the templates of its
own `.xml` files, so a template listed there never reaches the web client and the field fails to render.

Exceptions: none.

```python
{'assets': {'web.assets_qweb': ['library/static/src/**/*.xml']}}
```

```python
{'assets': {'web.assets_backend': ['library/static/src/**/*']}}
```

Source: `odoo/addons/base/models/assetsbundle.py:27`, `:319-332`.

### Write the output directive of the series' Owl

Rule: an Owl template prints a value with `t-out`, never `t-raw`.

Why: `t-raw` is deprecated and warns at each compile; `t-out` prints the value escaped unless it is `markup`.

Exceptions: none.

```xml
<span t-raw="value"/>
```

```xml
<span t-out="value"/>
```

Source: `addons/web/static/lib/owl/owl.js:5284-5290`.

### Translate the text, then put the value in

Rule: `_t` receives a literal term with a `%s` placeholder and the values after it, as `_t("%s copies", count)`.

Why: a term built with the value (`` _t(`${count} copies`) ``) is never found among the translations.

Exceptions: none.

```javascript
import { _t } from "@web/core/l10n/translation";
const text = _t(`${count} copies`);
```

```javascript
import { _t } from "@web/core/l10n/translation";
const text = _t("%s copies", count);
```

Source: `addons/web/static/src/core/l10n/translation.js:95`.

### Translate a singular and a plural as two terms

Rule: a text that counts is two literal terms picked by the count, `"1 copy"` when it is 1 and `"%s copies"`
with the count otherwise, never one term with a plural ending added in code.

Why: `_t` has no plural form, so an ending added in code stays English in every language, and a term built
with it is never found among the translations.

Exceptions: none.

```javascript
const text = _t("%s copy", count) + (count === 1 ? "" : "s");
```

```javascript
const text = count === 1 ? _t("1 copy") : _t("%s copies", count);
```

Source: `addons/web/static/src/core/l10n/translation.js:95`, `addons/mail/static/src/discuss/core/common/thread_model_patch.js:325`, `odoo/tools/translate.py:1495-1500`.

### Read and write the value through the series' field API

Rule: a field component writes its value with `this.props.record.update({ [this.props.name]: value })`, never
with `_setValue`.

Why: `_setValue`, `value` and `mode` belong to the legacy `AbstractFieldOwl`, which no longer exists; a field
component writes through its record.

Exceptions: none.

```javascript
this._setValue(this.value + 1);
```

```javascript
this.props.record.update({ [this.props.name]: this.value + 1 });
```

Source: `addons/web/static/src/model/relational_model/record.js:311-316`.

## Verify

- `node --input-type=module --check < library/static/src/copies_field/copies_field.js` catches syntax errors
  before Odoo runs, with no copy of the file: the file uses `import`, so node reads it from stdin as an ES
  module; it exits 1 and prints the `SyntaxError` on an error.

- `oasis --project <root> test-module --compact library` installs the module on a disposable database with
  its manifest and the views that name the widget, then runs its tests (a new module has no database to
  update); a tour that opens the list and the form proves the widget renders (the `tours` recipe of
  `odoo-testing`), since a missing widget or template, or a list that fails on the widget, shows only when a
  view loads it. In the list, the tour finds the widget's cell by `.o_data_cell .o_field_widget[name=copies]`
  and a read-only cell without a widget by `.o_data_cell[name=<field>]`, which has no `.o_field_widget`
  inside (15.0 `addons/web/static/src/legacy/js/views/list/list_renderer.js:562-564`, `:584`; 19.0
  `addons/web/static/src/views/list/list_renderer.xml:290-300`).
- `oasis --project <root> view-info library.book` confirms which views name `widget="library_copies"`.
- For the add-on, `oasis --project <root> test-module --compact library_member` installs it on top of `library`;
  its inherited list view fails the install when the parent has no `copies` field. A tour step on the add-on
  widget's text adapts `library_book_copies_tour` of the `tours` recipe of `odoo-testing` (the widget cell is the
  same `.o_field_widget[name=copies]`; only the text it waits for changes):
  `.o_data_row:has(.o_data_cell[name=name]:contains(Hyperion)) .o_field_widget[name=copies]:contains("3 copies")`.
  The tour goes in the add-on's own files, with its own tour name and start URL, as that recipe's add-on tour
  does.

## Changed from 15.0

- Introduction: adds `addons/web/static/src/views/fields/badge/badge_field.js`, `addons/web/static/src/views/fields/boolean_toggle/boolean_toggle_field.js`; drops `addons/account/static/src/js/account_resequence_field.js`, `addons/account/static/src/xml/account_resequence.xml`, `web.field_registry`, `web.field_registry_owl`, `web.AbstractFieldOwl`
- Example, `library/static/src/copies_field/copies_field.js`: adds `import { Component } from "@odoo/owl";`, `import { _t } from "@web/core/l10n/translation";`, `import { registry } from "@web/core/registry";`, `import { standardFieldProps } from "@web/views/fields/standard_field_props";`, `"library.CopiesField"`, `this.props.record.data`, `this.props.name`, `this.props.record.update`, `_t`, `"integer"`, `"fields"`, `"library_copies"`, `registry.category`; drops `'library.CopiesField'`, `odoo.define`, `'web.AbstractFieldOwl'`, `'web.field_registry_owl'`, `this._setValue`, `this.copies`, `CopiesField.template`, `'integer'`, `CopiesField.supportedFieldTypes`, `CopiesField.description`, `'library_copies'`, `fieldRegistryOwl.add`
- Example, `library/static/src/copies_field/copies_field.xml`: adds `class="d-flex align-items-center gap-2"`, `t-if="!props.readonly"`, `t-on-click="() => this.increment(-1)"`, `t-out="value"`, `t-on-click="() => this.increment(1)"`; drops `owl="1"`, `class="d-flex align-items-center"`, `t-if="mode === 'edit'"`, `t-on-click="increment(-1)"`, `class="mx-2"`, `t-esc="copies"`, `t-on-click="increment(1)"`
- Example, `library/__manifest__.py`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`, `'web.assets_qweb'`
- Example, `library/views/library_book_views.xml`: adds `bg_color="text-bg-danger"`, `invisible="active"`, `invisible="state != 'borrowed'"`, `required="state == 'borrowed'"`, `<list>`, `column_invisible="context.get('hide_borrower')"`; drops `bg_color="bg-danger"`, `attrs="{'invisible': [('active', '=', True)]}"`, `attrs="{'invisible': [('state', '!=', 'borrowed')], 'required': [('state', '=', 'borrowed')]}"`, `<tree>`, `invisible="context.get('hide_borrower')"`
- Example, "Owl is version 2.8.4 (`addons/web/static/lib/owl/owl.js:5869`),...": adds `static template`, `static props`; drops `owl`, `const { Component } = owl;`, `owl.hooks`, `CopiesField.template = '...'`
- Example, "Registration: `registry.category("fields")` holds entries `{ component, displayName, supportedTypes, extractProps, ... }`,...": adds `registry.category("fields")`, `{ component, displayName, supportedTypes, extractProps, ... }`, `extractProps(fieldInfo, dynamicInfo)`, `options`; drops `odoo.define`, `require`, `web.AbstractFieldOwl`, `web.field_registry_owl`, `web.field_registry`
- Example, "The value: the field component...": adds `name`, `record`, `id`, `readonly`, `this.props.record.data[this.props.name]`, `await this.props.record.update({...})`; drops `this.value`, `record.data[name]`, `this._setValue(value)`, `this.mode`, `'edit'`, `'readonly'`, `String(...)`
- Example, "Every file under `<module>/static/src` or...": adds `<module>/static/src`, `static/tests`, `/** @odoo-module ignore **/`; drops `import`, `export`, `/** @odoo-module **/`, `odoo.define`
- Example, "Templates: the XML goes in...": adds `t-name`, `markup`; drops `web.assets_qweb`, `owl="1"`, `<templates>`, `t-esc`, `t-raw`, `t-on-click="increment(-1)"`
- Example, "In a list the same...": adds `readonly`; drops `label`, `noLabel`
- Example, "A widget of a module...": adds `add`, `'web.assets_backend': ['library_member/static/src/**/*']`, `@library/copies_field/copies_field`, `"Template ... already exists"`; drops `odoo.define`, `'web.assets_backend': ['library_member/static/src/**/*.js']`, `'web.assets_qweb': ['library_member/static/src/**/*.xml']`, `"Template ... already defined"`, `"Service ... already defined"`
- Example, "`addons/base_iban` does the same for...": only its `path:line` sources change
- Example, `import { Component } from...`: adds `import { Component } from "@odoo/owl";`, `import { _t } from "@web/core/l10n/translation";`, `import { registry } from "@web/core/registry";`, `import { standardFieldProps } from "@web/views/fields/standard_field_props";`, `"library_member.CopiesTextField"`, `this.props.record.data`, `this.props.name`, `"fields"`, `"library_member_copies"`, `registry.category`, `"integer"`; drops `'library_member.CopiesTextField'`, `odoo.define`, `'web.AbstractFieldOwl'`, `'web.core'`, `'web.field_registry_owl'`, `this.value`, `_.str.sprintf`, `CopiesTextField.template`, `'integer'`, `CopiesTextField.supportedFieldTypes`, `'library_member_copies'`, `fieldRegistryOwl.add`
- Example, `<t t-name="library_member.CopiesTextField"> <span t-out="copiesText"/>`: adds `t-out="copiesText"`; drops `owl="1"`, `t-esc="copiesText"`
- Example, "`position="attributes"` sets each `<attribute>` to...": only its `path:line` sources change
- Example, "The `_t` of this series...": only its `path:line` sources change
- Example, `from lxml import etree from...`: adds `'list'`, `'views'`, `view.id`; drops `view_type='tree'`
- Example, "`get_views` returns each view with...": adds `['views'][<type>]`, `list`; drops `tree`
- Rule "Register an entry object, not the component class" (was "Register a form widget in the legacy Owl registry"): good form adds `"fields"`, `"library_copies"`, `registry.category`, `"integer"`; drops `'library.CopiesField'`, `odoo.define`, `'web.AbstractFieldOwl'`, `'web.field_registry_owl'`, `CopiesField`, `CopiesField.template`, `'library_copies'`, `fieldRegistryOwl.add`
- Rule "Prefix the widget key with the module name": good form adds `"fields"`, `"library_copies"`, `registry.category`; drops `'library_copies'`, `fieldRegistryOwl.add`
- Rule "Load the template where the series' Owl reads it": good form adds `'assets'`, `'web.assets_backend'`; drops `t-name="library.CopiesField"`, `owl="1"`, `<t>`, `t-esc="copies"`, `<span>`
- Rule "Write the output directive of the series' Owl": good form adds `t-out="value"`; drops `t-esc="copies"`
- Rule "Name no getter `label` or `noLabel` on a widget class": removed
- Rule "Translate the text, then put the value in": good form adds `import { _t } from "@web/core/l10n/translation";`; drops `'web.core'`, `_.str.sprintf`
- Rule "Translate a singular and a plural as two terms": good form drops `_.str.sprintf`
- Rule "Read and write the value through the series' field API": good form adds `this.props.record.update`, `this.props.name`, `this.value`; drops `this._setValue`, `this.copies`
- Verify: adds `node --input-type=module --check < library/static/src/copies_field/copies_field.js`, `import`, `SyntaxError`; drops `node --check library/static/src/copies_field/copies_field.js`, `odoo.define`
