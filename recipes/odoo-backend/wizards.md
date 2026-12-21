# Recipe: wizards (TransientModel dialogs)

Checked against: every series.

Official docs: 15.0=https://www.odoo.com/documentation/15.0/developer/reference/backend/actions.html, 19.0=https://www.odoo.com/documentation/19.0/developer/reference/backend/actions.html

Part of the [backend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 8a2481dfc), or of this series when none is
written. The example, a dialog of the `library` module the recipes build ([module.md](module.md)) that lends
several selected books at once, follows `addons/mass_mailing/wizard/mailing_list_merge.py` and its
`mailing_list_merge_views.xml` (a `TransientModel` filled from the selected records, a form in a dialog, an
action bound to the list), which have the same shape in both series.

## When to use

A dialog that asks the user for a few values and then acts on records: on the ones selected in a list (the
Action menu) or on the record of a form (a button). The wizard is a `models.TransientModel`: its records are
real rows, kept only until the vacuum deletes them, so it stores nothing the business needs. The rule it applies
stays in the model ([model.md](model.md), [compute-constraint.md](compute-constraint.md)); who may run it is
decided by its access rows (the `access` recipe of `odoo-security`).

## Files

1. `library/wizard/library_book_borrow_wizard.py`: the `TransientModel`, one per file, named after the model.
2. `library/wizard/library_book_borrow_wizard_views.xml`: its form view and the window action that opens it.
3. `library/wizard/__init__.py`: `from . import library_book_borrow_wizard`.
4. `library/__init__.py`: the file of [module.md](module.md), which imports `wizard` after `models`, as
   `addons/mass_mailing/__init__.py:7` does in both series; a wizard package nothing imports defines no model,
   and its view stops the install.
5. `library/__manifest__.py`: the manifest of [module.md](module.md), whose `data` lists the views file after
   the security files and before the views that open the wizard, the order of
   `addons/mass_mailing/__manifest__.py` (15.0 line 32, 19.0 line 38).
6. `library/security/ir.model.access.csv`: the file of [module.md](module.md), with a row for
   `model_library_book_borrow_wizard`; a wizard needs its rows like any model.
7. `library/models/library_book.py`: the book of [model.md](model.md), which the wizard writes.

## Example

`library/wizard/__init__.py`:

```python
from . import library_book_borrow_wizard
```

`library/wizard/library_book_borrow_wizard.py`: the books come from the selection, the borrower from the user;
one button lends and closes the dialog, the other lends and opens the borrowed books:

```python id=wizard since=15.0
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class LibraryBookBorrowWizard(models.TransientModel):
    _name = 'library.book.borrow.wizard'
    _description = 'Borrow Books'

    book_ids = fields.Many2many('library.book', string='Books', required=True)
    borrower_id = fields.Many2one('res.partner', string='Borrower', required=True)

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        context = self.env.context
        if 'book_ids' in fields_list and not defaults.get('book_ids') \
                and context.get('active_model') == 'library.book' and context.get('active_ids'):
            defaults['book_ids'] = [Command.set(context['active_ids'])]
        return defaults

    def _borrow(self):
        self.ensure_one()
        unavailable = self.book_ids.filtered(lambda book: book.state != 'available')
        if unavailable:
            raise UserError(_("Not available: %(books)s.", books=', '.join(unavailable.mapped('name'))))
        self.book_ids.write({'state': 'borrowed', 'borrower_id': self.borrower_id.id})

    def action_borrow(self):
        self._borrow()
        return {'type': 'ir.actions.act_window_close'}

    def action_borrow_and_open(self):
        self._borrow()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Borrowed Books"),
            'res_model': 'library.book',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.book_ids.ids)],
        }
```

