# Recipe: QWeb PDF reports

Checked against: every series.

Official docs: 15.0=https://www.odoo.com/documentation/15.0/developer/reference/backend/reports.html, 19.0=https://www.odoo.com/documentation/19.0/developer/reference/backend/reports.html

Part of the [views and frontend skill](../../SKILL.md). A path in `path:line` is relative to the Odoo source
root of the series written before it (15.0 at commit 3a28e5b0, 19.0 at commit 892856083), or of this series
when none is written; a bare `:<line>` is in `odoo/addons/base/models/ir_actions_report.py`. The example, a
printable card of a book of the `library` module the recipes build (the `module` recipe of `odoo-backend`),
follows the quotation of `addons/sale` (an `ir.actions.report` record bound to the model, a template that loops
on `docs` and calls one document template per record with `t-lang`), which has the same shape in both series:
15.0 `addons/sale/report/sale_report.xml:4-13` and `addons/sale/report/sale_report_templates.xml:3-5`,
`:182-188`; 19.0 `addons/sale/report/ir_actions_report.xml:4-13` and
`addons/sale/report/ir_actions_report_templates.xml:3-5`, `addons/sale/report/ir_actions_report_templates.xml:390-396`.

## When to use

A document the user prints or downloads from a record: a card, a receipt, a certificate. The report is an
`ir.actions.report` record that names a QWeb template; the server renders the template to HTML and
`wkhtmltopdf` turns the HTML into a PDF. The fields the template reads are in the `model` recipe of
`odoo-backend`; a page of a website or a route that answers HTML is a controller (the `controllers` recipe of
`odoo-backend`), not a report.

## Files

1. `library/report/library_book_templates.xml`: the QWeb templates, a document template for one book and the
   report template that loops on the books.
2. `library/report/library_book_reports.xml`: the `ir.actions.report` record that names the report template
   and binds it to the Print menu of `library.book`.
3. `library/models/library_book.py`: the book of the `model` recipe of `odoo-backend`, whose fields the
   template reads; the binding refers to its model XML id, `model_library_book`.
4. `library/__manifest__.py`: the manifest of the `module` recipe of `odoo-backend`, whose `data` lists both
   files after the security files. A report needs no access row of its own: it reads the books as the user who
   prints them, so the rows of `library.book` decide who may print what.

The two files follow `addons/event/report/` (`event_event_templates.xml` and `event_event_reports.xml`, both
series). A report model (below) is optional and not part of the built module.

## Example

`library/report/library_book_templates.xml`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <template id="report_book_document">
        <t t-call="web.external_layout">
            <t t-set="doc" t-value="doc.with_context(lang=book_lang)"/>
            <div class="page">
                <h2 t-field="doc.name"/>
                <table class="table table-sm">
                    <tr>
                        <th>ISBN</th>
                        <td><span t-field="doc.isbn"/></td>
                    </tr>
                    <tr>
                        <th>Author</th>
                        <td><span t-field="doc.author_id"/></td>
                    </tr>
                    <tr>
                        <th>Published</th>
                        <td><span t-field="doc.date_published"/></td>
                    </tr>
                    <tr>
                        <th>Pages</th>
                        <td><span t-field="doc.pages"/></td>
                    </tr>
                    <tr>
                        <th>Status</th>
                        <td><span t-field="doc.state"/></td>
                    </tr>
                    <tr t-if="doc.borrower_id">
                        <th>Borrower</th>
                        <td><span t-field="doc.borrower_id"/></td>
                    </tr>
                </table>
            </div>
        </t>
    </template>

    <template id="report_book">
        <t t-call="web.html_container">
            <t t-foreach="docs" t-as="doc">
                <t t-set="book_lang" t-value="doc.borrower_id.lang or user.lang"/>
                <t t-call="library.report_book_document" t-lang="book_lang"/>
            </t>
        </t>
    </template>
</odoo>
```

`library/report/library_book_reports.xml`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="action_report_library_book" model="ir.actions.report">
        <field name="name">Book Card</field>
        <field name="model">library.book</field>
        <field name="report_type">qweb-pdf</field>
        <field name="report_name">library.report_book</field>
        <field name="report_file">library.report_book</field>
        <field name="print_report_name">'Book - %s' % object.name</field>
        <field name="binding_model_id" ref="model_library_book"/>
        <field name="binding_type">report</field>
        <field name="paperformat_id" ref="base.paperformat_euro"/>
    </record>
</odoo>
```

