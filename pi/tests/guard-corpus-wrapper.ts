// lib/bash-guard.ts as the guard tests see it under guard-corpus.ts: the same exports, with classifyBash and
// directoryChanges recording their command (GUARD_CORPUS) before they run.
import { appendFileSync } from "node:fs";
import * as real from "../lib/bash-guard.ts";

export * from "../lib/bash-guard.ts";

function record(command: unknown): void {
  const file = process.env.GUARD_CORPUS;
  if (file && typeof command === "string") appendFileSync(file, `${JSON.stringify(command)}\n`);
}

export const classifyBash: typeof real.classifyBash = (command, context) => {
  record(command);
  return real.classifyBash(command, context);
};

export const directoryChanges: typeof real.directoryChanges = (command, context) => {
  record(command);
  return real.directoryChanges(command, context);
};
