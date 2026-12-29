# Recipe: a model test (TransactionCase)

Checked against: every series.

Official docs: 15.0=https://www.odoo.com/documentation/15.0/developer/reference/backend/testing.html, 19.0=https://www.odoo.com/documentation/19.0/developer/reference/backend/testing.html

Part of the [testing skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written.

## When to use

A test of model logic: a constraint that rejects a value, a computed or written result, or an access right
checked as a given user. Use a [tour](tours.md) for a flow through the web client.

The example tests the `library.book` of the `library` module the recipes build. It needs, from `odoo-backend`
(`references/<series>/` of that skill), `module.md` (the manifest and the access CSV, whose
`base.group_user` row gives internal users read access only) and `model.md` (`library.book`: `name` with a
unique SQL constraint, `pages` with an `@api.constrains` that raises `ValidationError` below 1).

## Files

1. `library/tests/__init__.py`: imports each test file. Odoo imports the `tests` package of the module and
   collects only its submodules named `test_*` (15.0 `odoo/tests/loader.py:45-46`; 19.0
   `odoo/tests/loader.py:65`). The module's three test files are this recipe's, the record rule test of the
   `record-rules` recipe of `odoo-security` and the tour test of the [tour recipe](tours.md); building only
   this piece, keep the `test_library_book` import.
2. `library/tests/test_library_book.py`: the test class.

The module's own `__init__.py` does not import `tests`, and the manifest lists no test file.

## Example

`library/tests/__init__.py`:

```python
from . import test_library_book
from . import test_library_rules
from . import test_ui
```

`library/tests/test_library_book.py`:

```python id=book-test since=15.0
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestLibraryBook(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.book = cls.env['library.book'].create({'name': 'Dune', 'pages': 412})
        cls.reader = new_test_user(cls.env, login='reader', groups='base.group_user')

    def test_pages_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self.book.pages = 0
        self.assertEqual(self.book.pages, 412)

    def test_name_is_unique(self):
        other = self.env['library.book'].create({'name': 'Emma', 'pages': 300})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            other.name = 'Dune'
            other.flush()

    def test_name_is_required(self):
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self.book.name = False
            self.book.flush()

    def test_a_create_without_a_name_is_refused(self):
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self.env['library.book'].create({'pages': 100})

    def test_reader_reads_but_cannot_create(self):
        self.assertEqual(self.book.with_user(self.reader).read(['name'])[0]['name'], 'Dune')
        with self.assertRaises(AccessError):
            self.env['library.book'].with_user(self.reader).create({'name': 'Emma', 'pages': 300})
```

```python id=book-test since=19.0
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestLibraryBook(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.book = cls.env['library.book'].create({'name': 'Dune', 'pages': 412})
        cls.reader = new_test_user(cls.env, login='reader', groups='base.group_user')

    def test_pages_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self.book.pages = 0
        self.assertEqual(self.book.pages, 412)

    def test_name_is_unique(self):
        other = self.env['library.book'].create({'name': 'Emma', 'pages': 300})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            other.name = 'Dune'
            self.env.flush_all()

    def test_name_is_required(self):
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self.book.name = False
            self.env.flush_all()

    def test_a_create_without_a_name_is_refused(self):
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self.env['library.book'].create({'pages': 100})

    def test_reader_reads_but_cannot_create(self):
        self.assertEqual(self.book.with_user(self.reader).read(['name'])[0]['name'], 'Dune')
        with self.assertRaises(AccessError):
            self.env['library.book'].with_user(self.reader).create({'name': 'Emma', 'pages': 300})
```

- `setUpClass` builds the data once for the class; each test runs in a savepoint rolled back after it (15.0
  `odoo/tests/common.py:803`, `:862-864`; 19.0 `odoo/tests/common.py:990`). `cls.env` is the superuser:
  access is only tested through `with_user`.
- A record created through the test's own environment (`cls.env`, `self.env`) belongs to the superuser: the
  ORM sets `create_uid` to the user of the environment that creates it (15.0 `odoo/tests/common.py:832`,
  `odoo/models.py:4038`; 19.0 `odoo/tests/common.py:1080`, `odoo/orm/models.py:4810`). A record rule on
  `create_uid` (the `record-rules` recipe of `odoo-security`) is exercised only by records created
  `self.env['library.book'].with_user(user).create(...)`.
- `self.assertRaises` opens a savepoint and rolls it back when the exception is raised, so the test goes on
  with the data unchanged; for `AccessError` it also clears the cache first (15.0
  `odoo/tests/common.py:419-431`; 19.0 `odoo/tests/common.py:502-512`).
- A Python constraint raises on `create` or `write`; an SQL constraint raises `IntegrityError` only when the
  write reaches the database, hence the flush inside the block, and `mute_logger('odoo.sql_db')` silences the
  `bad query` error it logs (15.0 `odoo/sql_db.py:314`; 19.0 `odoo/sql_db.py:443`).
- `required=True` is tested the same way: it is the column's `NOT NULL` (15.0 `odoo/fields.py:980-986`; 19.0
  `odoo/orm/fields.py:1161-1167`), and the ORM checks nothing in Python, so a write of `False` raises
  `IntegrityError` only at the flush (`test_name_is_required`), while a create without the value raises it in
  the create, which inserts the row at once (15.0 `odoo/models.py:4187`; 19.0 `odoo/orm/models.py:4897`): its
  test needs no flush, only the create inside `assertRaises` (`test_a_create_without_a_name_is_refused`).

