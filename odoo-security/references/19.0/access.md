# Recipe: groups and model access (ir.model.access.csv)

Checked against: 19.0.

Official docs: [19.0](https://www.odoo.com/documentation/19.0/developer/reference/backend/security.html#access-rights)

Part of the [security skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written. Record rules, which narrow an allowed operation to some records, are in [record-rules.md](record-rules.md).

The example adds the groups of the `library` module the recipes build. It needs, from `odoo-backend`
(`references/<series>/` of that skill), `module.md` (the manifest, `models/__init__.py` and the access CSV)
and `model.md` (`library.book`). The CSV also has the rows of `library.loan` (`compute-constraint.md`) and
`library.author` (`inheritance.md`) and the row of the wizard `library.book.borrow.wizard` (`wizards.md`);
building only the book, keep its three rows.

## When to use

A module adds a model, or a group that grants operations on a model. Every concrete model, wizards
(`TransientModel`) included, needs at least one `ir.model.access` row, or only the superuser can use it: the
loader only warns "The models [...] have no access rules in module ..." (`odoo/modules/loading.py:259` in both
series). The usual shape is a *user* group with limited rights and a *manager* group that implies it and adds
the rest.

## Files

1. `library/security/library_groups.xml`: the groups, and the record that names their application, before
   anything that refers to them.
2. `library/security/ir.model.access.csv`: one row per model and group; it names the groups, so it comes
   after them. The file is the one of `module.md`, shown here unchanged.
3. The record rules of [record-rules.md](record-rules.md), then views, menus and data.
4. `library/__manifest__.py` `data`: in that order, security first, as `addons/fleet/__manifest__.py:32-33`
   does in both series.

The model XML id `model_<model with dots as underscores>` (`model_library_book`) exists as soon as the model
is loaded, before the `data` files; a model of another module takes that module's prefix
(`sale.model_sale_order`). So a module that extends `library` writes `library.group_library_user` in
`group_id:id` and `library.model_library_book` in `model_id:id` for the `library` ones, its own without a prefix.

## Example

`library/__manifest__.py`, the manifest of `module.md` (building only this piece, keep the two first `data`
entries and drop the others and `assets`):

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

`library/security/library_groups.xml`: a group's application is its `privilege_id`, a `res.groups.privilege`
whose `category_id` is the `ir.module.category` (`odoo/addons/base/models/res_groups.py:36`,
`odoo/addons/base/models/res_groups_privilege.py:13`); `res.groups` has no `category_id`. The shape is the one of
`addons/maintenance/security/maintenance.xml:3-16`. The manager implies the user, who implies `base.group_user`
(internal user), so a manager has every right of both; `user_ids` puts `admin` in the manager group.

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

`Command` is in the evaluation context of data files in both series (15.0 `odoo/tools/convert.py:58`; 19.0
`odoo/tools/convert.py:45`), so `Command.link(...)` replaces the numeric `(4, id)` that older files write.

`library/security/ir.model.access.csv`, the file of `module.md`:

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_employee,library.book.employee,model_library_book,base.group_user,1,0,0,0
access_library_book_user,library.book.user,model_library_book,group_library_user,1,1,1,0
access_library_book_manager,library.book.manager,model_library_book,group_library_manager,1,1,1,1
access_library_loan_employee,library.loan.employee,model_library_loan,base.group_user,1,0,0,0
access_library_loan_user,library.loan.user,model_library_loan,group_library_user,1,1,1,0
access_library_loan_manager,library.loan.manager,model_library_loan,group_library_manager,1,1,1,1
access_library_author_employee,library.author.employee,model_library_author,base.group_user,1,0,0,0
access_library_author_user,library.author.user,model_library_author,group_library_user,1,1,1,0
access_library_author_manager,library.author.manager,model_library_author,group_library_manager,1,1,1,1
access_library_book_borrow_wizard_user,library.book.borrow.wizard.user,model_library_book_borrow_wizard,group_library_user,1,1,1,0
```

The header is the one the loader suggests (`odoo/modules/loading.py:260` in both series); the columns are the
`ir.model.access` fields `name`, `model_id`, `group_id`, `perm_read`, `perm_write`, `perm_create` and
`perm_unlink` (15.0 `odoo/addons/base/models/ir_model.py:1717-1724`; 19.0
`odoo/addons/base/models/ir_model.py:2101-2108`). The matrix: every internal user reads; the library user
reads, writes and creates; only the manager deletes. The wizard row lets the library user, who may write
books, run the borrow dialog; it grants no delete because the vacuum deletes wizard records as the superuser (15.0
`odoo/models.py:6769`; 19.0 `odoo/orm/models_transient.py:79-80`).

The rows of a user's groups add up: an operation is allowed when an active row of one of the user's groups,
or a row without group, grants it (`odoo/addons/base/models/ir_model.py:2157-2175`).

In code, test membership with `self.env.user.has_group('library.group_library_manager')`, the full XML id
(15.0 `odoo/addons/base/models/res_users.py:895`; 19.0 `odoo/addons/base/models/res_users.py:1089`).

The names below differ between the series; `oasis --project <root> model-info res.groups` lists the ones of the
checkout.

- A group specification such as `'library.group_library_user,!library.group_library_manager'` is checked with
  `self.env.user.has_groups(spec)` (`odoo/addons/base/models/res_users.py:1057`); `user_has_groups` no longer
  exists.

- `sequence` orders the groups of a privilege (`_order = 'privilege_id, sequence, name, id'`,
  `odoo/addons/base/models/res_groups.py:14`, `:35`).

- A group's users are `user_ids`, the users put in it explicitly (`odoo/addons/base/models/res_groups.py:17`).

- A user's groups are `group_ids`, the ones given explicitly (write this one in data and tests), and
  `all_group_ids`, which adds the implied ones (`odoo/addons/base/models/res_users.py:267-268`); `groups_id` no
  longer exists.

- A group name is unique per privilege, `UNIQUE (privilege_id, name)`
  (`odoo/addons/base/models/res_groups.py:39`).

- The groups a group implies, transitively, are `all_implied_ids`, and the groups that imply it
  `implied_by_ids`; `implied_ids` holds the direct ones (`odoo/addons/base/models/res_groups.py:69-77`).

- A row without group that grants an operation logs "Rule ... has no group, this is a deprecated feature"
  (`odoo/addons/base/models/ir_model.py:2229`) and applies to every user.

The official security page of neither series describes `res.groups.privilege` or the order of the groups;
those points rely on the source.

## Conventions

- Name a row `access_<model with dots as underscores>_<group>` and its `name` `<model>.<group>`, the id the
  loader's warning suggests (`access_<model>`) followed by the group.

- Name the access file `security/ir.model.access.csv`: a CSV data file loads into the model its file name spells
  (`odoo/tools/convert.py:721-722`).

- Link groups with `Command.link(ref('<group>'))`, not the numeric `(4, ref('<group>'))`.

## Mistakes

### List the groups before the CSV that names them

Rule: in the manifest `data`, the file that defines a group comes before every access CSV whose `group_id:id`
names it.

Why: the loader reads `data` in order, so a CSV row whose group is not loaded yet stops the install with "No
matching record found for external id".

Exceptions: rows that name only groups of other modules (`base.group_user`) may come before the groups file.

```python
{
    'data': [
        'security/ir.model.access.csv',
        'security/library_groups.xml',
    ],
}
```

```python
{
    'data': [
        'security/library_groups.xml',
        'security/ir.model.access.csv',
    ],
}
```

Source: `odoo/modules/loading.py:55`, `odoo/addons/base/models/ir_fields.py:542-551`, `:592`, `addons/fleet/__manifest__.py:32-33`.

### Write the model XML id in `model_id:id`

Rule: `model_id:id` holds `model_<model with dots as underscores>`, with the module prefix for a model of another
module (`sale.model_sale_order`), never the model name.

Why: the column takes an XML id; the model name (`library.book`) is not one, so the import fails, and a model
of another module without its prefix is looked up in this module.

Exceptions: none.

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_employee,library.book.employee,library.book,base.group_user,1,0,0,0
access_sale_order_library,sale.order.library,model_sale_order,group_library_user,1,0,0,0
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_employee,library.book.employee,model_library_book,base.group_user,1,0,0,0
access_sale_order_library,sale.order.library,sale.model_sale_order,group_library_user,1,0,0,0
```

Source: `odoo/addons/base/models/ir_model.py:63-65`, `odoo/addons/base/models/ir_fields.py:546-549`.

### Write the group fields of the checkout's series

Rule: a `res.groups` record names its application with `privilege_id` and its users with `user_ids`, never
`category_id` or `users`.

Why: `category_id` and `users` do not exist on `res.groups` here, so a group written for 15.0 fails the
install with "Invalid field".

Exceptions: `name`, `implied_ids` and `comment` are the same in every series.

```xml
<odoo>
    <record id="group_library_manager" model="res.groups">
        <field name="name">Manager</field>
        <field name="category_id" ref="base.module_category_services"/>
        <field name="users" eval="[Command.link(ref('base.user_admin'))]"/>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="group_library_manager" model="res.groups">
        <field name="name">Manager</field>
        <field name="privilege_id" ref="res_groups_privilege_library"/>
        <field name="user_ids" eval="[Command.link(ref('base.user_admin'))]"/>
    </record>
</odoo>
```

Source: `odoo/addons/base/models/res_groups.py:14-17`, `:35-36`, `odoo/orm/models.py:4661-4662`.

### Write the user groups field of the checkout's series

Rule: the values of a `res.users` create or write name the groups `group_ids`, never `groups_id`.

Why: `groups_id` does not exist on `res.users` here; a create raises "Invalid field 'groups_id' in
'res.users'" and a write "Invalid field 'groups_id' on model 'res.users'".

Exceptions: `new_test_user(env, login, groups='...')` takes XML ids and fills the field of its series.

```python
user = env['res.users'].create({
    'name': 'Reader',
    'login': 'reader',
    'groups_id': [(6, 0, [env.ref('library.group_library_user').id])],
})
```

```python
user = env['res.users'].create({
    'name': 'Reader',
    'login': 'reader',
    'group_ids': [(6, 0, [env.ref('library.group_library_user').id])],
})
```

Source: `odoo/addons/base/models/res_users.py:267-268`, `odoo/orm/models.py:4661-4662`, `:4412-4413`, `odoo/tests/common.py:221-222`.

### Give every row a group

Rule: every row of `ir.model.access.csv` fills `group_id:id`; a read for every employee names `base.group_user`.

Why: a row without group applies to every user, portal and public users included, so it opens the model far
wider than intended.

Exceptions: none; even a read for everybody names `base.group_user` (internal users) or the portal group.

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_all,library.book.all,model_library_book,,1,1,1,0
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_employee,library.book.employee,model_library_book,base.group_user,1,0,0,0
access_library_book_user,library.book.user,model_library_book,group_library_user,1,1,1,0
```

Source: `odoo/addons/base/models/ir_model.py:2168-2171`, `:2229`.

### Make the manager group imply the user group

Rule: the manager group's `implied_ids` links the user group of the same application, not only
`base.group_user`.

Why: a manager that does not imply the user lacks the user's rows and record rules, and the user form no longer
orders the two groups as levels of one privilege.

Exceptions: groups that are meant to be independent (a separate feature), not levels of one application.

```xml
<odoo>
    <record id="group_library_manager" model="res.groups">
        <field name="name">Manager</field>
        <field name="implied_ids" eval="[Command.link(ref('base.group_user'))]"/>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="group_library_manager" model="res.groups">
        <field name="name">Manager</field>
        <field name="implied_ids" eval="[Command.link(ref('group_library_user'))]"/>
    </record>
</odoo>
```

Source: `odoo/addons/base/models/res_groups.py:69-73`, `:354`, `odoo/addons/base/models/res_users.py:268`, `odoo/addons/base/models/ir_rule.py:158`.

### Grant each group only the operations of its matrix

Rule: each row grants its group only the operations the written access matrix gives it; a user row is not a
copy of the manager row.

Why: a row copied from the manager's gives the user group delete (or write) rights nobody decided, and no test
fails because the allowed path still works.

Exceptions: none; write the intended matrix first and grant only that.

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_user,library.book.user,model_library_book,group_library_user,1,1,1,1
access_library_book_manager,library.book.manager,model_library_book,group_library_manager,1,1,1,1
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_user,library.book.user,model_library_book,group_library_user,1,1,1,0
access_library_book_manager,library.book.manager,model_library_book,group_library_manager,1,1,1,1
```

Source: `odoo/addons/base/models/ir_model.py:2160-2175`.

### Test access as a user of each group, not as admin

Rule: an access test runs each allowed and denied operation `with_user` a user of the group it covers, made
with `new_test_user`, never as `self.env` or `base.user_admin`.

Why: the test environment is the superuser, and `base.user_admin` is usually a manager, so neither proves what
the user group may or may not do.

Exceptions: none.

```python
def test_user_cannot_delete(self):
    book = self.env['library.book'].create({'name': 'Dune'})
    book.unlink()
```

```python
def test_user_cannot_delete(self):
    user = new_test_user(self.env, login='library_user', groups='library.group_library_user')
    book = self.env['library.book'].create({'name': 'Dune'})
    with self.assertRaises(AccessError):
        book.with_user(user).unlink()
```

Source: `odoo/tests/common.py:1080`, `odoo/addons/base/models/ir_model.py:2179-2181`.

### Check a group by its full XML id

Rule: `has_group` gets the XML id with its module, `library.group_library_manager`, never the id alone.

Why: `has_group` looks the XML id up as written and an unknown one has no group, so without the module prefix
the check is silently false for every user.

Exceptions: none.

```python
if self.env.user.has_group('group_library_manager'):
    self.state = 'lost'
```

```python
if self.env.user.has_group('library.group_library_manager'):
    self.state = 'lost'
```

Source: `odoo/addons/base/models/res_users.py:1117-1119`, `odoo/tools/set_expression.py:146-151`.

### Prefix the groups and models of `library` in an add-on's CSV

Rule: the access CSV of an add-on that depends on `library` (here `library_member`, with a model
`library.reservation` of its own) writes the groups and models of `library` with their prefix,
`library.group_library_user` and `library.model_library_book`, and its own ids without one.

Why: an id without a dot is read as an id of the module whose file loads, `library_member.group_library_user`,
which does not exist, so the install stops with "Module loading library_member failed: file
library_member/security/ir.model.access.csv could not be processed" and "No matching record found for external
id 'group_library_user'".

Exceptions: the ids of `base` and other modules always take their prefix too (`base.group_user`).

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_reservation_user,library.reservation.user,model_library_reservation,group_library_user,1,1,1,0
access_library_book_member,library.book.member,model_library_book,group_library_user,1,0,0,0
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_reservation_user,library.reservation.user,model_library_reservation,library.group_library_user,1,1,1,0
access_library_book_member,library.book.member,library.model_library_book,library.group_library_user,1,0,0,0
```

Source: `odoo/orm/models.py:918`, `odoo/addons/base/models/ir_fields.py:546-549`, `:592`, `odoo/tools/convert.py:758`.

## Verify

- `oasis --project <root> model-info res.groups` and
  `oasis --project <root> model-info res.users --field group_ids` (or `--field groups_id`) confirm the field
  names of the checkout's series before writing them.
- `oasis --project <root> module-info library --section security` lists the groups, the ACL rows per model and
  the rules as the module declares them; `--section data` the `data` order.
- `oasis --project <root> update-module --compact library <database>` reports the "have no access rules"
  warning and install errors.
- `oasis --project <root> verify-module --compact library` (fresh install, update, tests) and
  `oasis --project <root> test-module --compact library` with tests that use a non-admin user of each group
  (`with_user`), for allowed and denied operations.

## Changed from 15.0

- Example, `library/__manifest__.py`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`, `'web.assets_qweb'`
- Example, "`library/security/library_groups.xml`: a group's application is...": adds `privilege_id`, `res.groups.privilege`, `res.groups`, `user_ids`; drops `Library`, `parent_id`, `users`
- Example, `library/security/library_groups.xml`: adds `id="res_groups_privilege_library"`, `model="res.groups.privilege"`, `<field name="sequence">10</field>`, `name="privilege_id"`, `ref="res_groups_privilege_library"`, `<field name="sequence">20</field>`, `name="user_ids"`; drops `id="module_category_library"`, `model="ir.module.category"`, `name="parent_id"`, `ref="module_category_library"`, `name="users"`
- Example, "The rows of a user's...": reworded; its `path:line` sources change
- Example, "A group specification such as...": adds `self.env.user.has_groups(spec)`, `user_has_groups`; drops `self.user_has_groups(spec)`, `res.users`, `has_groups`
- Example, "`sequence` orders the groups of...": adds `_order = 'privilege_id, sequence, name, id'`; drops `res.groups`, `_order = 'name'`, `"Invalid field 'sequence' on model 'res.groups'"`
- Example, "A group's users are `user_ids`,...": adds `user_ids`; drops `users`
- Example, "A user's groups are `group_ids`,...": reworded; its `path:line` sources change
- Example, "A group name is unique...": adds `UNIQUE (privilege_id, name)`; drops `unique (category_id, name)`
- Example, "The groups a group implies,...": adds `all_implied_ids`, `implied_by_ids`; drops `trans_implied_ids`
- Example, "A row without group that...": adds `"Rule ... has no group, this is a deprecated feature"`
- Conventions: only its `path:line` sources change
- Rule "List the groups before the CSV that names them": only its `path:line` sources change
- Rule "Write the model XML id in `model_id:id`": only its `path:line` sources change
- Rule "Write the group fields of the checkout's series": good form adds `name="privilege_id"`, `ref="res_groups_privilege_library"`, `name="user_ids"`; drops `name="category_id"`, `ref="module_category_library"`, `name="users"`
- Rule "Write the user groups field of the checkout's series": good form adds `'group_ids'`; drops `'groups_id'`
- Rule "Give every row a group": only its `path:line` sources change
- Rule "Make the manager group imply the user group": reworded; its `path:line` sources change
- Rule "Grant each group only the operations of its matrix": only its `path:line` sources change
- Rule "Test access as a user of each group, not as admin": only its `path:line` sources change
- Rule "Check a group by its full XML id": explanation drops `"External ID ... must be fully qualified"`
- Rule "Prefix the groups and models of `library` in an add-on's CSV": only its `path:line` sources change