```python id=wizard since=19.0
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class LibraryBookBorrowWizard(models.TransientModel):
    _name = 'library.book.borrow.wizard'
    _description = 'Borrow Books'

    book_ids = fields.Many2many('library.book', string='Books', required=True)
    borrower_id = fields.Many2one('res.partner', string='Borrower', required=True)

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        context = self.env.context
        if 'book_ids' in fields_list and not defaults.get('book_ids') \
                and context.get('active_model') == 'library.book' and context.get('active_ids'):
            defaults['book_ids'] = [Command.set(context['active_ids'])]
        return defaults

    def _borrow(self):
        self.ensure_one()
        unavailable = self.book_ids.filtered(lambda book: book.state != 'available')
        if unavailable:
            raise UserError(self.env._("Not available: %(books)s.", books=', '.join(unavailable.mapped('name'))))
        self.book_ids.write({'state': 'borrowed', 'borrower_id': self.borrower_id.id})

    def action_borrow(self):
        self._borrow()
        return {'type': 'ir.actions.act_window_close'}

    def action_borrow_and_open(self):
        self._borrow()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Borrowed Books"),
            'res_model': 'library.book',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.book_ids.ids)],
        }
```

`library/wizard/library_book_borrow_wizard_views.xml`: the form, with its buttons in the `<footer>`, and the
action, a dialog (`target` `new`) listed in the Action menu of the book list:

```xml id=wizard-views since=15.0
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_book_borrow_wizard_view_form" model="ir.ui.view">
        <field name="name">library.book.borrow.wizard.form</field>
        <field name="model">library.book.borrow.wizard</field>
        <field name="arch" type="xml">
            <form string="Borrow Books">
                <group>
                    <field name="borrower_id"/>
                </group>
                <field name="book_ids">
                    <tree>
                        <field name="name"/>
                        <field name="isbn"/>
                        <field name="state"/>
                    </tree>
                </field>
                <footer>
                    <button name="action_borrow" type="object" string="Borrow" class="btn-primary" data-hotkey="q"/>
                    <button name="action_borrow_and_open" type="object" string="Borrow and Open" class="btn-secondary"/>
                    <button string="Cancel" special="cancel" class="btn-secondary" data-hotkey="z"/>
                </footer>
            </form>
        </field>
    </record>

    <record id="library_book_borrow_wizard_action" model="ir.actions.act_window">
        <field name="name">Borrow</field>
        <field name="res_model">library.book.borrow.wizard</field>
        <field name="view_mode">form</field>
        <field name="target">new</field>
        <field name="binding_model_id" ref="model_library_book"/>
        <field name="binding_view_types">list</field>
    </record>
</odoo>
```

```xml id=wizard-views since=19.0
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_book_borrow_wizard_view_form" model="ir.ui.view">
        <field name="name">library.book.borrow.wizard.form</field>
        <field name="model">library.book.borrow.wizard</field>
        <field name="arch" type="xml">
            <form string="Borrow Books">
                <group>
                    <field name="borrower_id"/>
                </group>
                <field name="book_ids">
                    <list>
                        <field name="name"/>
                        <field name="isbn"/>
                        <field name="state"/>
                    </list>
                </field>
                <footer>
                    <button name="action_borrow" type="object" string="Borrow" class="btn-primary" data-hotkey="q"/>
                    <button name="action_borrow_and_open" type="object" string="Borrow and Open" class="btn-secondary"/>
                    <button string="Cancel" special="cancel" class="btn-secondary" data-hotkey="x"/>
                </footer>
            </form>
        </field>
    </record>

    <record id="library_book_borrow_wizard_action" model="ir.actions.act_window">
        <field name="name">Borrow</field>
        <field name="res_model">library.book.borrow.wizard</field>
        <field name="view_mode">form</field>
        <field name="target">new</field>
        <field name="binding_model_id" ref="model_library_book"/>
        <field name="binding_view_types">list</field>
    </record>
</odoo>
```

