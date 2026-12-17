# Recipes, second set: controllers, wizards, QWeb reports, crons

Four new task recipes for Odoo 15.0 and 19.0 in the existing `odoo-*` skills, made exactly like the twelve that
exist (one source per recipe under `recipes/`, rendered per series, examples in the `library` module, `path:line`
citations checked against the Odoo sources). Branch feat/v0.25.0, after the audit follow-ups of `v0.25.0.md`.

## Specs

- S1. The four topics, proposed by the parent and taken up by the user (L1, L2): "controllers, wizards, reportes
  QWeb y crons, para 15.0 y 19.0, con las diferencias entre series explícitas".
- S2. Order and checkpoint (parent's proposal in the same message the user answered with the source path, L3):
  "arranco por controllers, que es la que más base tiene, y te la muestro terminada antes de seguir con las otras
  tres, para que valides el nivel antes de multiplicarlo por cuatro."
- S3. Odoo sources, read-only (L3): "/home/andres/Work/odoo/source aqui estan". Community 15.0 is
  `/home/andres/Work/odoo/source/odoo-15/odoo` at commit 3a28e5b0a and 19.0 is
  `/home/andres/Work/odoo/source/odoo-19/odoo` at 8a2481dfc, the commits the existing recipes cite. Nothing is
  written or run there.
- S4. Placement, by the existing split of the skills: controllers, wizards and crons in `odoo-backend`; QWeb PDF
  reports in `odoo-views-frontend`.

- S5. Hybrid format (L7, from the audit's option B and the parent's before/after proposal the user approved: "dale
  vamos con hibrido entonces para no perder el esqueleto de oasis"): keep the oasis skeleton (the `library` example,
  `since=` series blocks, `path:line` citations, `Changed from`); write each Mistake as Odoo 20 writes a rule: a
  `Rule:` line a reviewer answers yes or no that names the alternative, then `Why:` without citations, `Exceptions:`,
  minimal bad/good snippets, and a `Source:` line with the citations; one-line conventions go as bullets under
  `## Conventions`; the skill's gate table gains a "Read it when" column. Odoo 20 is a reference only: no text is
  copied, and every rule taken from it is checked in the 15.0 and 19.0 sources first. Controllers is the pilot; the
  twelve existing recipes move to the format in a later task.

## Tasks

- [x] T1 (S1-S4) worker: `recipes/odoo-backend/controllers.md` with its rendered files and registration. Commit: 29d8e8d
- [x] T6 (S5) inline: the hybrid format in `recipes/README.md`, the recipe checks and tests, `odoo-backend/SKILL.md`,
  and controllers rewritten as the pilot. Commit: 4f5db75
- [x] T2 ask: the user validates the level of T1 (in the T6 format) before the other three. Per-series Source: b2a9f2f
- [x] T3 (S1, S3, S4) worker: wizards. Commit: 6d95593
- [x] T4 (S1, S3, S4) worker: crons. Commit: 5d3e8b8
- [x] T5 (S1, S3, S4) worker: QWeb PDF reports. Commit: feb5658
- [ ] T7 (S5): the twelve existing recipes in the hybrid format. Commit:
- [ ] T8 (L6 answer): build `library` and run its tests on disposable 15.0 and 19.0 databases with oasis. Commit:

## Log

- L1 (2026-12-07, user, after the answer about how much of Odoo 15 and 19 oasis covers, which proposed friction
  first or recipes): "vamos por alli luego por las recetas"
- L2 (2026-12-08, user): "entonces seguimos con las recetas?"
- L3 (2026-12-08, user, to the request for the two Odoo source paths): "/home/andres/Work/odoo/source aqui estan"
- L4 (2026-12-14, evidence): T1 done in 29d8e8d. The worker could not commit and asked whether to wire
  `library/__init__.py` in module.md (the shared copy lacked `from . import controllers`, so the assembled routes
  would answer 404); the parent took that technical decision (wire it) and edited module.md inline. Full suite on
  the tree of 29d8e8d: Python 1195 OK, node 300 pass; recipe_module builds 15.0 and 19.0. Slice: 1,298+/17-
  lines, mostly rendered copies. Spot-checked citations: 15.0 odoo/http.py:451, 19.0 odoo/http.py:812-818,
  :2272-2276, ir_http.py:330-334. Not run against a live Odoo. Next: T2, the user validates the level.
- L5 (2026-12-16, user, after the native review of the whole branch stopped with lens_context_budget_exceeded):
  "pero eso lo venia pidiendo desde hace tienpo y revisar la rrrrama en tramos pequeños / para armar las skills
  checa como lo hace odoo20 para sus skill, /home/andres/Work/odoo/source/odoo-20 alli esta el source, pero no se
  si alli ya vienen las skills para lo que queremos armar". Finding: Odoo master (odoo-20/odoo at ddc89c84) ships
  `skills/` (odoo-guidelines with guidelines/controllers.md and reports.md, odoo-web-guidelines, odoo-security,
  odoo-review, odoo-git, odoo-stable-policy): short checkable rules, schematic examples, no real-file citations.
  Answers: recipe style "Adoptar el estilo de Odoo 20"; review "Revisar solo el tramo pendiente".
- L6 (2026-12-16, user, to the conflict between the Odoo 20 style and the recipe tests): "aqui convendria hacer una
  analisis/auditoria para ver que nos conviene, segun yo deberiamos tomar o seguir el estilo de odoo 20 pero al
  final nose". A read-only audit runs before any rewrite; T2 to T5 wait on its decision, and the native review of the
  pending slice waits until the recipe is final.
- L7 (2026-12-16, user): audit done (option B recommended; 6 of 7 checked Odoo 20 rules do not hold as written on
  15.0, `bearer_scope` does not exist on 19.0). Answers: upstream "Solo como referencia (recomendado)"; live run
  "Sí, agregar una tarea"; style, after the before/after: "dale vamos con hibrido entonces para no perder el
  esqueleto de oasis".
- L8 (2026-12-16, evidence): T6 done in 4f5db75. RED: the new hybrid checks failed only on controllers 15.0/19.0 ("no Rule
  line first"); GREEN after the worker's rewrite. Full suite: Python 1197 OK, node 300 pass; recipe_module builds
  15.0 and 19.0. Left out of Odoo 20: `bearer_scope` (absent in 19.0) and loosening `readonly` (unchecked). Open for
  T2: `Source:` lines cite both series in each rendered file (the recipes' existing convention) or only their own.
- L9 (2026-12-16, user): Source answer "Solo las de su serie (recomendado)" (done in b2a9f2f, with a check that a
  rendered Source names no series). On what T2 validates: "eso no depende de como lo use odoo no de mi o no entiendo
  que debo valdiar"; then "donde lo reviso?" and "si luego del analisis y auditoria es la mejor opcion dale,
  continua con los 3 siguientes". T3-T5 run one writer at a time: they share module.md's manifest and
  `__init__.py`, the RECIPES and HYBRID sets of the tests, the SKILL.md gates and the changelog.
- L10 (2026-12-16, evidence): T3 done in 6d95593. The worker wired module.md and access.md; the parent copied the same
  manifest line and access row into inheritance, record-rules, tours, actions-menus and owl-component. Full suite:
  Python 1197 OK, node 300 pass; recipe_module builds library/wizard/ on 15.0 and 19.0. Spot-checked: default_get
  `fields_list` (15.0 models.py:1381) vs `fields` (19.0 orm/models.py:1271), Cancel hotkey z vs x
  (mailing_list_merge_views.xml:23), `group_ids` (19.0 ir_actions.py:329). Not run on a live Odoo (T8).
- L11 (2026-12-16, evidence): T4 done in 5d3e8b8. The parent pasted the worker's final `library_book.py` (with
  `_cron_mark_lost`) into model.md and compute-constraint.md. Full suite: Python 1197 OK, node 300 pass;
  recipe_module builds library/data/ir_cron_data.xml on 15.0 and 19.0. Spot-checked `_commit_progress` (19.0
  ir_cron.py:845). Follow-up found by the worker, not fixed: shared_copy_problems misses a label on a wrapped
  paragraph, so a stale shared copy is caught only by recipe_module.
- L12 (2026-12-16, evidence): T5 done in feb5658. The parent restored the general "Report or template change" gate the
  worker had replaced, beside the new recipe gate. Full suite: Python 1197 OK, node 300 pass; recipe_module builds
  library/report/ on 15.0 and 19.0. Spot-checked `_render_qweb_pdf` (15.0 ir_actions_report.py:853, 19.0 :1035).
  Recipe slices for native review: 29d8e8d (controllers), 4f5db75 + b2a9f2f (hybrid format), 6d95593 (wizards),
  5d3e8b8 (crons), feb5658 (reports).
- L13 (2026-12-16, evidence): native review of the recipe range from 1230e58 stopped with
  lens_context_budget_exceeded (no authority created). The last slice alone (9dd8e46..c6afa1c, the reports recipe)
  was approved: review-1f63289b42d35114, lenses readability and reliability, receipt burned. Advisory, non-blocking:
  R2-001 the renderer's `## Changed from` lists truncated first lines with block ids instead of what changed (all
  recipes); R3 the report example is not executed on a live Odoo (T8). The slices 29d8e8d, 4f5db75, b2a9f2f, 6d95593
  and 5d3e8b8 can only be reviewed alone from a checkout of each commit.
- L14 (2026-12-16, user "si dale" to reviewing the other recipe slices one by one from scratch worktrees): all
  approved, receipts burned. 29d8e8d (controllers) review-e1a17a142fca3bcd; 4f5db75..b2a9f2f (hybrid format)
  review-e8e8383fa8786f15; 6d95593 (wizards) review-f4d0a4dc7a575c18; 5d3e8b8 (crons) review-b6aea0f4db15d57e;
  feb5658 (reports) review-1f63289b42d35114. Advisory follow-ups, not done: controllers example: the extended CSV
  route turns auth='public' but books_csv reads without sudo (would fail for anonymous users), the borrow check is
  not race-safe, the public catalog and the books route have no record limit, CSV values are not escaped against
  formula injection; crons 19.0 test should invalidate the cache after method_direct_trigger; wizards Verify covers
  the happy path only; the hybrid checker does not enforce Source last; the gate header "Read it when" fits some
  rows badly; every recipe's `Changed from` lists truncated lines (R2-001). The T6 checkbox was left unticked; fixed.
- L15 (2026-12-16): the user, asked about v0.25.0 ("no estaba pendiente subir unos cambios para la version 0.25?"),
  chose "Corregir primero y después publicar" and "PRs encadenados". Fixed in 3404930: the controllers extension example
  (no auth='public' over a parent that reads without sudo) and the 19.0 cron test (invalidate_all after the job).
  Full suite: Python 1197 OK, node 300 pass. The other advisories stay follow-ups.
