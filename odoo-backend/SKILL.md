---
name: odoo-backend
description: "Trigger: Odoo model, ORM, field, compute, constraint, create, write, cron, controller, wizard, backend. Implement batch-safe server behavior."
license: Apache-2.0
metadata:
  author: openalliance
  version: "1.0"
---

## Activation Contract

Use for Odoo Python backend changes: modules, models, fields, computes, constraints, `create`/`write`, inheritance, crons, controllers. Not for ACL or record rules (`odoo-security`), views or assets (`odoo-views-frontend`), or test design (`odoo-testing`). Project instructions and permissions apply; this skill authorizes no access.

Common to every series: run `oasis doctor` and open `references/<series>/` for its `series=`, else `odoo_release=`. No `references/<series>/` (a series without recipes): read the Odoo source's own skills in place at `<community>/skills/` (the workspace's `community`) when that directory exists; oasis never installs them.

## Hard Rules

- Inspect the manifest, dependencies, inherited models, security and nearby tests before editing.
- Confirm uncertain APIs in the checkout series' Odoo source when permitted, read-only; never copy another series' API.
- Keep `create`/`write`, computes and jobs batch-safe for any recordset.
- Declare accurate `@api.depends`; weigh stored recomputation cost.
- Enforce invariants server-side, never with `onchange` alone. Prefer ORM; justify raw SQL with parameterization and cache/flush handling.
- Minimize and justify `sudo()`; respect permissions, company context, transactions and side effects.
- Take controller route types and access checks from `controllers.md`.
- Apply validated project/Odoo criteria while coding; query SonarQube only at verification, per the [bounded SonarQube workflow](../odoo-testing/references/evidence-policy.md); static analysis never replaces functional checks.

## Decision Gates

| Read it when | Action |
| --- | --- |
| New module, manifest, `__init__` or hook | `references/<series>/module.md` |
| Controller route | `references/<series>/controllers.md` |
| `TransientModel` wizard | `references/<series>/wizards.md` |
| New model, fields, display name, access check | `references/<series>/model.md` |
| Compute, constraint, index, `create`/`write` override | `references/<series>/compute-constraint.md` |
| `_inherit`, `_inherits` or a mixin | `references/<series>/inheritance.md` |
| Behavior change with a deterministic test | Observe the failure, then verify the fix |
| Stored field added or changed | Plan a fresh installation and a separate update |
| Cron or external call | `references/<series>/crons.md`: idempotency, timeout, failure visibility, retries |
| Only a functional module name is known | `oasis --project <root> find-module <words>` (Gentle Shell: `oasis_find_module`) |

## Execution Steps

1. Trace callers, field names and tests in scope. Before reading Odoo source on a model, run `oasis --project <root> model-info <model>` (Gentle Shell: `oasis_model_info`); add `--field`, `--module` or `--methods`.
2. Implement the smallest Odoo-native change per the gate's recipe.
3. Run focused tests and applicable install/update checks; never invent a runner.

## Output Contract

Report changed files, commands and evidence, skipped checks, security and recomputation risks.

## References

- Recipes in `references/<series>/`: `module.md`, `model.md`, `compute-constraint.md`, `inheritance.md`, `controllers.md`, `wizards.md`, `crons.md`.
- [Project capability contract](../odoo-environment/references/project-contract.md).
- [Verification evidence policy](../odoo-testing/references/evidence-policy.md).