<!-- since=15.0 id=flush -->
- The flush is `records.flush()`: without field names it writes every pending update of every model
  (`odoo/models.py:5668`, `:5690-5694`); `self.env['base'].flush()` is the same call. `flush_all` does not
  exist.
<!-- end -->

<!-- since=19.0 id=flush -->
- The flush is `self.env.flush_all()` (`odoo/orm/environments.py:380`); records have no `flush()` method.
<!-- end -->

<!-- since=15.0 id=new-test-user-groups -->
- `new_test_user` takes a comma-separated list of group XML ids, writes them to `groups_id` and fills name,
  password and email (`odoo/tests/common.py:110`, `:136-137`).
<!-- end -->

<!-- since=19.0 id=new-test-user-groups -->
- `new_test_user` takes a comma-separated list of group XML ids, writes them to `group_ids` and fills name,
  password and email (`odoo/tests/common.py:195`, `:221-222`).
<!-- end -->

- Tags: a test class gets `standard` and `at_install` by default. `at_install` runs right after the module is
  installed; `post_install` runs after every module of the run is installed, so overrides from other modules
  are present. Name one of the two: `tagged` warns when a class has both or neither (15.0
  `odoo/tests/common.py:2834-2835`; 19.0 `odoo/tests/common.py:2771`).

<!-- since=15.0 id=subclass-tags -->
- The default tags are set again on every class (`odoo/tests/common.py:295`), so a subclass does not inherit
  the parent's `tagged`: tag each class.
<!-- end -->

<!-- since=19.0 id=subclass-tags -->
- The default tags are set only on a class that has none (`odoo/tests/common.py:316-317`), so a subclass
  inherits the parent's `tagged`.
<!-- end -->

<!-- since=15.0 id=test-collection -->
- From a test file the loader runs every test class in its namespace, imported ones and inherited `test_*`
  methods included (`odoo/tests/loader.py:85`, `unittest.TestLoader().loadTestsFromModule`).
<!-- end -->

<!-- since=19.0 id=test-collection -->
- From a test file the loader runs only the classes defined in that file and, of each, only the methods it
  defines itself (`odoo/tests/loader.py:25`, `:29`).
<!-- end -->

<!-- since=15.0 id=savepoint-case -->
- `SavepointCase` still exists as a deprecated alias of `TransactionCase` that warns
  (`odoo/tests/common.py:869-876`).
<!-- end -->

<!-- since=19.0 id=savepoint-case -->
- `SavepointCase` no longer exists: write `TransactionCase`.
<!-- end -->

<!-- since=15.0 id=form-import -->
- `Form` is defined in `odoo.tests.common` (`odoo/tests/common.py:1884`) and re-exported by `odoo.tests`
  (`odoo/tests/__init__.py:2`): `from odoo.tests import Form` works.
<!-- end -->

<!-- since=19.0 id=form-import -->
- `Form` lives in `odoo/tests/form.py:27`, re-exported by `odoo.tests` (`odoo/tests/__init__.py:10`); importing
  it from `odoo.tests.common` warns "Since 18.0: odoo.tests.common.Form is deprecated"
  (`odoo/tests/common.py:92-104`).
<!-- end -->

