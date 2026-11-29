# Lint one module without starting Odoo

Declare an existing trusted Pylint rcfile in the series section of the project's `oasis-workspace.toml`:

```toml
[series."19.0"]
# Keep the section's other required keys.
lint_rcfile = 'config/lint/.pylintrc'
```

With authorization for the declared paths and installed plugins, run:

```bash
~/.agents/skills/oasis/oasis --project /absolute/project lint-module your_module
```

The project Python must already provide Pylint and pylint-odoo supporting Odoo 19. The command selects the whole module from the section's project-contained addon roots, preserves rcfile rules/plugins, selects Odoo 19 and the environment's own Python, whatever its version (`--py-version` is the `major.minor` the environment runs; no declared Python is required since v0.22.0), and disables bytecode/Pylint persistence. It returns raw analyzer stdout/stderr/status; it never installs dependencies, starts services, uses database credentials or automatically fixes warnings. Trusted rcfile hooks/plugins are not sandboxed. A relative rcfile path resolves from the workspace file's directory, like the other section paths; external paths require explicit access consent. Missing lint config does not affect other commands. `lint-module --help` describes this contract; `verify-module` remains separate.

Run at a relevant baseline and after a Python/manifest work unit, not each edit. See [Pylint guidance and evidence reuse](../odoo-testing/references/pylint-odoo-guidance.md) alongside the independent [SonarQube policy](../odoo-testing/references/evidence-policy.md). Static analysis never replaces functional Odoo checks.