What each part does:

- `report_type` is `qweb-pdf` (the default), `qweb-html` or `qweb-text` (15.0 `:102-110`; 19.0 `:171-179`).
  `report_name` is `<module>.<template id>`: the server renders it at `/report/<converter>/<report_name>/<ids>`,
  `pdf`, `html` or `text` (15.0 `addons/web/controllers/main.py:1910-1937`; 19.0
  `addons/web/controllers/report.py:23-50`). `report_file` is only copied into the action the web client
  receives (15.0 `:1030`; 19.0 `:1179`); nothing reads it to find the template.
- `print_report_name` is a Python expression on `object` (the record) and `time` that names the downloaded
  file; it applies when one record is printed, else the file takes the report's `name` (15.0
  `addons/web/controllers/main.py:2009-2017`; 19.0 `addons/web/controllers/report.py:129-137`).
- `binding_model_id` puts the report in the Print menu of the model's list and form (`binding_view_types`,
  default `list,form`: 15.0 `odoo/addons/base/models/ir_actions.py:35-40`; 19.0
  `odoo/addons/base/models/ir_actions.py:74-79`). `binding_type` defaults to `report` on `ir.actions.report`
  (15.0 `:98`; 19.0 `:167`); the example writes it, as `sale` does.
- `paperformat_id` is the page size and margins; without it the report takes the company's
  (`get_paperformat`, 15.0 `:257-258`; 19.0 `:289-290`), by default `base.paperformat_euro` (15.0
  `odoo/addons/base/models/res_company.py:89`; 19.0 `odoo/addons/base/models/res_company.py:87`).

<!-- since=15.0 id=report-groups -->
- `groups_id` restricts the report to groups (`:114`), as in `addons/sale/report/sale_report.xml:24`.
<!-- end -->

<!-- since=19.0 id=report-groups -->
- `group_ids` restricts the report to groups (`:183`), as in `addons/sale/report/ir_actions_report.xml:24`.
  `domain` shows the report in the Print menu only when one of the selected records matches it
  (`:193`, `get_valid_action_reports` at `:1197-1209`).
<!-- end -->

<!-- since=15.0 id=docs -->
- Without a report model the server gives the template `doc_ids`, `doc_model` and `docs`, the records browsed
  as the user who prints (`.sudo(False)`, `:984-995`), plus `user`, `res_company`, `time`,
  `context_timestamp` and `web_base_url` (`:698-705`).
<!-- end -->

<!-- since=19.0 id=docs -->
- Without a report model the server gives the template `doc_ids`, `doc_model` and `docs`, the records browsed
  in the environment of the caller, the user who prints (`:1134-1142`), plus `user`, `res_company`, `time`,
  `context_timestamp` and `web_base_url` (`:784-790`).
<!-- end -->

- `web.html_container` wraps the whole output in the report page, whose `<main>` the PDF step looks for
  (15.0 `addons/web/views/report_templates.xml:104-109`, `:29`; 19.0
  `addons/web/views/report_templates.xml:93-98`, `addons/web/views/report_templates.xml:31`). `web.external_layout`, called once per record, draws
  the company header and footer around a `div` of class `article`, one per record; it takes the company from
  `o.company_id`, where `o` is `doc` (15.0 `addons/web/views/report_templates.xml:498-517`; 19.0
  `addons/web/views/report_templates.xml:820-839`). The content goes in `<div class="page">`.
- The PDF step cuts the HTML at each `article` and moves the headers and footers out of the body (15.0
  `:347-413`; 19.0 `:384-440`): each book starts on its own page with its company's header.

<!-- since=15.0 id=t-lang -->
- `t-lang` on the node of a `t-call` renders the called template in that language: it becomes the `lang`
  option of the call (`odoo/addons/base/models/ir_qweb.py:209-211`), and the call switches the language of
  the template it loads (`odoo/addons/base/models/qweb.py:1296-1302`). The static text of
  `report_book_document` and of the layout it calls is then the borrower's language, or the printing user's
  when the book has no borrower. `t-lang` on a node without `t-call` raises nothing and switches no language.
<!-- end -->

<!-- since=19.0 id=t-lang -->
- `t-lang` on the node of a `t-call` renders the called template in that language; on a node without `t-call`
  the template fails to compile with `SyntaxError` "t-lang is an alias of t-options-lang but only available
  on the same node of t-call" (`odoo/addons/base/models/ir_qweb.py:2647-2651`, documented at `odoo/addons/base/models/ir_qweb.py:258-268`). The
  static text of `report_book_document` and of the layout it calls is then the borrower's language, or the
  printing user's when the book has no borrower.
