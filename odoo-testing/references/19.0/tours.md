# Recipe: a web tour run by an HttpCase

Checked against: 19.0.

Official docs: [19.0](https://www.odoo.com/documentation/19.0/developer/reference/backend/testing.html#integration-testing)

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
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("library_book_tour", {
    steps: () => [
        {
            content: "create a book from the list",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "type its title",
            trigger: ".o_field_widget[name=name] :is(input, textarea)",
            run: "edit Dune",
        },
        {
            content: "type its pages",
            trigger: ".o_field_widget[name=pages] :is(input, textarea)",
            run: "edit 412",
        },
        {
            content: "save it",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "the record is saved",
            trigger: ".o_form_saved",
        },
    ],
});
```

`library/__manifest__.py`, the manifest of `module.md` (building only this piece, keep the `data` entries of
the pieces you build and the `web.assets_tests` bundle):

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

`library/security/library_groups.xml`, the same copy as the `access` recipe of `odoo-security`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="res_groups_privilege_library" model="res.groups.privilege">
        <field name="name">Library</field>
        <field name="category_id" ref="base.module_category_services"/>
    </record>
    <record id="group_library_user" model="res.groups">
        <field name="name">User</field>
        <field name="sequence">10</field>
        <field name="privilege_id" ref="res_groups_privilege_library"/>
        <field name="implied_ids" eval="[Command.link(ref('base.group_user'))]"/>
    </record>
    <record id="group_library_manager" model="res.groups">
        <field name="name">Manager</field>
        <field name="sequence">20</field>
        <field name="privilege_id" ref="res_groups_privilege_library"/>
        <field name="implied_ids" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="user_ids" eval="[Command.link(ref('base.user_root')), Command.link(ref('base.user_admin'))]"/>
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

`library/views/library_menus.xml`, the same copy as the `actions-menus` recipe of `odoo-views-frontend`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_book_action" model="ir.actions.act_window">
        <field name="name">Books</field>
        <field name="res_model">library.book</field>
        <field name="path">library-books</field>
        <field name="view_mode">list,form</field>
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
        self.start_tour('/odoo/action-library.library_book_action', 'library_book_tour', login='admin')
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

- The tour is added to the `web_tour.tours` registry, the category the tour service reads
  (`addons/web_tour/static/src/js/tour_service.js:58`, `:67`); `steps` is a function that returns the steps
  (`:53`, called at `:95`), and the schema has no `test` key (`:51-56`).

- Every file under `static/src` and `static/tests` is a module, so the file needs no `/** @odoo-module **/`
  header (`odoo/tools/js_transpiler.py:725-727`).

- `start_tour` opens the action; the tour has no `url`, because a `url` that differs from the start URL makes
  the run redirect to it (`addons/web_tour/static/src/js/tour_service.js:157-158`).

- The web client URL of an action is `/odoo/action-<xml id>` (`addons/web/static/src/core/browser/router.js:206-209`).

- A step without `run` only waits for its trigger (`addons/web_tour/static/src/js/tour_automatic/tour_step_automatic.js:191-193`):
  write `run: "click"` to click.

- Typing is `run: "edit Dune"` (`addons/web_tour/static/src/js/tour_automatic/tour_helpers_hoot.js:130-133`).

- A field renders as `.o_field_widget[name=<field>]` (`addons/web/static/src/views/fields/field.js:375`) around
  the element its widget draws: an `<input>` for a char or number field
  (`addons/crm/static/tests/tours/crm_rainbowman.js:19`), a `<textarea>` for `widget="text"`
  (`addons/web/static/src/views/fields/text/text_field.xml:10`), as the partner's `name` is in
  `base.view_partner_form` (`odoo/addons/base/views/res_partner_views.xml:140-141`). So write
  `.o_field_widget[name=<field>] :is(input, textarea)`; `:is()` is plain CSS, which the tour's query passes to the
  browser when the trigger has no hoot pseudo-class such as `:contains`
  (`addons/web/static/lib/hoot-dom/helpers/dom.js:1037-1040`). A many2one is the same `input`
  (`addons/account/static/tests/tours/tax_group_tests.js:30`).

- A saved record without changes gets `.o_form_saved` (`addons/web/static/src/views/form/form_compiler.js:227`).

- The step schema has no `extra_trigger` (`addons/web_tour/static/src/js/tour_service.js:26-49`): put both
  conditions in one `trigger`.

- An action that opens a kanban first has its create button at `.o-kanban-button-new` (15.0
  `addons/web/static/src/legacy/xml/kanban.xml:5`; 19.0 `addons/web/static/src/views/kanban/kanban_controller.xml:8`),
  where `crm_rainbowman.js` starts (line 14 in both); with `on_create="quick_create"` and quick create enabled it
  opens a quick-create card instead of the form (15.0
  `addons/web/static/src/legacy/js/views/kanban/kanban_controller.js:340`; 19.0
  `addons/web/static/src/views/kanban/kanban_controller.js:446`).

- A many2one is typed in its input with `edit`, then its suggestion is clicked with `run: "click"` on
  `.ui-menu-item:not(.o_m2o_dropdown_option) a:contains(Dune)`; `addons/account/static/tests/tours/tax_group_tests.js:28-37`
  writes `.ui-menu-item a:contains(...)`, which also matches the entry `Create "Dune"`, listed after the
  suggestions whenever something is typed (`addons/web/static/src/views/fields/relational_utils.js:420-438`,
  `:463-465`, `:488-492`). A book with an ISBN shows as `[isbn] name` there (the label of `model.md`), which
  still contains the title; a book the user cannot find leaves only the create entry, and the step clicks it
  and creates a book (the rule below).

- A list is checked on its cells: a step on `.o_data_row .o_data_cell:contains(Dune)` waits for a row that shows
  the text, `:contains` being hoot's (`addons/web/static/lib/hoot-dom/helpers/dom.js:1217`, as
  `addons/hr_skills/static/tests/tours/skills_tour.js:117` writes it). A display-only widget is checked the same
  way, on the text of its cell or field.
- Every field cell is `.o_data_cell[name=<field>]` (`addons/web/static/src/views/list/list_renderer.xml:290-292`).
  A read-only cell of a field without a `widget` holds only the formatted value, with no `.o_field_widget`
  inside (`:299`, `addons/web/static/src/views/list/list_renderer.js:501-511`): a step on
  `.o_field_widget[name=<field>]` waits for it until the tour times out. The `.o_field_widget` is there only for
  a field with a `widget` or a row in edition (`list_renderer.xml:300`), as
  `addons/purchase_stock/static/tests/tours/product_replenishment.js:152` finds a cell by
  `.o_data_cell[name="supplier_id"]:contains("Partner A")`.
- One row is found by a cell of it with `:has`, then the cell inside it:
  `.o_data_row:has(.o_data_cell[name=name]:contains(Dune)) .o_data_cell[name=isbn]` waits for the ISBN of the
  row of Dune; hoot reads `:has` with a `:contains` inside (`addons/web/static/lib/hoot-dom/helpers/dom.js:1236`),
  as `addons/mrp/static/tests/tours/mrp_sm_sml_synchronization.js:10` writes it. `run: "click"` on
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
registry.category("web_tour.tours").add("library_book_copies_tour", {
    steps: () => [
        {
            content: "the list shows the copies of the book the test created",
            trigger: ".o_data_row:has(.o_data_cell[name=name]:contains(Hyperion)) .o_field_widget[name=copies]:contains(3)",
        },
    ],
});
```

A method of `TestLibraryUi` above starts it; `Hyperion` is a title neither the tour's `Dune` nor its 3 copies
contain, and the book keeps the default `state`, so the `Available` filter shows it:

```python
def test_list_shows_the_copies_widget(self):
    self.env['library.book'].create({'name': 'Hyperion', 'copies': 3})
    self.start_tour('/odoo/action-library.library_book_action', 'library_book_copies_tour', login='admin')
```

- JavaScript unit tests are Hoot, bundled in `web.assets_unit_tests` (`addons/web/__manifest__.py:471`); a tour
  is not one.

The official 19.0 testing page still shows the older form, `import tour from 'web_tour.tour'; tour.register(...)`;
the 19.0 source registers with `registry.category("web_tour.tours").add(...)`, and this recipe follows the
source.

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

- The start URL names the action with the add-on's prefix, `/odoo/action-library_member.library_loan_action`:
  without it the name is looked up as an action `path` and the load fails with "The action “library_loan_action”
  does not exist." (`addons/web/controllers/action.py:27-39`).

- The tour name carries the add-on's name, `library_member_loan_tour`: adding a tour of an existing name throws
  "Cannot add key ... it already exists" (`addons/web/static/src/core/registry.js:103-107`).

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
    'version': '19.0.1.0.0',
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
            <list string="Loans">
                <field name="book_id"/>
                <field name="borrower_id"/>
                <field name="date"/>
                <field name="date_due"/>
            </list>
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
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("library_member_loan_tour", {
    steps: () => [
        {
            content: "create a loan from the list",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "check that the loan form opened",
            trigger: ".o_form_editable .o_field_widget[name=book_id]",
        },
        {
            content: "type the book",
            trigger: ".o_field_widget[name=book_id] :is(input, textarea)",
            run: "edit Hyperion",
        },
        {
            content: "pick the book",
            trigger: ".ui-menu-item:not(.o_m2o_dropdown_option) a:contains('Hyperion')",
            run: "click",
        },
        {
            content: "type the borrower",
            trigger: ".o_field_widget[name=borrower_id] :is(input, textarea)",
            run: "edit Paul Atreides",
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
            trigger: ".o_form_saved",
        },
    ],
});
```

The form view carries `o_form_editable` while it is in edit mode (`addons/web/static/src/views/form/form_compiler.js:231`).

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
        self.start_tour('/odoo/action-library_member.library_loan_action', 'library_member_loan_tour', login='admin')
        loan = self.env['library.loan'].search([('book_id', '=', self.book.id)])
        self.assertEqual(loan.borrower_id, self.borrower)
```

## Conventions

- Write `run` on every step that acts; give each step a `content` that says what it does.

- Give the books of an add-on's tour test titles of their own, never one `library`'s tests use (`Dune`).

- Give a tour user a login of 8 characters or more: `start_tour` logs in with the login as the password, and
  `new_test_user` pads a shorter one with `x` (`odoo/tests/common.py:226-228`, `:2545`).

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

Source: `addons/web/views/webclient_templates.xml:5-6`, `addons/crm/__manifest__.py:83`.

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

Source: `odoo/tests/common.py:2606`, `addons/web_tour/static/src/js/tour_service.js:286`.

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

Source: `odoo/tests/common.py:2511-2512`.

### Register the tour in the form of the checkout's series

Rule: a tour is added to `registry.category("web_tour.tours")` with `steps` as a function that returns the
steps, never registered with `tour.register` from `web_tour.tour`.

Why: `web_tour.tour` and `tour.register` no longer exist, and the service calls `steps()`, so a tour written
for 15.0 either fails to load or has an array where a function is expected.

Exceptions: none.

```javascript
import tour from 'web_tour.tour';

tour.register('library_book_tour', { test: true }, [
    { trigger: ".o_list_button_add", run: "click" },
]);
```

```javascript
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("library_book_tour", {
    steps: () => [{ trigger: ".o_list_button_add", run: "click" }],
});
```

Source: `addons/web_tour/static/src/js/tour_service.js:53`, `:58`, `:95`.

### Write the field steps the way the series renders and types them

Rule: a field step triggers on `.o_field_widget[name=<field>] :is(input, textarea)` and types with
`run: "edit <value>"`, never with `text`.

Why: the 19.0 input sits inside `.o_field_widget`, which carries the `name`, the inner element depends on the
widget (`<textarea>` for `widget="text"`), and `text` is not an action, so a step written for 15.0 or for one
widget waits for an element that never appears or fails on its `run`.

Exceptions: buttons such as `.o_list_button_add` and `.o_form_button_save` have the same class in every series.

```javascript
const step = { trigger: "input[name=name]", run: "text Dune" };
```

```javascript
const step = { trigger: ".o_field_widget[name=name] :is(input, textarea)", run: "edit Dune" };
```

Source: `addons/web/static/src/views/fields/field.js:375`, `addons/web/static/src/views/fields/text/text_field.xml:10`, `addons/web_tour/static/src/js/tour_automatic/tour_helpers_hoot.js:130-133`, `addons/web_tour/static/src/js/tour_automatic/tour_step_automatic.js:112-116`.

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

Source: `addons/web/static/src/views/fields/relational_utils.js:420-438`, `:488-492`, `addons/web/static/src/core/autocomplete/autocomplete.xml:53-55`, `addons/web_tour/static/src/js/tour_automatic/tour_step_automatic.js:133`.

### Find a read-only list cell by `.o_data_cell[name=<field>]`

Rule: a step on a read-only list cell of a field without a `widget` triggers on `.o_data_cell[name=<field>]`,
never on `.o_field_widget[name=<field>]`.

Why: the list prints such a cell as its formatted text, with no field widget inside, so a step on
`.o_field_widget[name=<field>]` waits for an element that never appears and the tour times out.

Exceptions: a cell whose field has a `widget`, or a row in edition, also holds `.o_field_widget[name=<field>]`;
`.o_data_cell[name=<field>]` still finds it.

```javascript
const step = { trigger: ".o_data_row .o_field_widget[name=name]:contains(Dune)" };
```

```javascript
const step = { trigger: ".o_data_row .o_data_cell[name=name]:contains(Dune)" };
```

Source: `addons/web/static/src/views/list/list_renderer.xml:290-300`, `addons/web/static/src/views/list/list_renderer.js:501-511`.

### End on a check of the saved form, then assert in Python

Rule: a tour that saves ends on a step that only waits for `.o_form_saved`, and the test asserts the record in
Python after `start_tour`.

Why: a tour that ends on the save click can finish before the server saved, so the Python assertion races the
browser; a last step on `.o_form_saved` waits for the save.

Exceptions: none.

```javascript
const steps = [
    { trigger: ".o_form_button_save", run: "click" },
];
```

```javascript
const steps = [
    { trigger: ".o_form_button_save", run: "click" },
    { trigger: ".o_form_saved" },
];
```

Source: `addons/web/static/src/views/form/form_compiler.js:227`.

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

Source: `odoo/tests/common.py:2545`, `odoo/addons/base/models/ir_model.py:2178`.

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

- The tour ran only when the Odoo log has the line `tour succeeded`: the tour logs it to the browser console
  when the last step passes (`addons/web_tour/static/src/js/tour_automatic/tour_automatic.js:135-136`), the
  test waits for it (`odoo/tests/common.py:2622`) and logs each console line (`odoo/tests/common.py:1754-1762`).
  Search for that line, not for `library`: every log line names its database (`odoo/netsvc.py:255`) and the
  test database is named after the module, so `library` matches every line.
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

## Changed from 15.0

- Example, `library/static/tests/tours/library_book_tour.js`: adds `import { registry } from "@web/core/registry";`, `"web_tour.tours"`, `"library_book_tour"`, `registry.category`, `".o_form_saved"`; drops `import tour from 'web_tour.tour';`, `'library_book_tour'`, `tour.register`, `".o_form_readonly"`
- Example, `library/__manifest__.py`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`, `'web.assets_qweb'`
- Example, `library/security/library_groups.xml`: adds `id="res_groups_privilege_library"`, `model="res.groups.privilege"`, `<field name="sequence">10</field>`, `name="privilege_id"`, `ref="res_groups_privilege_library"`, `<field name="sequence">20</field>`, `name="user_ids"`; drops `id="module_category_library"`, `model="ir.module.category"`, `name="parent_id"`, `ref="module_category_library"`, `name="users"`
- Example, `library/views/library_book_views.xml`: adds `bg_color="text-bg-danger"`, `invisible="active"`, `invisible="state != 'borrowed'"`, `required="state == 'borrowed'"`, `<list>`, `column_invisible="context.get('hide_borrower')"`; drops `bg_color="bg-danger"`, `attrs="{'invisible': [('active', '=', True)]}"`, `attrs="{'invisible': [('state', '!=', 'borrowed')], 'required': [('state', '=', 'borrowed')]}"`, `<tree>`, `invisible="context.get('hide_borrower')"`
- Example, `library/views/library_menus.xml`: adds `<field name="path">library-books</field>`, `<field name="view_mode">list,form</field>`; drops `<field name="view_mode">tree,form</field>`
- Example, `library/tests/test_ui.py`: adds `'/odoo/action-library.library_book_action'`
- Example, "The tour is added to...": adds `web_tour.tours`, `test`; drops `tour.register(name, options, steps)`, `web_tour.tour`, `test: true`
- Example, "Every file under `static/src` and...": adds `static/src`, `static/tests`; drops `import`
- Example, "`start_tour` opens the action; the...": drops `url: '/web'`, `.o_list_button_add`
- Example, "The web client URL of...": adds `/odoo/action-<xml id>`; drops `/web#action=<xml id>`
- Example, "A step without `run` only...": adds `run: "click"`; drops `run: function () {}`
- Example, "Typing is `run: "edit Dune"` (`addons/web_tour/static/src/js/tour_automatic/tour_helpers_hoot.js:130-133`).": adds `run: "edit Dune"`; drops `run: "text Dune"`
- Example, "A field renders as `.o_field_widget[name=<field>]`...": adds `.o_field_widget[name=<field>]`, `<textarea>`, `widget="text"`, `base.view_partner_form`, `.o_field_widget[name=<field>] :is(input, textarea)`, `:is()`, `:contains`, `input`; drops `o_field_widget`, `input[name=<field>]`, `div`, `div.o_field_widget[name=partner_id] div input`, `vat`, `partner_autocomplete`, `.o_field_widget[name=<field>] input, input[name=<field>]`
- Example, "A saved record without changes...": adds `.o_form_saved`; drops `.o_form_readonly`
- Example, "The step schema has no...": adds `trigger`
- Example, "A many2one is typed in...": adds `edit`, `run: "click"`, `.ui-menu-item a:contains(...)`; drops `run: 'click'`, `run`, `:not(...)`, `.ui-menu-item a:contains(Dune)`
- Example, "A list is checked on...": adds `.o_data_cell[name="supplier_id"]:contains("Partner A")`; drops `<td>`, `name`, `.o_data_cell .o_field_widget[name=<field>]`, `tr:has(.td-product_name:contains(...))`
- Example, `registry.category("web_tour.tours").add("library_book_copies_tour", { steps: () =>...`: adds `"web_tour.tours"`, `"library_book_copies_tour"`, `registry.category`; drops `'library_book_copies_tour'`, `tour.register`
- Example, `def test_list_shows_the_copies_widget(self): self.env['library.book'].create({'name': 'Hyperion', 'copies':...`: adds `'/odoo/action-library.library_book_action'`
- Example, "JavaScript unit tests are Hoot,...": adds `web.assets_unit_tests`; drops `web.qunit_suite_tests`
- Example, "The official 19.0 testing page...": new; adds `import tour from 'web_tour.tour'; tour.register(...)`, `registry.category("web_tour.tours").add(...)`
- Example, "The start URL names the...": adds `/odoo/action-library_member.library_loan_action`, `path`, `"The action “library_loan_action” does not exist."`; drops `/web#action=library_member.library_loan_action`
- Example, "The tour name carries the...": adds `"Cannot add key ... it already exists"`; drops `"Tour ... is already defined"`
- Example, `'name': 'Library Members', 'version': '19.0.1.0.0',...`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`
- Example, `<record id="library_loan_view_form" model="ir.ui.view"> <field name="name">library.loan.form</field>...`: adds `<list>`; drops `<tree>`
- Example, `import { registry } from...`: adds `import { registry } from "@web/core/registry";`, `"web_tour.tours"`, `"library_member_loan_tour"`, `registry.category`, `".o_form_saved"`; drops `import tour from 'web_tour.tour';`, `'library_member_loan_tour'`, `tour.register`, `".o_form_readonly"`
- Example, "The form view carries `o_form_editable`...": only its `path:line` sources change
- Example, `from odoo.tests import HttpCase, tagged...`: adds `'/odoo/action-library_member.library_loan_action'`
- Conventions, "Give a step that only...": removed; drops `run: function () {}`, `run`
- Conventions, "Give a tour user a...": only its `path:line` sources change
- Rule "Put the tour in `static/tests/tours` and `web.assets_tests`": only its `path:line` sources change
- Rule "Start the tour by the name it is registered with": only its `path:line` sources change
- Rule "Give a step that only checks `run: function () {}`": removed
- Rule "Tag an `HttpCase` `post_install`": only its `path:line` sources change
- Rule "Register the tour in the form of the checkout's series": good form adds `import { registry } from "@web/core/registry";`, `"web_tour.tours"`, `"library_book_tour"`, `registry.category`; drops `import tour from 'web_tour.tour';`, `'library_book_tour'`, `tour.register`
- Rule "Write the field steps the way the series renders and types them": explanation adds `.o_field_widget[name=<field>] :is(input, textarea)`, `run: "edit <value>"`, `text`, `.o_field_widget`, `name`, `<textarea>`, `widget="text"`, `run`; drops `.o_field_widget[name=<field>] input, input[name=<field>]`, `run: "text <value>"`, `edit`, `.o_field_widget[name=...]`
- Rule "Click a many2one suggestion, never its create entry": only its `path:line` sources change
- Rule "Find a read-only list cell by `.o_data_cell[name=<field>]`": explanation drops `name`, `.o_data_cell .o_field_widget[name=<field>]`
- Rule "End on a check of the saved form, then assert in Python": good form adds `".o_form_saved"`; drops `".o_form_readonly"`
- Rule "Log in as a user with the groups the flow needs": only its `path:line` sources change
- Verify: adds `tour succeeded`; drops `Tour library_book_tour succeeded`