The row of `library/security/ir.model.access.csv` ([module.md](module.md)): the library user, who may write
books, may run the wizard; the manager implies the user:

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_borrow_wizard_user,library.book.borrow.wizard.user,model_library_book_borrow_wizard,group_library_user,1,1,1,0
```

What each part does:

<!-- since=15.0 id=transient-access -->
- A `TransientModel` is checked by `ir.model.access` like any model: `check` has no case for transient models
  (`odoo/addons/base/models/ir_model.py:1786-1822`), and the loader warns "The models ... have no access rules"
  for every model that is not abstract (`odoo/modules/loading.py:250-259`). The class docstring
  (`odoo/models.py:6716-6718`) and a comment of `check` (`odoo/addons/base/models/ir_model.py:1794`) still say
  that every user may create wizard records and see only their own; the code does not do that, and no record
  rule limits a wizard record to its creator.
<!-- end -->

<!-- since=19.0 id=transient-access -->
- A `TransientModel` uses the access rows and record rules of any model, as its docstring says
  (`odoo/orm/models_transient.py:10-16`): `check` has no case for transient models
  (`odoo/addons/base/models/ir_model.py:2157-2190`), and the loader warns "The models ... have no access rules"
  for every model that is not abstract (`odoo/modules/loading.py:250-259`). No record rule limits a wizard
  record to its creator.
<!-- end -->

<!-- since=15.0 id=vacuum -->
- The autovacuum deletes wizard records not written for `transient_age_limit` hours (1.0 by default) and,
  with `osv_memory_count_limit`, the oldest beyond that count, never one younger than five minutes
  (`odoo/models.py:6725-6769`, `odoo/tools/config.py:295-300`).
<!-- end -->

<!-- since=19.0 id=vacuum -->
- The autovacuum deletes wizard records not written for `transient_age_limit` hours (1.0 by default) and,
  with `osv_memory_count_limit`, the oldest beyond that count, never one younger than five minutes
  (`odoo/orm/models_transient.py:22-81`, `odoo/tools/config.py:440-445`).
<!-- end -->

<!-- since=15.0 id=transient-m2o -->
- A `Many2one` from the wizard to a regular model defaults to `ondelete='set null'`, or `'cascade'` when
  required, so a wizard row never blocks deleting the record (`odoo/fields.py:2728-2732`); a `Many2one` from a
  regular model to a wizard is refused (`odoo/fields.py:2748-2751`).
<!-- end -->

<!-- since=19.0 id=transient-m2o -->
- A `Many2one` from the wizard to a regular model defaults to `ondelete='set null'`, or `'cascade'` when
  required, so a wizard row never blocks deleting the record (`odoo/orm/fields_relational.py:276-280`); a
  `Many2one` from a regular model to a wizard is refused (`odoo/orm/fields_relational.py:296-299`).
<!-- end -->

<!-- since=15.0 id=default-get -->
- `default_get(fields_list)` returns the defaults of the fields the form asks for: a `default_<field>` key of
  the context first, then the user defaults and the field's `default` (`odoo/models.py:1381`, `:1406-1410`).
  The override calls `super()` and fills only what is still missing, as
  `addons/mass_mailing/wizard/mailing_list_merge.py:12-28` does. `create` calls it for the fields it is not
  given (`odoo/models.py:4032`, `:1967`), so a test that creates the wizard with the same context gets the same
  books.
<!-- end -->

<!-- since=19.0 id=default-get -->
- `default_get(fields)` returns the defaults of the fields the form asks for: a `default_<field>` key of the
  context first, then the user defaults and the field's `default` (`odoo/orm/models.py:1271`, `:1290-1294`).
  The override calls `super()` and fills only what is still missing, as
  `addons/mass_mailing/wizard/mailing_list_merge.py:12-29` does. `create` calls it for the fields it is not
  given (`odoo/orm/models.py:4802`, `:1592`), so a test that creates the wizard with the same context gets the
  same books. The argument is named `fields` here; the override
  calls it `fields_list` so that it does not hide the `fields` module.
<!-- end -->

<!-- since=15.0 id=active-context -->
- The web client puts the source records in the context: the Action menu of a list sets `active_id`,
  `active_ids` (the selection) and `active_model` (`addons/web/static/src/legacy/js/components/action_menus.js:137-141`),
  and a `type="action"` button of a form sets them to its record
  (`addons/web/static/src/webclient/actions/action_service.js:1191-1195`).
<!-- end -->

<!-- since=19.0 id=active-context -->
- The web client puts the source records in the context: the Action menu of a list sets `active_id`,
  `active_ids` (the selection) and `active_model` (`addons/web/static/src/search/action_menus/action_menus.js:101-105`),
  and a `type="action"` button of a form sets them to its record
  (`addons/web/static/src/webclient/actions/action_service.js:1554-1558`).
<!-- end -->

<!-- since=15.0 id=action-fields -->
- `target` `new` opens the action in a dialog (`odoo/addons/base/models/ir_actions.py:237`).
  `binding_model_id` lists it in the Action menu of that model, in the views `binding_view_types` names
  (default `list,form`, `odoo/addons/base/models/ir_actions.py:35-40`): `list` names the list view there even
  on this series, whose view type is `tree`, as `addons/mass_mailing/wizard/mailing_list_merge_views.xml:35`
  writes it.
<!-- end -->

<!-- since=19.0 id=action-fields -->
- `target` `new` opens the action in a dialog (`odoo/addons/base/models/ir_actions.py:317`).
  `binding_model_id` lists it in the Action menu of that model, in the views `binding_view_types` names
  (default `list,form`, `odoo/addons/base/models/ir_actions.py:74-79`), as
  `addons/mass_mailing/wizard/mailing_list_merge_views.xml:35` writes it.
<!-- end -->

<!-- since=15.0 id=button-return -->
- A `type="object"` button calls the method on the wizard record; a returned dictionary is cleaned and run as
  an action (`addons/web/controllers/main.py:1327-1331`), and anything else closes the dialog, as an explicit
  `{'type': 'ir.actions.act_window_close'}` does (`addons/web/static/src/webclient/actions/action_service.js:1186-1190`).
  `special="cancel"` closes it without calling anything (`:1164-1165`).
<!-- end -->

<!-- since=19.0 id=button-return -->
- A `type="object"` button calls the method on the wizard record; a returned dictionary is cleaned and run as
  an action (`addons/web/controllers/dataset.py:35-41`), and anything else closes the dialog, as an explicit
  `{'type': 'ir.actions.act_window_close'}` does (`addons/web/static/src/webclient/actions/action_service.js:1546-1550`).
  `special="cancel"` closes it without calling anything (`:1524-1525`).
<!-- end -->

<!-- since=15.0 id=returned-mode -->
- A returned window action without `views` gets them from `view_mode`; this series' list mode is `tree`, which
  the web controller renames `list` for the client (`addons/web/controllers/main.py:259-329`).
<!-- end -->

<!-- since=19.0 id=returned-mode -->
- A returned window action without `views` gets them from `view_mode` (`addons/web/controllers/utils.py:23-26`,
  `:105-140`); the list mode is `list`, and a `tree` mode stops the client with "View types not defined tree
  found in act_window action" (`addons/web/static/src/webclient/actions/action_service.js:1215-1233`).
<!-- end -->

A form opens the wizard with a button of type `action` whose `name` is the action's XML id inside `%(...)d`,
which the loader replaces with the id (15.0 `odoo/tools/convert.py:122-138`; 19.0
`odoo/tools/convert.py:105-122`); the button's `context` may add `default_<field>` keys. In a module that depends
on `library`, a header button of the book form:

```xml
<button name="%(library.library_book_borrow_wizard_action)d" type="action" string="Borrow"
        context="{'default_borrower_id': borrower_id}"/>
