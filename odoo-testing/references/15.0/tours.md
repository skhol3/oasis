# Recipe: a web tour run by an HttpCase

Checked against: 15.0.

Official docs: [15.0](https://www.odoo.com/documentation/15.0/developer/reference/backend/testing.html#integration-testing)

Part of the [testing skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written.

## When to use

A test of a flow through the web client: open an action, fill a form, save, and check the result. Use a
[model test](model-tests.md) for logic that needs no browser; it is faster and more precise.

The example creates a `library.book` of the `library` module the recipes build through the web client. It
needs, from `odoo-backend` (`references/<series>/` of that skill), `module.md` (the manifest and the access CSV)
and `model.md` (`library.book` with `name` and `pages`), and shows the same copies of the files it uses from the
other skills:

- the groups of the `access` recipe of `odoo-security`: `admin` is in `library.group_library_manager`, whose
  access rows allow every operation on books (without them, give the `base.group_user` row of the CSV create
  and write);
- the book views of the `views` recipe of `odoo-views-frontend`, a list with its create button and a form with
  the fields `name` and `pages` (the tour uses no other element of them; building without the Owl widget, drop
  `widget="library_copies"`);
- the window action `library.library_book_action` of its `actions-menus` recipe, which opens the list first,
  and its menus.

It follows `crm`'s `crm_rainbowman` tour (`addons/crm/static/tests/tours/crm_rainbowman.js`, run by
`addons/crm/tests/test_crm_ui.py`).

## Files

1. `library/static/tests/tours/library_book_tour.js`: the tour.
2. `library/__manifest__.py`: the tour file in the `web.assets_tests` bundle under `assets` (15.0
   `addons/crm/__manifest__.py:91`; 19.0 `addons/crm/__manifest__.py:83`). `data` keeps its usual order; the
   tour needs no `data` entry.
3. `library/tests/__init__.py`: imports the test file.
4. `library/tests/test_ui.py`: the `HttpCase` that starts the tour.
5. `library/security/library_groups.xml`, `library/views/library_book_views.xml` and
   `library/views/library_menus.xml`: the groups, the book views and the action with its menus, the same copies
   as their recipes, after the access CSV in `data`.
6. The Python package `websocket-client` in the Odoo environment: without it every `HttpCase` browser test is
   skipped with "websocket-client module is not installed" (15.0 `odoo/tests/common.py:931-933`; 19.0
   `odoo/tests/common.py:1273-1275`), the run still reports 0 failed and `test-module` exits 0. Neither
   series' `requirements.txt` lists it, so `oasis doctor --environment` does not report it missing, and oasis
   installs nothing: install it into the environment yourself, for example
   `uv pip install --python <environment>/bin/python websocket-client`; `test-module --compact` then prints
   `skipped=<n> skip_reason=<reason>`, and the command of Verify lists the skipped tests.
   Check it with the Python of the Odoo environment, `<environment>/bin/python -c "import websocket"`, not the
   system's `python3`: Odoo imports it in the interpreter that runs the tests and skips on an `ImportError` there
   (15.0 `odoo/tests/common.py:55-59`; 19.0 `odoo/tests/common.py:74-78`), whatever the system Python has.
7. A tour of an add-on module that depends on `library` (`library_member`): the same files in the add-on's own
   directory, with its own `web.assets_tests` glob, and the list, form and action of a model that has no views
   yet; see the end of the Example.

## Example

`library/static/tests/tours/library_book_tour.js`:

```javascript
/** @odoo-module **/

import tour from 'web_tour.tour';

tour.register('library_book_tour', {
    test: true,
}, [
    {
        content: "create a book from the list",
        trigger: ".o_list_button_add",
        run: "click",
    },
    {
        content: "type its title",
        trigger: ".o_field_widget[name=name] input, input[name=name]",
        run: "text Dune",
    },
    {
        content: "type its pages",
        trigger: ".o_field_widget[name=pages] input, input[name=pages]",
        run: "text 412",
    },
    {
        content: "save it",
        trigger: ".o_form_button_save",
        run: "click",
    },
    {
        content: "the record is saved",
        trigger: ".o_form_readonly",
    },
]);
```

`library/__manifest__.py`, the manifest of `module.md` (building only this piece, keep the `data` entries of
the pieces you build and the `web.assets_tests` bundle):

```python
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

`library/security/library_groups.xml`, the same copy as the `access` recipe of `odoo-security`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="module_category_library" model="ir.module.category">
        <field name="name">Library</field>
        <field name="parent_id" ref="base.module_category_services"/>
    </record>
    <record id="group_library_user" model="res.groups">
        <field name="name">User</field>
        <field name="category_id" ref="module_category_library"/>
        <field name="implied_ids" eval="[Command.link(ref('base.group_user'))]"/>
    </record>
    <record id="group_library_manager" model="res.groups">
        <field name="name">Manager</field>
        <field name="category_id" ref="module_category_library"/>
        <field name="implied_ids" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="users" eval="[Command.link(ref('base.user_root')), Command.link(ref('base.user_admin'))]"/>
    </record>
</odoo>
```

`library/views/library_book_views.xml`, the same copy as the `views` recipe of `odoo-views-frontend`:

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

`library/views/library_menus.xml`, the same copy as the `actions-menus` recipe of `odoo-views-frontend`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_book_action" model="ir.actions.act_window">
        <field name="name">Books</field>
        <field name="res_model">library.book</field>
        <field name="view_mode">tree,form</field>
        <field name="context">{'search_default_available': 1}</field>
        <field name="help" type="html">
            <p class="o_view_nocontent_smiling_face">Add your first book</p>
        </field>
    </record>

    <!-- root menu: no parent, the app in the main menu -->
    <menuitem id="library_menu_root" name="Library" sequence="200" groups="group_library_user"/>
    <!-- section menu: a parent and no action -->
    <menuitem id="library_menu_catalog" name="Catalog" parent="library_menu_root" sequence="10"/>
    <!-- action menu: its name defaults to the action name -->
    <menuitem id="library_book_menu" action="library_book_action" parent="library_menu_catalog" sequence="10"/>
</odoo>
```

`library/tests/__init__.py`, the file of the [model test](model-tests.md) (building only this piece, keep the
`test_ui` import):

```python
from . import test_library_book
from . import test_library_rules
from . import test_ui
```

`library/tests/test_ui.py`:

```python
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryUi(HttpCase):

    def test_create_book_tour(self):
        self.start_tour('/web#action=library.library_book_action', 'library_book_tour', login='admin')
        book = self.env['library.book'].search([('name', '=', 'Dune')])
        self.assertEqual(book.pages, 412)
```

- `start_tour(url, name, login=...)` opens the URL in a headless Chrome as that user, waits for the tour to be
  ready and runs it (15.0 `odoo/tests/common.py:1767`; 19.0 `odoo/tests/common.py:2594`). The browser's
  requests use the test's transaction, so the Python test sees what the tour created.
- A step waits for its `trigger`, then performs its `run`. End the tour with a step that only checks the saved
  form, so it ends after the save, not before, and assert the record in Python.
- `web_tour` depends on `web` and installs itself with it (15.0 `addons/web_tour/__manifest__.py:44`; 19.0
  `addons/web_tour/__manifest__.py:70`), and `mail` depends on it (15.0 `addons/mail/__manifest__.py:11`; 19.0
  `addons/mail/__manifest__.py:63`), so the manifest does not list it.

- The tour is registered with `tour.register(name, options, steps)` from `web_tour.tour`
  (`addons/web_tour/static/src/js/tour_manager.js:74`), with `test: true` so it is never offered to users, as
  `addons/crm/static/tests/tours/crm_rainbowman.js:3-7` does; `steps` is an array, the last argument.

- `/** @odoo-module **/` on the first line lets the file use `import`; without it the file is not transpiled
  (`odoo/tools/js_transpiler.py:585-594`).

- `start_tour` opens the action; the tour has no `url`, because a `url` option makes the run load that URL
  instead (`addons/web_tour/static/src/js/tour_manager.js:208-215`): with `url: '/web'` the tour starts on the
  home menu and fails waiting for `.o_list_button_add`.

- The web client URL of an action is `/web#action=<xml id>` (`addons/web/controllers/main.py:816`); the hash
  takes the XML id as well as the number, as `addons/test_website_modules/tests/test_configurator.py:17` starts
  its tour (`addons/web/static/src/webclient/actions/action_service.js:256-267`).

- A step without `run` performs a default action, a click or typing in an input, except on the last step
  (`addons/web_tour/static/src/js/tour_manager.js:516-525`): write `run` on every action step, give a step that
  only checks in the middle of the tour `run: function () {}`, which does nothing
  (`addons/crm/static/tests/tours/crm_rainbowman.js:34`), and leave `run` out only on the last step.

- Typing is `run: "text Dune"` (`addons/web_tour/static/src/js/running_tour_action_helper.js:28-29`), which
  replaces the value of the input (`:85-96`).

- The root element of a field widget carries the field's `name` and the class `o_field_widget`
  (`addons/web/static/src/legacy/js/fields/abstract_field.js:223-224`). For a char or number field that root is
  the `<input>` itself, `input[name=<field>]` (`addons/crm/static/tests/tours/crm_rainbowman.js:17`); other
  widgets put a `div` there with the input inside: a many2one (`div.o_field_widget[name=partner_id] div input`,
  `addons/account/static/tests/tours/tax_group_tests.js:36`), and the partner's `name` and `vat` once the
  auto-installed `partner_autocomplete` is there, whose widget turns into a `div` in edit mode and appends an
  input without a `name` (`addons/partner_autocomplete/static/src/js/partner_autocomplete_fieldchar.js:47-49`,
  `:102`; `addons/partner_autocomplete/views/res_partner_views.xml:8-15`). So write
  `.o_field_widget[name=<field>] input, input[name=<field>]`, which matches both: a trigger is a jQuery selector
  whose first visible match is used (`addons/web_tour/static/src/js/tour_manager.js:280-282`).

- After a save the form goes back to read mode, `.o_form_readonly`
  (`addons/web/static/src/legacy/js/views/form/form_renderer.js:1189-1190`), the check
  `addons/crm/static/tests/tours/crm_email_and_phone_propagation.js:29` ends on.

- `extra_trigger` is a second selector the step also waits for (`addons/crm/static/tests/tours/crm_rainbowman.js:33`).

- An action that opens a kanban first has its create button at `.o-kanban-button-new` (15.0
  `addons/web/static/src/legacy/xml/kanban.xml:5`; 19.0 `addons/web/static/src/views/kanban/kanban_controller.xml:8`),
  where `crm_rainbowman.js` starts (line 14 in both); with `on_create="quick_create"` and quick create enabled it
  opens a quick-create card instead of the form (15.0
  `addons/web/static/src/legacy/js/views/kanban/kanban_controller.js:340`; 19.0
  `addons/web/static/src/views/kanban/kanban_controller.js:446`).

- A many2one is typed in its input, then its suggestion is clicked by a step with `run: 'click'` on
  `.ui-menu-item:not(.o_m2o_dropdown_option) a:contains(Dune)`; `addons/account/static/tests/tours/tax_group_tests.js:34-41`
  leaves `run` out there, which clicks too, but the rule above keeps `run` on every action step. The
  `:not(...)` leaves out the entry `Create "Dune"`, which also contains the text: it is listed whenever no
  suggestion is exactly the typed text (`addons/web/static/src/legacy/js/fields/relational_fields.js:683-696`),
  so it is there for a book with an ISBN, which shows as `[isbn] name` (the label of `model.md`), and for a book
  the user cannot find; `.ui-menu-item a:contains(Dune)` may then click it and create a book (the rule below).

- A list is checked on its cells: a step on `.o_data_row .o_data_cell:contains(Dune)` waits for a row that shows
  the text, `:contains` being jQuery's (`addons/sale_product_configurator/static/tests/tours/product_configurator_advanced_ui.js:102`).
  A display-only widget is checked the same way, on the text of its cell or field.
- A read-only cell of a field without a `widget` is the `<td>` alone, `.o_data_cell[name=<field>]` with the
  formatted value as its text and no `.o_field_widget` inside
  (`addons/web/static/src/legacy/js/views/list/list_renderer.js:521`, `:584`): a step on
  `.o_field_widget[name=<field>]` waits for it until the tour times out. A cell whose field has a `widget` gets
  no `name`; the widget inside carries it, `.o_data_cell .o_field_widget[name=<field>]` (`:530-531`,
  `:562-564`; `addons/web/static/src/legacy/js/fields/abstract_field_owl.js:88-89`).
- One row is found by a cell of it with `:has`, then the cell inside it:
  `.o_data_row:has(.o_data_cell[name=name]:contains(Dune)) .o_data_cell[name=isbn]` waits for the ISBN of the
  row of Dune, as `addons/sale_product_configurator/static/tests/tours/product_configurator_optional_products_ui.js:34`
  finds its row with `tr:has(.td-product_name:contains(...))`; `run: "click"` on
  `.o_data_row .o_data_cell[name=name]:contains(Dune)` opens that book.

- Records the test creates in `setUpClass` or `setUp` with `cls.env` reach the browser: the server's requests
  run on the test's cursor (15.0 `odoo/tests/common.py:1599-1603`; 19.0 `odoo/tests/common.py:2245-2248`), and
  the browser call flushes it before opening the URL (15.0 `odoo/tests/common.py:1724-1728`; 19.0
  `odoo/tests/common.py:2546-2550`). They are rolled back with the test, like the records the tour creates.
- `library.library_book_action` opens with the `Available` filter on (`{'search_default_available': 1}` of
  `library_menus.xml`), so its list shows only the books whose `state` is `available` (15.0
  `addons/web/static/src/legacy/js/control_panel/control_panel_model_extension.js:164-168`; 19.0
  `addons/web/static/src/search/search_model.js:1416-1419`). A book the test creates for the tour to find in the
  list keeps the default `state`; a `borrowed` or `lost` one never shows, and the step that waits for it fails
  when the tour times out.
- Each book the test or the tour creates takes a title no other book has: the unique title of `model.md` refuses
  a second one, with an `IntegrityError` at the test's create, or at the tour's save, where the server turns it
  into the dialog "A book with this title already exists." (15.0 `odoo/service/model.py:108-110`; 19.0
  `odoo/service/model.py:207-214`) and the next step waits until the tour times out. The tour's `Dune` is
  therefore not also a book of the test's setup or of a data file of the module. Pick titles that do not contain
  each other as well, since `:contains(Dune)` also matches `Dune Messiah`.

A tour that only checks what a view shows does not type its records: the test creates them in Python before
`start_tour` (the bullet on records above), and the tour only waits for them. Here a second tour checks the
text of a widget cell, the `copies` of a book the test creates, drawn by the `library_copies` widget of the
list: a widget cell is found by the `.o_field_widget[name=<field>]` inside it (the list cell bullets above), and
its text is what the widget draws in read mode, the count alone, since its buttons are hidden there (the Owl
widget recipe of `odoo-views-frontend`). The tour goes in the same file, after the first; its one step is the
last, so it needs no `run`:

```javascript
tour.register('library_book_copies_tour', {
    test: true,
}, [
    {
        content: "the list shows the copies of the book the test created",
        trigger: ".o_data_row:has(.o_data_cell[name=name]:contains(Hyperion)) .o_field_widget[name=copies]:contains(3)",
    },
]);
```

A method of `TestLibraryUi` above starts it; `Hyperion` is a title neither the tour's `Dune` nor its 3 copies
contain, and the book keeps the default `state`, so the `Available` filter shows it:

```python
def test_list_shows_the_copies_widget(self):
    self.env['library.book'].create({'name': 'Hyperion', 'copies': 3})
    self.start_tour('/web#action=library.library_book_action', 'library_book_copies_tour', login='admin')
```

- JavaScript unit tests are QUnit, bundled in `web.qunit_suite_tests` (`addons/web/__manifest__.py:498`); a tour
  is not one.

A tour in an add-on module, a `library_member` that depends on `library`, lives in the add-on's directory and
names the add-on's ids. The add-on here opens the loans of `library` (the `library.loan` of `compute-constraint.md`
of `odoo-backend`), a model `library` gives no views:

- A model without views still opens in Odoo's default views, a list of its `_rec_name` alone and a form of every
  field (15.0 `odoo/models.py:1512-1551`, used at `:1693-1695`; 19.0
  `odoo/addons/base/models/ir_ui_view.py:2788-2849`, used at `:3053-3056`), but no action or menu opens it. The
  add-on brings its own list and form with the fields the tour uses, and a window action with its menu; the tour
  starts at that action.
- The tour file goes under `library_member/static/tests/tours/`, and the add-on's manifest lists the glob
  `library_member/static/tests/tours/**/*` in `web.assets_tests`: the first part of an asset path is the
  installed module whose files it reads (15.0 `odoo/addons/base/models/ir_asset.py:316-324`; 19.0
  `odoo/addons/base/models/ir_asset.py:340-349`), so the glob of `library`'s manifest never reaches them.
- The start URL names the action with the add-on's prefix, `/web#action=library_member.library_loan_action`:
  without it the XML id is not found and no action loads (`addons/web/controllers/main.py:1584-1592`), so the
  tour waits for a list that never opens.

- The tour name carries the add-on's name, `library_member_loan_tour`: a second tour of an existing name is
  ignored with "Tour ... is already defined" (`addons/web_tour/static/src/js/tour_manager.js:78-81`).

