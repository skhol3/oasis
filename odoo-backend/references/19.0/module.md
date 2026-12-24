# Recipe: a minimal module

Checked against: 19.0.

Official docs: [19.0](https://www.odoo.com/documentation/19.0/developer/reference/backend/module.html)

Part of the [backend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083). The layout follows
`addons/lunch` (`__manifest__.py`, `__init__.py`, `models/__init__.py`), which has the same shape in both.

The recipes of the code skills build one module, `library`: this one, then [model.md](model.md),
[compute-constraint.md](compute-constraint.md), [inheritance.md](inheritance.md),
[controllers.md](controllers.md), [wizards.md](wizards.md) and [crons.md](crons.md) of this skill, the
`access` and `record-rules` recipes of `odoo-security`, the `views`, `actions-menus`, `view-inheritance`,
`owl-component` and `qweb-reports` recipes of `odoo-views-frontend`, and the `model-tests` and `tours` recipes of
`odoo-testing`, each under `references/<series>/` of its skill. This recipe gives, final, the files they all
share: the manifest lists every file the other recipes add, `models/__init__.py` every model file and
`security/ir.model.access.csv` the rows of every model. An agent building only one piece keeps the entries of
that piece and drops the others. Every other file is given whole in the recipe that adds it, and a recipe that
repeats a file shows the same copy.

## When to use

A new addon, or a new Python package or manifest key in an existing one: `__manifest__.py`, the
`__init__.py` files that import the models, the `data` list, `assets`, install hooks and controllers. The
fields of a model are in [model.md](model.md); computes and constraints in
[compute-constraint.md](compute-constraint.md); `_inherit` in [inheritance.md](inheritance.md); routes in
[controllers.md](controllers.md); dialogs in [wizards.md](wizards.md); scheduled jobs in [crons.md](crons.md).

## Files

1. `library/__manifest__.py`: `name`, `version`, `depends`, `data`, `assets`, `author`, `license`. The
   directory name is the technical name (`library`).
2. `library/__init__.py`: `from . import controllers`, `from . import models` and `from . import wizard`
   (plus hooks when there are some).
   It does not import `tests`: the test loader imports `<module>.tests` itself and runs the `test_*` modules that
   `tests/__init__.py` imports (15.0 `odoo/tests/loader.py:29`, `:45-46`; 19.0 `odoo/tests/loader.py:57-66`).
3. `library/models/__init__.py`: one `from . import <file>` per model file. A file that extends a model
   defined in this module comes after the file that defines it: models are built in import order, and an
   extension of a model not built yet fails with "Model ... does not exist in registry" (15.0
   `odoo/models.py:621-623`; 19.0 `odoo/orm/model_classes.py:173-175`). Extensions of other modules' models
   (`res_partner`) go last.
4. `library/models/library_book.py` ([model.md](model.md)), `library/models/library_loan.py`
   ([compute-constraint.md](compute-constraint.md)), `library/models/library_author.py` and
   `library/models/res_partner.py` ([inheritance.md](inheritance.md)).
5. `library/security/ir.model.access.csv`: rows per model, or only the superuser can use it (the loader
   warns "The models ... have no access rules in module ...", `odoo/modules/loading.py:259` in both series).
6. The manifest `data`, in this order (the order of `addons/lunch/__manifest__.py`, 15.0 lines 24-39, 19.0
   lines 22-37), because each file may refer only to XML ids loaded before it: the groups XML,
   `security/ir.model.access.csv`, record rules, reports, wizard views (before the views whose buttons open
   them), views (each file declares its window action before
   the menu that opens it; the file of root menus last), then `data/*.xml`. Demo records go under `demo`
   (loaded only in demo mode), never `data`. The loader reads each list in order (15.0
   `odoo/modules/loading.py:64`; 19.0 `odoo/modules/loading.py:55`); the official module page states no
   order inside `data`, so this one comes from the loader.
7. The manifest `assets`: bundles of static files, not `data` files.
8. An add-on module of `library` (end of the Example) is its own directory beside `library`: a manifest that
   depends on `library`, an `__init__.py` that imports nothing when the add-on has no Python, and its data
   files, whose XML ids take the add-on's name as prefix and whose names take the add-on's name too: its menus
   file is `views/<module>_menus.xml` after the module that holds it, `circulation/views/circulation_menus.xml`
   for an add-on named `circulation` (`actions-menus` recipe of `odoo-views-frontend`). A `tests/` package of the add-on still runs with that
   empty `__init__.py`: the test loader imports it, as for `library` (item 2).

## Example

`library/__manifest__.py`:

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

What the manifest lists, by recipe: the three `security/` files come from the `access` and `record-rules`
recipes, the two `report/` files from `qweb-reports`, `wizard/library_book_borrow_wizard_views.xml` from
[wizards.md](wizards.md), `views/library_book_views.xml` from `views`, `views/library_author_views.xml` from
[inheritance.md](inheritance.md), `views/res_partner_views.xml` from `view-inheritance`,
`views/library_menus.xml` from `actions-menus`, `data/ir_cron_data.xml` from [crons.md](crons.md),
`static/src/` from `owl-component` and `static/tests/tours/` from `tours`. Building only some of them, keep
their entries and delete the others: a `data` file that does not exist stops the install, an asset glob that
matches nothing loads nothing.

`depends`: `mail` for `mail.thread` ([inheritance.md](inheritance.md)), `web` for the Owl widget's imports
and bundles; `base` comes with both. No `web_tour`: `mail` depends on it (15.0
`addons/mail/__manifest__.py:11`; 19.0 `addons/mail/__manifest__.py:63`) and it installs itself with `web`
(15.0 `addons/web_tour/__manifest__.py:44`; 19.0 `addons/web_tour/__manifest__.py:70`).

`assets` on this series: the JavaScript and the Owl templates together in `web.assets_backend`, the test
tours in `web.assets_tests` (`addons/fleet/__manifest__.py:52-57`).

`version` starts with the series, `19.0.1.0.0`, and has 2 to 5 parts (`odoo/modules/module.py:550-554`). A
version of another series (`15.0.1.0.0`) logs "incompatible version" and sets `installable=False`
(`odoo/modules/module.py:465-467`).

In both series a `version` of two or three parts (`'1.0'`) gets the series prefixed, and a missing `license`
logs a warning and defaults to `LGPL-3` (15.0 `odoo/modules/module.py:368-370`; 19.0
`odoo/modules/module.py:432-434`).

A missing `author` logs "Missing `author` key in manifest" (`odoo/modules/module.py:428-430`), and an empty
`depends` becomes `['base']` (`odoo/modules/module.py:438-440`): write both.

Python: 3.10 to 3.14 (`odoo/release.py:39-40`); the default environment is 3.12.

`library/__init__.py`:

```python
from . import controllers
from . import models
from . import wizard
```

`library/models/__init__.py`:

```python
from . import library_author
from . import library_book
from . import library_loan
from . import res_partner
```

`library/security/ir.model.access.csv`:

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

The model XML id is `model_` plus the model name with dots as underscores. The rows that name
`group_library_user` and `group_library_manager` need `security/library_groups.xml` of the `access` recipe,
which also explains this matrix; without that file, keep the `base.group_user` row of each model you build
and give it the rights the piece needs. The wizard of [wizards.md](wizards.md) has one row, for the library
user, who may write books.

An install hook is a function of the package named in the manifest: `'post_init_hook': 'post_init_hook'` in
`__manifest__.py` and, in `library/__init__.py`, a function that takes an environment
(`pre_init_hook(env)`, `post_init_hook(env)`, `uninstall_hook(env)`; `odoo/modules/loading.py:187`, `:245`,
`:556`):

```python
from . import controllers
from . import models
from . import wizard


def post_init_hook(env):
    env['library.book'].search([('copies', '<', 1)]).write({'copies': 1})
```

The official module page keeps hooks for a setup or cleanup that "is either extremely difficult or
impossible through the api": prefer data files and model code.

A controller lives in `library/controllers/`, imported by `library/__init__.py`. A route that answers JSON
calls from the web client takes `type='jsonrpc'`; `type='json'` still works but warns "Since 19.0,
@route(type='json') is a deprecated alias to @route(type='jsonrpc')" (`odoo/http.py:812-818`). The routes of
`library` are in [controllers.md](controllers.md).

An add-on module of `library` lives in its own directory beside it: `library_lost_filter` adds a "Lost" filter
to the books' search view of the `views` recipe. Its manifest depends on `library` (which brings `mail` and
`web`) and lists only its own files; it is not an `application`.

