# Recipe: Owl field widget

Checked against: every series.

Official docs: 15.0=https://www.odoo.com/documentation/15.0/developer/reference/frontend/owl_components.html, 19.0=https://www.odoo.com/documentation/19.0/developer/reference/frontend/owl_components.html

Part of the [views and frontend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source
root of the series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series
when none is written.

<!-- since=15.0 id=intro -->
The example follows `addons/account/static/src/js/account_resequence_field.js` and its template
`addons/account/static/src/xml/account_resequence.xml`: on this series the form, list and kanban views are the
legacy ones, and they find a widget only in the legacy registries `web.field_registry` and
`web.field_registry_owl` (`addons/web/static/src/legacy/js/views/basic/basic_view.js:82-99`). The newer
`registry.category("fields")` exists (`addons/web/static/src/fields/fields.js:10`), but these views never read
it, so the widget is an Owl 1 class extending `web.AbstractFieldOwl`, registered in `web.field_registry_owl`.
<!-- end -->

<!-- since=19.0 id=intro -->
The example follows `addons/web/static/src/views/fields/badge/badge_field.js` and
`addons/web/static/src/views/fields/boolean_toggle/boolean_toggle_field.js`: an Owl 2 component and its entry
in `registry.category("fields")`, where the form, list and kanban views look a widget up
(`addons/web/static/src/views/fields/field.js:122-142`).
<!-- end -->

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

```javascript id=component since=15.0
odoo.define('library.CopiesField', function (require) {
"use strict";

const AbstractFieldOwl = require('web.AbstractFieldOwl');
const fieldRegistryOwl = require('web.field_registry_owl');

class CopiesField extends AbstractFieldOwl {
    get copies() {
        return this.value || 0;
    }

    increment(delta) {
        // the legacy parser reads text, as an input gives it
        return this._setValue(String(Math.max(0, this.copies + delta)));
    }
}
CopiesField.template = 'library.CopiesField';
CopiesField.supportedFieldTypes = ['integer'];
CopiesField.description = 'Copies counter';

fieldRegistryOwl.add('library_copies', CopiesField);

return CopiesField;
});
```

```javascript id=component since=19.0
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

```xml id=template since=15.0
<?xml version="1.0" encoding="UTF-8"?>
<templates xml:space="preserve">
    <t t-name="library.CopiesField" owl="1">
        <div class="d-flex align-items-center">
            <button t-if="mode === 'edit'" type="button" class="btn btn-sm btn-secondary"
                    t-on-click="increment(-1)">-</button>
            <span class="mx-2" t-esc="copies"/>
            <button t-if="mode === 'edit'" type="button" class="btn btn-sm btn-secondary"
                    t-on-click="increment(1)">+</button>
        </div>
    </t>
</templates>
```

```xml id=template since=19.0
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

```python id=manifest since=15.0
{
    'name': 'Library',
    'version': '15.0.1.0.0',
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
            'library/static/src/**/*.js',
        ],
        'web.assets_qweb': [
            'library/static/src/**/*.xml',
        ],
        'web.assets_tests': [
            'library/static/tests/tours/**/*',
        ],
    },
    'application': True,
    'installable': True,
}
```

```python id=manifest since=19.0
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

```xml id=book-views since=15.0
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
                    <widget name="web_ribbon" title="Archived" bg_color="bg-danger" attrs="{'invisible': [('active', '=', True)]}"/>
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
                            <field name="borrower_id"
                                   attrs="{'invisible': [('state', '!=', 'borrowed')], 'required': [('state', '=', 'borrowed')]}"/>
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
            <tree string="Books" decoration-muted="state == 'lost'">
                <field name="name"/>
                <field name="author_id"/>
                <field name="isbn" optional="show"/>
                <field name="date_published" optional="hide"/>
                <field name="copies" widget="library_copies"/>
                <field name="borrower_id" invisible="context.get('hide_borrower')"/>
                <field name="state" widget="badge"/>
            </tree>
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

```xml id=book-views since=19.0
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

<!-- since=15.0 id=owl-version -->
- Owl is version 1.4.11 (`addons/web/static/lib/owl/owl.js:5604`), the global `owl`: no `@odoo/owl` import;
  `const { Component } = owl;` and hooks from `owl.hooks` when a component needs them. The class gets its
  template and types as properties after it, `CopiesField.template = '...'`, as core does
  (`addons/account/static/src/js/account_resequence_field.js:27`).
<!-- end -->

<!-- since=19.0 id=owl-version -->
- Owl is version 2.8.4 (`addons/web/static/lib/owl/owl.js:5869`), imported from `@odoo/owl`, with
  `static template` and `static props` on the class (`addons/web/static/src/views/fields/integer/integer_field.js:9-13`).
<!-- end -->

<!-- since=15.0 id=registration -->
- Registration: the file is an `odoo.define` module that `require`s `web.AbstractFieldOwl` and
  `web.field_registry_owl`, so it runs after them, and adds the class itself under its key; the registry
  accepts only an Owl component class (`addons/web/static/src/legacy/js/fields/field_registry_owl.js:6-9`).
  The form looks the key up in `web.field_registry` first, then in `web.field_registry_owl`
  (`addons/web/static/src/legacy/js/views/basic/basic_view.js:87-88`).
<!-- end -->

<!-- since=19.0 id=registration -->
- Registration: `registry.category("fields")` holds entries `{ component, displayName, supportedTypes,
  extractProps, ... }`, checked when they are added (`addons/web/static/src/views/fields/field.js:65-76`,
  `addons/web/static/src/core/registry.js:100-101`). An `extractProps(fieldInfo, dynamicInfo)` function in the
  entry turns view `options` into more props (`field.js:450`, as `badge_field.js:58-63` does).
<!-- end -->

<!-- since=15.0 id=value-api -->
- The value: `this.value` reads `record.data[name]` (`addons/web/static/src/legacy/js/fields/abstract_field_owl.js:331-333`),
  `this._setValue(value)` parses it with the parser of the field type and notifies the view (`:527-529`,
  `:550`), and `this.mode` is `'edit'` or `'readonly'` (`:228-230`). The integer parser reads text and fails on
  a number (`addons/web/static/src/legacy/js/fields/field_utils.js:565-574`), hence `String(...)`. A form opens
  in read mode on this series, so the buttons show only after Edit.
<!-- end -->

<!-- since=19.0 id=value-api -->
- The value: the field component passes `name`, `record`, `id` and `readonly`
  (`addons/web/static/src/views/fields/standard_field_props.js:9-14`); read with
  `this.props.record.data[this.props.name]`, write with `await this.props.record.update({...})`
  (`boolean_toggle_field.js:15`). `readonly` is true when the view's modifier says so or the record is not in
  edition (`field.js:464`).
<!-- end -->

<!-- since=15.0 id=modules -->
- A file is an ES module (`import`/`export`) only when its first comment is `/** @odoo-module **/`
  (`odoo/tools/js_transpiler.py:585-594`); without it, the file is plain JavaScript, here an `odoo.define`
  module.
<!-- end -->

<!-- since=19.0 id=modules -->
- Every file under `<module>/static/src` or `static/tests` is an ES module, with no header needed;
  `/** @odoo-module ignore **/` opts out (`odoo/tools/js_transpiler.py:713-728`).
<!-- end -->

<!-- since=15.0 id=template-bundle -->
- Templates: the XML goes in `web.assets_qweb`, the JavaScript in `web.assets_backend`
  (`addons/web/__manifest__.py:41`). That bundle feeds both the legacy QWeb and Owl; only a template that
  carries `owl="1"` and sits directly under `<templates>` reaches Owl
  (`addons/web/static/src/legacy/js/core/session.js:239-246`, `addons/account/static/src/xml/account_resequence.xml:17`).
  Owl 1 prints with `t-esc` (escaped) or `t-raw`, and has no `t-out` (`addons/web/static/lib/owl/owl.js:2316`,
  `:2325`); `t-on-click="increment(-1)"` calls the method with its arguments, as
  `addons/web/static/src/legacy/xml/base.xml:324` does.
<!-- end -->

<!-- since=19.0 id=template-bundle -->
- Templates: the XML goes in `web.assets_backend` with the JavaScript (`addons/fleet/__manifest__.py:52-55`);
  any `t-name` of the bundle is an Owl template. `t-out` escapes unless the value is `markup`.
<!-- end -->

<!-- since=15.0 id=list-cell -->
- In a list the same class renders every cell in read mode (`addons/web/static/src/legacy/js/views/list/list_renderer.js:973`,
  wrapped as in a form by `addons/web/static/src/legacy/js/views/basic/basic_renderer.js:748`), so the buttons stay
  hidden. The list builds the column header from the class: it reads `label` and `noLabel` on its prototype
  (`list_renderer.js:929-932`), so the class names no getter so (a rule below).
<!-- end -->

<!-- since=19.0 id=list-cell -->
- In a list the same component renders every cell, with `readonly` true unless the row is in edition
  (`addons/web/static/src/views/fields/field.js:464`), so the buttons stay hidden.
<!-- end -->

- A display-only widget is this component without the buttons and the method they call; a view can also set
  `readonly="1"` on the field.

<!-- since=15.0 id=extension-module -->
- A widget of a module that extends `library` (say `library_member`) takes names of its own: its registry key
  (`library_member_badge`; the legacy registry replaces a key silently), its template
  (`library_member.MemberBadge`; Owl throws "Template ... already defined", `addons/web/static/lib/owl/owl.js:1657-1658`)
  and its `odoo.define` module (`library_member.MemberBadge`; "Service ... already defined",
  `addons/web/static/src/boot.js:146`). Its own manifest lists its files with its own paths,
  `'web.assets_backend': ['library_member/static/src/**/*.js']` and
  `'web.assets_qweb': ['library_member/static/src/**/*.xml']`, and its view inherits the `library` one
  (`inherit_id` `library.library_book_view_form`, the [view inheritance recipe](view-inheritance.md)).
<!-- end -->

<!-- since=19.0 id=extension-module -->
- A widget of a module that extends `library` (say `library_member`) takes names of its own: its registry key
  (`library_member_badge`; `add` throws on an existing key) and its template (`library_member.MemberBadge`; a
  second template of one name throws "Template ... already exists", `addons/web/static/src/core/templates.js:166-167`).
  Its own manifest lists its files with its own paths, `'web.assets_backend': ['library_member/static/src/**/*']`;
  it imports from `library` as `@library/copies_field/copies_field` (`odoo/tools/js_transpiler.py:68-81`), and its
  view inherits the `library` one (`inherit_id` `library.library_book_view_form`, the
  [view inheritance recipe](view-inheritance.md)).
<!-- end -->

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

<!-- since=15.0 id=addon-widget-source -->
`addons/base_iban` does the same for `acc_number`: it registers `iban`
(`addons/base_iban/static/src/js/iban_widget.js:126`) and sets it from an inherited view
(`addons/base_iban/views/partner_view.xml:8-10`).
<!-- end -->

<!-- since=19.0 id=addon-widget-source -->
`addons/base_iban` does the same for `acc_number`: it registers `iban`
(`addons/base_iban/static/src/components/iban_widget/iban_widget.js:33`) and sets it from an inherited view
(`addons/base_iban/views/partner_view.xml:8-10`).
<!-- end -->

The add-on's component, `library_member/static/src/copies_text_field/copies_text_field.js`, with the singular
and the plural as two terms (a rule below):

```javascript id=addon-component since=15.0
odoo.define('library_member.CopiesTextField', function (require) {
"use strict";

const AbstractFieldOwl = require('web.AbstractFieldOwl');
const { _t } = require('web.core');
const fieldRegistryOwl = require('web.field_registry_owl');

class CopiesTextField extends AbstractFieldOwl {
    get copiesText() {
        const copies = this.value || 0;
        return copies === 1 ? _t("1 copy") : _.str.sprintf(_t("%s copies"), copies);
    }
}
CopiesTextField.template = 'library_member.CopiesTextField';
CopiesTextField.supportedFieldTypes = ['integer'];

fieldRegistryOwl.add('library_member_copies', CopiesTextField);

return CopiesTextField;
});
```

```javascript id=addon-component since=19.0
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

```xml id=addon-template since=15.0
<?xml version="1.0" encoding="UTF-8"?>
<templates xml:space="preserve">
    <t t-name="library_member.CopiesTextField" owl="1">
        <span t-esc="copiesText"/>
    </t>
</templates>
```

```xml id=addon-template since=19.0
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

<!-- since=15.0 id=addon-attributes -->
- `position="attributes"` sets each `<attribute>` to its text, so `widget="library_member_copies"` replaces the
  parent's `library_copies` and keeps the field's other attributes (`odoo/tools/template_inheritance.py:195-217`;
  the view inheritance recipe's rule "Change attributes instead of replacing a node"). Without
  `library_member` installed, the list keeps `library_copies`.
<!-- end -->

<!-- since=19.0 id=addon-attributes -->
- `position="attributes"` sets each `<attribute>` to its text, so `widget="library_member_copies"` replaces the
  parent's `library_copies` and keeps the field's other attributes (`odoo/tools/template_inheritance.py:305-311`;
  the view inheritance recipe's rule "Change attributes instead of replacing a node"). Without
  `library_member` installed, the list keeps `library_copies`.
<!-- end -->

<!-- since=15.0 id=addon-plural -->
- The `_t` of this series has no plural form; `addons/web/static/src/legacy/js/fields/basic_fields.js:1204-1206`
  picks one of two terms by the count the same way. Both literals reach the translation files, since every
  `_t("...")` of a `.js` file under `static/src` is extracted (`odoo/tools/translate.py:1144-1149`).
<!-- end -->

<!-- since=19.0 id=addon-plural -->
- The `_t` of this series has no plural form; `addons/mail/static/src/discuss/core/common/thread_model_patch.js:325`
  picks one of two terms by the count the same way. Both literals reach the translation files, since every
  `_t("...")` of a `.js` file under `static/src` is extracted (`odoo/tools/translate.py:1495-1500`).
<!-- end -->

Its model test, `library_member/tests/test_library_member_views.py` (imported by `library_member/tests/__init__.py`),
reads the list of `library` as the web client gets it, with the inherited views applied, and checks the widget,
without a browser:

```python id=addon-view-test since=15.0
from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryMemberViews(TransactionCase):

    def test_list_shows_copies_as_text(self):
        view = self.env.ref('library.library_book_view_list')
        arch = self.env['library.book'].fields_view_get(view_id=view.id, view_type='tree')['arch']
        field = etree.fromstring(arch).xpath("//field[@name='copies']")[0]
        self.assertEqual(field.get('widget'), 'library_member_copies')
```

```python id=addon-view-test since=19.0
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

<!-- since=15.0 id=addon-view-test-method -->
- `fields_view_get` returns the view with its inherited views applied (`odoo/models.py:1704`, `:1684-1686`); the
  list type is `tree`. `get_views` does not exist on this series.
<!-- end -->

<!-- since=19.0 id=addon-view-test-method -->
- `get_views` returns each view with its inherited views applied under `['views'][<type>]`
  (`odoo/addons/base/models/ir_ui_view.py:2926`, `:2954-2960`, `:3051`); the list type is `list`.
  `fields_view_get` no longer exists on this series.
<!-- end -->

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

<!-- since=15.0 id=registry-rule -->
### Register a form widget in the legacy Owl registry

Rule: a field widget for the form, list and kanban views is added to `web.field_registry_owl`, never to
`registry.category("fields")`.

Why: the legacy form, list and kanban views never read `registry.category("fields")`, so a widget added there
logs "Missing widget" and the field falls back to the widget of its type.

Exceptions: none.

```javascript
/** @odoo-module **/
import { registry } from "@web/core/registry";

const { Component } = owl;

class CopiesField extends Component {}
CopiesField.template = 'library.CopiesField';

registry.category("fields").add("library_copies", CopiesField);
```

```javascript
odoo.define('library.CopiesField', function (require) {
"use strict";

const AbstractFieldOwl = require('web.AbstractFieldOwl');
const fieldRegistryOwl = require('web.field_registry_owl');

class CopiesField extends AbstractFieldOwl {}
CopiesField.template = 'library.CopiesField';

fieldRegistryOwl.add('library_copies', CopiesField);
});
```

Source: `addons/web/static/src/legacy/js/views/basic/basic_view.js:86-99`.
<!-- end -->

<!-- since=19.0 id=registry-rule -->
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
<!-- end -->

### Prefix the widget key with the module name

Rule: a widget key starts with the name of the module that registers it (`library_copies` in `library`,
`library_member_copies` in the add-on `library_member`), never a core key such as `integer` nor a key under the
name of a module it depends on (`library_copies_text` in `library_member`), and no module of the checkout registers
it yet: search every addons path for the key before writing it,
`grep -rnE "\.add\(['\"]<key>['\"]" <addons path>/*/static/src` for each addons path of the checkout, which
must print nothing.

<!-- since=15.0 id=key-rule -->
Why: the legacy registry replaces an existing key without a word, so a key such as `integer` swaps the core
widget for every view, and a key under `library_` from `library_member` swaps the widget `library` adds under it
in a later version. The registry is one for the whole web client, so a module of the checkout that does not depend
on the add-on but registers the same key (an earlier attempt, a sibling add-on) swaps one widget for the other in
every view once both are installed, the one whose file loads last winning.

Exceptions: replacing the core widget is the point.

```javascript
fieldRegistryOwl.add('integer', CopiesField);
```

```javascript
fieldRegistryOwl.add('library_copies', CopiesField);
```

Source: `addons/web/static/src/legacy/js/core/registry.js:52-58`.
<!-- end -->

<!-- since=19.0 id=key-rule -->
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
<!-- end -->

### Load the template where the series' Owl reads it

<!-- since=15.0 id=template-rule -->
Rule: an Owl template goes in `web.assets_qweb`, as a direct child of `<templates>` with `owl="1"`.

Why: a template without `owl="1"`, or nested below another element, goes to the legacy QWeb only, and the field
fails to render with "Template library.CopiesField does not exist".

Exceptions: a template for a legacy widget, not an Owl component.

```xml
<templates>
    <t t-name="library.CopiesField">
        <span t-esc="copies"/>
    </t>
</templates>
```

```xml
<templates>
    <t t-name="library.CopiesField" owl="1">
        <span t-esc="copies"/>
    </t>
</templates>
```

Source: `addons/web/static/src/core/assets.js:153-159`, `addons/web/static/lib/owl/owl.js:1714`.
<!-- end -->

<!-- since=19.0 id=template-rule -->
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
<!-- end -->

### Write the output directive of the series' Owl

<!-- since=15.0 id=output-rule -->
Rule: an Owl template prints a value with `t-esc`, never `t-out`.

Why: Owl 1 has no `t-out` directive, so the template fails to compile with "Unknown QWeb directive: 't-out'"
and the field does not render.

Exceptions: none.

```xml
<span t-out="copies"/>
```

```xml
<span t-esc="copies"/>
```

Source: `addons/web/static/lib/owl/owl.js:1867-1871`, `:2312-2329`.
<!-- end -->

<!-- since=19.0 id=output-rule -->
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
<!-- end -->

<!-- since=15.0 id=label-rule -->
### Name no getter `label` or `noLabel` on a widget class

Rule: a widget class defines no getter named `label` or `noLabel`; a getter for a text has another name, such as
`copiesLabel`.

Why: the list reads `label` and `noLabel` on the widget's prototype to build the column header, so a getter of
that name runs without a record, throws, and the whole list fails to render; the form never reads them, so the
widget seems to work.

Exceptions: none.

```javascript
class CopiesField extends AbstractFieldOwl {
    get label() {
        return `${this.value || 0} copies`;
    }
}
```

```javascript
class CopiesField extends AbstractFieldOwl {
    get copiesLabel() {
        return `${this.value || 0} copies`;
    }
}
```

Source: `addons/web/static/src/legacy/js/views/list/list_renderer.js:929-932`, `addons/web/static/src/legacy/js/fields/abstract_field_owl.js:276-277`, `:331-332`.
<!-- end -->

<!-- since=19.0 id=label-rule -->
<!-- end -->

### Translate the text, then put the value in

<!-- since=15.0 id=translate-rule -->
Rule: `_t` receives a literal term with a `%s` placeholder, and `_.str.sprintf` puts the value in after the
translation.

Why: the `_t` of this series takes one argument, so `_t("%s copies", n)` shows `%s copies`, and a term built
with the value is never found among the translations.

Exceptions: none.

```javascript
const { _t } = require('web.core');
const text = _t(`${count} copies`);
```

```javascript
const { _t } = require('web.core');
const text = _.str.sprintf(_t("%s copies"), count);
```

Source: `addons/web/static/src/legacy/js/core/translation.js:41-46`.
<!-- end -->

<!-- since=19.0 id=translate-rule -->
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
<!-- end -->

### Translate a singular and a plural as two terms

Rule: a text that counts is two literal terms picked by the count, `"1 copy"` when it is 1 and `"%s copies"`
with the count otherwise, never one term with a plural ending added in code.

Why: `_t` has no plural form, so an ending added in code stays English in every language, and a term built
with it is never found among the translations.

Exceptions: none.

<!-- since=15.0 id=plural-rule -->
```javascript
const text = _.str.sprintf(_t("%s copy"), count) + (count === 1 ? "" : "s");
```

```javascript
const text = count === 1 ? _t("1 copy") : _.str.sprintf(_t("%s copies"), count);
```

Source: `addons/web/static/src/legacy/js/core/translation.js:41-46`, `addons/web/static/src/legacy/js/fields/basic_fields.js:1204-1206`, `odoo/tools/translate.py:1144-1149`.
<!-- end -->

<!-- since=19.0 id=plural-rule -->
```javascript
const text = _t("%s copy", count) + (count === 1 ? "" : "s");
```

```javascript
const text = count === 1 ? _t("1 copy") : _t("%s copies", count);
```

Source: `addons/web/static/src/core/l10n/translation.js:95`, `addons/mail/static/src/discuss/core/common/thread_model_patch.js:325`, `odoo/tools/translate.py:1495-1500`.
<!-- end -->

### Read and write the value through the series' field API

<!-- since=15.0 id=value-rule -->
Rule: a legacy field component changes its value with `this._setValue(text)`, never with
`this.props.record.update`.

Why: a legacy field component has no `props.record.update`; it changes its value with `_setValue`, which
parses text.

Exceptions: none.

```javascript
this.props.record.update({ [this.props.name]: this.copies + 1 });
```

```javascript
this._setValue(String(this.copies + 1));
```

Source: `addons/web/static/src/legacy/js/fields/abstract_field_owl.js:550-560`.
<!-- end -->

<!-- since=19.0 id=value-rule -->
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
<!-- end -->

## Verify

<!-- since=15.0 id=syntax-check -->
- `node --check library/static/src/copies_field/copies_field.js` catches syntax errors before Odoo runs (an
  `odoo.define` file is plain JavaScript).
<!-- end -->

<!-- since=19.0 id=syntax-check -->
- `node --input-type=module --check < library/static/src/copies_field/copies_field.js` catches syntax errors
  before Odoo runs, with no copy of the file: the file uses `import`, so node reads it from stdin as an ES
  module; it exits 1 and prints the `SyntaxError` on an error.
<!-- end -->

- `oasis --project <root> test-module --compact library` installs the module on a disposable database with
  its manifest and the views that name the widget, then runs its tests (a new module has no database to
  update); a tour that opens the list and the form proves the widget renders (the `tours` recipe of
  `odoo-testing`), since a missing widget or template, or a list that fails on the widget, shows only when a
  view loads it. In the list, the tour finds the widget's cell by `.o_data_cell .o_field_widget[name=copies]`
  and a read-only cell without a widget by `.o_data_cell[name=<field>]`, which has no `.o_field_widget`
  inside (15.0 `addons/web/static/src/legacy/js/views/list/list_renderer.js:562-564`, `:584`; 19.0
  `addons/web/static/src/views/list/list_renderer.xml:290-300`).
<!-- since=19.0 id=unknown-widget -->
- A `widget` key no module registers fails nothing: the web client only logs
  `Missing widget: <key> for field of type <type>` in the browser console and the field falls back to its default
  widget, the one of its type
  (`addons/web/static/src/views/fields/field.js:140`, `:142`). The install and a tour that only finds the cell
  pass with a wrong key; a step that waits for what the widget itself shows catches it.
<!-- end -->
- `oasis --project <root> view-info library.book` confirms which views name `widget="library_copies"`.
- For the add-on, `oasis --project <root> test-module --compact library_member` installs it on top of `library`;
  its inherited list view fails the install when the parent has no `copies` field. A tour step on the add-on
  widget's text adapts `library_book_copies_tour` of the `tours` recipe of `odoo-testing` (the widget cell is the
  same `.o_field_widget[name=copies]`; only the text it waits for changes):
  `.o_data_row:has(.o_data_cell[name=name]:contains(Hyperion)) .o_field_widget[name=copies]:contains("3 copies")`.
  The tour goes in the add-on's own files, with its own tour name and start URL, as that recipe's add-on tour
  does.