<!-- since=15.0 id=commit -->
- `self.env.cr.commit()` is not blocked: the class cursor is a plain database cursor
  (`odoo/modules/registry.py:721-728`), so it commits test data into the database.
<!-- end -->

<!-- since=19.0 id=commit -->
- `self.env.cr.commit()` and `rollback()` raise "Cannot commit or rollback a cursor from inside a test"
  (`odoo/tests/common.py:1069-1073`).
<!-- end -->

<!-- since=15.0 id=test-tags-stop -->
- `--test-tags` does not imply `--stop-after-init` (`odoo/tools/config.py:534`); oasis passes
  `--stop-after-init` on every test run, so a run still ends.
<!-- end -->

<!-- since=19.0 id=test-tags-stop -->
- `--test-tags` implies `--stop-after-init` (`odoo/tools/config.py:725-726`).
<!-- end -->

<!-- since=15.0 id=demo-data -->
- A new database loads demo data unless `--without-demo` says otherwise (`odoo/tools/config.py:111-113`); oasis
  passes `--without-demo=all` to its test runs, and `install-module --with-demo` and
  `create-database --with-demo` pass nothing, so they get the default demo data.
<!-- end -->

<!-- since=19.0 id=demo-data -->
- A new database loads no demo data unless `--with-demo` (`odoo/tools/config.py:238-239`); oasis still passes
  `--without-demo` to its test runs, and `install-module --with-demo` and `create-database --with-demo` pass
  `--with-demo`.
<!-- end -->

<!-- since=15.0 id=server-port -->
- The second server port of a test run is `--longpolling-port` (`odoo/tools/config.py:136`).
<!-- end -->

<!-- since=19.0 id=server-port -->
- The second server port of a test run is `--gevent-port` (`odoo/tools/config.py:266`).
<!-- end -->

A test that the list hides inactive records (archived books) checks the search the list runs, as a user of the
list: the list loads its rows through `web_search_read`, a search on the view's domain (15.0
`addons/web/controllers/main.py:1301`, `addons/web/models/models.py:62`; 19.0
`addons/web/static/src/model/relational_model/relational_model.js:690`, `addons/web/models/models.py:67`), and
every search leaves out the records whose `active` is false unless the domain names `active` (15.0
`odoo/models.py:4485-4489`; 19.0 `odoo/orm/models.py:5378-5384`). Archive the record with `action_archive()`
(15.0 `odoo/models.py:5105`; 19.0 `odoo/orm/models.py:5818`), then assert both sides: the plain search misses
it, the search of the `Archived` filter finds it. A method of `TestLibraryBook` above:

```python
def test_list_hides_archived_books(self):
    archived = self.env['library.book'].create({'name': 'Emma', 'pages': 300})
    archived.action_archive()
    books = self.env['library.book'].with_user(self.reader)
    self.assertEqual(books.search([('name', 'in', ['Dune', 'Emma'])]), self.book)
    self.assertEqual(books.search([('active', '=', False), ('name', '=', 'Emma')]), archived)
```

A test that the module's window action and views exist, without a browser, reads them by XML id: `self.env.ref`
raises `ValueError` for an id no record has (15.0 `odoo/api.py:589`, `odoo/addons/base/models/ir_model.py:1968`;
19.0 `odoo/orm/environments.py:158-164`, `odoo/addons/base/models/ir_model.py:2306`). It then asks for the views
as the action does, which names no view (the `actions-menus` recipe of `odoo-views-frontend`), so it also proves
that the action opens the module's own list and form. A method of `TestLibraryBook` above:

```python id=views-exist-test since=15.0
def test_book_action_opens_the_book_views(self):
    action = self.env.ref('library.library_book_action')
    self.assertEqual((action.res_model, action.view_mode), ('library.book', 'tree,form'))
    books = self.env['library.book']
    self.assertEqual(books.fields_view_get(view_type='tree')['view_id'], self.env.ref('library.library_book_view_list').id)
    self.assertEqual(books.fields_view_get(view_type='form')['view_id'], self.env.ref('library.library_book_view_form').id)
```

```python id=views-exist-test since=19.0
def test_book_action_opens_the_book_views(self):
    action = self.env.ref('library.library_book_action')
    self.assertEqual((action.res_model, action.view_mode), ('library.book', 'list,form'))
    views = self.env['library.book'].get_views([(False, 'list'), (False, 'form')])['views']
    self.assertEqual(views['list']['id'], self.env.ref('library.library_book_view_list').id)
    self.assertEqual(views['form']['id'], self.env.ref('library.library_book_view_form').id)
```