<!-- end -->

- `doc.with_context(lang=book_lang)` re-reads the book in that language, as `sale` re-reads the order: the
  values of translatable fields and the language the layout marks on the `article` (`data-oe-lang`, read from
  `o.env.context`) follow the record's environment, not `t-lang` (15.0
  `addons/web/views/report_templates.xml:472`, `:390-398`; 19.0 `addons/web/views/report_templates.xml:542-546`,
  `:420-424`). The `t-set` sits inside the `t-call` of `web.external_layout`, so the layout gets the re-read
  record as `o`.

A report model changes what the template gets. It is an `AbstractModel` named `report.<report_name>`; when it
exists, the server calls its `_get_report_values(docids, data)` and gives the template what it returns, and
nothing else: no `docs`, `doc_ids` or `doc_model` unless the method returns them (15.0 `:973-975`, `:984-987`;
19.0 `:1123-1125`, `:1134-1135`). The same code serves both series, as `account` writes its invoice report
(`addons/account/report/account_invoice_report.py`, 15.0 lines 134-154; 19.0 lines 173-193); the file goes in a
`report/` package, which the module's `__init__.py` then imports:

```python
from odoo import api, models


class ReportLibraryBook(models.AbstractModel):
    _name = 'report.library.report_book'
    _description = 'Library Book Card'

    @api.model
    def _get_report_values(self, docids, data=None):
        books = self.env['library.book'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'library.book',
            'docs': books,
            'borrowed_count': len(books.filtered(lambda book: book.state == 'borrowed')),
        }
```

Printing from code: a button method returns `self.env.ref('library.action_report_library_book').report_action(self)`,
which the web client prints like the Print menu (15.0 `:1006-1038`; 19.0 `:1155-1187`). Rendering the file
itself, for an attachment or a mail, takes the series' call:

```python id=render-call since=15.0
report = self.env.ref('library.action_report_library_book')
pdf, report_type = report._render_qweb_pdf(books.ids)
```

```python id=render-call since=19.0
pdf, report_type = self.env['ir.actions.report']._render_qweb_pdf('library.action_report_library_book', books.ids)
```

<!-- since=15.0 id=render-signature -->
- `_render_qweb_pdf(res_ids=None, data=None)` is a method of the report record (`:853`), as are
  `_render_qweb_html(docids, data=None)` and `_render_qweb_text` (`:950`, `:962`); each returns the content and
  its type. `_get_report_from_name(report_name)` finds the record by its `report_name` (`:544-551`).
<!-- end -->

<!-- since=19.0 id=render-signature -->
- `_render_qweb_pdf(report_ref, res_ids=None, data=None)` is called on the model, with the report first: an
  XML id, a `report_name`, an id or the record (`_get_report`, `:660-685`; `:1035`); `_render_qweb_html` and
  `_render_qweb_text` take `(report_ref, docids, data=None)` (`:1106`, `:1115`). Each returns the content and
  its type; `res_ids` may be a single id (`:1037-1038`).
<!-- end -->

<!-- since=15.0 id=test-fallback -->
- In a test run (`test_enable` or `test_file`) `_render_qweb_pdf` returns the HTML and `'html'` instead of a
  PDF, unless the context has `force_report_rendering` (`:866-867`).
<!-- end -->

<!-- since=19.0 id=test-fallback -->
- In a test run (a current test or `test_enable`) `_render_qweb_pdf` returns the HTML and `'html'` instead of
  a PDF, unless the context has `force_report_rendering` (`:1029-1030`).
<!-- end -->

wkhtmltopdf is a program of the system, not a Python package: the server looks for `wkhtmltopdf` on `PATH`
and logs "You need Wkhtmltopdf to print a pdf version of the reports." when it is missing. Its state is
`install` (missing), `upgrade` (older than 0.12.0), `ok`, `workers` (the server runs with exactly one worker)
or `broken`. When the state is not `ok` or `upgrade`, the web client shows a notice and opens the report as
HTML instead of downloading a PDF (route `/report/check_wkhtmltopdf`), and `_render_qweb_pdf` called from code
raises "Unable to find Wkhtmltopdf on this system. The PDF can not be created.".

