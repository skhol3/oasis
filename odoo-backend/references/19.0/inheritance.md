# Recipe: model inheritance (`_inherit`, `_inherits`, mixins)

Checked against: 19.0.

Official docs: [19.0](https://www.odoo.com/documentation/19.0/developer/reference/backend/orm.html#inheritance-and-extension)

Part of the [backend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source root of the
series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series when none is
written. The example follows `addons/lunch/models/res_users.py` (extension),
`addons/lunch/models/lunch_supplier.py` (mixins), `addons/product/models/product_product.py` and
`odoo/addons/base/models/res_users.py` (delegation).

## When to use

Pick the form by what must happen to the table and the records:

| Goal | Write | Table and records |
|---|---|---|
| Add fields or change methods of an existing model | `_inherit = 'res.partner'` (a string, no `_name`) | the same table and records; every user of the model sees the change |
| Add mixins to an existing model | `_name = 'res.partner'` and `_inherit = ['res.partner', 'mail.activity.mixin']` | the same table, with the mixin's fields and methods |
| A new model built from another one or from mixins (prototype) | a new `_name` and `_inherit = ['mail.thread', 'mail.activity.mixin']` | a new table with copies of the parent's fields; no record is shared |
| A new model whose records each own a record of another model (delegation) | `_inherits = {'res.partner': 'partner_id'}` and that required `Many2one` | a new table with only its own fields; the parent's fields are read and written on the linked record |

`addons/mail/models/res_partner.py` adds mixins to the partner that way (15.0 lines 13-14, 19.0 lines 15-16).
The 19.0 ORM page says "`_inherits` is more or less implemented, avoid it if you can": use delegation only
when each record must own a record of the parent, as `product.product` and `res.users` do. No official page
of either series covers mixins (`mail.thread`, `mail.activity.mixin`); the mixin rows rely on the source.

Views of an inherited model are extended with XPath: the `view-inheritance` recipe of `odoo-views-frontend`.

## Files

1. `library/__manifest__.py`: `depends` lists the module of every model inherited (`mail` for `mail.thread`
   and `mail.activity.mixin`; `base` holds `res.partner`). The manifest is the one of [module.md](module.md).
2. `library/models/res_partner.py`: the extension, named after the extended model.
3. `library/models/library_author.py`: the new model with mixins and delegation.
4. `library/models/__init__.py`: `library_author` before `res_partner`, the extension of another module's
   model last ([module.md](module.md)).
5. `library/security/ir.model.access.csv`: the rows of `model_library_author` (an extension needs none;
   [module.md](module.md)).
6. `library/views/library_author_views.xml`: the form with the chatter, after the CSV in `data`. The
   partner form gets the new fields through view inheritance (the `view-inheritance` recipe).

## Example

`library/__manifest__.py`, the manifest of [module.md](module.md) (building only this piece, keep the
`security/ir.model.access.csv` and `views/library_author_views.xml` entries of `data` and drop `assets`):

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

`library/models/res_partner.py`: an extension adds fields and overrides a method, calling `super()`; the
fields are the ones the partner form of the `view-inheritance` recipe shows:

```python
from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    library_card = fields.Char(copy=False)
    library_member_since = fields.Date()
    library_note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('library_card') and not vals.get('library_member_since'):
                vals['library_member_since'] = fields.Date.context_today(self)
        return super().create(vals_list)
```

`library/models/library_author.py`: mixins (prototype) plus delegation to `res.partner`, as `product.product`
combines `_inherits` with `mail.thread` (15.0 `addons/product/models/product.py:81-82`; 19.0
`addons/product/models/product_product.py:19-20`). Each author owns a contact, `partner_id`, which is what the
book's `author_id` of [model.md](model.md) points to:

```python
from odoo import fields, models


class LibraryAuthor(models.Model):
    _name = 'library.author'
    _description = 'Library Author'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _inherits = {'res.partner': 'partner_id'}

    partner_id = fields.Many2one('res.partner', required=True, ondelete='cascade', index=True)
    genre = fields.Selection(
        [('fiction', 'Fiction'), ('non_fiction', 'Non-fiction'), ('poetry', 'Poetry')],
        default='fiction', tracking=True,
    )
```

`library/views/library_author_views.xml`: `name`, `email` and `phone` are the partner's, shown as the
author's own:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="library_author_view_form" model="ir.ui.view">
        <field name="name">library.author.form</field>
        <field name="model">library.author</field>
        <field name="arch" type="xml">
            <form>
                <sheet>
                    <group>
                        <field name="name"/>
                        <field name="email"/>
                        <field name="phone"/>
                        <field name="genre"/>
                    </group>
                </sheet>
                <chatter/>
            </form>
        </field>
    </record>
</odoo>
```

How it behaves:

- Redefining a field in an extension changes only the attributes you pass; the others stay. Extend a
  selection with `selection_add=[('value', 'Label')]` and, when the field is required, an `ondelete` policy
  per new value (`ondelete={'value': 'cascade'}`, or `'set default'` when the field has a default); a
  required field without one is refused (15.0 `odoo/fields.py:2449-2451`; 19.0
  `odoo/orm/fields_selection.py:134-136`).
- A method override calls `super()` and returns its result, unless replacing the behavior is the point. The
  partner's `create` keeps the batch form of the method it overrides.
- With `_inherits`, creating an author creates its partner from the partner's values; fields defined
  locally win over the parent's (15.0 `odoo/models.py:2934`; 19.0 `odoo/orm/model_classes.py:492-494`);
  deleting the partner deletes the author (`ondelete='cascade'`), deleting the author leaves the partner.
- `tracking=True` is accepted only on models that inherit `mail.thread` (15.0
  `addons/mail/models/mail_thread.py:448-450`; 19.0 `addons/mail/models/mail_thread.py:505-507`).

- The chatter of a `mail.thread` form is `<chatter/>` after `</sheet>`
  (`addons/lunch/views/lunch_supplier_views.xml:109`); the form compiler builds it only from that tag.

- Only a string `_inherit` sets `_name` to the extended model; a list without `_name` takes `_name` from the
  class name and logs "Class ... has no _name, please make it explicit" (`odoo/orm/models.py:241-249`).

- `_inherits` without its `Many2one` field, or with one that is not required with `ondelete='cascade'` or
  `'restrict'`, is a `TypeError` (`odoo/orm/model_classes.py:466-477`); the field becomes the delegation
  field by itself, and `delegate=True` on a `Many2one` whose model is not in `_inherits` is a `TypeError`
  (`odoo/orm/fields_relational.py:255-264`).

- A delegation field gets `bypass_search_access=True` by itself (`odoo/orm/fields_relational.py:256-259`); on
  another `Many2one` that attribute replaces `auto_join` (`odoo/orm/fields_relational.py:39`; as
  `odoo/addons/base/models/res_users.py:223` declares on `partner_id`).

## Conventions

- Name an extension's file and class after the extended model: `res_partner.py`, `class ResPartner`.
- Import the extensions of other modules' models last in `models/__init__.py`.
- Declare the `Many2one` of `_inherits` with `required=True`, `ondelete='cascade'` and `index=True`.

## Mistakes

### Write an extension with a string `_inherit`

Rule: a class that extends one model sets `_inherit = '<model>'` as a string and no `_name`; a list goes only
with `_name` set to the extended model, to add mixins.

Why: a list without `_name` takes `_name` from the class name, with the warning "has no _name, please make it
explicit", so unless the class name spells the model it defines a new model instead of extending it.

Exceptions: adding mixins to an existing model takes a list, with `_name` set to that model.

```python
from odoo import fields, models


class LibraryPartner(models.Model):
    _inherit = ['res.partner', 'mail.activity.mixin']

    library_card = fields.Char()
```

```python
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    library_card = fields.Char()
```

Source: `odoo/orm/models.py:241-249`.

### Extend a model instead of copying it when its users must see the change

Rule: a field every user of `res.partner` must see goes in a class with `_inherit = 'res.partner'` and no
`_name`, never in a new `_name` that inherits the partner.

Why: a new `_name` with `_inherit = 'res.partner'` creates a second table that copies the partner fields, and
nothing that uses `res.partner` sees the new field.

Exceptions: a prototype is meant: a model of its own that reuses another's fields.

```python
from odoo import fields, models


class LibraryMember(models.Model):
    _name = 'library.member'
    _description = 'Library Member'
    _inherit = 'res.partner'

    library_card = fields.Char()
```

```python
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    library_card = fields.Char()
```

Source: `odoo/orm/model_classes.py:178-189`, `:266`.

### Depend on the module of every inherited model

Rule: `depends` lists the module that defines each model of `_inherit` and `_inherits` (`mail` for
`mail.thread`), not only `base`.

Why: a fresh database stops the install with "Model ... inherits from non-existing model ...", or the module
works only where the other one happens to be installed first.

Exceptions: `base`, which every module gets.

```python
{'name': 'Library', 'depends': ['base']}
```

```python
{'name': 'Library', 'depends': ['mail', 'web']}
```

Source: `odoo/orm/model_classes.py:195-196`.

### Extend an abstract model with an abstract class

Rule: a class that extends an `AbstractModel` such as `mail.thread` is a `models.AbstractModel`, never a
`models.Model`.

Why: a `models.Model` class under the `_name` of an `AbstractModel` fails with "transforms the abstract model
... into a non-abstract model", and the module does not load.

Exceptions: none.

```python
from odoo import models


class MailThread(models.Model):
    _inherit = 'mail.thread'
```

```python
from odoo import models


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'
```

Source: `odoo/orm/model_classes.py:235-238`.

### Add selection values with `selection_add`

Rule: an extension adds values to a `Selection` with `selection_add`, plus an `ondelete` policy per new value
when the field is required, never with `selection=`.

Why: `selection=` in an extension replaces the list, with the warning "overrides existing selection; use
selection_add instead", and drops the values other modules added.

Exceptions: none.

```python
from odoo import fields, models


class LibraryAuthor(models.Model):
    _inherit = 'library.author'

    genre = fields.Selection([('essay', 'Essay')])
```

```python
from odoo import fields, models


class LibraryAuthor(models.Model):
    _inherit = 'library.author'

    genre = fields.Selection(selection_add=[('essay', 'Essay')], ondelete={'essay': 'set default'})
```

Source: `odoo/orm/fields_selection.py:110`, `:134-136`.

### Call `super()` and keep the signature in an override

Rule: an override keeps the signature and decorator of the method it overrides, calls `super()` and returns
its result.

Why: every extension class is a base of the model's class, and `super()` is what runs the next one, so an
override that skips `super()`, drops its return value or changes its signature stops the overrides of other
modules of the same method.

Exceptions: replacing the behavior is the point, and no other module overrides the method.

```python
from odoo import models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def create(self, vals):
        return self.browse()
```

```python
from odoo import api, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.model_create_multi
    def create(self, vals_list):
        return super().create(vals_list)
```

Source: `odoo/orm/model_classes.py:193-209`.

### Keep the parent's field names off a delegating model

Rule: a model with `_inherits` gives its own fields names its parent does not use (`agent_email`, not
`email`).

Why: with `_inherits`, a local field with the name of a parent field hides it, so the value is no longer the
partner's.

Exceptions: hiding the parent's field is the point.

```python
from odoo import fields, models


class LibraryAuthor(models.Model):
    _inherit = 'library.author'

    email = fields.Char()
```

```python
from odoo import fields, models


class LibraryAuthor(models.Model):
    _inherit = 'library.author'

    agent_email = fields.Char()
```

Source: `odoo/orm/model_classes.py:492-494`.

### Track fields only on `mail.thread` models

Rule: a field with `tracking=True` belongs to a model that inherits `mail.thread`; add the mixin, with `mail`
in `depends`, before tracking.

Why: `tracking=True` on a model without `mail.thread` only logs "unknown parameter", and nothing is tracked.

Exceptions: none.

```python
from odoo import fields, models


class LibraryShelf(models.Model):
    _name = 'library.shelf'
    _description = 'Library Shelf'

    name = fields.Char(tracking=True)
```

```python
from odoo import fields, models


class LibraryShelf(models.Model):
    _name = 'library.shelf'
    _description = 'Library Shelf'
    _inherit = ['mail.thread']

    name = fields.Char(tracking=True)
```

Source: `odoo/orm/fields.py:530-533`, `addons/mail/models/mail_thread.py:505-507`.

### Write the chatter of the checkout's series

Rule: the chatter of a form is `<chatter/>` after `</sheet>`, never a `<div class="oe_chatter">`.

Why: the form compiler builds the chatter only from `<chatter/>`, so an `oe_chatter` block shows no chatter.

Exceptions: none.

```xml
<form>
    <sheet/>
    <div class="oe_chatter">
        <field name="message_follower_ids"/>
        <field name="activity_ids"/>
        <field name="message_ids"/>
    </div>
</form>
```

```xml
<form>
    <sheet/>
    <chatter/>
</form>
```

Source: `addons/mail/static/src/chatter/web/form_compiler.js:46-49`, `addons/lunch/views/lunch_supplier_views.xml:109`.

## Verify

- `oasis --project <root> model-info res.partner --module library` (Gentle Shell: `oasis_model_info`) shows
  only what `library` adds to the model; without `--module` it lists every extending module and field
  overrides.
- `oasis --project <root> model-info library.author` shows the inherited mixins and the delegation.
- `oasis --project <root> view-info library.author` lists the views of the model and what extends them.
- `oasis --project <root> verify-module --compact library` installs on a fresh database (so a missing
  `depends` shows), updates and tests; `oasis --project <root> test-module --compact library` with a test that
  creates an author and reads `partner_id.name`.

## Changed from 15.0

- Example, `library/__manifest__.py`: adds `'version': '19.0.1.0.0'`; drops `'version': '15.0.1.0.0'`, `'web.assets_qweb'`
- Example, `library/views/library_author_views.xml`: adds `<chatter>`; drops `class="oe_chatter"`, `<div>`, `name="message_follower_ids"`, `name="activity_ids"`, `name="message_ids"`
- Example, "The chatter of a `mail.thread`...": adds `<chatter/>`; drops `<div class="oe_chatter">`, `message_follower_ids`, `activity_ids`, `message_ids`
- Example, "Only a string `_inherit` sets...": adds `"Class ... has no _name, please make it explicit"`; drops `_inherit[0]`
- Example, "`_inherits` without its `Many2one` field,...": adds `TypeError`
- Example, "A delegation field gets `bypass_search_access=True`...": adds `bypass_search_access=True`, `Many2one`, `auto_join`; drops `auto_join=True`
- Rule "Write an extension with a string `_inherit`": explanation adds `"has no _name, please make it explicit"`
- Rule "Extend a model instead of copying it when its users must see the change": only its `path:line` sources change
- Rule "Depend on the module of every inherited model": only its `path:line` sources change
- Rule "Extend an abstract model with an abstract class": only its `path:line` sources change
- Rule "Add selection values with `selection_add`": only its `path:line` sources change
- Rule "Call `super()` and keep the signature in an override": only its `path:line` sources change
- Rule "Keep the parent's field names off a delegating model": only its `path:line` sources change
- Rule "Track fields only on `mail.thread` models": only its `path:line` sources change
- Rule "Write the chatter of the checkout's series": good form adds `<chatter>`; drops `class="oe_chatter"`, `<div>`, `name="message_follower_ids"`, `<field>`, `name="activity_ids"`, `name="message_ids"`
