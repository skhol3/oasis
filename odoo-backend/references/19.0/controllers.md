# Recipe: HTTP and JSON-RPC controllers

Checked against: 19.0.

Official docs: [19.0](https://www.odoo.com/documentation/19.0/developer/reference/backend/http.html)

Part of the [backend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 8a2481dfc), or of this series when none is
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

```python
import csv
import io

from odoo import http
from odoo.exceptions import UserError
from odoo.http import content_disposition, request


class LibraryController(http.Controller):

    @http.route('/library/books', type='jsonrpc', auth='user')
    def books(self, limit=80):
        return request.env['library.book'].search_read([], ['name', 'isbn', 'copies', 'state'], limit=limit)

    @http.route('/library/book/<int:book_id>/borrow', type='jsonrpc', auth='user')
    def borrow(self, book_id):
        book = request.env['library.book'].browse(book_id).exists()
        if not book:
            raise request.not_found()
        book.check_access('read')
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
            writer.writerow([book.name, book.isbn or '', book.copies])
        return request.make_response(output.getvalue(), headers=[
            ('Content-Type', 'text/csv; charset=utf-8'),
            ('Content-Disposition', content_disposition('books.csv')),
        ])

    @http.route('/library/catalog', type='http', auth='public', methods=['GET'])
    def catalog(self):
        books = request.env['library.book'].sudo().search_read([('state', '=', 'available')], ['name', 'isbn'])
        return request.make_json_response(books)
```

What each part does:

- `type` is `'http'` (the default, `odoo/http.py:963`) or `'jsonrpc'`; `'json'` still works but warns "Since
  19.0, @route(type='json') is a deprecated alias to @route(type='jsonrpc')" (`odoo/http.py:812-818`), and any
  other value fails an assertion (`odoo/http.py:819-820`). The third type, `'json2'`
  (`odoo/http.py:2713-2714`), is the external JSON API of `addons/rpc/controllers/json2.py`, not for the web
  client. A request whose `Content-Type` does not suit the route's type answers 415 Unsupported Media Type
  (`odoo/http.py:2272-2289`): a JSON-RPC call sends `application/json`.

- A JSON-RPC route takes the members of `params` as keyword arguments and returns any JSON-serializable value,
  which the dispatcher wraps as the `result` of a JSON-RPC response (15.0 `odoo/http.py:632`, `:716`; 19.0
  `odoo/http.py:2671`, `:2677`, `:2703-2710`). An exception becomes its `error` member, which the web client
  shows: `request.not_found()` raised gives code 404, an expired session code 100 (15.0
  `odoo/http.py:673-682`; 19.0 `odoo/http.py:2694-2699`).

- A `context` member of `params` is an ordinary argument (`odoo/http.py:2671`): a method that declares it
  applies it itself with `request.update_context(**context)`, as `addons/lunch/controllers/main.py:12-14` does;
  a method that does not declare it gets it dropped with the log line "called ignoring args"
  (`odoo/http.py:832-835`).

- An `http` route returns a response: text, bytes or `None` become an HTML response, a `werkzeug` response is
  kept, and anything else raises `TypeError` "returns an invalid value" (`Response.load`,
  `odoo/http.py:1618-1647`, applied at `:838-839`). For JSON, `request.make_json_response(data)` serializes the
  data and sets the content type (`odoo/http.py:2150-2167`).

- A page rendered from a QWeb template is `request.render('<module>.<template id>', values)`, a lazy response
  rendered at the end of the request (15.0 `odoo/http.py:844`; 19.0 `odoo/http.py:2192`), for a
  `<template>` of a `data` file the manifest lists. A file download sets `Content-Disposition` with
  `content_disposition(filename)` from `odoo.http` (15.0 `odoo/http.py:1738`; 19.0 `odoo/http.py:352`).
- `methods` restricts the HTTP verbs; without it every verb is accepted (15.0 `odoo/http.py:463-464`; 19.0
  `odoo/http.py:789-790`). Give `GET` to routes that only read.
- CSRF: an `http` route called with a verb other than `GET`, `HEAD`, `OPTIONS` or `TRACE` needs a valid
  `csrf_token` parameter, or answers 400 "Session expired (invalid CSRF token)" (15.0 `odoo/http.py:785-817`;
  19.0 `odoo/http.py:2568-2577`). A QWeb form sends it with
  `<input type="hidden" name="csrf_token" t-att-value="request.csrf_token()"/>`. JSON-RPC routes are not
  checked in either series (19.0 `odoo/http.py:792-794`). `csrf=False` is for callers outside Odoo (webhooks),
  which then need a check of their own (a signature, a token).

- `auth` (default `'user'`, `odoo/http.py:916`) is one of four methods (`odoo/http.py:772-787`, implemented at
  `odoo/addons/base/models/ir_http.py:212-268`): `'user'` needs a logged-in session (an `http` route redirects
  to `/web/login`, `odoo/http.py:2596-2604`), `'bearer'` takes an API key from an `Authorization: Bearer`
  header and does not save a session (`odoo/http.py:827-828`), `'public'` runs as the logged-in user or as
  `base.public_user`, and `'none'` has no user, for the framework. A `readonly=True` route may run on a
  read-only replica; `auth='none'` routes are read-only by default (`odoo/http.py:795-797`, `:973`).

- `request.env` runs as that user, so `search_read`, `search` and `write` in a route apply the access rows and
  record rules: the list and the CSV show only what the user may read. `sudo()` drops both, so a route that
  uses it checks first: `borrow` checks that the user may read the book, then writes only the two fields the
  borrowing sets, as `addons/lunch/controllers/main.py` checks before it writes the user's location with
  `sudo()` (15.0 lines 66-70 and 122-124; 19.0 lines 83-89 and 144-146). The public catalog uses `sudo()`
  because the public user has no access row on books; its domain and its field list are what it publishes.

- The check before `sudo()` is `check_access(operation)`, which raises, or `has_access(operation)`, which
  returns a boolean; both cover the access rows and the record rules (`odoo/orm/models.py:4106`, `:4123`), as in
  [model.md](model.md).

- A route argument `<model("library.book"):book>` is checked for read access before the method runs: a missing
  record, or a forbidden one for the public user, answers 404 (`odoo/addons/base/models/ir_http.py:330-344`).
  The example takes `<int:book_id>` and checks with `exists()`, which behaves the same in both series.

Extending a controller of another module: subclass its class, override the method, decorate the override with
`@http.route()` (its arguments merge into the parent's, so an empty decorator keeps the URL, type and auth) and
call `super()`. `addons/auth_signup/controllers/main.py` extends `Home.web_login` that way (15.0 lines 16-19;
19.0 lines 23-26). A module that depends on `library` changes the CSV route the same way:

```python
from odoo import http
from odoo.addons.library.controllers.main import LibraryController


class LibraryControllerExtra(LibraryController):

    @http.route(auth='public')
    def books_csv(self):
        return super().books_csv()
```

- The routes of a controller are built from its subclasses in installed modules only, merging the `@route`
  arguments along the classes (`odoo/http.py:848-951`); an override that changes `type` keeps the original with
  the warning "The endpoint ... changes the route type" (`odoo/http.py:963-970`).
- An override without `@http.route()` still serves the URL, decorated by the framework with the warning "is not
  decorated by @route(), decorating it myself" (`odoo/http.py:926-928`); write the decorator anyway.
- The `web` controllers live in one module per area (`Home` in `odoo.addons.web.controllers.home`,
  `addons/web/controllers/home.py:34`), the module `auth_signup` imports them from
  (`addons/auth_signup/controllers/main.py:9`); `odoo.addons.web.controllers.main` is empty and warns that it is
  deprecated (`addons/web/controllers/main.py:1-8`).

The route type itself is a rule of [module.md](module.md) ("Write the route type of the checkout's series").

## Mistakes

### Decorate every override of a route with `@http.route()`

Why: the framework decorates the override itself but logs "is not decorated by @route(), decorating it
myself" at every start, which hides real warnings; the 19.0 `route` docstring calls the decorator mandatory
(`odoo/http.py:759-762`).

Exceptions: a helper method that is not a route in the parent class.

```python
from odoo.addons.library.controllers.main import LibraryController


class LibraryControllerExtra(LibraryController):

    def books_csv(self):
        return super().books_csv()
```

```python
from odoo import http
from odoo.addons.library.controllers.main import LibraryController


class LibraryControllerExtra(LibraryController):

    @http.route()
    def books_csv(self):
        return super().books_csv()
```

### Import the controller to extend from its module in the checkout's series

Why: `odoo.addons.web.controllers.main` is an empty, deprecated module here, so importing `Home` from it fails
with `ImportError` and the module does not load.

Exceptions: controllers of the module's own dependencies that did not move, such as
`odoo.addons.library.controllers.main`.

```python
from odoo.addons.web.controllers.main import Home
```

```python
from odoo.addons.web.controllers.home import Home
```

### Check the user's access before `sudo()`

Why: `sudo()` skips the access rows and the record rules, so a route that browses an id from the request and
writes as superuser lets any user change a book of another company or one a rule hides.

Exceptions: data meant for everyone, read with a fixed domain and field list (the public catalog).

```python
@http.route('/library/book/<int:book_id>/borrow', type='jsonrpc', auth='user')
def borrow(self, book_id):
    book = request.env['library.book'].sudo().browse(book_id)
    book.write({'state': 'borrowed', 'borrower_id': request.env.user.partner_id.id})
```

```python
@http.route('/library/book/<int:book_id>/borrow', type='jsonrpc', auth='user')
def borrow(self, book_id):
    book = request.env['library.book'].browse(book_id).exists()
    if not book:
        raise request.not_found()
    book.check_access('read')
    book.sudo().write({'state': 'borrowed', 'borrower_id': request.env.user.partner_id.id})
```

### Name the records and fields a public route publishes

Why: under `sudo()` no access row or record rule filters anything, so `search_read([])` on an `auth='public'`
route sends anyone every book of every company, lost and borrowed ones included, with every field: the price,
the borrower, the librarian.

Exceptions: none.

```python
books = request.env['library.book'].sudo().search_read([])
```

```python
books = request.env['library.book'].sudo().search_read([('state', '=', 'available')], ['name', 'isbn'])
```

### Keep CSRF on routes a browser posts to

Why: `csrf=False` on a form route lets another site post to it with the user's session; the token costs one
hidden input.

Exceptions: an endpoint called from outside Odoo (a webhook), with `csrf=False` and a check of its own.

```python
@http.route('/library/book/suggest', type='http', auth='user', methods=['POST'], csrf=False)
def suggest(self, name):
    request.env['library.book'].create({'name': name})
    return request.redirect('/library/books.csv')
```

```python
@http.route('/library/book/suggest', type='http', auth='user', methods=['POST'])
def suggest(self, name):
    request.env['library.book'].create({'name': name})
    return request.redirect('/library/books.csv')
```

### Return a response from an `http` route

Why: a dict returned by an `http` route raises `TypeError` "returns an invalid value", so the caller gets a
server error instead of the data.

Exceptions: a JSON-RPC route, which returns plain values.

```python
@http.route('/library/catalog', type='http', auth='public', methods=['GET'])
def catalog(self):
    return {'books': request.env['library.book'].sudo().search_read([], ['name'])}
```

```python
@http.route('/library/catalog', type='http', auth='public', methods=['GET'])
def catalog(self):
    return request.make_json_response({'books': request.env['library.book'].sudo().search_read([], ['name'])})
```

## Verify

- `oasis --project <root> lint-module library` runs Pylint on the controllers without starting Odoo.
- `oasis --project <root> test-module --compact library` with an `HttpCase` that calls the routes, in a file
  imported by `library/tests/__init__.py` (the `model-tests` recipe of `odoo-testing`), for example:

```python
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryController(HttpCase):

    def test_books_answers_json_rpc(self):
        self.env['library.book'].create({'name': 'Dune'})
        self.authenticate('admin', 'admin')
        books = self.make_jsonrpc_request('/library/books', {})
        self.assertIn('Dune', [book['name'] for book in books])
```

  `make_jsonrpc_request` (`odoo/tests/common.py:2643`) wraps the parameters, posts them and returns the `result`
  or raises on an `error`.

- On a running server, `oasis --project <root> restart` loads the new routes; then open `/library/books.csv` as
  a logged-in user and `/library/catalog` logged out.
- `oasis --project <root> verify-module --compact library` before handing over.

## Changed from 15.0

- `controller`: `@http.route('/library/books', type='jsonrpc', auth='user')`
- `route-type`: `type` is `'http'` (the default, `odoo/http.py:963`) or `'jsonrpc'`; `'json'` still works but warns "Since
- `json-context`: A `context` member of `params` is an ordinary argument (`odoo/http.py:2671`): a method that declares it
- `http-return`: An `http` route returns a response: text, bytes or `None` become an HTML response, a `werkzeug` response is
- `auth-values`: `auth` (default `'user'`, `odoo/http.py:916`) is one of four methods (`odoo/http.py:772-787`, implemented at
- `access-check`: The check before `sudo()` is `check_access(operation)`, which raises, or `has_access(operation)`, which
- `model-converter`: A route argument `<model("library.book"):book>` is checked for read access before the method runs: a missing
- `extend-routing`: The routes of a controller are built from its subclasses in installed modules only, merging the `@route`
- `redecorate-rule`: Why: the framework decorates the override itself but logs "is not decorated by @route(), decorating it
- `import-rule`: Why: `odoo.addons.web.controllers.main` is an empty, deprecated module here, so importing `Home` from it fails
- `sudo-rule`: Why: `sudo()` skips the access rows and the record rules, so a route that browses an id from the request and
- `http-return-rule`: Why: a dict returned by an `http` route raises `TypeError` "returns an invalid value", so the caller gets a
- `route-test`: `books = self.make_jsonrpc_request('/library/books', {})`
- `route-test-helper`: `make_jsonrpc_request` (`odoo/tests/common.py:2643`) wraps the parameters, posts them and returns the `result`