<!-- since=15.0 id=views-exist-method -->
- `fields_view_get(view_type=...)` without a `view_id` returns the model's default view of that type, the one
  the action opens, with its id under `view_id` (`odoo/models.py:1681`, `:1689`, `:1704`); the list type is
  `tree`. `get_views` does not exist on this series.
<!-- end -->

<!-- since=19.0 id=views-exist-method -->
- `get_views` with `False` as the view id returns, per type, the model's default view, the one the action
  opens, with its id under `id` (`odoo/addons/base/models/ir_ui_view.py:2926`, `:3046`, `:3148`); the list
  type is `list`. `fields_view_get` no longer exists on this series.
<!-- end -->

- What an inherited view changes is tested on the same call's `arch`, as the add-on test of the Owl widget
  recipe of `odoo-views-frontend` checks its widget.

The official 15.0 testing page writes `odoo.tests.common.TransactionCase`, the 19.0 page
`odoo.tests.TransactionCase`; `odoo.tests` re-exports `common` in both series (15.0 `odoo/tests/__init__.py:2`;
19.0 `odoo/tests/__init__.py:9`), so the example's import works on both. The same holds for
`@tagged('post_install', '-at_install')`, `with_user` and `new_test_user(env, login, groups=...)`; and
`test-module --only Class[.method]` becomes `--test-tags /<module>:Class.method` in both.

## Conventions

- Build the data a class shares in `setUpClass`; each test rolls back to its own savepoint.
- Assert a rejection inside `with self.assertRaises(...)`, then check that the record kept its value.
- Silence the `bad query` error an expected SQL failure logs with `mute_logger('odoo.sql_db')`.

## Mistakes

### Name test files `test_*.py` and import them

Rule: every test file is named `test_<topic>.py` and `tests/__init__.py` imports it.

Why: a file with another name, or one `tests/__init__.py` does not import, is never collected, and the run
passes with no test of it.

Exceptions: helper modules (a base class, fixtures) are imported by the test files, not collected.

```python
from . import library_book_tests
```

```python
from . import test_library_book
```

<!-- since=15.0 id=test-files-source -->
Source: `odoo/tests/loader.py:45-46`.
<!-- end -->

<!-- since=19.0 id=test-files-source -->
Source: `odoo/tests/loader.py:65`.
<!-- end -->

### Tag a class `post_install` and remove `at_install`

Rule: a class that runs after installation is tagged `@tagged('post_install', '-at_install')`, never
`@tagged('post_install')` alone.

Why: `at_install` is a default tag, so `@tagged('post_install')` alone leaves both and `tagged` warns that the
class is neither one nor the other.

Exceptions: a test that must run before other modules are installed keeps `at_install` only.

```python
@tagged('post_install')
class TestLibraryBook(TransactionCase):
    pass
```

```python
@tagged('post_install', '-at_install')
class TestLibraryBook(TransactionCase):
    pass
```

<!-- since=15.0 id=tags-source -->
Source: `odoo/tests/common.py:295`, `:2834-2835`.
<!-- end -->

<!-- since=19.0 id=tags-source -->
Source: `odoo/tests/common.py:316-317`, `:2771`.
<!-- end -->

### Call `super().setUpClass()` first

Rule: an overridden `setUpClass` calls `super().setUpClass()` before it uses `cls.env`.

Why: the parent's `setUpClass` opens the cursor and builds `cls.env`; without it there is no environment and
the class fails before its first test.

Exceptions: none.

```python
@classmethod
def setUpClass(cls):
    cls.book = cls.env['library.book'].create({'name': 'Dune'})
```

```python
@classmethod
def setUpClass(cls):
    super().setUpClass()
    cls.book = cls.env['library.book'].create({'name': 'Dune'})
```

<!-- since=15.0 id=setup-class-source -->
Source: `odoo/tests/common.py:823-832`.
<!-- end -->

<!-- since=19.0 id=setup-class-source -->
Source: `odoo/tests/common.py:1019`, `:1080`.
<!-- end -->

### Test access through `with_user`

Rule: a test of access rights runs the operation through `with_user(<user>)` and reads with `read()` or a
search as that user, never through `self.env`.

