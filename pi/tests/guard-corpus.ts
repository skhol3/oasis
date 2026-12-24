// Records every command the guard tests classify, for tests/test_guard_differential.py (v0.34.0 S2): loaded with
// `node --import`, it routes every import of lib/bash-guard.ts to a wrapper whose classifyBash and directoryChanges
// append their command to the file GUARD_CORPUS names (one JSON string per line), then run the real ones. The tests
// themselves run unchanged.
import * as nodeModule from "node:module";

const registerHooks = (nodeModule as { registerHooks?: (hooks: unknown) => void }).registerHooks;
if (!registerHooks) throw new Error("module.registerHooks is missing (Node 22.15+ or 23.5+)");
const WRAPPER = new URL("./guard-corpus-wrapper.ts", import.meta.url).href;

registerHooks({
  resolve(specifier: string, context: { parentURL?: string }, nextResolve: (s: string, c: unknown) => { url: string }) {
    const resolved = nextResolve(specifier, context);
    if (resolved.url.endsWith("/lib/bash-guard.ts") && context.parentURL !== WRAPPER) {
      return { url: WRAPPER, shortCircuit: true };
    }
    return resolved;
  },
});
