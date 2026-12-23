import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, mkdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { findModules, formatModules, loadModules, parseManifest } from "../lib/modules.ts";

test("parseManifest reads name, summary and category strings without evaluating the file", () => {
  const manifest = `# -*- coding: utf-8 -*-
{
    'name': 'Mass Production Order',
    "summary"  :
        "Plan the day's production in one order",
    'category' :'Manufacturing/Manufacturing',
    'version': '19.0.1.0.0',
    'depends': ['mrp'],
    'assets': {'web.assets_backend': ['oa_x/static/src/**/*']},
}
`;
  assert.deepEqual(parseManifest(manifest), {
    name: "Mass Production Order",
    summary: "Plan the day's production in one order",
    category: "Manufacturing/Manufacturing",
  });
  assert.deepEqual(parseManifest(`{'name': 'It\\'s "quoted"'}`), { name: `It's "quoted"` });
  assert.deepEqual(parseManifest("{'depends': ['base']}"), {});
});

const MODULES = [
  { technical: "oa_mrp_daily_report", name: "Daily Report", category: "Reporting" },
  { technical: "oa_mrp_mass_production_order", name: "Mass Production Order", summary: "Group production orders" },
  { technical: "oa_sale_margin", name: "Sale Margin" },
  { technical: "coffee_mass" },
];

test("findModules ranks by distinct query tokens found and keeps partial matches", () => {
  const { matches, total } = findModules(MODULES, "daily mass production", 10);
  assert.deepEqual(
    matches.map((module) => module.technical),
    ["oa_mrp_mass_production_order", "coffee_mass", "oa_mrp_daily_report"],
  );
  assert.equal(total, 3);
});

test("findModules sorts equal scores by technical name, cuts to the limit and ignores non-matches", () => {
  const { matches, total } = findModules(MODULES, "MRP!", 1);
  assert.deepEqual(matches.map((module) => module.technical), ["oa_mrp_daily_report"]);
  assert.equal(total, 2);
  assert.deepEqual(findModules(MODULES, "inventory", 10), { matches: [], total: 0 });
  assert.deepEqual(findModules(MODULES, "  --  ", 10), { matches: [], total: 0 });
  assert.equal(findModules(Array.from({ length: 12 }, (_, i) => ({ technical: `m_${i}` })), "m").matches.length, 10);
});

test("formatModules puts the match count first and the manifest name after a dash", () => {
  const { matches, total } = findModules(MODULES, "daily mass production", 2);
  assert.equal(
    formatModules(matches, total),
    "matches: 2/3\noa_mrp_mass_production_order — Mass Production Order\ncoffee_mass",
  );
  assert.equal(formatModules([], 0), "matches: 0/0");
});

