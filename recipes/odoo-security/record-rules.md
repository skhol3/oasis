# Recipe: record rules (ir.rule), multi-company rules and sudo

Checked against: every series.

Official docs: 15.0=https://www.odoo.com/documentation/15.0/developer/reference/backend/security.html#record-rules, 19.0=https://www.odoo.com/documentation/19.0/developer/reference/backend/security.html#record-rules

Part of the [security skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written. The groups and the access rows a rule builds on are explained in [access.md](access.md); this recipe
shows the same copies of their files, so it can be followed alone.

The example restricts the `library.book` of the `library` module the recipes build. It needs, from
`odoo-backend` (`references/<series>/` of that skill), `module.md` (the manifest, `models/__init__.py` and the
access CSV) and `model.md` (`library.book`, whose `user_id`, the librarian, and `company_id` the rules
filter on).

## When to use

An access row ([access.md](access.md)) allows an operation on a whole model; a record rule narrows it to the
records its domain matches. Use one when a group may see or change only some records (its own, its team's,
its companies'), and a global rule for company isolation. "The records the user created" are the ones whose
`create_uid` is the user (the rule on it below).

How rules combine (15.0 `odoo/addons/base/models/ir_rule.py:148-170`; 19.0
`odoo/addons/base/models/ir_rule.py:141-174`):

- "Record rules are default-allow" (official security page): with no rule on a model for an operation, the
  access rows alone decide.
- A rule applies only to the operations whose `perm_read`, `perm_write`, `perm_create`, `perm_unlink` is
  true; all four default to true and at least one must be (15.0 `:25-34`; 19.0 `:27-35`).
- **Global** rules (no `groups`; `global` is computed as `not groups`, 15.0 `:64`, 19.0 `:56`) are AND-ed: no
  group can widen them.
- **Group** rules of the user's groups are OR-ed together, then AND-ed with the global ones. Rules of groups
  the user is not in are ignored; when none applies to an operation, only the global rules filter it.
- Superuser mode skips both the rules and the access rows: `_get_rules` returns no rule when `env.su` (15.0
  `:128-129`; 19.0 `:120-121`) and the access check returns true (15.0
  `odoo/addons/base/models/ir_model.py:1787-1789`; 19.0 `odoo/addons/base/models/ir_model.py:2179-2181`).

<!-- since=15.0 id=rule-context -->
- `domain_force` is evaluated with `user` (the current user), `time` (the Python module), `company_ids` (the
  companies enabled in the switcher, by default all the user's companies) and `company_id` (the current
  company) (`odoo/addons/base/models/ir_rule.py:54-59`).
<!-- end -->

<!-- since=19.0 id=rule-context -->
- `domain_force` is evaluated with `user` (the current user), `company_ids` (the companies enabled in the
  switcher, by default all the user's companies) and `company_id` (the current company) only; there is no
  `time` (`odoo/addons/base/models/ir_rule.py:47-51`). A domain that does not evaluate fails the rule's
  constraint, "Invalid domain" (`odoo/addons/base/models/ir_rule.py:64-74`).
<!-- end -->

<!-- since=15.0 id=inherits-rules -->
- A model filters only with its own rules: the rules of an `_inherits` parent do not apply to the child
  (`odoo/addons/base/models/ir_rule.py:148-151`).
<!-- end -->

<!-- since=19.0 id=inherits-rules -->
- The rules of an `_inherits` parent also filter the child, through its stored link field
  (`odoo/addons/base/models/ir_rule.py:144-150`).
<!-- end -->

## Files

1. `library/security/library_groups.xml` and `library/security/ir.model.access.csv`: the groups and rows of
   [access.md](access.md), the same copies.
2. `library/security/library_rules.xml`: the rules, in `<data noupdate="1">` as core modules do (15.0
   `addons/maintenance/security/maintenance.xml:11-70`; 19.0 `addons/maintenance/security/maintenance.xml:18-73`),
   after the groups they name.
3. `library/tests/test_library_rules.py`: allowed and denied paths for a non-admin user of each group,
   imported by `library/tests/__init__.py` (the file of the `model-tests` recipe of `odoo-testing`, shown
   here).
4. `library/__manifest__.py` `data`: groups, access CSV, rules, then views and data.
5. `library_loan_creator/`: an add-on that adds a creator rule on `library.loan`, complete with its manifest,
   its rules and its test (the end of the example).

## Example

`library/__manifest__.py`, the manifest of `module.md` (building only this piece, keep the three
`security/` entries of `data` and drop the others and `assets`):

```python id=manifest-version-bundles since=15.0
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

```python id=manifest-version-bundles since=19.0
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

`library/security/library_groups.xml`, the file of [access.md](access.md): a user group and a manager group
that implies it, with `admin` among the managers.

```xml id=groups-xml since=15.0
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

```xml id=groups-xml since=19.0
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

`library/security/ir.model.access.csv`, the file of `module.md` (building only the book, keep its three rows):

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

`library/security/library_rules.xml`: library users read every book of their companies but write, create and
delete only the books they are the librarian of (`perm_read` false: the rule does not filter reads); managers,
who imply the user group, get a rule that matches everything, OR-ed with the user rule; a global rule isolates
companies, as the multi-company rules of `addons/maintenance/security/maintenance.xml` do (15.0 lines 42-64;
19.0 lines 49-71).

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <data noupdate="1">
        <record id="library_book_rule_user" model="ir.rule">
            <field name="name">Books: users change the books they are the librarian of</field>
            <field name="model_id" ref="model_library_book"/>
            <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
            <field name="domain_force">[('user_id', '=', user.id)]</field>
            <field name="perm_read" eval="False"/>
            <field name="perm_write" eval="True"/>
            <field name="perm_create" eval="True"/>
            <field name="perm_unlink" eval="True"/>
        </record>
        <record id="library_book_rule_manager" model="ir.rule">
            <field name="name">Books: managers change all books</field>
            <field name="model_id" ref="model_library_book"/>
            <field name="groups" eval="[Command.link(ref('group_library_manager'))]"/>
            <field name="domain_force">[(1, '=', 1)]</field>
        </record>
        <record id="library_book_rule_company" model="ir.rule">
            <field name="name">Books: multi-company</field>
            <field name="model_id" ref="model_library_book"/>
            <field name="domain_force">[('company_id', 'in', company_ids + [False])]</field>
        </record>
    </data>
</odoo>
```

`+ [False]` keeps records without a company visible in every company, the form core uses (15.0
`addons/fleet/security/fleet_security.xml:86`; 19.0 `addons/fleet/security/fleet_security.xml:46`); it is
harmless here because `company_id` is required.

The manager rule leaves its four `perm_` flags at their default, true, so it covers every operation the user
rule filters (write, create and delete): the group rules are OR-ed per operation among the rules whose flag for
it is true, so a manager rule without one of those flags leaves managers under the user rule for that operation
(15.0 `odoo/addons/base/models/ir_rule.py:131-136`, `:164-170`; 19.0 `odoo/addons/base/models/ir_rule.py:123-130`,
`:165-173`).

`library/tests/__init__.py`, the file of the `model-tests` recipe (building only this piece, keep the
`test_library_rules` import):

```python
from . import test_library_book
from . import test_library_rules
from . import test_ui
```

`library/tests/test_library_rules.py`:

```python id=rules-test since=15.0
from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestLibraryRules(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='library_user', groups='library.group_library_user')
        cls.manager = new_test_user(cls.env, login='library_manager', groups='library.group_library_manager')
        cls.mine = cls.env['library.book'].create({'name': 'Mine', 'user_id': cls.user.id})
        cls.theirs = cls.env['library.book'].create({'name': 'Theirs', 'user_id': cls.manager.id})
        cls.books = cls.mine | cls.theirs

    def test_user_reads_all_but_writes_only_own(self):
        visible = self.env['library.book'].with_user(self.user).search([('id', 'in', self.books.ids)])
        self.assertEqual(visible, self.books)
        self.mine.with_user(self.user).write({'name': 'Still mine'})
        with self.assertRaises(AccessError):
            self.theirs.with_user(self.user).check_access_rule('write')
        with self.assertRaises(AccessError):
            self.theirs.with_user(self.user).write({'name': 'Taken'})

    def test_manager_writes_all(self):
        self.books.with_user(self.manager).write({'pages': 100})
        self.assertEqual(set(self.books.mapped('pages')), {100})

    def test_other_company_is_hidden(self):
        other = self.env['res.company'].create({'name': 'Other company'})
        hidden = self.env['library.book'].create({'name': 'Elsewhere', 'company_id': other.id})
        self.assertFalse(self.env['library.book'].with_user(self.manager).search([('id', '=', hidden.id)]))

    def test_enabled_companies_filter_the_books(self):
        main = self.env.company
        branch = self.env['res.company'].create({'name': 'Branch'})
        user = new_test_user(self.env, login='library_branch', groups='library.group_library_user',
                             company_id=main.id, company_ids=[Command.set([main.id, branch.id])])
        there = self.env['library.book'].create({'name': 'Branch book', 'company_id': branch.id})
        books = self.env['library.book'].with_user(user)
        self.assertIn(there, books.search([]))
        self.assertNotIn(there, books.with_context(allowed_company_ids=[main.id]).search([]))
```

```python id=rules-test since=19.0
from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestLibraryRules(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='library_user', groups='library.group_library_user')
        cls.manager = new_test_user(cls.env, login='library_manager', groups='library.group_library_manager')
        cls.mine = cls.env['library.book'].create({'name': 'Mine', 'user_id': cls.user.id})
        cls.theirs = cls.env['library.book'].create({'name': 'Theirs', 'user_id': cls.manager.id})
        cls.books = cls.mine | cls.theirs

    def test_user_reads_all_but_writes_only_own(self):
        visible = self.env['library.book'].with_user(self.user).search([('id', 'in', self.books.ids)])
        self.assertEqual(visible, self.books)
        self.mine.with_user(self.user).write({'name': 'Still mine'})
        self.assertFalse(self.theirs.with_user(self.user).has_access('write'))
        with self.assertRaises(AccessError):
            self.theirs.with_user(self.user).write({'name': 'Taken'})

    def test_manager_writes_all(self):
        self.books.with_user(self.manager).write({'pages': 100})
        self.assertEqual(set(self.books.mapped('pages')), {100})

    def test_other_company_is_hidden(self):
        other = self.env['res.company'].create({'name': 'Other company'})
        hidden = self.env['library.book'].create({'name': 'Elsewhere', 'company_id': other.id})
        self.assertFalse(self.env['library.book'].with_user(self.manager).search([('id', '=', hidden.id)]))

    def test_enabled_companies_filter_the_books(self):
        main = self.env.company
        branch = self.env['res.company'].create({'name': 'Branch'})
        user = new_test_user(self.env, login='library_branch', groups='library.group_library_user',
                             company_id=main.id, company_ids=[Command.set([main.id, branch.id])])
        there = self.env['library.book'].create({'name': 'Branch book', 'company_id': branch.id})
        books = self.env['library.book'].with_user(user)
        self.assertIn(there, books.search([]))
        self.assertNotIn(there, books.with_context(allowed_company_ids=[main.id]).search([]))
```

`test_enabled_companies_filter_the_books` gives a user two companies (`new_test_user` passes `company_id` and
`company_ids` to the user's create, 15.0 `odoo/tests/common.py:136-137`; 19.0 `odoo/tests/common.py:221-222`)
and enables one with `allowed_company_ids` in the context, as the company switcher does. Without that key
`company_ids` holds every company of the user (15.0 `odoo/api.py:676-693`; 19.0
`odoo/orm/environments.py:266-283`), so a test that never sets it never sees a book hidden by the companies
the user disabled.

The manager test writes `pages`, not `name`: the unique title of `model.md` refuses one title on two books. The
books are created by the superuser of the test (`cls.env`); `with_user` runs each check as the user it names,
with that user's rules.

A record created through the test's own environment (`cls.env`, `self.env`) belongs to the superuser: the ORM
sets `create_uid` to the user of the environment that creates it (15.0 `odoo/tests/common.py:832`,
`odoo/models.py:4038`; 19.0 `odoo/tests/common.py:1080`, `odoo/orm/models.py:4810`). A rule on `create_uid`
(the creator rule below) is therefore exercised only by records the test creates
`self.env['library.book'].with_user(self.user).create(...)`; on a record created by the superuser it matches
no user, and the test proves only the denied path.

<!-- since=15.0 id=creator-test-needs -->
That create runs everything the model does on a create as the user, so the test gives the user what it needs
and data the model accepts. The constraints run as the user (`odoo/models.py:1378`): a loan's `_check_copies`
reads its book, which needs a read access row and a rule that shows the book to the user
(`odoo/models.py:3306`, `:3339`, `:3410-3412`), else the create fails with an `AccessError`. And it counts the
open loans against the book's `copies` (default 1), so a test that opens two loans of one book creates the book
with `'copies': 2`, else the second create fails with "All 1 copies of ... are on loan.".
<!-- end -->

<!-- since=19.0 id=creator-test-needs -->
That create runs everything the model does on a create, so the test gives the user data the model accepts: a
loan's `_check_copies` counts the open loans against the book's `copies` (default 1), so a test that opens two
loans of one book creates the book with `'copies': 2`, else the second create fails with "All 1 copies of ...
are on loan.". The constraints run as the superuser here (`odoo/orm/models.py:1262-1270`), so the book needs no
read access for them; the user still needs it for every value of the book the test reads through
`with_user(self.user)`, which checks it (`odoo/orm/models.py:3807`).
<!-- end -->

A creator rule added to a model that already has records (a later version of the module, or an add-on that
adds the rule) leaves each of those records with the creator it had: the superuser for the records of data
files and of code run at install, the admin or another user for the rest. No user of the group is their
creator, so the rule lets none of them edit those records; only a rule that matches them, as the manager
rule, does. When users must edit them, decide who owns each one and write it while the module loads: in a
`post-` migration script of the version that adds the rule (`library/migrations/<version>/post-<name>.py`
with `migrate(cr, version)`, run on an update only), or in the `post_init_hook` of an add-on that adds it on
install. Write it into `create_uid`, or into an owner field the rule filters on instead (as the librarian
`user_id` of the example). A `default` on a new owner field does not do it: the existing rows get the value
the default returns while the module loads, as the superuser. `create_uid` keeps a written value only while
the registry loads and the environment is the superuser's, as in those two places; any other create or write
drops it.

The `post_init_hook` of an add-on that adds a creator rule on install and gives the books the superuser created
to the admin, archived books included (`'post_init_hook': 'post_init_hook'` in its manifest):

```python id=owner-hook since=15.0
from odoo import SUPERUSER_ID, api


def post_init_hook(cr, registry):
    env = api.Environment(cr, SUPERUSER_ID, {})
    books = env['library.book'].with_context(active_test=False).search([('create_uid', '=', SUPERUSER_ID)])
    books.write({'create_uid': env.ref('base.user_admin').id})
```

```python id=owner-hook since=19.0
from odoo import SUPERUSER_ID


def post_init_hook(env):
    books = env['library.book'].with_context(active_test=False).search([('create_uid', '=', SUPERUSER_ID)])
    books.write({'create_uid': env.ref('base.user_admin').id})
```

The hook runs before the registry is ready (15.0 `odoo/modules/registry.py:103`; 19.0
`odoo/orm/registry.py:239`), so the write keeps `create_uid`; the same write from a button or a cron drops it.
To hand the books over to someone the users choose later, write the owner field instead (`user_id`), which any
write keeps.

<!-- since=15.0 id=existing-creator-source -->
The data files load as the superuser (`odoo/tools/convert.py:716`, `:785`); the `post-` scripts run after them
(`odoo/modules/loading.py:227`, `odoo/modules/migration.py:105-106`, `:186`) and the hook after the data of an
install, `post_init_hook(cr, registry)` (`odoo/modules/loading.py:237-240`); a new column takes its default for
the existing rows (`odoo/models.py:2760`, `:2766-2767`); and the ORM drops a `create_uid` value unless
`env.uid == SUPERUSER_ID and not self.pool.ready` (`odoo/models.py:3795-3797`, `:4020-4024`).
<!-- end -->

<!-- since=19.0 id=existing-creator-source -->
The data files load as the superuser (`odoo/modules/loading.py:406`, `:219`); the `post-` scripts run after them
(`odoo/modules/loading.py:232`, `odoo/modules/migration.py:151-152`, `:253`) and the hook after the data of an
install, `post_init_hook(env)` (`odoo/modules/loading.py:242-245`); a new column takes its default for the
existing rows (`odoo/orm/models.py:3147`, `:3152-3153`); and the ORM drops a `create_uid` value unless
`env.uid == SUPERUSER_ID and not self.pool.ready` (`odoo/orm/models.py:4398-4400`, `:4792-4794`).
<!-- end -->

A loan's company is its book's: the loan of `compute-constraint.md` of `odoo-backend` declares
`company_id = fields.Many2one(related='book_id.company_id', store=True)`, so a create never passes a company, and a
multi-company rule on loans, `[('company_id', 'in', company_ids + [False])]` as the book's above, filters the
company the book gave. The ORM computes a related field and a stored computed field as the superuser (15.0
`odoo/fields.py:401`, `:409`; 19.0 `odoo/orm/fields.py:448`, `:456`), so filling `company_id` and `duration` from
the book reads it whatever the user's rules.

<!-- since=15.0 id=loan-reads-book -->
Creating a loan as a user still reads its book as that user: `_check_copies` runs as the user and reads the
book's `copies`, so a user who may create loans also needs the book's read row and a rule that shows it (the
paragraph on what the creator test needs, above).
<!-- end -->

<!-- since=19.0 id=loan-reads-book -->
Creating a loan reads its book as the superuser only: the constraints run as the superuser too (the paragraph on
what the creator test needs, above), so the create needs no read access to the book; the user needs it for every
value of the book read through `with_user`.
<!-- end -->

A complete add-on with a creator rule: `library_loan_creator` lets library users change only the loans they
created, and managers every loan. `library` has no rule on `library.loan`, so its access rows alone decided
until now (the user row allows read, write and create, not delete). The add-on depends on `library` and names its
ids with that prefix; the manager rule is needed because managers are also in the user group, whose rule would
otherwise hold them too. A loan created before the add-on keeps the creator it had: the user who created it still
changes it, and only managers change the loans of data files and of code run as the superuser; a hook as above
hands those to someone else.

`library_loan_creator/__manifest__.py`, with an `__init__.py` that holds only a comment (no Python):

```python id=loan-creator-manifest since=15.0
{
    'name': 'Library Loan Creator',
    'version': '15.0.1.0.0',
    'summary': 'Users change only the loans they created',
    'category': 'Services',
    'author': 'Your Company',
    'license': 'LGPL-3',
    'depends': ['library'],
    'data': [
        'security/library_loan_rules.xml',
    ],
    'installable': True,
}
```

```python id=loan-creator-manifest since=19.0
{
    'name': 'Library Loan Creator',
    'version': '19.0.1.0.0',
    'summary': 'Users change only the loans they created',
    'category': 'Services',
    'author': 'Your Company',
    'license': 'LGPL-3',
    'depends': ['library'],
    'data': [
        'security/library_loan_rules.xml',
    ],
    'installable': True,
}
```

`library_loan_creator/security/library_loan_rules.xml`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <data noupdate="1">
        <record id="library_loan_rule_user_created" model="ir.rule">
            <field name="name">Loans: users change the loans they created</field>
            <field name="model_id" ref="library.model_library_loan"/>
            <field name="groups" eval="[Command.link(ref('library.group_library_user'))]"/>
            <field name="domain_force">[('create_uid', '=', user.id)]</field>
            <field name="perm_read" eval="False"/>
        </record>
        <record id="library_loan_rule_manager" model="ir.rule">
            <field name="name">Loans: managers change all loans</field>
            <field name="model_id" ref="library.model_library_loan"/>
            <field name="groups" eval="[Command.link(ref('library.group_library_manager'))]"/>
            <field name="domain_force">[(1, '=', 1)]</field>
        </record>
    </data>
</odoo>
```

`library_loan_creator/tests/__init__.py` holds `from . import test_library_loan_rules`, and
`library_loan_creator/tests/test_library_loan_rules.py` creates each loan as the user who owns it:

```python
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestLibraryLoanRules(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='loan_user', groups='library.group_library_user')
        cls.other = new_test_user(cls.env, login='loan_other', groups='library.group_library_user')
        cls.manager = new_test_user(cls.env, login='loan_manager', groups='library.group_library_manager')
        cls.book = cls.env['library.book'].create({'name': 'Loan Rules Book'})
        cls.borrower = cls.env['res.partner'].create({'name': 'Loan Rules Borrower'})

    def create_loan(self, user):
        return self.env['library.loan'].with_user(user).create(
            {'book_id': self.book.id, 'borrower_id': self.borrower.id})

    def test_user_changes_the_loans_they_created(self):
        loan = self.create_loan(self.user)
        self.assertEqual(loan.create_uid, self.user)
        loan.write({'note': 'Mine'})
        self.assertEqual(loan.note, 'Mine')

    def test_user_cannot_change_the_loan_of_another_user(self):
        loan = self.create_loan(self.other)
        with self.assertRaises(AccessError):
            loan.with_user(self.user).write({'note': 'Taken'})

    def test_manager_changes_every_loan(self):
        loan = self.create_loan(self.other)
        loan.with_user(self.manager).write({'note': 'Checked'})
        self.assertEqual(loan.note, 'Checked')

    def test_user_cannot_change_a_loan_the_superuser_created(self):
        loan = self.env['library.loan'].create({'book_id': self.book.id, 'borrower_id': self.borrower.id})
        self.assertNotEqual(loan.create_uid, self.user)
        with self.assertRaises(AccessError):
            loan.with_user(self.user).write({'note': 'Taken'})

    def test_user_still_reads_every_loan(self):
        loan = self.create_loan(self.other)
        loans = self.env['library.loan'].with_user(self.user)
        self.assertEqual(loans.search([('id', '=', loan.id)]), loan)
        self.assertEqual(loan.with_user(self.user).read(['borrower_id'])[0]['borrower_id'][0], self.borrower.id)

    def test_user_cannot_delete_the_loan_of_another_user(self):
        loan = self.create_loan(self.other)
        with self.assertRaises(AccessError):
            loan.with_user(self.user).unlink()
        self.assertTrue(loan.exists())
```

`test_user_cannot_change_a_loan_the_superuser_created` pins the loans of data files and of code run as the
superuser: a loan created through the test's own environment has the superuser as `create_uid`, so the user rule
matches none of its users and the write is refused; only a manager changes it.

The last two tests pin what the add-on keeps: its user rule leaves reading out (`perm_read` false), and a rule
applies only to the operations it is marked for (15.0 `odoo/addons/base/models/ir_rule.py:132`; 19.0
`odoo/addons/base/models/ir_rule.py:126`), so a user still reads every loan; and a delete is still refused by the
access row of `library`, which gives the user group no `perm_unlink`, checked before any rule (15.0
`odoo/models.py:3648-3649`; 19.0 `odoo/orm/models.py:4211`).

Each test opens one loan of the book, whose `copies` is 1, and rolls it back, so `_check_copies` never refuses
one; a test that opens two loans of the book creates it with `'copies': 2` (above). The book and the borrower are
the superuser's: a user only reads them, which their access rows allow and no rule narrows.

<!-- since=15.0 id=access-methods -->
In code, `records.check_access_rights('write')` checks the access rows (with `raise_exception=False` it returns
a boolean) and `records.check_access_rule('write')` the record rules of `records`, raising an `AccessError`
(`odoo/models.py:3559`, `:3565`); call both. `check_access` and `has_access` do not exist.
<!-- end -->

<!-- since=19.0 id=access-methods -->
In code, `records.check_access('write')` raises an `AccessError` and `records.has_access('write')` returns a
boolean; both cover the access rows and the rules (`odoo/orm/models.py:4108`, `:4125`).
`check_access_rights` and `check_access_rule` are deprecated since 18.0 (`odoo/orm/models.py:4168-4191`).
<!-- end -->

<!-- since=15.0 id=filtered-access -->
`records._filter_access_rules('write')` keeps the allowed subset (`odoo/models.py:3602`;
`_filter_access_rules_python` at `:3631` filters in Python).
<!-- end -->

<!-- since=19.0 id=filtered-access -->
`records._filtered_access('write')` keeps the allowed subset (`odoo/orm/models.py:4132`);
`_filter_access_rules` and `_filter_access_rules_python` are deprecated aliases (`:4193-4200`).
<!-- end -->

<!-- since=15.0 id=sudo-flag -->
`sudo()` keeps the user but skips both checks; its docstring warns it can cross record rules and mix companies
(`odoo/models.py:5259-5291`). `sudo(user)` with a user only logs "deprecated use of sudo(user), use
with_user(user) instead" and acts as `with_user` (`:5286-5288`).
<!-- end -->

<!-- since=19.0 id=sudo-flag -->
`sudo()` keeps the user but skips both checks; its docstring warns it can cross record rules and mix companies
(`odoo/orm/models.py:5975-5999`). It takes only a boolean: `sudo(user)` fails `assert isinstance(flag, bool)`
(`:5996`).
<!-- end -->

So read or write only the fields needed, on records already checked, and never return sudo records to the
caller unfiltered. `with_user(user)` runs as that user with its rules: use it in tests.

<!-- since=15.0 id=check-company-domain -->
A `Many2one` with `check_company=True` gets the company domain in the form only when it has no `domain` of its
own (`odoo/fields.py:2651-2652`).
<!-- end -->

<!-- since=19.0 id=check-company-domain -->
A `Many2one` with `check_company=True` gets the company domain in the form added to its own `domain`
(`odoo/orm/fields_relational.py:150-158`).
<!-- end -->

<!-- since=15.0 id=json-route -->
A controller that returns records to the web client runs as the logged-in user, so the rules apply unless it
switches to `sudo()`; a JSON route there takes `type='json'`, as the only route types are `'http'` and `'json'`
(`odoo/http.py:451`).
<!-- end -->

<!-- since=19.0 id=json-route -->
A controller that returns records to the web client runs as the logged-in user, so the rules apply unless it
switches to `sudo()`; a JSON route there takes `type='jsonrpc'`, and `type='json'` is a deprecated alias that
warns (`odoo/http.py:812-818`).
<!-- end -->

`check_access`, `has_access` and `_filtered_access` are not on the official security page of either series;
those points rely on the source.

A rule of a module that extends `library` names the `library` ids with their prefix,
`<field name="model_id" ref="library.model_library_book"/>` and `ref('library.group_library_user')`; an id without
one is looked up in that module. It is OR-ed with the `library` rules of the same groups like any other (the rule
on widening below).

## Conventions

- Put the rules in `<data noupdate="1">`, after the groups they name, as core modules do.
<!-- since=15.0 id=rule-name-convention -->
- Name a rule after its model, who it applies to and what it lets them do (`Books: managers change all books`):
  the access error a user in debug mode gets lists the failing rules by that name
  (`odoo/addons/base/models/ir_rule.py:245-266`).
<!-- end -->

<!-- since=19.0 id=rule-name-convention -->
- Name a rule after its model, who it applies to and what it lets them do (`Books: managers change all books`):
  the access error a user in debug mode gets lists the failing rules by that name
  (`odoo/addons/base/models/ir_rule.py:253-259`).
<!-- end -->

- Write `[(1, '=', 1)]` for a rule that matches everything, as the manager rule of the example does.

## Mistakes

### Remove an operation from the access row, not with `perm_read="False"`

Rule: an operation a group must not do is 0 in its access row, never a rule whose `perm_` flag for it is false.

Why: `perm_read` false on a rule means the rule does not filter reads, so every record stays readable; it
never forbids the operation.

Exceptions: a rule that should filter only writes, as the user rule of the example, sets the read flag false on
purpose.

```xml
<odoo>
    <record id="library_book_rule_no_read" model="ir.rule">
        <field name="name">Books: employees do not read</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('base.group_user'))]"/>
        <field name="perm_read" eval="False"/>
    </record>
</odoo>
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_user,library.book.user,model_library_book,group_library_user,1,1,1,0
```

<!-- since=15.0 id=perm-flag-source -->
Source: `odoo/addons/base/models/ir_rule.py:25-28`, `:131-136`.
<!-- end -->

<!-- since=19.0 id=perm-flag-source -->
Source: `odoo/addons/base/models/ir_rule.py:27-30`, `:123-130`.
<!-- end -->

### Isolate companies in one global rule and put ownership in group rules

Rule: a rule without `groups` filters on the company only; a rule on ownership (`user_id`) names its groups.

Why: global rules are AND-ed for every user, admins included, so an ownership rule without group hides other
librarians' books from the managers too; several global rules on one model can leave no record at all, which
the 19.0 security page warns about.

Exceptions: none; one global company rule per model, the rest in group rules.

```xml
<odoo>
    <record id="library_book_rule_own" model="ir.rule">
        <field name="name">Books: own books</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="domain_force">[('user_id', '=', user.id)]</field>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="library_book_rule_own" model="ir.rule">
        <field name="name">Books: own books</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="domain_force">[('user_id', '=', user.id)]</field>
    </record>
</odoo>
```

<!-- since=15.0 id=global-source -->
Source: `odoo/addons/base/models/ir_rule.py:162-170`.
<!-- end -->

<!-- since=19.0 id=global-source -->
Source: `odoo/addons/base/models/ir_rule.py:160-173`.
<!-- end -->

### Give the manager a rule that matches everything

Rule: when the user group has a restricting rule and the manager group implies it, the manager group has its own
rule for the same operations with `[(1, '=', 1)]`.

Why: the manager implies the user group, so the user rule applies to managers too; without a manager rule to
OR it with, managers are restricted to their own books, and a manager rule that leaves out one of the user
rule's operations (`perm_write` false) restricts them on that one.

Exceptions: a manager that should be restricted like the user.

```xml
<odoo>
    <record id="library_book_rule_user" model="ir.rule">
        <field name="name">Books: own books</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="domain_force">[('user_id', '=', user.id)]</field>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="library_book_rule_user" model="ir.rule">
        <field name="name">Books: own books</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="domain_force">[('user_id', '=', user.id)]</field>
    </record>
    <record id="library_book_rule_manager" model="ir.rule">
        <field name="name">Books: all books</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_manager'))]"/>
        <field name="domain_force">[(1, '=', 1)]</field>
    </record>
</odoo>
```

<!-- since=15.0 id=manager-source -->
Source: `odoo/addons/base/models/ir_rule.py:131-136`, `:155`, `:164-170`.
<!-- end -->

<!-- since=19.0 id=manager-source -->
Source: `odoo/addons/base/models/ir_rule.py:123-130`, `:158`, `:165-173`.
<!-- end -->

### Filter the records a user created on `create_uid`

Rule: a rule on "the records the user created" compares `create_uid` with `user.id`, never a field of its own
whose default is the current user.

Why: the ORM sets `create_uid` to the creating user and drops any value a create or write gives it, while a
field with a default can be set to another user in the create values or changed later. It is set before the
rule's create check runs, so the rule always matches the user's new record. When users must create, leave
`perm_create` at its default true, as the example does; false makes no difference to them, since the rule then
only stops applying to create, where it refused nothing. Set it false only when another rule of the user's groups
limits creating: group rules are joined with OR, so a true one here lifts that limit. Forbid creating in the
access row.

Exceptions: a model with `_log_access = False` has no `create_uid`; an owner that can be handed over, as the
librarian `user_id` of the example, is a field of its own.

```xml
<odoo>
    <record id="library_book_rule_created" model="ir.rule">
        <field name="name">Books: users change the books they created</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="domain_force">[('creator_id', '=', user.id)]</field>
        <field name="perm_read" eval="False"/>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="library_book_rule_created" model="ir.rule">
        <field name="name">Books: users change the books they created</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="domain_force">[('create_uid', '=', user.id)]</field>
        <field name="perm_read" eval="False"/>
    </record>
</odoo>
```

<!-- since=15.0 id=create-uid-source -->
Source: `odoo/models.py:3793-3800`, `:4020-4024`, `:4038`, `:4261`, `addons/coupon/security/coupon_security.xml:6`, `odoo/addons/base/models/ir_rule.py:27`, `:131-132`, `:168-170`.
<!-- end -->

<!-- since=19.0 id=create-uid-source -->
Source: `odoo/orm/models.py:4394-4401`, `:4788-4792`, `:4810`, `:4959`, `addons/base_import/security/base_import_security.xml:6`, `odoo/addons/base/models/ir_rule.py:29`, `:126`, `:171-173`.
<!-- end -->

### Create the records of a creator rule's test as the user

Rule: a test of a rule on `create_uid` creates its records `with_user(user).create(...)` as the user the rule
matches, never through `self.env` or `cls.env`.

Why: a record created through the test's own environment has the superuser as `create_uid`, so the creator
rule matches it for no user: the allowed path fails, or a test that expects only refusals passes without
exercising the rule.

Exceptions: a record the test means to belong to someone else, as the book of another user a denied path
needs.

```python
def test_user_changes_the_books_they_created(self):
    book = self.env['library.book'].create({'name': 'Mine'})
    book.with_user(self.user).write({'pages': 10})
```

```python
def test_user_changes_the_books_they_created(self):
    book = self.env['library.book'].with_user(self.user).create({'name': 'Mine'})
    book.write({'pages': 10})
    self.assertEqual(book.create_uid, self.user)
```

<!-- since=15.0 id=creator-test-source -->
Source: `odoo/tests/common.py:832`, `odoo/models.py:4038`.
<!-- end -->

<!-- since=19.0 id=creator-test-source -->
Source: `odoo/tests/common.py:1080`, `odoo/orm/models.py:4810`.
<!-- end -->

### Narrow a group's access in its existing rule, not with another group rule

Rule: a condition that restricts a group goes into the domain of that group's existing rule, or into a global
rule when it holds for everyone, never into a second rule of the same group.

Why: the rules of a user's groups are OR-ed for each operation, so a second rule of `group_library_user` that
grants write on the books of the user's companies matches the books the ownership rule left out, and users then
edit every librarian's books: a new group rule widens access, it never narrows it.

Exceptions: widening is the point (a manager rule); a condition that must hold for everyone goes in a global
rule, which is AND-ed.

```xml
<odoo>
    <record id="library_book_rule_user_company" model="ir.rule">
        <field name="name">Books: users change the books of their companies</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="domain_force">[('company_id', 'in', company_ids)]</field>
        <field name="perm_read" eval="False"/>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="library_book_rule_user" model="ir.rule">
        <field name="name">Books: users change their books of their companies</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="groups" eval="[Command.link(ref('group_library_user'))]"/>
        <field name="domain_force">[('user_id', '=', user.id), ('company_id', 'in', company_ids)]</field>
        <field name="perm_read" eval="False"/>
    </record>
</odoo>
```

<!-- since=15.0 id=narrow-source -->
Source: `odoo/addons/base/models/ir_rule.py:164-170`.
<!-- end -->

<!-- since=19.0 id=narrow-source -->
Source: `odoo/addons/base/models/ir_rule.py:165-173`.
<!-- end -->

### Prove a changed `noupdate` rule on a fresh install

Rule: a changed rule of a `noupdate="1"` block is proven with `verify-module`, which installs the module fresh,
not with `update-module` alone.

Why: an update does not overwrite a record of a `noupdate="1"` block that already exists, so the changed domain
never reaches an existing database and the update "passes".

Exceptions: a rule outside a `noupdate` block, which an update rewrites.

```bash
oasis --project <root> update-module --compact library <database>
```

```bash
oasis --project <root> verify-module --compact library
```

<!-- since=15.0 id=noupdate-source -->
Source: `odoo/tools/convert.py:507-510`.
<!-- end -->

<!-- since=19.0 id=noupdate-source -->
Source: `odoo/tools/convert.py:357-360`.
<!-- end -->

### Filter companies on `company_ids`

Rule: a multi-company rule compares `company_id` with `company_ids` (`'in'`), never with `company_id` (`'='`).

Why: `company_id` is only the current company, so a rule on it hides the records of the other companies the
user enabled in the switcher.

Exceptions: drop `+ [False]` only when records without a company must be hidden; with an optional `company_id`
it keeps them visible.

```xml
<odoo>
    <record id="library_book_rule_company" model="ir.rule">
        <field name="name">Books: multi-company</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="domain_force">[('company_id', '=', company_id)]</field>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="library_book_rule_company" model="ir.rule">
        <field name="name">Books: multi-company</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="domain_force">[('company_id', 'in', company_ids + [False])]</field>
    </record>
</odoo>
```

<!-- since=15.0 id=company-ids-source -->
Source: `odoo/addons/base/models/ir_rule.py:54-59`, `odoo/api.py:676-693`.
<!-- end -->

<!-- since=19.0 id=company-ids-source -->
Source: `odoo/addons/base/models/ir_rule.py:47-51`, `odoo/orm/environments.py:266-283`.
<!-- end -->

### Check access with the methods of the checkout's series

<!-- since=15.0 id=check-access-rule -->
Rule: code that switches to `sudo()` first calls `check_access_rights` and `check_access_rule` as the user,
never `check_access` or `has_access`.

Why: `check_access` and `has_access` do not exist on this series, so the call raises `AttributeError`.

Exceptions: code that does not switch to `sudo()` needs no explicit check: the ORM checks the current user.

```python
def action_mark_lost(self):
    if not self.has_access('write'):
        return False
    self.sudo().write({'state': 'lost'})
    return True
```

```python
def action_mark_lost(self):
    self.check_access_rights('write')
    self.check_access_rule('write')
    self.sudo().write({'state': 'lost'})
    return True
```
<!-- end -->

<!-- since=19.0 id=check-access-rule -->
Rule: code that switches to `sudo()` first calls `check_access` (or tests `has_access`) as the user, never
`check_access_rights` or `check_access_rule`.

Why: `check_access_rights` and `check_access_rule` are deprecated aliases here and emit a `DeprecationWarning`
when called; `check_access` does both checks.

Exceptions: code that does not switch to `sudo()` needs no explicit check: the ORM checks the current user.

```python
def action_mark_lost(self):
    self.check_access_rights('write')
    self.check_access_rule('write')
    self.sudo().write({'state': 'lost'})
    return True
```

```python
def action_mark_lost(self):
    self.check_access('write')
    self.sudo().write({'state': 'lost'})
    return True
```
<!-- end -->

<!-- since=15.0 id=check-access-source -->
Source: `odoo/models.py:3559`, `:3565`.
<!-- end -->

<!-- since=19.0 id=check-access-source -->
Source: `odoo/orm/models.py:4108`, `:4125`, `:4168-4191`.
<!-- end -->

<!-- since=19.0 id=time-rule -->
### Keep `time` out of `domain_force`

Rule: a `domain_force` uses only `user`, `company_ids` and `company_id`, never `time`; it compares with a stored
field instead.

Why: the evaluation context of this series has no `time`, so the rule fails its domain constraint and the
install stops with "Invalid domain".

Exceptions: none; compare with a stored field the model computes instead.

```xml
<odoo>
    <record id="library_book_rule_published" model="ir.rule">
        <field name="name">Books: published ones</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="domain_force">[('date_published', '&lt;=', time.strftime('%Y-%m-%d'))]</field>
    </record>
</odoo>
```

```xml
<odoo>
    <record id="library_book_rule_published" model="ir.rule">
        <field name="name">Books: published ones</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="domain_force">[('date_published', '!=', False)]</field>
    </record>
</odoo>
```

Source: `odoo/addons/base/models/ir_rule.py:47-51`, `:64-74`.
<!-- end -->

### Switch the user with `with_user`, not `sudo(user)`

Rule: code that runs as another user calls `with_user(user)`, and passes `sudo()` no argument or a boolean.

<!-- since=15.0 id=sudo-user-why -->
Why: `sudo(user)` only works through a deprecation path that logs a warning with a stack trace on every call,
and the name says superuser while the records run as the user with its rules.
<!-- end -->

<!-- since=19.0 id=sudo-user-why -->
Why: `sudo()` accepts only a boolean here, so `sudo(user)` fails with an `AssertionError`.
<!-- end -->

Exceptions: none.

```python
book.sudo(self.user).write({'name': 'Taken'})
```

```python
book.with_user(self.user).write({'name': 'Taken'})
```

<!-- since=15.0 id=sudo-user-source -->
Source: `odoo/models.py:5286-5288`.
<!-- end -->

<!-- since=19.0 id=sudo-user-source -->
Source: `odoo/orm/models.py:5996`.
<!-- end -->

### Fix the rule, not the caller, after an access error

Rule: an `AccessError` a user should not get is fixed in the access row or the rule that refuses it, never by
wrapping the failing call in `sudo()`.

Why: `sudo()` around the failing call hides the bug, skips every rule and can mix companies; the next user of
the method inherits the hole.

Exceptions: a narrow read the user may not do but the feature needs (a count, a sequence), on records already
checked, with a comment that says why.

```python
def action_borrow(self):
    self.sudo().write({'state': 'borrowed', 'borrower_id': self.env.user.partner_id.id})
```

```python
def action_borrow(self):
    self.write({'state': 'borrowed', 'borrower_id': self.env.user.partner_id.id})
```

<!-- since=15.0 id=fix-rule-source -->
Source: `odoo/models.py:5264-5271`.
<!-- end -->

<!-- since=19.0 id=fix-rule-source -->
Source: `odoo/orm/models.py:5978-5985`.
<!-- end -->

### Test rules as a user of each group

Rule: a rule test runs each allowed and denied operation `with_user` a non-admin user of the group it covers,
never as `self.env` or `base.user_admin`.

Why: `self.env` of a test is the superuser, which skips the rules, and `base.user_admin` is a manager, whose
rule matches everything; neither shows what the user group sees.

Exceptions: none.

```python
def test_user_cannot_take_a_book(self):
    self.theirs.write({'name': 'Taken'})
```

```python
def test_user_cannot_take_a_book(self):
    with self.assertRaises(AccessError):
        self.theirs.with_user(self.user).write({'name': 'Taken'})
```

<!-- since=15.0 id=test-rules-source -->
Source: `odoo/tests/common.py:832`, `odoo/addons/base/models/ir_rule.py:128-129`.
<!-- end -->

<!-- since=19.0 id=test-rules-source -->
Source: `odoo/tests/common.py:1080`, `odoo/addons/base/models/ir_rule.py:120-121`.
<!-- end -->

## Verify

- `oasis --project <root> module-info library --section security` lists each rule with its model and groups
  (or global).
- `oasis --project <root> model-info library.book` confirms the fields a `domain_force` names exist (a wrong name
  fails the rule's domain check at install).
- `oasis --project <root> verify-module --compact library`: fresh install (noupdate rules created), update
  and tests.
- `oasis --project <root> test-module --compact library` runs the allowed and denied tests per group.