```

<!-- since=15.0 id=action-groups -->
To show the Action menu entry only to library users, give the action `groups_id`
(`odoo/addons/base/models/ir_actions.py:248`), as the `actions-menus` recipe of `odoo-views-frontend` does for
menus; the access row still decides who may run it.
<!-- end -->

<!-- since=19.0 id=action-groups -->
To show the Action menu entry only to library users, give the action `group_ids`
(`odoo/addons/base/models/ir_actions.py:329`), as the `actions-menus` recipe of `odoo-views-frontend` does for
menus; the access row still decides who may run it.
<!-- end -->

## Conventions

- Put wizards in `library/wizard/`, one model per file and its views beside it in `<file>_views.xml`, as
  `addons/mass_mailing/wizard/` does in both series.
- Name the model after the object and what the dialog does: `library.book.borrow.wizard`.
- Put the buttons in `<footer>`: the main one `btn-primary` with `data-hotkey="q"`, then `Cancel` with
  `special="cancel"`.

<!-- since=15.0 id=cancel-hotkey -->
- Give `Cancel` `data-hotkey="z"`, as `addons/mass_mailing/wizard/mailing_list_merge_views.xml:23` does.
<!-- end -->

<!-- since=19.0 id=cancel-hotkey -->
- Give `Cancel` `data-hotkey="x"`, as `addons/mass_mailing/wizard/mailing_list_merge_views.xml:23` does.
<!-- end -->

- Return `{'type': 'ir.actions.act_window_close'}` to close the dialog, not `True` or nothing, so the intent is
  written.
- Keep the business rule in the model when other code needs it; the wizard collects values and calls it.

## Mistakes

### Give every wizard an access row

Rule: every `TransientModel` has an `ir.model.access` row for each group that opens it, as a regular model does.

Why: no transient case skips the access check, so without a row the click on a button, which saves the wizard,
fails for every user but the superuser with "You are not allowed to create 'Borrow Books'", and the loader only
warns at install.

Exceptions: a wizard only code run as the superuser uses.

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_user,library.book.user,model_library_book,group_library_user,1,1,1,0
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_user,library.book.user,model_library_book,group_library_user,1,1,1,0
access_library_book_borrow_wizard_user,library.book.borrow.wizard.user,model_library_book_borrow_wizard,group_library_user,1,1,1,0
```