- The test creates the book and the borrower the tour picks; the tour checks in the middle that the add-on's form
  opened, then types each many2one and clicks its suggestion.
- The add-on's book takes a title of its own, `Hyperion`, never `Dune`, the title `library`'s tests and tour use:
  the add-on runs in a database where `library` is installed, and the unique title of `model.md` refuses a second
  `Dune` there (a data file's, or one a 15.0 test committed, `model-tests.md`), while `:contains('Dune')` would
  match the other book as well (the bullet on titles above).

`library_member/__manifest__.py` (and an `__init__.py`, empty without models):

```python
{
    'name': 'Library Members',
    'version': '15.0.1.0.0',
    'summary': 'Loans of the library',
    'category': 'Services',
    'author': 'Your Company',
    'license': 'LGPL-3',
    'depends': ['library'],
    'data': [
        'views/library_loan_views.xml',
        'views/library_member_menus.xml',
    ],
    'assets': {
        'web.assets_tests': [
            'library_member/static/tests/tours/**/*',
        ],
    },
    'installable': True,
}
```

`library_member/views/library_loan_views.xml`, the views `library.loan` did not have:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_loan_view_form" model="ir.ui.view">
        <field name="name">library.loan.form</field>
        <field name="model">library.loan</field>
        <field name="arch" type="xml">
            <form string="Loan">
                <sheet>
                    <group>
                        <field name="book_id"/>
                        <field name="borrower_id"/>
                        <field name="date"/>
                        <field name="duration"/>
                        <field name="date_due"/>
                    </group>
                </sheet>
            </form>
        </field>
    </record>

    <record id="library_loan_view_list" model="ir.ui.view">
        <field name="name">library.loan.list</field>
        <field name="model">library.loan</field>
        <field name="arch" type="xml">
            <tree string="Loans">
                <field name="book_id"/>
                <field name="borrower_id"/>
                <field name="date"/>
                <field name="date_due"/>
            </tree>
        </field>
    </record>
</odoo>
```

`library_member/views/library_member_menus.xml`, the action (its `view_mode` left to the series' default, list
then form) and its menu under the Library app, with the prefix on the ids of `library`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_loan_action" model="ir.actions.act_window">
        <field name="name">Loans</field>
        <field name="res_model">library.loan</field>
    </record>
    <menuitem id="library_loan_menu" action="library_loan_action" parent="library.library_menu_root"
              groups="library.group_library_user" sequence="20"/>
</odoo>
```

`library_member/static/tests/tours/library_member_loan_tour.js`:

```javascript
/** @odoo-module **/

import tour from 'web_tour.tour';

tour.register('library_member_loan_tour', {
    test: true,
}, [
    {
        content: "create a loan from the list",
        trigger: ".o_list_button_add",
        run: "click",
    },
    {
        content: "check that the loan form opened",
        trigger: ".o_form_editable .o_field_widget[name=book_id]",
        run: function () {},
    },
    {
        content: "type the book",
        trigger: ".o_field_widget[name=book_id] input, input[name=book_id]",
        run: "text Hyperion",
    },
    {
        content: "pick the book",
        trigger: ".ui-menu-item:not(.o_m2o_dropdown_option) a:contains('Hyperion')",
        run: "click",
    },
    {
        content: "type the borrower",
        trigger: ".o_field_widget[name=borrower_id] input, input[name=borrower_id]",
        run: "text Paul Atreides",
    },
    {
        content: "pick the borrower",
        trigger: ".ui-menu-item:not(.o_m2o_dropdown_option) a:contains('Paul Atreides')",
        run: "click",
    },
    {
        content: "save it",
        trigger: ".o_form_button_save",
        run: "click",
    },
    {
        content: "the loan is saved",
        trigger: ".o_form_readonly",
    },
]);
```

The form view carries `o_form_editable` while it is in edit mode
(`addons/web/static/src/legacy/js/views/form/form_renderer.js:1189`).

`library_member/tests/__init__.py` holds `from . import test_ui`, and `library_member/tests/test_ui.py`:

```python
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryMemberUi(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # a title of its own: never Dune, the book library's own tour creates
        cls.book = cls.env['library.book'].create({'name': 'Hyperion'})
        cls.borrower = cls.env['res.partner'].create({'name': 'Paul Atreides'})

    def test_create_loan_tour(self):
        self.start_tour('/web#action=library_member.library_loan_action', 'library_member_loan_tour', login='admin')
        loan = self.env['library.loan'].search([('book_id', '=', self.book.id)])
        self.assertEqual(loan.borrower_id, self.borrower)
```

## Conventions

- Write `run` on every step that acts; give each step a `content` that says what it does.
- Give a step that only checks, in the middle of the tour, `run: function () {}`; only the last step has no `run`.

- Give the books of an add-on's tour test titles of their own, never one `library`'s tests use (`Dune`).
- Give a tour user a login of 8 characters or more: `start_tour` logs in with the login as the password, and
  `new_test_user` pads a shorter one with `x` (`odoo/tests/common.py:141-143`, `:1723`).

## Mistakes

### Put the tour in `static/tests/tours` and `web.assets_tests`

Rule: the tour file lives under `static/tests/tours` and is listed in the `web.assets_tests` bundle, never under
`static/src` or in `web.assets_backend`.

Why: a tour in `static/src` or in `web.assets_backend` is loaded for every user of the web client, while
`web.assets_tests` is loaded only for the test browser or with `debug=tests`.

Exceptions: none.

```python
{'assets': {'web.assets_backend': ['library/static/src/tours/library_book_tour.js']}}
```

```python
{'assets': {'web.assets_tests': ['library/static/tests/tours/**/*']}}
```

Source: `addons/web/views/webclient_templates.xml:5-6`, `addons/crm/__manifest__.py:91`.

### Start the tour by the name it is registered with

Rule: the name passed to `start_tour` is the exact name the tour is registered with.

Why: `start_tour` waits for a tour of that name to be ready, so a different name fails the test after the
timeout without running a step.

Exceptions: none.

```python
self.start_tour(self.url, 'library_tour', login='admin')
```

```python
self.start_tour(self.url, 'library_book_tour', login='admin')
```

Source: `odoo/tests/common.py:1777`, `:1368`.

### Give a step that only checks `run: function () {}`

Rule: a step in the middle of the tour that only waits for its trigger has `run: function () {}`; only the last
step leaves `run` out.

Why: a step without `run` performs its trigger's default action, typing "Test" into an input or clicking any other
element, so a check on the form's name field types into it and a check on a button presses it; the tour then
goes on from a form or a page the next steps did not expect.

Exceptions: the last step, whose default action is skipped.

```javascript
const steps = [
    { trigger: ".o_list_button_add", run: "click" },
    { trigger: ".o_form_editable .o_field_widget[name=name]" },
    { trigger: ".o_field_widget[name=name] input, input[name=name]", run: "text Dune" },
];
```

```javascript
const steps = [
    { trigger: ".o_list_button_add", run: "click" },
    { trigger: ".o_form_editable .o_field_widget[name=name]", run: function () {} },
    { trigger: ".o_field_widget[name=name] input, input[name=name]", run: "text Dune" },
];
```

Source: `addons/web_tour/static/src/js/tour_manager.js:516-525`, `addons/web_tour/static/src/js/running_tour_action_helper.js:43-49`, `:85-88`.

### Tag an `HttpCase` `post_install`

Rule: an `HttpCase` class is tagged `@tagged('post_install', '-at_install')`, never `at_install`.

Why: at install time the registry is not fully loaded, and the browser run warns "HttpCase test should be in
post_install only".

Exceptions: none.

```python
@tagged('at_install')
class TestLibraryUi(HttpCase):
    pass
```

```python
@tagged('post_install', '-at_install')
class TestLibraryUi(HttpCase):
    pass
```

Source: `odoo/tests/common.py:1713-1714`.

### Register the tour in the form of the checkout's series

Rule: a tour is registered with `tour.register(name, options, steps)` from `web_tour.tour`, never added to
`registry.category("web_tour.tours")`.

Why: the 15.0 tour manager reads only the tours of `tour.register`, so a tour added to a registry category is
never found and `start_tour` times out.

Exceptions: none.

```javascript
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("library_book_tour", {
    steps: () => [{ trigger: ".o_list_button_add", run: "click" }],
});
```

```javascript
/** @odoo-module **/

import tour from 'web_tour.tour';

tour.register('library_book_tour', { test: true }, [
    { trigger: ".o_list_button_add", run: "click" },
]);
```

Source: `addons/web_tour/static/src/js/tour_manager.js:74`, `odoo/tests/common.py:1777`.

### Write the field steps the way the series renders and types them

Rule: a field step triggers on `.o_field_widget[name=<field>] input, input[name=<field>]` and types with
`run: "text <value>"`, never with `edit`.

Why: depending on the widget, the 15.0 input is the `.o_field_widget[name=...]` element itself or sits inside
it, and `edit` is not an action, so a step written for one of the two shapes, or for 19.0, waits for an element
that never appears.

Exceptions: buttons such as `.o_list_button_add` and `.o_form_button_save` have the same class in every series.

```javascript
const step = { trigger: ".o_field_widget[name=name] input", run: "edit Dune" };
```

```javascript
const step = { trigger: ".o_field_widget[name=name] input, input[name=name]", run: "text Dune" };
```

Source: `addons/web/static/src/legacy/js/fields/abstract_field.js:223-224`, `addons/web_tour/static/src/js/running_tour_action_helper.js:28-29`, `addons/web_tour/static/src/js/tour_manager.js:519-520`.

### Click a many2one suggestion, never its create entry

Rule: the step that picks a many2one value triggers on `.ui-menu-item:not(.o_m2o_dropdown_option) a:contains(<text>)`,
never on `.ui-menu-item a:contains(<text>)`.

Why: the entry `Create "<text>"` is a `.ui-menu-item` whose link contains the typed text, so when the record is
missing (archived, of another company, not readable by the tour's user) the step clicks it, creates a record
named like the one it wanted and goes on; the tour then fails later, or a unique constraint refuses the new
record, far from the step that went wrong. Leaving the create entries out makes the step wait for the record
itself and time out there.

Exceptions: a step that means to create the record clicks `.o_m2o_dropdown_option a:contains(<text>)`.

```javascript
const step = { trigger: ".ui-menu-item a:contains('Dune')", run: "click" };
```

```javascript
const step = { trigger: ".ui-menu-item:not(.o_m2o_dropdown_option) a:contains('Dune')", run: "click" };
```

Source: `addons/web/static/src/legacy/js/fields/relational_fields.js:683-696`, `addons/web/static/src/legacy/js/libs/autocomplete.js:30-35`.

### Find a read-only list cell by `.o_data_cell[name=<field>]`

Rule: a step on a read-only list cell of a field without a `widget` triggers on `.o_data_cell[name=<field>]`,
never on `.o_field_widget[name=<field>]`.

Why: the list prints such a cell as its formatted text, with no field widget inside, so a step on
`.o_field_widget[name=<field>]` waits for an element that never appears and the tour times out.

Exceptions: a cell whose field has a `widget` carries no `name` itself; find it by
`.o_data_cell .o_field_widget[name=<field>]`.

```javascript
const step = { trigger: ".o_data_row .o_field_widget[name=name]:contains(Dune)" };
```

```javascript
const step = { trigger: ".o_data_row .o_data_cell[name=name]:contains(Dune)" };
```

Source: `addons/web/static/src/legacy/js/views/list/list_renderer.js:521`, `:562-564`, `:584`.

### End on a check of the saved form, then assert in Python

Rule: a tour that saves ends on a step that only waits for `.o_form_readonly`, and the test asserts the record
in Python after `start_tour`.

Why: a tour that ends on the save click can finish before the server saved, so the Python assertion races the
browser; a last step on `.o_form_readonly` waits for the save.

Exceptions: none.

```javascript
const steps = [
    { trigger: ".o_form_button_save", run: "click" },
];
```

```javascript
const steps = [
    { trigger: ".o_form_button_save", run: "click" },
    { trigger: ".o_form_readonly" },
];
```

Source: `addons/web/static/src/legacy/js/views/form/form_renderer.js:1189-1190`.

### Log in as a user with the groups the flow needs

Rule: `start_tour` logs in as a user whose groups allow every step of the flow, a `new_test_user` with those
groups, never one the access rows forbid.

Why: a user without the library groups cannot create books, so the tour stops at the first step the access
rows forbid.

Exceptions: `admin`, when the module puts it in the manager group as the `access` recipe does.

```python
self.start_tour(self.url, 'library_book_tour', login='reader')
```

```python
user = new_test_user(self.env, login='librarian', groups='library.group_library_manager')
self.start_tour(self.url, 'library_book_tour', login=user.login)
```

Source: `odoo/tests/common.py:1723`, `odoo/addons/base/models/ir_model.py:1786`.

## Verify

`<root>` is the project's absolute path: `--project` refuses a relative one.

- `oasis --project <root> test-module --compact library`: the tour runs in the `post_install` phase of a
  disposable database. Report the `phase=tests database=<name> exit=<code>` line, the `stdout_log=` and
  `stderr_log=` paths and the failures; `tests=<K>` (since oasis 0.27.0) comes from the Odoo log's line
  `<N> failed, <M> error(s) of <K> tests when loading database ...` (15.0 `odoo/service/server.py:566-568`;
  19.0 `odoo/service/server.py:725-728`). Whenever the log has that summary, `failed=<n>` follows, `failed=0`
  included (since oasis 0.30.0), and `failed_tests=` only when n > 0. A line `skipped=<n> skip_reason=<reason>`
  (and `skipped: <n> (<reason>)` in the report) means tests did not run, a tour without `websocket-client` for
  one, even though the run exits 0. To see which, run
  `grep -h ': skipped ' <stdout_log> <stderr_log>` with the two paths of the `stdout_log=` and `stderr_log=`
  lines: it prints Odoo's skip lines, `... INFO <database> <logger>: skipped <test>`, the ones oasis counts
  (15.0 `odoo/tests/runner.py:99`, without the reason; 19.0 `odoo/tests/result.py:157`, with ` : <reason>`
  after the test). A skip of `TestLibraryUi` means the tour did not run.

- The tour ran only when the Odoo log has the line `Tour library_book_tour succeeded`: the tour manager logs it to
  the browser console when the last step passes (`addons/web_tour/static/src/js/tour_manager.js:459-460`), and
  the test logs each console line (`odoo/tests/common.py:1215-1218`). Search for that line, not for `library`:
  every log line names its database (`odoo/netsvc.py:165`) and the test database is named after the module, so
  `library` matches every line.

- `oasis --project <root> test-module --compact --only TestLibraryUi.test_create_book_tour library`: the tour
  alone while iterating. `--reuse` keeps the test database (`test_prefix`, the checkout slug, then `library`)
  between runs; run once without it at the end. The kept database stays afterwards (`prune-test-databases` drops
  only disposable `_r<hex>` ones): `oasis --project <root> drop-database <name>` moves it to the trash, and it
  runs only with `--confirm <name>`.
- `oasis --project <root> test-module --compact library_member`: the add-on's tour, with `library` installed as
  its dependency; the same `skipped` and succeeded checks apply (`skipped TestLibraryMemberUi`).
- `oasis --project <root> view-info library.book` and
  `oasis --project <root> xmlid-info library.library_book_action`: the fields and the action the tour depends
  on.
- `oasis --project <root> verify-module --compact library`: the separate update check after a manifest
  `assets` or `data` change.

## Changed from earlier series

Oldest supported series.