<!-- since=15.0 id=wkhtmltopdf -->
- The state is read once, when the server imports the module (`:52-84`); a server started before the install
  keeps `install` until it restarts. The web client: `addons/web/static/src/webclient/actions/action_service.js:1038-1059`;
  the error from code: `:920-925`.
<!-- end -->

<!-- since=19.0 id=wkhtmltopdf -->
- The state is read at the first use and cached for the life of the server process (`_wkhtml`,
  `:89-155`); a server started before the install keeps `install` until it restarts. The web client:
  `addons/web/static/src/webclient/actions/reports/utils.js:34-75`; the error from code: `:865-870`.
- Several records in one PDF need a wkhtmltopdf "with patched qt": with an unpatched build a failed run raises
  "Tried to convert multiple documents in wkhtmltopdf using unpatched QT", and a test is skipped (`:107-108`,
  `:623-628`).
<!-- end -->

- A module that must produce PDFs on the server (attached to a mail, stored) may declare the program,
  `'external_dependencies': {'bin': ['wkhtmltopdf']}`: the module then refuses to install without it (15.0
  `odoo/modules/module.py:491-502`; 19.0 `odoo/modules/module.py:246-265`), and `oasis --project <root> doctor
  --environment` lists it as `missing_bin`. `library` does not: printing falls back to HTML, and its tests
  render HTML.

## Conventions

- Put the templates in `report/<model>_templates.xml` and the report actions in `report/<model>_reports.xml`,
  as `addons/event/report/` does.
- Name the action `action_report_<what>`, the report template `report_<what>` and the document template
  `report_<what>_document`.
- Set `report_file` to the value of `report_name`, as the core reports do.
- List the report files in `data` after the security files and before the views.
- Write `t-out` and `t-field` in a report template; `t-esc` and `t-raw` are deprecated.
- Print from a button with `report_action(records)`, not with a URL built by hand.

## Mistakes

### Declare a report with an `ir.actions.report` record

<!-- since=15.0 id=record-rule -->
Rule: a report is a `<record model="ir.actions.report">` with its fields, never a `<report>` tag.

Why: the `<report>` tag still loads on this series but logs "The <report> tag is deprecated, use a <record> tag",
and 19.0 no longer knows it, so the module does not port.
<!-- end -->

<!-- since=19.0 id=record-rule -->
Rule: a report is a `<record model="ir.actions.report">` with its fields, never a `<report>` tag.

Why: the data file schema has no `<report>` tag, so the file fails validation and the module does not install.
<!-- end -->

Exceptions: none.

```xml
<odoo>
    <report id="action_report_library_book" model="library.book" string="Book Card"
            report_type="qweb-pdf" name="library.report_book" file="library.report_book"/>
</odoo>
```

```xml
<odoo>
    <record id="action_report_library_book" model="ir.actions.report">
        <field name="name">Book Card</field>
        <field name="model">library.book</field>
        <field name="report_type">qweb-pdf</field>
        <field name="report_name">library.report_book</field>
        <field name="binding_model_id" ref="model_library_book"/>
    </record>
</odoo>
```

<!-- since=15.0 id=record-source -->
Source: `odoo/tools/convert.py:275-299`, `:726`, `odoo/netsvc.py:128`.
<!-- end -->

<!-- since=19.0 id=record-source -->
Source: `odoo/tools/convert.py:598-602`, `odoo/tools/convert.py:774-788`.
<!-- end -->

### Wrap the report in `web.html_container` and each record in `web.external_layout`

Rule: the report template calls `web.html_container` around the loop on `docs`, and each record's content is
inside a `t-call="web.external_layout"`, in a `div` of class `page`.

Why: without the container the HTML has no `<main>` and the PDF step fails while the HTML preview still works;
without the layout there is no header, no footer and no page break between records, since every record lands
in one body.

Exceptions: a report without the company's layout, which calls `web.basic_layout` or `web.internal_layout`
instead of `web.external_layout`, still inside `web.html_container`.

```xml
<template id="report_book">
    <t t-foreach="docs" t-as="doc">
        <h2 t-field="doc.name"/>
    </t>
</template>
```

```xml
<template id="report_book">
    <t t-call="web.html_container">
        <t t-foreach="docs" t-as="doc">
            <t t-call="web.external_layout">
                <div class="page">
                    <h2 t-field="doc.name"/>
                </div>
            </t>
        </t>
    </t>
</template>
```