test("loadModules reads each manifest under the addons roots and keeps the first duplicate", () => {
  const root = mkdtempSync(join(tmpdir(), "oasis-pi-"));
  try {
    const first = join(root, "addons");
    const second = join(root, "vendor");
    for (const [dir, module, manifest] of [
      [first, "coffee", "{'name': 'Coffee'}"],
      [first, "notes", "not a dict"],
      [second, "coffee", "{'name': 'Vendor Coffee'}"],
      [second, "roast", "{'name': 'Roast', 'category': 'Manufacturing'}"],
    ]) {
      mkdirSync(join(dir, module), { recursive: true });
      writeFileSync(join(dir, module, "__manifest__.py"), manifest);
    }
    mkdirSync(join(first, "static"));
    assert.deepEqual(loadModules([first, second, join(root, "missing")]), [
      { technical: "coffee", name: "Coffee" },
      { technical: "notes" },
      { technical: "roast", name: "Roast", category: "Manufacturing" },
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

// v0.25.0 S11, v0.33.0 S5: `oasis find-module` (tools/find_module.py) owns the rule and these functions mirror it, byte
// for byte; the oasis_find_module tool prints what the CLI prints. A scratch project with two addons paths; manifests with the
// string forms, escapes, whitespace and names that sort differently by UTF-16 unit and by code point.
test("oasis find-module prints what formatModules(findModules(loadModules(...))) returns", () => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "oasis-pi-")));
  try {
    const project = join(root, "project");
    for (const directory of ["source/odoo/odoo/addons", "source/odoo/addons", "project"]) {
      mkdirSync(join(root, directory), { recursive: true });
    }
    writeFileSync(join(project, "oasis-workspace.toml"), [
      "workspace_version = 3", "", '[series."19.0"]', "community = '../source/odoo'", "environment = '.venv'",
      "config = 'dev/odoo.conf'", "env_file = 'dev/env'", "compose = 'dev/compose.yml'",
      "requirements = 'dev/requirements'", "addons_paths = ['addons', 'vendor']", "db_service = 'db'",
      "dev_prefix = 'cc_dev_'", "test_prefix = 'cc_test_'", "logs = 'logs'", "data_dir = 'data'", "",
    ].join("\n"));
    const manifests: [string, string, string][] = [
      ["addons", "coffee", "{'name': 'Coffee', 'category': 'Point of Sale'}"],
      ["addons", "coffee_shop", '{\r\n  "name": """Coffee\r\n   Shop""",\r\n  "summary": \'\'\'Sell\tcoffee\'\'\',\r\n}'],
      ["addons", "notes", "not a dict"],
      ["addons", "escaped", "{'name': 'It\\'s \\\"quoted\\\" \\n daily\\\\report', 'summary': \"x\\\ry\"}"],
      ["addons", "spaced", "{'name': '  Mass \u3000production\ufeff\u00a0', 'category' : 'Manufacturing'}"],
      ["addons", "empty_name", "{'name': '', 'summary': 'Daily report'}"],
      ["addons", "x_\uFF21", "{'name': 'Wide X'}"],
      ["addons", "x_\u{1F600}", "{'name': 'Astral X'}"],
      ["addons", "Upper_Case", "{'name': 'MRP Daily'}"],
      ["vendor", "coffee", "{'name': 'Vendor Coffee'}"],
      ["vendor", "roast", "{'name': 'Roast', 'category': 'Manufacturing'}"],
    ];
    for (const [path, module, manifest] of manifests) {
      mkdirSync(join(project, path, module), { recursive: true });
      writeFileSync(join(project, path, module, "__manifest__.py"), manifest);
    }
    mkdirSync(join(project, "addons", "static"));
    const env = {
      ...Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith("GIT_") && !key.startsWith("OASIS_"))),
      XDG_CONFIG_HOME: join(root, "xdg-config"), XDG_STATE_HOME: join(root, "xdg-state"),
      GIT_CEILING_DIRECTORIES: root, PYTHONDONTWRITEBYTECODE: "1",
    };
    const modules = loadModules([join(project, "addons"), join(project, "vendor")]);
    const queries: [string, number][] = [
      ["coffee", 10], ["coffee shop", 10], ["daily mass production", 10], ["daily mass production", 2], ["x", 10],
      ["manuf", 10], ["it's quoted", 10], ["report", 10], ["MRP!", 1], ["vendor", 10], ["co", 30], ["", 10],
      ["--help", 10], ["y", 10], ["sale point", 30],
    ];
    for (const [query, limit] of queries) {
      const { matches, total } = findModules(modules, query, limit);
      const cli = execFileSync("python3", [
        "-I", "-B", fileURLToPath(new URL("../../oasis", import.meta.url)), "--project", project,
        "find-module", "--limit", String(limit), "--", query,
      ], { cwd: root, env, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
      assert.equal(cli, `${formatModules(matches, total)}\n`, `${query} (limit ${limit})`);
    }
    // The first module of a name wins, and both orders agree: UTF-16 units put the astral name first.
    const wide = findModules(modules, "x", 10);
    assert.equal(formatModules(wide.matches, wide.total), "matches: 2/2\nx_\u{1F600} — Astral X\nx_\uFF21 — Wide X");
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