Why: `self.env` is the superuser and never raises `AccessError`, and a field value it already cached is
returned without a check.

Exceptions: none.

```python
def test_reader_cannot_create(self):
    self.env['library.book'].create({'name': 'Emma'})
```

```python
def test_reader_cannot_create(self):
    with self.assertRaises(AccessError):
        self.env['library.book'].with_user(self.reader).create({'name': 'Emma'})
```

<!-- since=15.0 id=with-user-source -->
Source: `odoo/tests/common.py:832`, `odoo/addons/base/models/ir_model.py:1786-1789`, `odoo/fields.py:1082-1083`.
<!-- end -->

<!-- since=19.0 id=with-user-source -->
Source: `odoo/tests/common.py:1080`, `odoo/addons/base/models/ir_model.py:2178-2181`, `odoo/orm/fields.py:1671`.
<!-- end -->

### Create the users and records a test needs

Rule: a test creates the users and records it uses (`new_test_user`, `create`), never `env.ref` to demo data.

Why: oasis installs test databases without demo data, so `base.user_demo` and demo records do not exist and
`env.ref` raises.

Exceptions: data the module itself loads in `data` (not `demo`).

```python
@classmethod
def setUpClass(cls):
    super().setUpClass()
    cls.reader = cls.env.ref('base.user_demo')
```

```python
@classmethod
def setUpClass(cls):
    super().setUpClass()
    cls.reader = new_test_user(cls.env, login='reader', groups='base.group_user')
```

<!-- since=15.0 id=demo-source -->
Source: `odoo/tools/config.py:111-113`, `odoo/tests/common.py:110`.
<!-- end -->

<!-- since=19.0 id=demo-source -->
Source: `odoo/tools/config.py:238-239`, `odoo/tests/common.py:195`.
<!-- end -->

### Flush before expecting an SQL error

<!-- since=15.0 id=flush-rule -->
Rule: a test that expects an `IntegrityError` calls `records.flush()` inside the `assertRaises` block, never
`self.env.flush_all()`.

Why: the write stays pending in the cache until a flush, so the block ends without `IntegrityError` and the
assertion fails; `self.env.flush_all()` does not exist on this series.

Exceptions: a Python constraint raises on the write itself, and a create without a required value in the
create, which inserts the row at once: neither needs a flush.

```python
with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
    other.name = 'Dune'
    self.env.flush_all()
```

```python
with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
    other.name = 'Dune'
    other.flush()
```

Source: `odoo/models.py:5668`, `:5690-5694`.
<!-- end -->

<!-- since=19.0 id=flush-rule -->
Rule: a test that expects an `IntegrityError` calls `self.env.flush_all()` inside the `assertRaises` block,
never `records.flush()`.

Why: the write stays pending in the cache until a flush, so the block ends without `IntegrityError` and the
assertion fails; records have no `flush()` here.

Exceptions: a Python constraint raises on the write itself, and a create without a required value in the
create, which inserts the row at once: neither needs a flush.

```python
with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
    other.name = 'Dune'
    other.flush()
```

```python
with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
    other.name = 'Dune'
    self.env.flush_all()
```

Source: `odoo/orm/environments.py:380`.
<!-- end -->

### Roll back to a savepoint, never commit

Rule: a test never calls `self.env.cr.commit()` or `self.env.cr.rollback()`; it undoes a step with
`self.env.cr.savepoint()` or `assertRaises`.

<!-- since=15.0 id=commit-why -->
Why: the commit is not blocked on this series, so test data lands in the database and the next run starts
from it.
<!-- end -->

<!-- since=19.0 id=commit-why -->
Why: the test cursor refuses it with "Cannot commit or rollback a cursor from inside a test", and the test
fails.
<!-- end -->

Exceptions: none.

```python
def test_name_is_unique(self):
    self.env['library.book'].create({'name': 'Emma'})
    self.env.cr.commit()
```

```python
def test_name_is_unique(self):
    with self.env.cr.savepoint():
        self.env['library.book'].create({'name': 'Emma'})
```

<!-- since=15.0 id=commit-source -->
Source: `odoo/modules/registry.py:721-728`, `odoo/tests/common.py:863-864`.
<!-- end -->

<!-- since=19.0 id=commit-source -->
Source: `odoo/tests/common.py:1069-1073`.
<!-- end -->

### Keep shared setup in a base class without tests

