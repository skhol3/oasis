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

## Tasks

- [x] T1 (S1-S4) worker: `recipes/odoo-backend/controllers.md` with its rendered files and registration. Commit: 29d8e8d
- [ ] T2 ask: the user validates the level of T1 before the other three.
- [ ] T3 (S1, S3, S4) worker: wizards. Commit:
- [ ] T4 (S1, S3, S4) worker: crons. Commit:
- [ ] T5 (S1, S3, S4) worker: QWeb PDF reports. Commit:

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