<!-- since=15.0 id=access-source -->
Source: `odoo/addons/base/models/ir_model.py:1786-1822`, `odoo/modules/loading.py:250-259`.
<!-- end -->

<!-- since=19.0 id=access-source -->
Source: `odoo/addons/base/models/ir_model.py:2157-2190`, `odoo/modules/loading.py:250-259`.
<!-- end -->

### Check `active_model` before reading `active_ids`

Rule: `default_get` reads `active_ids` only when `active_model` is the model the ids belong to, and leaves the
field empty otherwise.

Why: every action and button that opens the wizard passes its own records as `active_ids`, so a button of
another model's form fills the books with ids of that model, which then point to unrelated books.

Exceptions: a value given as `default_<field>` in the context, which `super()` already returns.

```python
def default_get(self, fields_list):
    defaults = super().default_get(fields_list)
    defaults['book_ids'] = [Command.set(self.env.context.get('active_ids', []))]
    return defaults
```

```python
def default_get(self, fields_list):
    defaults = super().default_get(fields_list)
    if self.env.context.get('active_model') == 'library.book':
        defaults['book_ids'] = [Command.set(self.env.context.get('active_ids', []))]
    return defaults
```

<!-- since=15.0 id=active-source -->
Source: `addons/web/static/src/legacy/js/components/action_menus.js:137-141`, `addons/web/static/src/webclient/actions/action_service.js:1191-1195`, `addons/mass_mailing/wizard/mailing_list_merge.py:17-18`.
<!-- end -->

<!-- since=19.0 id=active-source -->
Source: `addons/web/static/src/search/action_menus/action_menus.js:101-105`, `addons/web/static/src/webclient/actions/action_service.js:1554-1558`, `addons/mass_mailing/wizard/mailing_list_merge.py:18-19`.
<!-- end -->

### Write the embedded list tag of the checkout's series

<!-- since=15.0 id=subview-rule -->
Rule: the list inside a `One2many` or `Many2many` field of the wizard form is `<tree>`, never `<list>`.

Why: only `form`, `tree`, `graph`, `kanban` and `calendar` children are taken as views of the related model;
a `<list>` child stays in the form, so its fields are checked against the wizard, which has no `isbn`, and the
view is refused when the module loads.

Exceptions: none.

```xml
<field name="book_ids">
    <list>
        <field name="isbn"/>
    </list>
</field>
```

```xml
<field name="book_ids">
    <tree>
        <field name="isbn"/>
    </tree>
</field>
```
<!-- end -->

<!-- since=19.0 id=subview-rule -->
Rule: the list inside a `One2many` or `Many2many` field of the wizard form is `<list>`, never `<tree>`.

Why: only `form`, `list`, `graph`, `kanban` and `calendar` children are taken as views of the related model;
a `<tree>` child stays in the form, so its fields are checked against the wizard, which has no `isbn`, and the
view is refused when the module loads.

Exceptions: none.

```xml
<field name="book_ids">
    <tree>
        <field name="isbn"/>
    </tree>
</field>
```

```xml
<field name="book_ids">
    <list>
        <field name="isbn"/>
    </list>
</field>
```
<!-- end -->

<!-- since=15.0 id=subview-source -->
Source: `odoo/addons/base/models/ir_ui_view.py:1395-1401`, `:1405-1410`.
<!-- end -->