`library_lost_filter/__manifest__.py`:

```python
{
    'name': 'Library Lost Filter',
    'version': '19.0.1.0.0',
    'summary': 'A Lost filter on books',
    'category': 'Services',
    'author': 'Your Company',
    'license': 'LGPL-3',
    'depends': ['library'],
    'data': [
        'views/library_book_views.xml',
    ],
    'installable': True,
}
```

`library_lost_filter/__init__.py` imports nothing, since the add-on has no models, controllers or hooks; the
file stays, because Odoo imports every installed module as the package `odoo.addons.<name>` (15.0
`odoo/modules/module.py:407`; 19.0 `odoo/modules/module.py:506`). `addons/gamification_sale_crm` has the same
shape in both series: an `__init__.py` with comments only and one data file. Tests of the add-on go in its own
`tests/` package and need no import in this file: the test loader imports `library_lost_filter.tests` itself
(15.0 `odoo/tests/loader.py:29`; 19.0 `odoo/tests/loader.py:57-61`).

```python
# No Python in this add-on: it only loads data files.
```

`library_lost_filter/views/library_book_views.xml` names its own record without a prefix, so its XML id is
`library_lost_filter.library_book_view_search_lost`, and names the view of `library` with that module's prefix,
as `addons/gamification_sale_crm/data/gamification_sale_crm_data.xml:10` refers to
`account.model_account_invoice_report` in both series:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_book_view_search_lost" model="ir.ui.view">
        <field name="name">library.book.search.lost</field>
        <field name="model">library.book</field>
        <field name="inherit_id" ref="library.library_book_view_search"/>
        <field name="arch" type="xml">
            <filter name="borrowed" position="after">
                <filter string="Lost" name="lost" domain="[('state', '=', 'lost')]"/>
            </filter>
        </field>
    </record>
