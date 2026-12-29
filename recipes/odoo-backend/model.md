# Recipe: a new model and its fields

Checked against: every series.

Official docs: 15.0=https://www.odoo.com/documentation/15.0/developer/reference/backend/orm.html, 19.0=https://www.odoo.com/documentation/19.0/developer/reference/backend/orm.html

Part of the [backend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written. The example, the `library.book` of the `library` module the recipes build ([module.md](module.md)),
follows `addons/lunch/models/lunch_product.py` and `lunch_supplier.py` (fields, company and currency) and
`addons/analytic/models/analytic_account.py` (display name and name search).

## When to use

A module needs a new business object (its own table): a `models.Model` with `_name`. For a field added to
an existing model use `_inherit` ([inheritance.md](inheritance.md)); computed fields, constraints and
`create`/`write` overrides are in [compute-constraint.md](compute-constraint.md); the module skeleton is in
[module.md](module.md).

A model such as a library member, with a unique email, required values and archived records hidden, takes its
rules from four recipes; read each where it is:

- unique and present: the unique `name` bullet of the Example below, and the rule "Make a unique value that must
  be present `required=True`" of [compute-constraint.md](compute-constraint.md);
- unique whatever its case, as an email: the bullet on a value unique whatever its case in
  [compute-constraint.md](compute-constraint.md), which says which part of `mail.blacklist` to follow;
- archived hidden, its unique value kept: the `active` and archived bullets below; the list keeps no `active`
  domain, the rule "Let `active` hide archived records, not a domain" of the `views` recipe of
  `odoo-views-frontend`;
- the tests: `test_name_is_unique`, `test_name_is_required`, `test_a_create_without_a_name_is_refused` and
  `test_list_hides_archived_books` of the `model-tests` recipe of `odoo-testing`.

## Files

1. `library/models/library_book.py`: one model per file, file named after the model. This recipe gives its
   final content; [compute-constraint.md](compute-constraint.md) repeats the same copy for its loans.
2. `library/models/__init__.py`: `from . import library_book` among the imports of [module.md](module.md).
3. `library/security/ir.model.access.csv`: the rows of `model_library_book` ([module.md](module.md)).
4. Views, the action and the menu: the `views` and `actions-menus` recipes of `odoo-views-frontend`, listed in
   the manifest `data` after the CSV.

## Example

`library/models/library_book.py`, final: its fields are the ones the other recipes use (`user_id` and
`company_id` for the record rules, `pages`, `copies` and `author_id` for the views, the widget and the tests),
and it refers to no model of another recipe:

```python id=book-display-name-search since=15.0
import threading
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression


class LibraryBook(models.Model):
    _name = 'library.book'
    _description = 'Library Book'
    _order = 'name, id'

    name = fields.Char(required=True)
    isbn = fields.Char(string='ISBN', index=True)
    author_id = fields.Many2one('res.partner', string='Author', index=True)
    date_published = fields.Date()
    pages = fields.Integer(default=1)
    copies = fields.Integer(default=1)
    loan_duration = fields.Integer(string='Loan Days', default=14)
    state = fields.Selection(
        [('available', 'Available'), ('borrowed', 'Borrowed'), ('lost', 'Lost')],
        default='available', required=True,
    )
    borrower_id = fields.Many2one('res.partner', string='Borrower')
    active = fields.Boolean(default=True)
    user_id = fields.Many2one('res.users', string='Librarian', default=lambda self: self.env.user)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    price = fields.Monetary(currency_field='currency_id', group_operator='avg', help="Replacement cost of one copy.")

    _sql_constraints = [
        ('name_unique', 'UNIQUE (name)', 'A book with this title already exists.'),
    ]

    def name_get(self):
        return [(book.id, f'[{book.isbn}] {book.name}' if book.isbn else book.name) for book in self]

    @api.depends('isbn')
    def _compute_display_name(self):
        super()._compute_display_name()

    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, name_get_uid=None):
        if name and operator in ('ilike', 'like', '=', '=like', '=ilike'):
            domain = expression.AND([args or [], ['|', ('name', operator, name), ('isbn', operator, name)]])
            return self._search(domain, limit=limit, access_rights_uid=name_get_uid)
        return super()._name_search(name, args=args, operator=operator, limit=limit, name_get_uid=name_get_uid)

    @api.constrains('pages')
    def _check_pages(self):
        for book in self:
            if book.pages < 1:
                raise ValidationError(_("%(book)s needs at least one page.", book=book.name))

    @api.model
    def _cron_mark_lost(self, days=90, batch_size=100):
        domain = [('state', '=', 'borrowed'), ('write_date', '<', fields.Datetime.now() - timedelta(days=days))]
        auto_commit = not getattr(threading.current_thread(), 'testing', False)
        books = self.search(domain, limit=batch_size)
        while books:
            books.write({'state': 'lost'})
            if auto_commit:
                self.env.cr.commit()
            books = self.search(domain, limit=batch_size)
```

```python id=book-display-name-search since=19.0
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LibraryBook(models.Model):
    _name = 'library.book'
    _description = 'Library Book'
    _order = 'name, id'
    _rec_names_search = ['name', 'isbn']

    name = fields.Char(required=True)
    isbn = fields.Char(string='ISBN', index='btree_not_null')
    author_id = fields.Many2one('res.partner', string='Author', index=True)
    date_published = fields.Date()
    pages = fields.Integer(default=1)
    copies = fields.Integer(default=1)
    loan_duration = fields.Integer(string='Loan Days', default=14)
    state = fields.Selection(
        [('available', 'Available'), ('borrowed', 'Borrowed'), ('lost', 'Lost')],
        default='available', required=True,
    )
    borrower_id = fields.Many2one('res.partner', string='Borrower')
    active = fields.Boolean(default=True)
    user_id = fields.Many2one('res.users', string='Librarian', default=lambda self: self.env.user)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    price = fields.Monetary(currency_field='currency_id', aggregator='avg', help="Replacement cost of one copy.")

    _name_unique = models.Constraint('UNIQUE (name)', 'A book with this title already exists.')

    @api.depends('name', 'isbn')
    def _compute_display_name(self):
        for book in self:
            book.display_name = f'[{book.isbn}] {book.name}' if book.isbn else book.name

    @api.constrains('pages')
    def _check_pages(self):
        for book in self:
            if book.pages < 1:
                raise ValidationError(self.env._("%(book)s needs at least one page.", book=book.name))

    @api.model
    def _cron_mark_lost(self, days=90, batch_size=100):
        domain = [('state', '=', 'borrowed'), ('write_date', '<', fields.Datetime.now() - timedelta(days=days))]
        books = self.search(domain, limit=batch_size)
        remaining = len(books) if len(books) < batch_size else self.search_count(domain)
        self.env['ir.cron']._commit_progress(remaining=remaining)
        books.write({'state': 'lost'})
        self.env['ir.cron']._commit_progress(len(books))
```

What each part does:

<!-- since=15.0 id=orm-source -->
- The ORM is `odoo/models.py`, `odoo/fields.py` and `odoo/api.py`: read field and model behavior there.
<!-- end -->

<!-- since=19.0 id=orm-source -->
- The ORM lives in `odoo/orm/` (`models.py`, `fields*.py`, `decorators.py`, `environments.py`,
  `commands.py`), re-exported by `odoo/fields`, `odoo/models` and `odoo/api` (`odoo/fields/__init__.py:5`,
  `odoo/models/__init__.py:7`, `odoo/api/__init__.py:5`): read field and model behavior there.
<!-- end -->

- `_description` is the label users see; a model without it logs "The model ... has no _description"
  (15.0 `odoo/models.py:716-717`; 19.0 `odoo/orm/model_classes.py:274-275`).
- `_order` is the default `ORDER BY` of `search` and of the list view; end it with `id` so the order is
  stable. The default is `'id'`.
- `_rec_name` names the field that labels a record; it defaults to `name` when the model has one (the book
  needs none), and a name that is not a field fails with "Invalid _rec_name" (15.0
  `odoo/models.py:3036-3040`; 19.0 `odoo/orm/model_classes.py:435-439`). The loan of
  [compute-constraint.md](compute-constraint.md) has no `name` and sets `_rec_name = 'book_id'`.

<!-- since=15.0 id=display-name -->
- The label of a record is what `name_get` returns, `(id, label)` pairs (`odoo/models.py:1845`, as
  `addons/analytic/models/analytic_account.py:145` adds the code); the many2one fields, the form title and
  the name search show it. The `display_name` field is computed from `name_get` (`odoo/models.py:1828-1843`)
  and depends only on `_rec_name`; the `@api.depends('isbn')` override adds the other field it reads, since
  the dependencies of a compute are collected along the class hierarchy (`odoo/fields.py:516-527`).
<!-- end -->

<!-- since=19.0 id=display-name -->
- The label of a record is `display_name`, computed by `_compute_display_name` from `_rec_name`
  (`odoo/orm/models.py:1439-1454`); override it, with `@api.depends` on the fields it reads, to build
  another label, as `addons/analytic/models/analytic_account.py:105` does. `name_get` no longer exists.
<!-- end -->

<!-- since=15.0 id=name-search -->
- Name search (the many2one input, `name_search`) looks in `_rec_name` only; to search another field
  override `_name_search(name, args, operator, limit, name_get_uid)` and return the ids of `_search`, as
  `addons/analytic/models/analytic_account.py:156-172` does (the default is `odoo/models.py:1916-1929`).
<!-- end -->

<!-- since=19.0 id=name-search -->
- Name search looks in the fields of `_rec_names_search` (`odoo/orm/models.py:433`, read by
  `_search_display_name` at `:1457-1470`); for anything else override `_search_display_name(operator, value)`
  and return a domain, as `addons/analytic/models/analytic_account.py:18` lists its fields. `_name_search` no
  longer exists.
<!-- end -->

<!-- since=15.0 id=aggregator -->
- `group_operator='avg'` sets how a grouped list or pivot aggregates the field (`odoo/fields.py:285`); the
  default for numbers is a sum.
<!-- end -->

<!-- since=19.0 id=aggregator -->
- `aggregator='avg'` sets how a grouped list or pivot aggregates the field; `group_operator` is a
  deprecated alias since 18.0 (`odoo/orm/fields.py:485-487`).
<!-- end -->

<!-- since=15.0 id=index-kinds -->
- `index` is a boolean: `index=True` creates a plain btree index (`odoo/fields.py:140`,
  `odoo/modules/registry.py:473-477`).
<!-- end -->

<!-- since=19.0 id=index-kinds -->
- `index` names a kind: `True` or `'btree'`, `'btree_not_null'` (the ISBN, often empty), `'trigram'`
  (`odoo/orm/fields.py:109-117`).
<!-- end -->

- `Monetary` takes its currency from `currency_field`, which defaults to `currency_id`; the named field must
  exist on the model, or setup fails with "Field ... with unknown currency_field" (15.0
  `odoo/fields.py:1487-1498`; 19.0 `odoo/orm/fields_numeric.py:223-234`). A related `currency_id`, as here
  and in `addons/lunch/models/lunch_product.py` (15.0 line 29, 19.0 line 26), is the usual source.
- `Many2one` with `required=True` defaults to `ondelete='restrict'` (`company_id`), otherwise to
  `'set null'` (`author_id`); `required` with `'set null'` is refused (15.0 `odoo/fields.py:2732-2737`; 19.0
  `odoo/orm/fields_relational.py:282-286`). A `One2many` needs the comodel's `Many2one` back to this model,
  and its values are written with `Command` (`from odoo.fields import Command`; 15.0
  `odoo/fields.py:3002`; 19.0 `odoo/fields/__init__.py:19`).
- `author_id` and `borrower_id` point to contacts (`res.partner`), so the book needs no model of another
  recipe; an author of [inheritance.md](inheritance.md) owns such a contact.
- `active = fields.Boolean(default=True)` makes the book archivable: every search leaves out the records whose
  `active` is false unless its domain names `active` or the context sets `active_test=False` (15.0
  `odoo/models.py:4484-4489`; 19.0 `odoo/orm/models.py:5377-5385`), so lists, many2one inputs and `search` in
  code skip archived books with no domain of their own.
- `Selection` takes a list of `(value, label)` pairs; extend it from another module with `selection_add`
  ([inheritance.md](inheritance.md)).
- `company_id` with `default=lambda self: self.env.company` and the `with_company`, `check_company=True` and
  `_check_company_auto` attributes work the same in both series (`addons/lunch/models/lunch_product.py`,
  15.0 lines 19-29, 19.0 lines 16-26); the multi-company record rule of the `record-rules` recipe filters on
  it.

<!-- since=15.0 id=sql-constraint -->
- `_sql_constraints` (the unique title) and `_check_pages` (a Python constraint) are explained in
  [compute-constraint.md](compute-constraint.md); the `model-tests` recipe tests both. The message of
  `_check_pages` is translated with `_` from `odoo`.
<!-- end -->

<!-- since=19.0 id=sql-constraint -->
- `_name_unique` (a `models.Constraint`) and `_check_pages` (a Python constraint) are explained in
  [compute-constraint.md](compute-constraint.md); the `model-tests` recipe tests both. The message of
  `_check_pages` is translated with `self.env._` (`odoo/orm/environments.py:315`).
<!-- end -->

- The unique `name` is also `required=True`: PostgreSQL's `UNIQUE` treats empty values (NULL) as distinct, so
  the constraint alone lets any number of books without a title through ([compute-constraint.md](compute-constraint.md)
  cites where the ORM stores an empty value as NULL and `required=True` makes the column `NOT NULL`). Any value
  that must be present and unique takes `required=True` beside its constraint the same way, such as a member's
  `email` under `UNIQUE (email)`; only a value some records may lack, unique when set (an ISBN), stays
  optional.
- An archived record keeps its unique value: the constraint is on the table, archived rows included (15.0
  `odoo/models.py:2906`, `odoo/tools/sql.py:148`; 19.0 `odoo/orm/table_objects.py:122`,
  `odoo/tools/sql.py:486-488`), and only searches leave archived records out. A new book with the title of an
  archived one is refused by the constraint although no list shows that book; unarchive it, or change its
  title, instead.

<!-- since=15.0 id=access-check -->
- Code that must check the current user's rights before acting (for example before a `sudo()`) calls
  `check_access_rights(operation)` for the access rows and `check_access_rule(operation)` for the record
  rules of `self` (`odoo/models.py:3559`, `:3565`); there is no `check_access`.
<!-- end -->

<!-- since=19.0 id=access-check -->
- Code that must check the current user's rights before acting (for example before a `sudo()`) calls
  `check_access(operation)`, which checks the access rows and the record rules of `self` and raises, or
  `has_access(operation)`, which returns a boolean (`odoo/orm/models.py:4108`, `:4125`);
  `check_access_rights` and `check_access_rule` are deprecated since 18.0 (`odoo/orm/models.py:4168-4185`).
<!-- end -->

## Conventions

- One model per file, named after the model with dots as underscores: `library.book` in `library_book.py`.
- End `_order` with `id`, so records with the same values keep a stable order.
- Give a model of one company a required `company_id` with `default=lambda self: self.env.company`.

## Mistakes

### Give every model a description and an access row

Rule: every new `_name` model sets `_description` and has an `ir.model.access` row for each group that uses it.

Why: without `_description` the log warns at every start, and without an access row the model works for the
superuser only.

Exceptions: none.

```python
from odoo import fields, models


class LibraryBook(models.Model):
    _name = 'library.book'

    name = fields.Char(required=True)
```

```python
from odoo import fields, models


class LibraryBook(models.Model):
    _name = 'library.book'
    _description = 'Library Book'

    name = fields.Char(required=True)
```

<!-- since=15.0 id=description-source -->
Source: `odoo/models.py:716-717`, `odoo/modules/loading.py:259`.
<!-- end -->

<!-- since=19.0 id=description-source -->
Source: `odoo/orm/model_classes.py:274-275`, `odoo/modules/loading.py:259`.
<!-- end -->

### Set `_rec_name` on a model without `name`

Rule: a model without a `name` field sets `_rec_name` to the field that labels its records (`book_id`).

<!-- since=15.0 id=rec-name-why -->
Why: the label becomes `library.loan,7` and the name search warns "Cannot execute name_search, no _rec_name
defined".
<!-- end -->

<!-- since=19.0 id=rec-name-why -->
Why: the label becomes `library.loan,7`, and the name search warns "Cannot search on display_name, no _rec_name
or _rec_names_search defined" and matches every record.
<!-- end -->

Exceptions: a model that overrides its display name and name search itself.

```python
from odoo import fields, models


class LibraryLoan(models.Model):
    _name = 'library.loan'
    _description = 'Library Loan'

    book_id = fields.Many2one('library.book', required=True)
```

```python
from odoo import fields, models


class LibraryLoan(models.Model):
    _name = 'library.loan'
    _description = 'Library Loan'
    _rec_name = 'book_id'

    book_id = fields.Many2one('library.book', required=True)
```

<!-- since=15.0 id=rec-name-source -->
Source: `odoo/models.py:1860-1862`, `:1925-1926`.
<!-- end -->

<!-- since=19.0 id=rec-name-source -->
Source: `odoo/orm/models.py:1452-1454`, `:1466-1470`.
<!-- end -->

### Build the label with the method of the checkout's series

<!-- since=15.0 id=label-rule -->
Rule: the label of a record is built by an override of `name_get`, never by a `_compute_display_name` override
alone.

Why: on this series the many2one fields and the name search show what `name_get` returns; a
`_compute_display_name` override alone changes the `display_name` field and nothing users see in a
many2one.

Exceptions: none.

```python
from odoo import api, models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    @api.depends('name', 'isbn')
    def _compute_display_name(self):
        for book in self:
            book.display_name = f'[{book.isbn}] {book.name}' if book.isbn else book.name
```

```python
from odoo import models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    def name_get(self):
        return [(book.id, f'[{book.isbn}] {book.name}' if book.isbn else book.name) for book in self]
```
<!-- end -->

<!-- since=19.0 id=label-rule -->
Rule: the label of a record is built by an override of `_compute_display_name`, never by `name_get` or
`_name_search`.

Why: `name_get` and `_name_search` are never called on this series, so a method copied from older code
silently leaves the default label and search.

Exceptions: none.

```python
from odoo import models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    def name_get(self):
        return [(book.id, f'[{book.isbn}] {book.name}' if book.isbn else book.name) for book in self]
```

```python
from odoo import api, models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    @api.depends('name', 'isbn')
    def _compute_display_name(self):
        for book in self:
            book.display_name = f'[{book.isbn}] {book.name}' if book.isbn else book.name
```
<!-- end -->

<!-- since=15.0 id=label-source -->
Source: `odoo/models.py:1828-1843`, `:1845`, `:1913-1914`.
<!-- end -->

<!-- since=19.0 id=label-source -->
Source: `odoo/orm/models.py:1439-1454`, `:1456-1470`.
<!-- end -->

### Depend on every field the label reads

<!-- since=15.0 id=label-depends-rule -->
Rule: a `name_get` that reads a field besides `_rec_name` comes with a `_compute_display_name` override that
calls `super()` under `@api.depends` on that field.

Why: `display_name` is computed from `name_get` but depends only on `_rec_name`, so a `name_get` that also
reads `isbn` leaves the label stale in the cache after the ISBN changes, in the form and the many2one fields of
the same request; an `_compute_display_name` override with `@api.depends('isbn')` adds the dependency, since
dependencies are collected along the class hierarchy.

Exceptions: a label built from `_rec_name` alone.

```python
from odoo import models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    def name_get(self):
        return [(book.id, f'[{book.isbn}] {book.name}' if book.isbn else book.name) for book in self]
```

```python
from odoo import api, models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    def name_get(self):
        return [(book.id, f'[{book.isbn}] {book.name}' if book.isbn else book.name) for book in self]

    @api.depends('isbn')
    def _compute_display_name(self):
        super()._compute_display_name()
```
<!-- end -->

<!-- since=19.0 id=label-depends-rule -->
Rule: an override of `_compute_display_name` carries `@api.depends` on every field it reads.

Why: an override without `@api.depends` keeps only the dependency of the base method, `_rec_name`, since
dependencies are collected along the class hierarchy, so the label stays stale in the cache after the ISBN
changes, in the form and the many2one fields of the same request.

Exceptions: a label built from `_rec_name` alone.

```python
from odoo import models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    def _compute_display_name(self):
        for book in self:
            book.display_name = f'[{book.isbn}] {book.name}' if book.isbn else book.name
```

```python
from odoo import api, models


class LibraryBook(models.Model):
    _inherit = 'library.book'

    @api.depends('name', 'isbn')
    def _compute_display_name(self):
        for book in self:
            book.display_name = f'[{book.isbn}] {book.name}' if book.isbn else book.name
```
<!-- end -->

<!-- since=15.0 id=label-depends-source -->
Source: `odoo/models.py:1828`, `odoo/fields.py:516-528`.
<!-- end -->

<!-- since=19.0 id=label-depends-source -->
Source: `odoo/orm/models.py:1439`, `odoo/orm/fields.py:584-596`.
<!-- end -->

### Write the field attributes of the checkout's series

<!-- since=15.0 id=attributes-rule -->
Rule: a field sets its aggregate with `group_operator=` and its index with `index=True`, never `aggregator=` or
an index kind such as `'btree_not_null'`.

Why: `aggregator=` only logs "Field ...: unknown parameter" and the average is missing, and
`index='btree_not_null'` is merely truthy, so it creates a plain btree index.

Exceptions: `index=True` is valid in every series.

```python
from odoo import fields

price = fields.Monetary(aggregator='avg')
isbn = fields.Char(index='btree_not_null')
```

```python
from odoo import fields

price = fields.Monetary(group_operator='avg')
isbn = fields.Char(index=True)
```
<!-- end -->

<!-- since=19.0 id=attributes-rule -->
Rule: a field sets its aggregate with `aggregator=`, never `group_operator=`, and names its index kind when a
plain btree does not fit (`index='btree_not_null'` for a column that is mostly empty).

Why: `group_operator=` still works but warns "Since Odoo 18, 'group_operator' is deprecated" whenever the
module is loaded, which hides real warnings.

Exceptions: `index=True` is valid in every series.

```python
from odoo import fields

price = fields.Monetary(group_operator='avg')
isbn = fields.Char(index=True)
```

```python
from odoo import fields

price = fields.Monetary(aggregator='avg')
isbn = fields.Char(index='btree_not_null')
```
<!-- end -->

<!-- since=15.0 id=attributes-source -->
Source: `odoo/fields.py:285`, `:476-479`, `odoo/modules/registry.py:473-477`.
<!-- end -->

<!-- since=19.0 id=attributes-source -->
Source: `odoo/orm/fields.py:109-117`, `:485-487`.
<!-- end -->

### Check access with the methods of the checkout's series

<!-- since=15.0 id=check-access-rule -->
Rule: code that checks the user's rights before a `sudo()` calls `check_access_rights(operation)` and
`check_access_rule(operation)`, never `check_access`.

Why: `check_access` does not exist on this series (`AttributeError`), and `check_access_rights` alone checks
the access rows but not the record rules.

Exceptions: code that does not switch to `sudo()` needs no explicit check: the ORM checks the current user.

```python
def action_mark_lost(self):
    self.check_access('write')
    self.sudo().write({'state': 'lost'})
```

```python
def action_mark_lost(self):
    self.check_access_rights('write')
    self.check_access_rule('write')
    self.sudo().write({'state': 'lost'})
```
<!-- end -->

<!-- since=19.0 id=check-access-rule -->
Rule: code that checks the user's rights before a `sudo()` calls `check_access(operation)`, or
`has_access(operation)` for a boolean, never `check_access_rights` and `check_access_rule`.

Why: `check_access_rights` and `check_access_rule` are deprecated aliases here and warn when called;
`check_access` does both checks.

Exceptions: code that does not switch to `sudo()` needs no explicit check: the ORM checks the current user.

```python
def action_mark_lost(self):
    self.check_access_rights('write')
    self.check_access_rule('write')
    self.sudo().write({'state': 'lost'})
```

```python
def action_mark_lost(self):
    self.check_access('write')
    self.sudo().write({'state': 'lost'})
```
<!-- end -->

<!-- since=15.0 id=check-access-source -->
Source: `odoo/models.py:3559`, `:3565`.
<!-- end -->

<!-- since=19.0 id=check-access-source -->
Source: `odoo/orm/models.py:4108`, `:4125`, `:4168-4185`.
<!-- end -->

### Point a `Monetary` field to a currency field of the model

Rule: a `Monetary` field names in `currency_field` (by default `currency_id`) a currency field of its own
model.

Why: setup asserts the currency field exists, so the module fails to install.

Exceptions: none; a model without a currency of its own takes the company's through a related field.

```python
from odoo import fields, models


class LibraryBook(models.Model):
    _name = 'library.book'
    _description = 'Library Book'

    price = fields.Monetary()
```

```python
from odoo import fields, models


class LibraryBook(models.Model):
    _name = 'library.book'
    _description = 'Library Book'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    price = fields.Monetary(currency_field='currency_id')
```

<!-- since=15.0 id=monetary-source -->
Source: `odoo/fields.py:1487-1498`.
<!-- end -->

<!-- since=19.0 id=monetary-source -->
Source: `odoo/orm/fields_numeric.py:223-234`.
<!-- end -->

### Keep `ondelete='set null'` off required many2one fields

Rule: a required `Many2one` takes `ondelete='restrict'` (its default) or `'cascade'`, never `'set null'`.

Why: a required field cannot be emptied when its target is deleted, so setup refuses the field.

Exceptions: none.

```python
from odoo import fields

company_id = fields.Many2one('res.company', required=True, ondelete='set null')
```

```python
from odoo import fields

company_id = fields.Many2one('res.company', required=True, ondelete='restrict')
```

<!-- since=15.0 id=ondelete-source -->
Source: `odoo/fields.py:2732-2737`.
<!-- end -->

<!-- since=19.0 id=ondelete-source -->
Source: `odoo/orm/fields_relational.py:282-286`.
<!-- end -->

### Give a `One2many` the `Many2one` it is the inverse of

Rule: a `One2many` names as its second argument a `Many2one` of the comodel that points back to this model.

<!-- since=15.0 id=one2many-why -->
Why: a `One2many` finds its records through the comodel field named second, so when the comodel has no field
of that name the registry setup fails with a `KeyError` and the module does not load.
<!-- end -->

<!-- since=19.0 id=one2many-why -->
Why: a `One2many` finds its records through the comodel field named second, so when the comodel has no field
of that name the registry setup fails with "'book_id' declared in ... does not exist on 'library.loan'" and the
module does not load.
<!-- end -->

Exceptions: none; the `Many2one` points back to this model.

```python
from odoo import fields, models


class LibraryLoan(models.Model):
    _name = 'library.loan'
    _description = 'Library Loan'

    book = fields.Char()


class LibraryBook(models.Model):
    _inherit = 'library.book'

    loan_ids = fields.One2many('library.loan', 'book_id')
```

```python
from odoo import fields, models


class LibraryLoan(models.Model):
    _name = 'library.loan'
    _description = 'Library Loan'

    book_id = fields.Many2one('library.book', required=True)


class LibraryBook(models.Model):
    _inherit = 'library.book'

    loan_ids = fields.One2many('library.loan', 'book_id')
```

<!-- since=15.0 id=one2many-source -->
Source: `odoo/fields.py:3381-3382`.
<!-- end -->

<!-- since=19.0 id=one2many-source -->
Source: `odoo/orm/fields_relational.py:888-895`.
<!-- end -->

### Give a new model a name of its own

Rule: a new model takes a `_name` no other module defines; changing a model of another module is an extension,
written with `_inherit` alone ([inheritance.md](inheritance.md)).

Why: a `_name` another module already defines, without `_inherit`, builds that model again from this class
alone and drops the other module's definition of it from the registry; with itself in `_inherit` it is an
extension. Neither gives a table of its own.

Exceptions: an extension is meant: then write `_inherit` alone.

```python
from odoo import models


class LibraryBook(models.Model):
    _name = 'product.template'
    _description = 'Library Book'
```

```python
from odoo import models


class LibraryBook(models.Model):
    _name = 'library.book'
    _description = 'Library Book'
```

<!-- since=15.0 id=own-name-source -->
Source: `odoo/models.py:620-637`.
<!-- end -->

<!-- since=19.0 id=own-name-source -->
Source: `odoo/orm/model_classes.py:172-189`.
<!-- end -->

## Verify

- `oasis --project <root> model-info library.book` (Gentle Shell: `oasis_model_info`) lists the fields,
  their attributes and the methods as defined in source; `--field price` shows one field and its overrides.
- `oasis --project <root> module-info library --section models` lists the models the module defines and
  extends; `--section security` the ACL rows per model.
- `oasis --project <root> verify-module --compact library` installs on a fresh database, updates and runs
  the tests; a new stored field also needs `oasis --project <root> update-module --compact library <database>`
  on an existing database.
