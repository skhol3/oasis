# Recipe: HTTP and JSON-RPC controllers

Checked against: every series.

Official docs: 15.0=https://www.odoo.com/documentation/15.0/developer/reference/backend/http.html, 19.0=https://www.odoo.com/documentation/19.0/developer/reference/backend/http.html

Part of the [backend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written. The example, the routes of the `library` module the recipes build ([module.md](module.md)), follows
`addons/lunch/controllers/main.py` (JSON-RPC routes for the web client, a check before `sudo()`) and
`addons/auth_signup/controllers/main.py` (an extension of another module's controller).

## When to use

A URL the module answers: JSON-RPC for its own web client code, a file or a page for a browser, an endpoint for
a caller outside Odoo. The business rule stays in the model ([model.md](model.md),
[compute-constraint.md](compute-constraint.md)): a route parses the request, calls the ORM and answers. Who may
read and write the records is decided by the access rows and record rules (the `access` and `record-rules`
recipes of `odoo-security`), which a route keeps unless it calls `sudo()`.

## Files

1. `library/controllers/main.py`: one `http.Controller` class with the routes of the module.
2. `library/controllers/__init__.py`: `from . import main`.
3. `library/__init__.py`: the file of [module.md](module.md), which imports `controllers` before `models`;
   a controllers package nothing imports registers no route, and its URLs answer 404.
4. `library/models/library_book.py`: the book of [model.md](model.md), which the routes read and write. A
   controller adds no model and no access row: the routes act as the user the route authenticates, so the rows
   of [module.md](module.md) and the `access` recipe decide what they may do.
5. No manifest entry: controllers are Python code, loaded with the package, not `data` files. A change needs a
   server restart, not a module update.

## Example

`library/controllers/__init__.py`:

```python
from . import main
```

`library/controllers/main.py`: a JSON-RPC route that lists the books the user may read, one that lets an
employee borrow a book (employees may read books but not write them, [module.md](module.md)), a CSV download
and a public catalog:

```python id=controller since=15.0
import csv
import io
import json

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import content_disposition, request

BOOKS_LIMIT = 80
FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def bounded_limit(limit):
    """The caller's limit, at least 1 and at most BOOKS_LIMIT (0 or None would read every book)."""
    try:
        limit = int(limit or BOOKS_LIMIT)
    except (TypeError, ValueError, OverflowError):
        limit = BOOKS_LIMIT
    return max(1, min(limit, BOOKS_LIMIT))


def csv_cell(value):
    """A text a spreadsheet would read as a formula, prefixed with a quote so it stays text."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


class LibraryController(http.Controller):

    @http.route('/library/books', type='json', auth='user')
    def books(self, limit=BOOKS_LIMIT):
        return request.env['library.book'].search_read(
            [], ['name', 'isbn', 'copies', 'state'], limit=bounded_limit(limit))

    @http.route('/library/book/<int:book_id>/borrow', type='json', auth='user')
    def borrow(self, book_id):
        book = request.env['library.book'].browse(book_id).exists()
        if not book:
            raise request.not_found()
        book.check_access_rights('read')
        book.check_access_rule('read')
        request.env.cr.execute('SELECT id FROM library_book WHERE id = %s FOR UPDATE NOWAIT', [book.id])
        if book.state != 'available':
            raise UserError(_("%(book)s is not available.", book=book.name))
        book.sudo().write({'state': 'borrowed', 'borrower_id': request.env.user.partner_id.id})
        return {'state': book.state}

    @http.route('/library/books.csv', type='http', auth='user', methods=['GET'])
    def books_csv(self):
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Title', 'ISBN', 'Copies'])
        for book in request.env['library.book'].search([]):
            writer.writerow([csv_cell(book.name), csv_cell(book.isbn or ''), book.copies])
        return request.make_response(output.getvalue(), headers=[
            ('Content-Type', 'text/csv; charset=utf-8'),
            ('Content-Disposition', content_disposition('books.csv')),
        ])

    @http.route('/library/catalog', type='http', auth='public', methods=['GET'])
    def catalog(self):
        books = request.env['library.book'].sudo().search_read(
            [('state', '=', 'available')], ['name', 'isbn'], limit=BOOKS_LIMIT)
        return request.make_response(json.dumps(books), headers=[('Content-Type', 'application/json')])
```

```python id=controller since=19.0
import csv
import io

from odoo import http
from odoo.exceptions import UserError
from odoo.http import content_disposition, request

BOOKS_LIMIT = 80
FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def bounded_limit(limit):
    """The caller's limit, at least 1 and at most BOOKS_LIMIT (0 or None would read every book)."""
    try:
        limit = int(limit or BOOKS_LIMIT)
    except (TypeError, ValueError, OverflowError):
        limit = BOOKS_LIMIT
    return max(1, min(limit, BOOKS_LIMIT))


def csv_cell(value):
    """A text a spreadsheet would read as a formula, prefixed with a quote so it stays text."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


class LibraryController(http.Controller):

    @http.route('/library/books', type='jsonrpc', auth='user')
    def books(self, limit=BOOKS_LIMIT):
        return request.env['library.book'].search_read(
            [], ['name', 'isbn', 'copies', 'state'], limit=bounded_limit(limit))

    @http.route('/library/book/<int:book_id>/borrow', type='jsonrpc', auth='user')
    def borrow(self, book_id):
        book = request.env['library.book'].browse(book_id).exists()
        if not book:
            raise request.not_found()
        book.check_access('read')
        book.lock_for_update()
        if book.state != 'available':
            raise UserError(request.env._("%(book)s is not available.", book=book.name))
        book.sudo().write({'state': 'borrowed', 'borrower_id': request.env.user.partner_id.id})
        return {'state': book.state}

    @http.route('/library/books.csv', type='http', auth='user', methods=['GET'])
    def books_csv(self):
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Title', 'ISBN', 'Copies'])
        for book in request.env['library.book'].search([]):
            writer.writerow([csv_cell(book.name), csv_cell(book.isbn or ''), book.copies])
        return request.make_response(output.getvalue(), headers=[
            ('Content-Type', 'text/csv; charset=utf-8'),
            ('Content-Disposition', content_disposition('books.csv')),
        ])

    @http.route('/library/catalog', type='http', auth='public', methods=['GET'])
    def catalog(self):
        books = request.env['library.book'].sudo().search_read(
            [('state', '=', 'available')], ['name', 'isbn'], limit=BOOKS_LIMIT)
        return request.make_json_response(books)
```

What each part does:

<!-- since=15.0 id=route-type -->
- `type` is `'http'` (the default) or `'json'`; any other value fails an assertion when the module is imported
  (`odoo/http.py:451`, `:519`). The request type comes from its `Content-Type`: `application/json` or
  `application/json-rpc` is a JSON request, anything else an HTTP one (`odoo/http.py:1427-1432`), and a request
  whose type is not the route's answers 400 Bad Request (`odoo/http.py:323-327`).
<!-- end -->

<!-- since=19.0 id=route-type -->
- `type` is `'http'` (the default, `odoo/http.py:963`) or `'jsonrpc'`; `'json'` still works but warns "Since
  19.0, @route(type='json') is a deprecated alias to @route(type='jsonrpc')" (`odoo/http.py:812-818`), and any
  other value fails an assertion (`odoo/http.py:819-820`). The third type, `'json2'`
  (`odoo/http.py:2713-2714`), is the external JSON API of `addons/rpc/controllers/json2.py`, not for the web
  client. A request whose `Content-Type` does not suit the route's type answers 415 Unsupported Media Type
  (`odoo/http.py:2272-2289`): a JSON-RPC call sends `application/json`.
<!-- end -->

- A JSON-RPC route takes the members of `params` as keyword arguments and returns any JSON-serializable value,
  which the dispatcher wraps as the `result` of a JSON-RPC response (15.0 `odoo/http.py:632`, `:716`; 19.0
  `odoo/http.py:2671`, `:2677`, `:2703-2710`). An exception becomes its `error` member, which the web client
  shows: `request.not_found()` raised gives code 404, an expired session code 100 (15.0
  `odoo/http.py:673-682`; 19.0 `odoo/http.py:2694-2699`).

<!-- since=15.0 id=json-context -->
- A `context` member of `params` is taken out and becomes the request's context (`odoo/http.py:633`); the
  method never receives it.
<!-- end -->

<!-- since=19.0 id=json-context -->
- A `context` member of `params` is an ordinary argument (`odoo/http.py:2671`): a method that declares it
  applies it itself with `request.update_context(**context)`, as `addons/lunch/controllers/main.py:12-14` does;
  a method that does not declare it gets it dropped with the log line "called ignoring args"
  (`odoo/http.py:832-835`).
<!-- end -->

<!-- since=15.0 id=http-return -->
- An `http` route returns a response: text or bytes become an HTML response, a falsy value a 204 No Content,
  a `werkzeug` response is kept (`odoo/http.py:547-558`, `:820-821`); anything else only logs "returns an
  invalid response type for an http request" (`odoo/http.py:560`) and the request then fails with a server error
  (`odoo/http.py:1446-1448`). For JSON, build
  the response: `request.make_response(json.dumps(data), headers=[('Content-Type', 'application/json')])`
  (`odoo/http.py:824`); there is no `make_json_response` on this series.
<!-- end -->

<!-- since=19.0 id=http-return -->
- An `http` route returns a response: text, bytes or `None` become an HTML response, a `werkzeug` response is
  kept, and anything else raises `TypeError` "returns an invalid value" (`Response.load`,
  `odoo/http.py:1618-1647`, applied at `:838-839`). For JSON, `request.make_json_response(data)` serializes the
  data and sets the content type (`odoo/http.py:2150-2167`).
<!-- end -->

- A page rendered from a QWeb template is `request.render('<module>.<template id>', values)`, a lazy response
  rendered at the end of the request (15.0 `odoo/http.py:844`; 19.0 `odoo/http.py:2192`), for a
  `<template>` of a `data` file the manifest lists.
- `methods` restricts the HTTP verbs; without it every verb is accepted (15.0 `odoo/http.py:463-464`; 19.0
  `odoo/http.py:789-790`).
- CSRF: an `http` route called with a verb other than `GET`, `HEAD`, `OPTIONS` or `TRACE` needs a valid
  `csrf_token` parameter, or answers 400 "Session expired (invalid CSRF token)" (15.0 `odoo/http.py:785-817`;
  19.0 `odoo/http.py:2568-2577`). JSON-RPC routes are not checked in either series (19.0
  `odoo/http.py:792-794`).

<!-- since=15.0 id=auth-values -->
- `auth` (default `'user'`, `odoo/http.py:978`) is one of three methods (`odoo/http.py:452-462`,
  implemented at `odoo/addons/base/models/ir_http.py:98-112`): `'user'` needs a logged-in session (an `http`
  route redirects to `/web/login`, `odoo/http.py:764-770`), `'public'` runs as the logged-in user or as
  `base.public_user`, and `'none'` has no user and no database environment, for the framework.
<!-- end -->

<!-- since=19.0 id=auth-values -->
- `auth` (default `'user'`, `odoo/http.py:916`) is one of four methods (`odoo/http.py:772-787`, implemented at
  `odoo/addons/base/models/ir_http.py:212-268`): `'user'` needs a logged-in session (an `http` route redirects
  to `/web/login`, `odoo/http.py:2596-2604`), `'bearer'` takes an API key from an `Authorization: Bearer`
  header and does not save a session (`odoo/http.py:827-828`), `'public'` runs as the logged-in user or as
  `base.public_user`, and `'none'` has no user, for the framework. A `readonly=True` route may run on a
  read-only replica; `auth='none'` routes are read-only by default (`odoo/http.py:795-797`, `:973`).
<!-- end -->

- `request.env` runs as that user, so `search_read`, `search` and `write` apply the access rows and record
  rules: the list and the CSV show only what the user may read. `borrow` checks that the user may read the book
  before it writes the two borrowing fields with `sudo()`, as `addons/lunch/controllers/main.py` checks before it
  writes the user's location (15.0 lines 66-70 and 122-124; 19.0 lines 83-89 and 144-146). The public catalog
  uses `sudo()` because the public user has no access row on books.

<!-- since=15.0 id=access-check -->
- The check before `sudo()` is `check_access_rights(operation)` for the access rows plus
  `check_access_rule(operation)` for the record rules (`odoo/models.py:3559`, `:3565`), as in
  [model.md](model.md).
<!-- end -->

<!-- since=19.0 id=access-check -->
- The check before `sudo()` is `check_access(operation)`, which raises, or `has_access(operation)`, which
  returns a boolean; both cover the access rows and the record rules (`odoo/orm/models.py:4108`, `:4125`), as in
  [model.md](model.md).
<!-- end -->

<!-- since=15.0 id=record-limit -->
- `books` keeps the caller's `limit` between 1 and `BOOKS_LIMIT` and the catalog reads `BOOKS_LIMIT` books, so a
  request never loads the whole table: 80, the page a list view shows by default (the `limit` of a window
  action, `odoo/addons/base/models/ir_actions.py:247`). `bounded_limit` turns 0 and `None` into the bound
  because the query writes `LIMIT` only when the limit is set (`odoo/osv/query.py:171`), so they would read
  every book. A limit that is not a number (`'all'`, a list) takes the bound too: `int()` would raise
  `ValueError` or `TypeError`, which the dispatcher logs with its traceback as "Exception during JSON request
  handling." and answers as an "Odoo Server Error" (`odoo/http.py:667-671`). The model's `_order` (`name, id`)
  makes the cut the same at every call; a caller that needs more pages adds an `offset` argument, which
  `search_read` takes (`odoo/models.py:5056`).
<!-- end -->

<!-- since=19.0 id=record-limit -->
- `books` keeps the caller's `limit` between 1 and `BOOKS_LIMIT` and the catalog reads `BOOKS_LIMIT` books, so a
  request never loads the whole table: 80, the page a list view shows by default (the `limit` of a window
  action, `odoo/addons/base/models/ir_actions.py:328`). `bounded_limit` turns 0 and `None` into the bound
  because the query writes `LIMIT` only when the limit is set (`odoo/tools/query.py:192`), so they would read
  every book. A limit that is not a number (`'all'`, a list) takes the bound too: `int()` would raise
  `ValueError` or `TypeError`, which the server logs with its traceback as "Exception during request handling."
  and answers as an "Odoo Server Error" (`odoo/http.py:2962-2963`, `:2689-2701`). The model's `_order`
  (`name, id`) makes the cut the same at every call; a caller that needs more pages adds an `offset` argument,
  which `search_read` takes (`odoo/orm/models.py:5769`).
<!-- end -->

- `csv_cell` puts a `'` before a text that starts with `=`, `+`, `-`, `@`, a tab or a carriage return, so a
  spreadsheet that opens the file shows a title such as `=HYPERLINK(...)` as text instead of running it as a
  formula. Odoo's own CSV export quotes `=`, `-` and `+` the same way (15.0
  `addons/web/controllers/main.py:1862-1864`; 19.0 `addons/web/controllers/export.py:685-687`); `@`, tab and
  carriage return are the other characters that spreadsheets start a formula on (OWASP, "CSV Injection"). The
  CSV route has no record limit: it is the logged-in user's download of the books they may read.

<!-- since=15.0 id=borrow-lock -->
- Two requests may borrow the same book at once, both reading `available` before either writes. `borrow` locks
  the book's row with `SELECT ... FOR UPDATE NOWAIT` before the check, as
  `addons/account_edi/models/account_edi_document.py:239` locks its documents. The second request then fails on
  the lock while the first runs, or with a serialization error when the first committed after the second began,
  since the request's cursor is in repeatable read (`odoo/sql_db.py:237`, `:438-441`). The dispatcher rolls back
  and runs the route again on both errors, up to five times (`odoo/http.py:339-368`,
  `odoo/service/model.py:22-23`, `:95-105`); the new run reads `borrowed` and raises "is not available". Without
  the lock the second write of the same row would fail the same way at the flush (`odoo/http.py:361-364`); the
  lock makes the refusal happen at the check, and keeps it when the check reads another row than the one the
  route writes (a loan record, a count of copies).
- `state` may already be in the cache when the lock runs: with a record rule on books, `check_access_rule`
  evaluates the rule's domain on the record (`odoo/models.py:3578`, `:3631-3633`), and reading one field
  fetches the book's other columns with it (`odoo/models.py:3270-3280`). The example still needs no
  `invalidate_cache()` after the lock: the cursor reads one snapshot for the whole transaction, so a read after
  the lock returns the same value, and a lock on a row that another request changed and committed after that
  snapshot fails with the serialization error above instead of succeeding (`odoo/sql_db.py:438-441`). A lock that
  succeeds therefore means the cached `state` is the row's current one.
<!-- end -->

<!-- since=19.0 id=borrow-lock -->
- Two requests may borrow the same book at once, both reading `available` before either writes. `borrow` locks
  the book's row with `lock_for_update()` before the check (`odoo/orm/models.py:5585-5610`): it selects the row
  `FOR UPDATE SKIP LOCKED`, so while the first request holds it the second raises `LockError` "Cannot grab a
  lock on records", a `UserError` whose `http_status` is 409 (`odoo/exceptions.py:109-116`). When the first committed after
  the second began, the lock fails with a serialization error instead, since the cursor is in repeatable read
  (`odoo/sql_db.py:373`); the dispatcher rolls back and runs the route again on it, up to five times
  (`odoo/http.py:2409`, `odoo/service/model.py:160-228`), and the new run reads `borrowed` and raises "is not
  available". Without the lock the second write of the same row would fail the same way at the flush
  (`odoo/service/model.py:189-190`); the lock makes the refusal happen at the check, and keeps it when the check
  reads another row than the one the route writes (a loan record, a count of copies).
- The dispatcher does not run the route again on `LockError`: it retries only the database's concurrency errors
  (`odoo/service/model.py:192`, `:216-221`). On this `jsonrpc` route the client gets no 409 either: the answer is
  HTTP 200 with a JSON-RPC `error` whose `data.name` is `odoo.exceptions.LockError` (`odoo/http.py:2689-2701`,
  `:468-474`), which the web client shows in its generic error dialog, since no dialog is registered for that
  name (`addons/web/static/src/core/errors/error_handlers.js:48-67`,
  `addons/web/static/src/core/errors/error_dialogs.js:228-240`); an `http` or `json2` route answers the 409
  status itself (`odoo/http.py:2611`, `:2752`). A client that gets it calls the route again after a short random
  wait, as the dispatcher waits between its own tries (`odoo/service/model.py:226-228`), a few times at most: the
  lock lasts only until the first request commits, and the new call reads `borrowed` and gets "is not
  available", a `UserError` it shows and does not retry.
<!-- end -->

<!-- since=15.0 id=model-converter -->
- A route argument `<model("library.book"):book>` is browsed as the request's user with no check
  (`odoo/addons/base/models/ir_http.py:50-53`, `:255-260`): a missing or forbidden id fails only when a field is
  read. The example takes `<int:book_id>` and checks with `exists()`, which behaves the same in both series.
<!-- end -->

<!-- since=19.0 id=model-converter -->
- A route argument `<model("library.book"):book>` is checked for read access before the method runs: a missing
  record, or a forbidden one for the public user, answers 404 (`odoo/addons/base/models/ir_http.py:330-344`).
  The example takes `<int:book_id>` and checks with `exists()`, which behaves the same in both series.
<!-- end -->

Extending a controller of another module: subclass its class, override the method, decorate the override with
`@http.route()` (its arguments merge into the parent's, so an empty decorator keeps the URL, type and auth) and
call `super()`. `addons/auth_signup/controllers/main.py` extends `Home.web_login` that way (15.0 lines 16-19;
19.0 lines 23-26). A module that depends on `library` extends the CSV route the same way, keeping its URL and
auth:

```python
from odoo import http
from odoo.addons.library.controllers.main import LibraryController


class LibraryControllerExtra(LibraryController):

    @http.route()
    def books_csv(self):
        response = super().books_csv()
        response.headers['Cache-Control'] = 'no-store'
        return response
```

An override that loosens `auth` (to `'public'`) also runs the parent's code as that user: the parent reads books
without `sudo()`, so the public user gets an access error. Loosen auth only on a method that reads what it
publishes itself, as the catalog route does.

<!-- since=15.0 id=extend-routing -->
- The routes of a controller are built from its subclasses in installed modules only, merging the `@route`
  arguments along the classes (`odoo/http.py:951-990`); an override that changes `type` keeps the original
  with the warning "Subclass re-defines ... with different type than original" (`odoo/http.py:886-889`).
- An override without `@http.route()` removes the route: only the most derived method is looked at, and it has
  no routing (`odoo/http.py:977`), so the URL answers 404.
- The `web` controllers live in `odoo.addons.web.controllers.main` (`Home` at
  `addons/web/controllers/main.py:809`), the module `auth_signup` imports them from
  (`addons/auth_signup/controllers/main.py:8`).
<!-- end -->

<!-- since=19.0 id=extend-routing -->
- The routes of a controller are built from its subclasses in installed modules only, merging the `@route`
  arguments along the classes (`odoo/http.py:848-951`); an override that changes `type` keeps the original with
  the warning "The endpoint ... changes the route type" (`odoo/http.py:963-970`).
- An override without `@http.route()` still serves the URL, decorated by the framework with the warning "is not
  decorated by @route(), decorating it myself" (`odoo/http.py:926-928`); write the decorator anyway.
- The `web` controllers live in one module per area (`Home` in `odoo.addons.web.controllers.home`,
  `addons/web/controllers/home.py:34`), the module `auth_signup` imports them from
  (`addons/auth_signup/controllers/main.py:9`); `odoo.addons.web.controllers.main` is empty and warns that it is
  deprecated (`addons/web/controllers/main.py:1-8`).
<!-- end -->

The route type itself is a rule of [module.md](module.md) ("Write the route type of the checkout's series").

## Conventions

- Give `methods=['GET']` to a route that only reads.
- Take a record id as `<int:book_id>`, browse it with `exists()` and raise `request.not_found()` when it is empty.
- An override keeps the parent's `type`; a route of another type is a new method with its own URL.
- Bound every search a route answers with a `limit` the caller cannot raise (`bounded_limit`).
- Pass every text cell of a CSV download through `csv_cell`.
<!-- since=15.0 id=content-disposition -->
- Name a download with `content_disposition(filename)` from `odoo.http` (`odoo/http.py:1738`).
<!-- end -->
<!-- since=19.0 id=content-disposition -->
- Name a download with `content_disposition(filename)` from `odoo.http` (`odoo/http.py:352`).
<!-- end -->

## Mistakes

### Decorate every override of a route with `@http.route()`

Rule: every method that overrides a route carries `@http.route()`; an empty one keeps the parent's URL, type and
auth.

<!-- since=15.0 id=redecorate-rule -->
Why: the routes are built from the most derived method only, so an override without the decorator has no
routing and its URL answers 404.
<!-- end -->

<!-- since=19.0 id=redecorate-rule -->
Why: the framework decorates the override itself but logs a warning for it at every start, which buries real
warnings; the `route` docstring calls the decorator mandatory.
<!-- end -->

Exceptions: a helper method that is not a route in the parent class.

```python
class LibraryControllerExtra(LibraryController):
    def books_csv(self):
        return super().books_csv()
```

```python
class LibraryControllerExtra(LibraryController):
    @http.route()
    def books_csv(self):
        return super().books_csv()
```

<!-- since=15.0 id=redecorate-source -->
Source: `odoo/http.py:951-990`, `:977`.
<!-- end -->

<!-- since=19.0 id=redecorate-source -->
Source: `odoo/http.py:759-762`, `:926-928`.
<!-- end -->

### Import `Home` from its module in the checkout's series

<!-- since=15.0 id=import-rule -->
Rule: `Home` is imported from `odoo.addons.web.controllers.main`, never from `odoo.addons.web.controllers.home`.

Why: `odoo.addons.web.controllers.home` does not exist on this series, so the import fails and the module does
not load.

Exceptions: controllers that did not move, such as `odoo.addons.library.controllers.main`.

```python
from odoo.addons.web.controllers.home import Home
```

```python
from odoo.addons.web.controllers.main import Home
```
<!-- end -->

<!-- since=19.0 id=import-rule -->
Rule: `Home` is imported from `odoo.addons.web.controllers.home`, never from `odoo.addons.web.controllers.main`.

Why: `odoo.addons.web.controllers.main` is empty and deprecated here, so the import fails with `ImportError` and
the module does not load.

Exceptions: controllers that did not move, such as `odoo.addons.library.controllers.main`.

```python
from odoo.addons.web.controllers.main import Home
```

```python
from odoo.addons.web.controllers.home import Home
```
<!-- end -->

<!-- since=15.0 id=import-source -->
Source: `addons/web/controllers/main.py:809`.
<!-- end -->

<!-- since=19.0 id=import-source -->
Source: `addons/web/controllers/home.py:34`, `addons/web/controllers/main.py:1-8`.
<!-- end -->

### Check the user's access before `sudo()`

<!-- since=15.0 id=sudo-rule -->
Rule: a route that writes with `sudo()` to a record whose id comes from the request first calls
`check_access_rights` and `check_access_rule` on it as the user.
<!-- end -->

<!-- since=19.0 id=sudo-rule -->
Rule: a route that writes with `sudo()` to a record whose id comes from the request first calls `check_access`
on it as the user.
<!-- end -->

Why: `sudo()` skips the access rows and the record rules, so any user could change a book of another company or
one a rule hides.

Exceptions: data meant for everyone, read with a fixed domain and field list (the public catalog).

```python
book = request.env['library.book'].sudo().browse(book_id)
book.write({'state': 'borrowed'})
```

```python id=sudo-good since=15.0
book = request.env['library.book'].browse(book_id).exists()
book.check_access_rights('read')
book.check_access_rule('read')
book.sudo().write({'state': 'borrowed'})
```

```python id=sudo-good since=19.0
book = request.env['library.book'].browse(book_id).exists()
book.check_access('read')
book.sudo().write({'state': 'borrowed'})
```

<!-- since=15.0 id=sudo-source -->
Source: `odoo/models.py:5264-5269`, `:3559`, `:3565`.
<!-- end -->

<!-- since=19.0 id=sudo-source -->
Source: `odoo/orm/models.py:5978-5983`, `:4108`.
<!-- end -->

### Name the records and fields a public route publishes

Rule: an `auth='public'` route that reads with `sudo()` passes a domain and a field list that name what it
publishes.

Why: under `sudo()` nothing filters, so `search_read([])` sends anyone every book of every company, lost and
borrowed ones included, with every field: the price, the borrower, the librarian.

Exceptions: none.

```python
books = request.env['library.book'].sudo().search_read([])
```

```python
books = request.env['library.book'].sudo().search_read([('state', '=', 'available')], ['name', 'isbn'])
```

<!-- since=15.0 id=public-source -->
Source: `odoo/addons/base/models/ir_http.py:98-112`, `odoo/models.py:5264-5269`.
<!-- end -->

<!-- since=19.0 id=public-source -->
Source: `odoo/addons/base/models/ir_http.py:212-268`, `odoo/orm/models.py:5978-5983`.
<!-- end -->

### Keep CSRF on routes a browser posts to

Rule: an `http` route a browser form posts to has no `csrf=False`, and its form sends
`<input type="hidden" name="csrf_token" t-att-value="request.csrf_token()"/>`.

Why: without the check another site can post to the route with the user's session.

Exceptions: an endpoint called from outside Odoo (a webhook), with `csrf=False` and a check of its own (a
signature, a token).

```python
@http.route('/library/book/suggest', type='http', auth='user', methods=['POST'], csrf=False)
def suggest(self, name):
    ...
```

```python
@http.route('/library/book/suggest', type='http', auth='user', methods=['POST'])
def suggest(self, name):
    ...
```

<!-- since=15.0 id=csrf-source -->
Source: `odoo/http.py:785-817`.
<!-- end -->

<!-- since=19.0 id=csrf-source -->
Source: `odoo/http.py:2568-2577`.
<!-- end -->

### Return a response from an `http` route

<!-- since=15.0 id=http-return-rule -->
Rule: an `http` route returns text, bytes or a response, never a dict; JSON goes out as
`request.make_response(json.dumps(data), headers=[('Content-Type', 'application/json')])`.

Why: a dict only logs "returns an invalid response type for an http request", and the request then fails with a
server error.
<!-- end -->

<!-- since=19.0 id=http-return-rule -->
Rule: an `http` route returns text, bytes or a response, never a dict; JSON goes out as
`request.make_json_response(data)`.

Why: a dict raises `TypeError` "returns an invalid value", a server error for the caller.
<!-- end -->

Exceptions: a JSON-RPC route, which returns plain values.

```python
@http.route('/library/catalog', type='http', auth='public', methods=['GET'])
def catalog(self):
    return {'books': books}
```

```python id=http-return-good since=15.0
@http.route('/library/catalog', type='http', auth='public', methods=['GET'])
def catalog(self):
    return request.make_response(json.dumps({'books': books}), headers=[('Content-Type', 'application/json')])
```

```python id=http-return-good since=19.0
@http.route('/library/catalog', type='http', auth='public', methods=['GET'])
def catalog(self):
    return request.make_json_response({'books': books})
```

<!-- since=15.0 id=http-return-source -->
Source: `odoo/http.py:547-560`, `:824`, `:1446-1448`.
<!-- end -->

<!-- since=19.0 id=http-return-source -->
Source: `odoo/http.py:1618-1647`, `:2150-2167`.
<!-- end -->

## Verify

- `oasis --project <root> lint-module library` runs Pylint on the controllers without starting Odoo.
- `oasis --project <root> test-module --compact library` with an `HttpCase` that calls the routes, in a file
  imported by `library/tests/__init__.py` (the `model-tests` recipe of `odoo-testing`), for example:

```python id=route-test since=15.0
import csv
import io
import json

from odoo.tests import HttpCase, tagged

from odoo.addons.library.controllers.main import BOOKS_LIMIT


@tagged('post_install', '-at_install')
class TestLibraryController(HttpCase):

    def jsonrpc(self, url, params):
        response = self.url_open(
            url,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'},
        )
        return response.json()['result']

    def test_books_answers_json_rpc(self):
        self.env['library.book'].create({'name': 'Dune'})
        self.authenticate('admin', 'admin')
        self.assertIn('Dune', [book['name'] for book in self.jsonrpc('/library/books', {})])

    def test_books_and_catalog_stop_at_the_limit(self):
        self.env['library.book'].create([{'name': f'Limit {n:03}'} for n in range(BOOKS_LIMIT + 1)])
        self.assertEqual(len(self.url_open('/library/catalog').json()), BOOKS_LIMIT)
        self.authenticate('admin', 'admin')
        self.assertEqual(len(self.jsonrpc('/library/books', {'limit': 1000})), BOOKS_LIMIT)
        self.assertEqual(len(self.jsonrpc('/library/books', {'limit': 0})), BOOKS_LIMIT)
        self.assertEqual(len(self.jsonrpc('/library/books', {'limit': 'all'})), BOOKS_LIMIT)

    def test_csv_keeps_formulas_as_text(self):
        self.env['library.book'].create([{'name': '=1+1'}, {'name': '@SUM(A1)'}, {'name': 'Emma'}])
        self.authenticate('admin', 'admin')
        rows = list(csv.reader(io.StringIO(self.url_open('/library/books.csv').text)))
        self.assertIn(["'=1+1", '', '1'], rows)
        self.assertIn(["'@SUM(A1)", '', '1'], rows)
        self.assertIn(['Emma', '', '1'], rows)
```

```python id=route-test since=19.0
import csv
import io

from odoo.tests import HttpCase, tagged

from odoo.addons.library.controllers.main import BOOKS_LIMIT


@tagged('post_install', '-at_install')
class TestLibraryController(HttpCase):

    def test_books_answers_json_rpc(self):
        self.env['library.book'].create({'name': 'Dune'})
        self.authenticate('admin', 'admin')
        books = self.make_jsonrpc_request('/library/books', {})
        self.assertIn('Dune', [book['name'] for book in books])

    def test_books_and_catalog_stop_at_the_limit(self):
        self.env['library.book'].create([{'name': f'Limit {n:03}'} for n in range(BOOKS_LIMIT + 1)])
        self.assertEqual(len(self.url_open('/library/catalog').json()), BOOKS_LIMIT)
        self.authenticate('admin', 'admin')
        self.assertEqual(len(self.make_jsonrpc_request('/library/books', {'limit': 1000})), BOOKS_LIMIT)
        self.assertEqual(len(self.make_jsonrpc_request('/library/books', {'limit': 0})), BOOKS_LIMIT)
        self.assertEqual(len(self.make_jsonrpc_request('/library/books', {'limit': 'all'})), BOOKS_LIMIT)

    def test_csv_keeps_formulas_as_text(self):
        self.env['library.book'].create([{'name': '=1+1'}, {'name': '@SUM(A1)'}, {'name': 'Emma'}])
        self.authenticate('admin', 'admin')
        rows = list(csv.reader(io.StringIO(self.url_open('/library/books.csv').text)))
        self.assertIn(["'=1+1", '', '1'], rows)
        self.assertIn(["'@SUM(A1)", '', '1'], rows)
        self.assertIn(['Emma', '', '1'], rows)
```

<!-- since=15.0 id=route-test-helper -->
  The test builds the JSON-RPC body and posts it with `url_open` (`odoo/tests/common.py:1624`); this series has
  no JSON-RPC helper.
<!-- end -->

<!-- since=19.0 id=route-test-helper -->
  `make_jsonrpc_request` (`odoo/tests/common.py:2647`) wraps the parameters, posts them and returns the `result`
  or raises on an `error`.
<!-- end -->

- On a running server, `oasis --project <root> restart` loads the new routes; then open `/library/books.csv` as
  a logged-in user and `/library/catalog` logged out.
- `oasis --project <root> verify-module --compact library` before handing over.