</odoo>
```

## Conventions

- Name the module directory with its technical name (`library`); the manifest `name` is the label users see.
- Name an add-on after the module it extends and what it adds: `library_lost_filter`, as `crm_sms` adds SMS to
  `crm`.
- Put demo records under `demo`, never `data`.
- Name an add-on's menus file after the add-on, `views/<module>_menus.xml`, never after the module it extends.
- Import `controllers` and `wizard` from `library/__init__.py` beside `models`.

## Mistakes

### Write the version of the checkout's series

Rule: `version` starts with `19.0.` (`19.0.1.0.0`), never with the prefix of another series.

Why: a version of another series makes the module uninstallable (`installable=False`, with an "incompatible
version" warning), so it silently disappears from the apps list.

Exceptions: a version of two or three parts (`'1.0'`) is valid in every series: the series is prefixed.

```python
{'name': 'Library', 'version': '15.0.1.0.0', 'depends': ['mail', 'web']}
```

```python
{'name': 'Library', 'version': '19.0.1.0.0', 'depends': ['mail', 'web']}
```

Source: `odoo/modules/module.py:465-467`, `:550-554`.

### Depend on every module whose models, groups or views you use

Rule: `depends` lists every module whose models, groups or views the module uses, not only `base`.

Why: a model that is only installed by chance (`mail.thread` with `depends` on `base`) works on the developer's
database and fails on a fresh one with "inherits from non-existing model".

Exceptions: modules that a listed dependency already pulls in (`base` through `mail`).

```python
{'name': 'Library', 'depends': ['base']}
```

```python
{'name': 'Library', 'depends': ['mail', 'web']}
```

Source: `odoo/orm/model_classes.py:195-196`, `odoo/addons/base/models/ir_model.py:2306`.

### List each data file after the files it refers to

Rule: each `data` file comes after the files whose XML ids it uses: groups, access CSV, record rules, reports,
wizard views, views, menus, then `data/*.xml`.

Why: the loader reads `data` in order, so a menu before its action stops the install with "External ID not
found", and an access row before its group with "No matching record found for external id".

Exceptions: files that refer to no XML id of the module may go anywhere after the security files.

```python
{
    'data': [
        'views/library_menus.xml',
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
        'views/library_menus.xml',
    ],
}
```

Source: `odoo/modules/loading.py:55`, `odoo/addons/base/models/ir_model.py:2306`, `odoo/addons/base/models/ir_fields.py:543`, `:592`.

### Create every file `data` lists before the first test run

Rule: when the tests of a module or an add-on are written first, every file its manifest `data` lists already
exists, an `<odoo/>` with no record for a view written later, or the entry waits until its file is written.

Why: the install opens each `data` file in order and stops at a missing one with a `FileNotFoundError`, before
any test runs, so the first run reports the missing file instead of the failing assertion the tests were
written to show.

Exceptions: none.

```python
{
    'name': 'Library Lost Filter',
    'depends': ['library'],
    'data': ['views/library_book_views.xml'],
}
```

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <!-- views/library_book_views.xml, until its view is written -->
</odoo>
```

Source: `odoo/modules/loading.py:61`, `:219`, `:284`, `odoo/tools/convert.py:690`, `odoo/tools/misc.py:272`, `:285`, `odoo/import_xml.rng:278`.

### Leave the access row of a model not written yet out of the failing run

Rule: when the tests of a new model are written first, `security/ir.model.access.csv` keeps for the failing run
only the rows of models that already exist, only its header line in a new module, and each row comes back with
the model it names.

Why: a row whose `model_id:id` names a model not defined yet fails with "No matching record found for external
id 'model_library_loan' in field 'Model'", and the CSV load stops the install with "Module loading library
failed: file library/security/ir.model.access.csv could not be processed" before any test runs, so the first
run reports the install instead of the failing assertion; a header line alone loads no row and the install goes
on, the loader only warning that the model has no access rules.

Exceptions: none.

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_loan_employee,library.loan.employee,model_library_loan,base.group_user,1,0,0,0
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
```

Source: `odoo/addons/base/models/ir_fields.py:592`, `odoo/tools/convert.py:740-743`, `:754-758`, `odoo/modules/loading.py:259`.

### Import every model file

Rule: `models/__init__.py` imports every model file of the module, and `library/__init__.py` imports `models`.

Why: a model class is registered only when its file is imported, so a file nothing imports silently defines
nothing, and the access CSV then fails on `model_library_loan`.

Exceptions: none.

```python
from . import library_book
```

```python
from . import library_author
from . import library_book
from . import library_loan
from . import res_partner
```

Source: `odoo/orm/models.py:266`, `odoo/orm/registry.py:423`.

### Give every new model an access row

Rule: every new model has a row in `security/ir.model.access.csv` for each group that uses it.

Why: the loader only warns "have no access rules", and every user but the superuser then gets an access
error on the model.

Exceptions: an `AbstractModel` or a `TransientModel` used only by the superuser; an `_inherit` extension, which
keeps the rows of the model it extends.

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_employee,library.book.employee,model_library_book,base.group_user,1,0,0,0
```

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_library_book_employee,library.book.employee,model_library_book,base.group_user,1,0,0,0
access_library_loan_employee,library.loan.employee,model_library_loan,base.group_user,1,0,0,0
```

Source: `odoo/modules/loading.py:250-259`, `odoo/addons/base/models/ir_model.py:2157-2190`.

### Write the hook signature of the checkout's series

Rule: every hook takes one `env`, never `(cr)` or `(cr, registry)`.

Why: a hook written for 15.0 (`post_init_hook(cr, registry)`) is called with one environment and fails the
install with a `TypeError`.

Exceptions: none; prefer data files when they can do the job.

```python
def post_init_hook(cr, registry):
    cr.execute("UPDATE library_book SET copies = 1")
```

```python
def post_init_hook(env):
    env['library.book'].search([]).write({'copies': 1})
```

Source: `odoo/modules/loading.py:187`, `:245`, `:556`.

### Write the route type of the checkout's series

Rule: a route that answers JSON calls takes `type='jsonrpc'`, never the deprecated `type='json'`.

Why: `type='json'` is a deprecated alias here: it works, but every load warns and the alias will go.

Exceptions: `type='http'` routes are written the same in every series.

```python
from odoo import http


class LibraryController(http.Controller):
    @http.route('/library/books', type='json', auth='user')
    def books(self):
        return http.request.env['library.book'].search_read([], ['name'])
```

```python
from odoo import http


class LibraryController(http.Controller):
    @http.route('/library/books', type='jsonrpc', auth='user')
    def books(self):
        return http.request.env['library.book'].search_read([], ['name'])
```

Source: `odoo/http.py:812-820`.

### Prefix the XML ids of other modules

Rule: a data file refers to another module's XML id with that module's name (`ref="library.library_book_view_search"`)
and to its own module's ids without a prefix.

Why: an XML id without a dot belongs to the module that loads the file, so `ref="library_book_view_search"` in
`library_lost_filter` looks up `library_lost_filter.library_book_view_search` and the install stops with
"External ID not found in the system".

Exceptions: the module's own prefix on its own ids (`library_lost_filter.library_book_view_search_lost`) also
works.

```xml
<field name="inherit_id" ref="library_book_view_search"/>
```

```xml
<field name="inherit_id" ref="library.library_book_view_search"/>
```

Source: `odoo/tools/convert.py:236-239`, `:594-596`, `odoo/addons/base/models/ir_model.py:2306`.

### Write `auto_install`, not `active`

Rule: a module that must install itself with its dependencies sets `'auto_install': True` (or a list of
them), never `'active'`.

Why: no manifest loader reads an `active` key, so the module never installs itself; the 19.0 module page
calls it "Deprecated. Replaced by `auto_install`."

Exceptions: none.

```python
{'name': 'Library Mail Bridge', 'depends': ['library', 'mail'], 'active': True}
```

```python
{'name': 'Library Mail Bridge', 'depends': ['library', 'mail'], 'auto_install': True}
```

Source: `odoo/modules/module.py:65`, `:445-458`.

### Set `license` and `author`

Rule: the manifest sets `license` and `author`.

Why: the install works without them, but the defaults and their warnings fill the log and hide real ones.

Exceptions: none.

```python
{'name': 'Library', 'depends': ['mail', 'web']}
```

```python
{'name': 'Library', 'depends': ['mail', 'web'], 'author': 'Your Company', 'license': 'LGPL-3'}
```

Source: `odoo/modules/module.py:428-430`, `:432-434`.

## Verify

- `oasis --project <root> module-info library` (Gentle Shell: `oasis_module_info`) shows the manifest, the
  models, the security and the `data` order as Odoo will read them; `--section data` prints that order.
- `oasis --project <root> lint-module library` runs Pylint with the project rcfile, without starting Odoo.
- `oasis --project <root> verify-module --compact library` installs, updates and tests on disposable
  databases; `oasis --project <root> test-module --compact library` runs the tests on a fresh install.
- On an existing database, `oasis --project <root> update-module --compact library <database>` reports
  install errors and the "no access rules" warning.

## Changed from 15.0

- Example, `library/__manifest__.py`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`, `'web.assets_qweb'`
- Example, "`assets` on this series: the...": drops `*.xml`, `web.assets_qweb`, `owl="1"`, `<templates>`, `owl-component`
- Example, "`version` starts with the series,...": adds `installable=False`, `"incompatible version"`; drops `15.0.`, `15.0.19.0.1.0.0`
- Example, "A missing `author` logs "Missing...": adds `['base']`, `` "Missing `author` key in manifest" ``; drops `'Odoo S.A.'`
- Example, "Python: 3.10 to 3.14 (`odoo/release.py:39-40`);...": drops `match`, `X | Y`
- Example, "An install hook is a...": adds `pre_init_hook(env)`, `post_init_hook(env)`, `uninstall_hook(env)`; drops `pre_init_hook(cr)`, `post_init_hook(cr, registry)`, `uninstall_hook(cr, registry)`, `from odoo import SUPERUSER_ID, api`, `api.Environment`
- Example, "A controller lives in `library/controllers/`,...": adds `type='jsonrpc'`, `"Since 19.0, @route(type='json') is a deprecated alias to @route(type='jsonrpc')"`; drops `'http'`, `'json'`
- Example, `'name': 'Library Lost Filter', 'version':...`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`
- Rule "Write the version of the checkout's series": good form adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`
- Rule "Depend on every module whose models, groups or views you use": only its `path:line` sources change
- Rule "List each data file after the files it refers to": only its `path:line` sources change
- Rule "Create every file `data` lists before the first test run": only its `path:line` sources change
- Rule "Leave the access row of a model not written yet out of the failing run": only its `path:line` sources change
- Rule "Import every model file": only its `path:line` sources change
- Rule "Give every new model an access row": only its `path:line` sources change
- Rule "Write the hook signature of the checkout's series": good form drops `from odoo import SUPERUSER_ID, api`, `api.Environment`
- Rule "Write the route type of the checkout's series": good form adds `type='jsonrpc'`; drops `type='json'`
- Rule "Prefix the XML ids of other modules": only its `path:line` sources change
- Rule "Write `auto_install`, not `active`": only its `path:line` sources change
- Rule "Set `license` and `author`": only its `path:line` sources change
- Rule "Write Python the series' interpreter runs": removed
