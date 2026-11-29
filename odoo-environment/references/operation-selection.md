# Operation selection rules

The full rules behind the decision gates of the `odoo-environment` skill.

- Separate requested outcomes: resource creation, module install/update, demo data, accounts/credentials, and server startup; none implies another.
- Consult current installed help and the project's applicable declarations before selecting an operation. Prefer supported end-to-end capabilities over ad-hoc substitutes; configuration alone does not prove execution.
- Respect target/namespace, new/existing-resource, and human-interaction preconditions. Never delete or replace resources to satisfy them without explicit authorization. If unsupported, explain the gap before proposing alternatives.
- Before module lifecycle work, confirm the checkout's series using matching `release.py` (`oasis doctor` prints `odoo_release=`) and permitted runtime checks; report unavailable evidence.
- Missing project wrapper is not a blocker when the installed global `~/.agents/skills/oasis/oasis` entry point, its tools, an authorized explicit project root, and the project's workspace file are available. If neither guarded interface is available, report unavailable; never guess substitutes. A template does not install capabilities.
- Checkout state unknown or not set up: `oasis status --json` (what is ready, what is missing, the `next` oasis command), then `oasis setup --plan --json`; answer its open questions with their flags, `--answer <id>=<value>` or `--answers <file.json>`. No oasis command needs a terminal. A stopped database service: `oasis --project <checkout> setup-postgres` (Tier A; it names no env file).
- Environment creation or installs: oasis never creates, syncs or installs into the environment (v0.22.0). `doctor --environment` names what it is missing with an example uv or pip command; seek explicit authorization for the exact isolated target and operation before running one.
