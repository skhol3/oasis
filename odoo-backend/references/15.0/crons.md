# Recipe: scheduled actions (ir.cron)

Checked against: 15.0.

Official docs: [15.0](https://www.odoo.com/documentation/15.0/developer/reference/backend/actions.html)

Part of the [backend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written; a bare `:<line>` is in `odoo/addons/base/models/ir_cron.py`. The example, a daily job of the `library`
module the recipes build ([module.md](module.md)) that marks as lost the books borrowed and left untouched for
90 days, follows `addons/account/data/service_cron.xml` and `_autopost_draft_entries` of
`addons/account/models/account_move.py` (a daily `ir.cron` record that calls one model method, which works in
batches), which exist in both series.

## When to use

Work that runs without a user, on a schedule: clean up, expire, remind, synchronize, recompute. The job is an
`ir.cron` record of a data file whose `code` calls one method of the model; the method holds the work, so it can
be tested and overridden like any other. The fields the method reads and writes are in [model.md](model.md); a
job a user starts from a dialog is a wizard ([wizards.md](wizards.md)).

## Files

1. `library/data/ir_cron_data.xml`: the `ir.cron` records of the module, in a `noupdate="1"` block.
2. `library/models/library_book.py`: the book of [model.md](model.md), final, with the method the job calls,
   `_cron_mark_lost`.
3. `library/__manifest__.py`: the manifest of [module.md](module.md), whose `data` lists `data/ir_cron_data.xml`
   last, after the files whose XML ids it could use. A cron record needs no access row: the scheduler reads it as
   the superuser and runs the job as its `user_id`.

## Example

`library/data/ir_cron_data.xml`: one daily job, first run tomorrow at 03:00 (server time), as the superuser:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo noupdate="1">
    <record id="ir_cron_library_book_mark_lost" model="ir.cron">
        <field name="name">Library: Mark Long-Borrowed Books as Lost</field>
        <field name="model_id" ref="model_library_book"/>
        <field name="state">code</field>
        <field name="code">model._cron_mark_lost(days=90, batch_size=100)</field>
        <field name="user_id" ref="base.user_root"/>
        <field name="interval_number">1</field>
        <field name="interval_type">days</field>
        <field name="numbercall">-1</field>
        <field name="doall" eval="False"/>
        <field name="nextcall" eval="(DateTime.now().replace(hour=3, minute=0) + timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')"/>
        <field name="priority">5</field>
    </record>
</odoo>
```

`library/models/library_book.py`, final: the copy of [model.md](model.md) with the job's method at the end of
the class:

```python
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

What each part does:

- An `ir.cron` is a server action with a schedule: it `_inherits` `ir.actions.server` (15.0 `:56-58`; 19.0
  `:104-108`), so `model_id`, `state` and `code` are the action's fields. `code` runs through `safe_eval` with
  `model`, the model of `model_id`, and `env` (15.0 `odoo/addons/base/models/ir_actions.py:517-518`, `:583-584`;
  19.0 `odoo/addons/base/models/ir_actions.py:1013-1017`, `odoo/addons/base/models/ir_actions.py:1139-1140`). `code` is the default `state` of a cron
  (15.0 `:81-86`; 19.0 `:142-148`); the example writes it anyway, as `service_cron.xml` does.
- The job runs as `user_id`, in an environment built for that user (15.0 `:319`; 19.0 `:482`); without the
  field it is the user who created the record (15.0 `:60`; 19.0 `:110`). `base.user_root` is the superuser, so
  the job sees every company's books; a job that must respect access rules names another user.
- `interval_number` and `interval_type` give the period. The types are the same in both series: `minutes`,
  `hours`, `days`, `weeks` and `months`, default `months` (15.0 `:33-39`, `:63-67`; 19.0 `:52-58`,
  `:113-117`).

- An `interval_number` of zero or less is accepted when the record is saved; the job is deactivated at its
  first run with the error "has been disabled because its interval number is null or negative" (`:311-314`).

- `nextcall` is the first run (required, default now: 15.0 `:70`; 19.0 `:118`). After a run the scheduler
  adds the interval in the user's time zone until the date is in the future (15.0 `:322-336`; 19.0 `:640-650`).
  The `eval` uses `DateTime` and `timedelta`, which a data file's `eval` provides, as
  `addons/account/data/service_cron.xml` does (15.0 line 8; 19.0 line 7).

- `numbercall` is how many runs are left, default `1`; `-1` means no limit. A run lowers it, and the job is
  deactivated when it reaches zero (`:68`, `:345`, `:363`), so a job without `numbercall` runs once. `doall`
  (default false) runs every missed occurrence after a downtime, up to `numbercall`, instead of one
  (`:69`, `:338-349`).

- `active` false keeps the job from running, and a trigger in the past is then dropped (15.0 `:507-509`; 19.0
  `:774-776`). `priority` orders the jobs that are ready, 0 first (15.0 `:212`); 19.0 puts the jobs that failed
  last before it (`ORDER BY failure_count, priority, id`, `:303`).
- The context of the run has `lastcall`, the end of the previous successful run (15.0 `:319`; 19.0 `:483`).
- One worker runs a job at a time: the scheduler takes the job's row with `FOR NO KEY UPDATE SKIP LOCKED`
  (15.0 `:277`; 19.0 `:365`), and editing a running job raises "Record cannot be modified right now" (15.0
  `:410-437`; 19.0 `:697-705`).

- A run has its own cursor, committed at the end (`:316-349`, `odoo/sql_db.py:157-162`). An exception is logged
  as "Call from cron ... failed in Job #..." and rolled back (`:397-408`), and the job is still moved to its next
  interval as if it had run (`:352-365`): no retry, no failure count, no deactivation. Only the log shows it.

- With workers, a cron worker that runs longer than `limit_time_real_cron` (by default `limit_time_real`, 120 s)
  is killed (`odoo/service/server.py:704-706`, `:820-829`, `:1119`). What it did not commit is lost, including
  the scheduler's new `nextcall`, so the job is ready again at the next poll.

- `_cron_mark_lost` writes one batch of `batch_size` books at a time and commits after each, so a killed run
  keeps the batches it committed and the next run goes on from there. It commits only outside tests, as
  `addons/mail/models/mail_mail.py:191-193` does: the test runner sets `testing` on its thread
  (`odoo/tests/loader.py:94`), and a test's cursor would otherwise commit its data.

- The domain selects only books still `borrowed`, and the run makes them `lost`: a second run, a retry or a
  "Run Manually" finds nothing to do twice. `write_date` changes with every edit of the book, so a book a
  librarian touched starts its 90 days again.

"Run Manually" on the job (`method_direct_trigger`, `:97-106`) runs the action in the user's own transaction,
as `user_id`; an exception reaches the user as an error.

## Conventions

- Put the jobs in `data/ir_cron_data.xml`, as `addons/auth_signup/data/ir_cron_data.xml` does in both series,
  inside `<odoo noupdate="1">`, so that a user's change of the interval or `active` survives a module update;
  a later change of the record then needs a migration script.
- Give the record the id `ir_cron_<what>` and a name `<App>: <what it does>`.
- Name the method `_cron_<what>` and decorate it `@api.model`; the leading underscore keeps it off RPC.
- Set `user_id` to `base.user_root`, as `auth_signup` does, unless the job must run with a user's rights.
- Pass the batch size in `code` (`batch_size=100`), so that a slow database can lower it without a code change.
- Set `nextcall` to a quiet hour for daily and longer jobs.

## Mistakes

### Write the call-count fields of the checkout's series

Rule: a recurring job sets `numbercall` to `-1` and `doall` to `False`.

Why: `numbercall` defaults to 1, so the job runs once and is then deactivated without an error; `doall`
true replays every missed run after a downtime, all at once.

Exceptions: a job meant to run a fixed number of times.

```xml
<record id="ir_cron_library_book_mark_lost" model="ir.cron">
    <field name="interval_number">1</field>
    <field name="interval_type">days</field>
</record>
```

```xml
<record id="ir_cron_library_book_mark_lost" model="ir.cron">
    <field name="interval_number">1</field>
    <field name="interval_type">days</field>
    <field name="numbercall">-1</field>
    <field name="doall" eval="False"/>
</record>
```

Source: `odoo/addons/base/models/ir_cron.py:68-69`, `:338-349`, `:363`.

### Call one model method from `code`

Rule: `code` is a single call, `model._cron_<what>(...)`, to a method of the model that does the work.

Why: `code` runs through `safe_eval`, without imports, outside any class: another module cannot override it, a
test cannot call it, and an error in it shows only as a failed job.

Exceptions: none.

```xml
<field name="code">model.search([('state', '=', 'borrowed')]).write({'state': 'lost'})</field>
```

```xml
<field name="code">model._cron_mark_lost(days=90, batch_size=100)</field>
```

Source: `odoo/addons/base/models/ir_actions.py:517-518`, `:583-584`.

### Select only the records still to process

Rule: the method's domain selects the records that still need the work, and the work moves each one out of the
domain in the same transaction.

Why: a job runs again for the same records: after a timeout, after an exception, from "Run Manually" or from a
trigger; a job that selects by date alone or keeps no trace sends the same reminder or posts the same entry
twice.

Exceptions: work that gives the same result however often it runs, such as recomputing a value from scratch.

```python
def _cron_remind_borrowers(self):
    for book in self.search([('state', '=', 'borrowed')]):
        book.message_post(body="Please return this book.")
```

```python
def _cron_remind_borrowers(self):
    for book in self.search([('state', '=', 'borrowed'), ('reminder_sent', '=', False)]):
        book.message_post(body="Please return this book.")
        book.reminder_sent = True
```

Source: `odoo/addons/base/models/ir_cron.py:97-106`, `:349-365`, `odoo/service/server.py:820-829`.

### Commit the work in batches

Rule: a method that may process more than one batch searches with `limit=batch_size` and commits after each
batch, outside tests only.

Why: a run longer than `limit_time_real_cron` is killed and loses everything it did not commit; the job is
ready again at once, starts over, and is killed again, forever. Without the test guard, the commit writes the
test's data into the database.

Exceptions: work that always fits in one short transaction.

```python
@api.model
def _cron_mark_lost(self, days=90):
    domain = [('state', '=', 'borrowed'), ('write_date', '<', fields.Datetime.now() - timedelta(days=days))]
    self.search(domain).write({'state': 'lost'})
```

```python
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

Source: `odoo/service/server.py:704-706`, `:820-829`, `odoo/addons/base/models/ir_cron.py:349-365`, `addons/mail/models/mail_mail.py:191-193`, `odoo/tests/loader.py:94`.

### Test the job through its record

Rule: a test runs the job with `method_direct_trigger()` on the record of the data file, not by calling the
method.

Why: calling the method skips the record's `code` and `user_id`, so a typo in `code`, a wrong argument or a
user without rights passes the test and fails in production.

Exceptions: a unit test of a helper the method calls.

```python
self.env['library.book']._cron_mark_lost()
```

```python
self.env.ref('library.ir_cron_library_book_mark_lost').method_direct_trigger()
```

Source: `odoo/addons/base/models/ir_cron.py:97-106`.

## Verify

- `oasis --project <root> lint-module library` runs Pylint on the method without starting Odoo.
- `oasis --project <root> update-module --compact library <database>` loads the data file and reports a field
  or a value the series refuses.
- `oasis --project <root> test-module --compact library` with a test that runs the job on books borrowed more
  than 90 days ago, in a file imported by `library/tests/__init__.py` (the `model-tests` recipe of
  `odoo-testing`), for example:

```python
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryCron(TransactionCase):

    def test_mark_lost_only_long_borrowed_books(self):
        borrowed, available = self.env['library.book'].create([
            {'name': 'Dune', 'state': 'borrowed'},
            {'name': 'Emma'},
        ])
        cron = self.env.ref('library.ir_cron_library_book_mark_lost')
        with freeze_time(fields.Datetime.now() + timedelta(days=91)):
            cron.method_direct_trigger()
            cron.method_direct_trigger()
        self.assertEqual(borrowed.state, 'lost')
        self.assertEqual(available.state, 'available')
```

  The second run finds nothing to do. `freeze_time` moves Python's clock, which the domain reads, and not the
  database's, which wrote `write_date`.

- On a running server, in developer mode, open Settings > Technical > Scheduled Actions, find "Library: Mark
  Long-Borrowed Books as Lost" and use "Run Manually"; the server log shows the run and any error.
- `oasis --project <root> verify-module --compact library` before handing over.

## Changed from earlier series

Oldest supported series.