<!-- since=19.0 id=subview-source -->
Source: `odoo/addons/base/models/ir_ui_view.py:1977-1984`, `:1986-1991`.
<!-- end -->

<!-- since=19.0 id=returned-mode-rule -->
### Write `list` in the view mode of a returned action

Rule: a window action a wizard method returns names the list mode `list`, never `tree`.

Why: `tree` is no view type any more and nothing renames it, so the client stops with "View types not defined
tree found in act_window action" after the books are already lent.

Exceptions: none.

```python
return {'type': 'ir.actions.act_window', 'res_model': 'library.book', 'view_mode': 'tree,form'}
```

```python
return {'type': 'ir.actions.act_window', 'res_model': 'library.book', 'view_mode': 'list,form'}
```

Source: `addons/web/controllers/utils.py:105-140`, `addons/web/static/src/webclient/actions/action_service.js:1215-1233`.
<!-- end -->

### Keep the reference on the wizard, not on the model

Rule: a wizard points to the records it acts on (`book_ids` on the wizard); a regular model never has a
`Many2one` to a wizard.

Why: a `Many2one` from a regular model to a `TransientModel` is refused when the table is created, so the
module does not install.

Exceptions: none; a `Many2one` from one wizard to another is allowed.

```python
class LibraryBook(models.Model):
    _inherit = 'library.book'

    borrow_wizard_id = fields.Many2one('library.book.borrow.wizard')
```

```python
class LibraryBookBorrowWizard(models.TransientModel):
    _name = 'library.book.borrow.wizard'
    _description = 'Borrow Books'

    book_ids = fields.Many2many('library.book')
```

<!-- since=15.0 id=m2o-source -->
Source: `odoo/fields.py:2748-2751`.
<!-- end -->

<!-- since=19.0 id=m2o-source -->
Source: `odoo/orm/fields_relational.py:296-299`.
<!-- end -->

## Verify

- `oasis --project <root> lint-module library` runs Pylint on the wizard without starting Odoo.
- `oasis --project <root> update-module --compact library <database>` reports a view the loader refuses and
  the "no access rules" warning.
- `oasis --project <root> test-module --compact library` with a test that creates the wizard with the context
  the Action menu sends, in a file imported by `library/tests/__init__.py` (the `model-tests` recipe of
  `odoo-testing`), for example:

```python
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestBorrowWizard(TransactionCase):

    def test_borrow_lends_the_selected_books(self):
        books = self.env['library.book'].create([{'name': 'Dune'}, {'name': 'Emma'}])
        reader = self.env['res.partner'].create({'name': 'Reader'})
        wizard = self.env['library.book.borrow.wizard'].with_context(
            active_model='library.book', active_ids=books.ids,
        ).create({'borrower_id': reader.id})
        self.assertEqual(wizard.book_ids, books)
        self.assertEqual(wizard.action_borrow(), {'type': 'ir.actions.act_window_close'})
        self.assertEqual(set(books.mapped('state')), {'borrowed'})

    def test_borrow_refuses_a_book_already_lent(self):
        lender = self.env['res.partner'].create({'name': 'Lender'})
        dune = self.env['library.book'].create({'name': 'Dune', 'state': 'borrowed', 'borrower_id': lender.id})
        emma = self.env['library.book'].create({'name': 'Emma'})
        reader = self.env['res.partner'].create({'name': 'Reader'})
        wizard = self.env['library.book.borrow.wizard'].with_context(
            active_model='library.book', active_ids=(dune | emma).ids,
        ).create({'borrower_id': reader.id})
        with self.assertRaisesRegex(UserError, 'Not available: Dune'):
            wizard.action_borrow()
        self.assertEqual((dune.state, dune.borrower_id), ('borrowed', lender))
        self.assertEqual((emma.state, emma.borrower_id), ('available', self.env['res.partner']))
```

  The second test is the refused case: one book of the selection is already lent, so `_borrow` raises its
  `UserError` before it writes, and neither book changes.

- On a running server, select books in the Library list and run Action > Borrow as a library user, then as an
  employee, who has no row: Odoo must refuse the second with an access error.
- `oasis --project <root> verify-module --compact library` before handing over.