<!-- since=15.0 id=layout-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:376`, `:390-413`, `addons/web/views/report_templates.xml:29`, `:104-109`, `:498-517`.
<!-- end -->

<!-- since=19.0 id=layout-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:406`, `:420-440`, `addons/web/views/report_templates.xml:31`, `addons/web/views/report_templates.xml:93-98`, `addons/web/views/report_templates.xml:820-839`.
<!-- end -->

### Put `t-lang` on the node that has the `t-call`

Rule: `t-lang` sits on the same node as the `t-call` of the document template; a part in another language is a
template of its own, called with `t-lang`.

<!-- since=15.0 id=lang-rule -->
Why: only `t-call` switches the language, so a `t-lang` on any other node is ignored without an error and the
report stays in the printing user's language.
<!-- end -->

<!-- since=19.0 id=lang-rule -->
Why: a `t-lang` on a node without `t-call` is a `SyntaxError` when the template compiles, so the report does
not print at all.
<!-- end -->

Exceptions: none.

```xml
<t t-foreach="docs" t-as="doc">
    <div t-lang="doc.borrower_id.lang">
        <t t-call="library.report_book_document"/>
    </div>
</t>
```

```xml
<t t-foreach="docs" t-as="doc">
    <t t-call="library.report_book_document" t-lang="doc.borrower_id.lang or user.lang"/>
</t>
```

<!-- since=15.0 id=lang-source -->
Source: `odoo/addons/base/models/ir_qweb.py:176-179`, `:209-211`, `odoo/addons/base/models/qweb.py:1296-1302`.
<!-- end -->

<!-- since=19.0 id=lang-source -->
Source: `odoo/addons/base/models/ir_qweb.py:2647-2651`.
<!-- end -->

### Return `docs` from `_get_report_values`

Rule: a report model's `_get_report_values` returns `doc_ids`, `doc_model` and `docs` itself whenever the
template reads them.

Why: with a report model the server adds nothing of its own, so a template that loops on `docs` prints an empty
document or fails on an undefined name.

Exceptions: a template that reads only the values the method returns under other names.

```python
@api.model
def _get_report_values(self, docids, data=None):
    return {'borrowed_count': self.env['library.book'].search_count([('state', '=', 'borrowed')])}
```

```python
@api.model
def _get_report_values(self, docids, data=None):
    books = self.env['library.book'].browse(docids)
    return {'doc_ids': docids, 'doc_model': 'library.book', 'docs': books}
```

<!-- since=15.0 id=values-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:977-997`.
<!-- end -->

<!-- since=19.0 id=values-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:1127-1144`.
<!-- end -->

### Render a report from code with the series' signature

<!-- since=15.0 id=render-rule -->
Rule: code renders a report by calling `_render_qweb_pdf(res_ids)` on the report record, never with the report
reference as the first argument.

Why: on this series the first argument is the record ids, so a reference passed there pushes the ids into
`data`, and the call fails with `AttributeError` before anything renders.
<!-- end -->

<!-- since=19.0 id=render-rule -->
Rule: code renders a report by calling `self.env['ir.actions.report']._render_qweb_pdf(report_ref, res_ids)`,
never with the record ids as the first argument.

Why: on this series the first argument is the report: ids passed there are taken as the report reference, and
the lookup fails before anything renders.
<!-- end -->

Exceptions: none; a button returns `report_action(records)`, which is the same in both series.

```python id=render-bad since=15.0
pdf, _type = self.env['ir.actions.report']._render_qweb_pdf('library.action_report_library_book', books.ids)
```

```python id=render-good since=15.0
pdf, _type = self.env.ref('library.action_report_library_book')._render_qweb_pdf(books.ids)
```

```python id=render-bad since=19.0
pdf, _type = self.env.ref('library.action_report_library_book')._render_qweb_pdf(books.ids)
```

```python id=render-good since=19.0
pdf, _type = self.env['ir.actions.report']._render_qweb_pdf('library.action_report_library_book', books.ids)
```

<!-- since=15.0 id=render-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:853-859`.
<!-- end -->

<!-- since=19.0 id=render-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:660-685`, `:1035-1042`.
<!-- end -->

### Write the groups field of the series

<!-- since=15.0 id=groups-rule -->
Rule: a report restricted to groups sets `groups_id`, never `group_ids`.

Why: `group_ids` does not exist on this series, so the record fails with "Invalid field 'group_ids' on model
'ir.actions.report'" and the module does not install.