Rule: setup that several test classes share lives in a base class with no `test_` method, which each test
class subclasses, never in a test class another one subclasses.

<!-- since=15.0 id=inherited-tests-why -->
Why: the loader runs every test class of a file with its inherited methods, so a subclass runs the parent's
tests again, and its default tags are reset, so it runs `at_install` unless it is tagged itself.
<!-- end -->

<!-- since=19.0 id=inherited-tests-why -->
Why: the loader runs only the methods a class defines itself, so a subclass that adds only setup runs none of
the parent's tests.
<!-- end -->

Exceptions: none.

```python
@tagged('post_install', '-at_install')
class TestLibraryBook(TransactionCase):
    def test_pages_must_be_positive(self):
        pass


class TestLibraryBookManager(TestLibraryBook):
    pass
```

```python
class LibraryCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.book = cls.env['library.book'].create({'name': 'Dune'})


@tagged('post_install', '-at_install')
class TestLibraryBook(LibraryCase):
    def test_pages_must_be_positive(self):
        pass
```

<!-- since=15.0 id=inherited-tests-source -->
Source: `odoo/tests/loader.py:85`, `odoo/tests/common.py:295`.
<!-- end -->

<!-- since=19.0 id=inherited-tests-source -->
Source: `odoo/tests/loader.py:25`, `:29`.
<!-- end -->

### Write `TransactionCase`, not `SavepointCase`

Rule: a test class subclasses `TransactionCase`, never `SavepointCase`.

<!-- since=15.0 id=savepoint-case-why -->
Why: `SavepointCase` is a deprecated alias here and warns when a test class subclasses it; `TransactionCase`
already runs each test in a savepoint.
<!-- end -->

<!-- since=19.0 id=savepoint-case-why -->
Why: `SavepointCase` does not exist here, so the import fails and no test of the file runs.
<!-- end -->

Exceptions: none.

```python
from odoo.tests.common import SavepointCase


class TestLibraryBook(SavepointCase):
    pass
```

```python
from odoo.tests import TransactionCase


class TestLibraryBook(TransactionCase):
    pass
```

<!-- since=15.0 id=savepoint-case-source -->
Source: `odoo/tests/common.py:869-876`.
<!-- end -->

<!-- since=19.0 id=savepoint-case-source -->
Source: `odoo/tests/__init__.py:9-10`, `odoo/tests/common.py:990`.
<!-- end -->

### Import `Form` from `odoo.tests`

Rule: `Form` is imported from `odoo.tests`, never from `odoo.tests.common`.

Why: `odoo.tests` exports `Form` in every series, while the `odoo.tests.common` import warns as deprecated
from 18.0 on.

Exceptions: none.

```python
from odoo.tests.common import Form
```

```python
from odoo.tests import Form
```

<!-- since=15.0 id=form-source -->
Source: `odoo/tests/__init__.py:2`, `odoo/tests/common.py:1884`.
<!-- end -->

<!-- since=19.0 id=form-source -->
Source: `odoo/tests/__init__.py:10`, `odoo/tests/common.py:92-104`.
<!-- end -->

## Verify

`<root>` is the project's absolute path: `--project` refuses a relative one.

- `oasis --project <root> test-module --compact library`: installs on a disposable database and runs the
  tests. Report the `phase=tests database=<name> exit=<code>` line, the `stdout_log=` and `stderr_log=` paths
  and the failures; `tests=<K>` (since oasis 0.27.0) comes from the Odoo log's line
  `<N> failed, <M> error(s) of <K> tests when loading database ...` (15.0 `odoo/service/server.py:566-568`;
  19.0 `odoo/service/server.py:725-728`), and `0 tests` there means none ran. Whenever the log has that
  summary, `failed=<n>` follows, `failed=0` included (since oasis 0.30.0), and `failed_tests=` only when n > 0.
- `oasis --project <root> test-module --compact --only TestLibraryBook.test_name_is_unique library`: one
  class or method while iterating; add `--reuse` to keep the test database between runs, then run once
  without it. The kept database stays afterwards: `oasis --project <root> drop-database <name>` moves it to the
  trash, and it runs only with `--confirm <name>`.
- `oasis --project <root> model-info library.book`: the fields and constraints the test relies on.
- `oasis --project <root> verify-module --compact library`: lint, update and test when stored fields,
  data or security changed with the test.