Exceptions: none.

```xml
<field name="group_ids" eval="[(4, ref('base.group_user'))]"/>
```

```xml
<field name="groups_id" eval="[(4, ref('base.group_user'))]"/>
```

Source: `odoo/addons/base/models/ir_actions_report.py:114`, `odoo/models.py:4049-4052`.
<!-- end -->

<!-- since=19.0 id=groups-rule -->
Rule: a report restricted to groups sets `group_ids`, never `groups_id`.

Why: `groups_id` was renamed, so the record fails with "Invalid field 'groups_id' in 'ir.actions.report'" and
the module does not install.

Exceptions: none.

```xml
<field name="groups_id" eval="[(4, ref('base.group_user'))]"/>
```

```xml
<field name="group_ids" eval="[(4, ref('base.group_user'))]"/>
```

Source: `odoo/addons/base/models/ir_actions_report.py:183`, `odoo/orm/models.py:4659-4662`.
<!-- end -->

### Test the report's HTML, not a PDF

Rule: a test asserts on the HTML of `_render_qweb_html`, never on the bytes of a PDF.

Why: under tests `_render_qweb_pdf` returns HTML instead of a PDF, so a test that expects `%PDF` fails
everywhere; forcing the rendering makes the test need wkhtmltopdf on every machine that runs it.

Exceptions: a test of PDF post-processing (attachments, merged documents) that forces the rendering, as the
`account` tests do, on a runner that has wkhtmltopdf.

```python id=test-bad since=15.0
pdf, _type = self.env.ref('library.action_report_library_book')._render_qweb_pdf(book.ids)
self.assertTrue(pdf.startswith(b'%PDF'))
```

```python id=test-good since=15.0
html, _type = self.env.ref('library.action_report_library_book')._render_qweb_html(book.ids)
self.assertIn(b'Dune', html)
```

```python id=test-bad since=19.0
pdf, _type = self.env['ir.actions.report']._render_qweb_pdf('library.action_report_library_book', book.ids)
self.assertTrue(pdf.startswith(b'%PDF'))
```

```python id=test-good since=19.0
html, _type = self.env['ir.actions.report']._render_qweb_html('library.action_report_library_book', book.ids)
self.assertIn(b'Dune', html)
```

<!-- since=15.0 id=test-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:866-867`, `addons/account/tests/test_ir_actions_report.py:43`.
<!-- end -->

<!-- since=19.0 id=test-source -->
Source: `odoo/addons/base/models/ir_actions_report.py:1029-1030`, `addons/account/tests/test_ir_actions_report.py:44`.
<!-- end -->

## Verify

- `oasis --project <root> update-module --compact library <database>` loads both files and reports a field,
  a tag or a template the series refuses.
- `oasis --project <root> xmlid-info library.action_report_library_book` shows the report action and its
  fields.
- `oasis --project <root> test-module --compact library` with a test that renders the report, in a file
  imported by `library/tests/__init__.py` (the `model-tests` recipe of `odoo-testing`), for example:

```python id=report-test since=15.0
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryReport(TransactionCase):

    def test_book_card_shows_the_book(self):
        book = self.env['library.book'].create({'name': 'Dune', 'isbn': '9780441013593'})
        report = self.env.ref('library.action_report_library_book')
        self.assertEqual(report.binding_model_id.model, 'library.book')
        html, report_type = report._render_qweb_html(book.ids)
        self.assertEqual(report_type, 'html')
        self.assertIn(b'9780441013593', html)
```

```python id=report-test since=19.0
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestLibraryReport(TransactionCase):

    def test_book_card_shows_the_book(self):
        book = self.env['library.book'].create({'name': 'Dune', 'isbn': '9780441013593'})
        report = self.env.ref('library.action_report_library_book')
        self.assertEqual(report.binding_model_id.model, 'library.book')
        html, report_type = self.env['ir.actions.report']._render_qweb_html(report.report_name, book.ids)
        self.assertEqual(report_type, 'html')
        self.assertIn(b'9780441013593', html)
```

- `oasis --project <root> doctor --environment` on a project that declares the program lists a missing
  `wkhtmltopdf` as `missing_bin`.
- On a running server, open a book, choose Print > Book Card, and check the PDF; `/report/html/library.report_book/<id>`
  shows the same report as HTML without wkhtmltopdf.
- `oasis --project <root> verify-module --compact library` before handing over.
