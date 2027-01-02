// The session entries the layer draws and the text rules other modules share with them: MenuEntry (the guard's
// decision record, lib/destructive.ts, and the results the action panel, removed in v0.38.0, left in earlier
// sessions), the lines shown of one, and a command as one shell line. No Pi imports: pi/ui/menu-entry.ts draws them.

const SHELL_SAFE = /^[A-Za-z0-9_@%+=:,./-]+$/;

function shellQuote(word: string): string {
  if (word === "") return "''";
  if (SHELL_SAFE.test(word)) return word;
  return `'${word.replaceAll("'", "'\"'\"'")}'`;
}

/** argv as one shell line, quoted like Python's shlex.join. */
export function shellJoin(argv: string[]): string {
  return argv.map(shellQuote).join(" ");
}

/** What a session entry stores (a custom entry, never sent to the model). */
export interface MenuEntry {
  label: string;
  command: string;
  exit?: number;
  note?: string;
  /** Earlier sessions only: the native odoo-bin line of a start / restart run. */
  native?: string;
  output: string;
}

// CSI and OSC sequences, then any other control character (tabs become spaces first).
const ESCAPES = /\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?/g;
const CONTROLS = /[\x00-\x1f\x7f-\x9f]/g;

/** A line without terminal control sequences (CSI, OSC, other control characters); tabs become spaces. */
export function plainLine(line: string): string {
  return line.replace(ESCAPES, "").replaceAll("\t", "    ").replace(CONTROLS, "");
}

/** The lines of an entry: title, command and output (its last lines unless expanded). */
export function entryLines(entry: MenuEntry, expanded: boolean, previewLines: number): string[] {
  const status = entry.note ?? (entry.exit !== undefined ? `exit ${entry.exit}` : "");
  const lines = [`oasis: ${entry.label}${status ? ` (${status})` : ""}`, `$ ${entry.command}`];
  if (entry.native) lines.push(`native: ${entry.native}`);
  if (!entry.output) return lines;
  const output = entry.output.split("\n").map(plainLine);
  if (expanded || output.length <= previewLines) return [...lines, ...output];
  const hidden = output.length - previewLines;
  return [...lines, `… ${hidden} earlier lines`, ...output.slice(hidden)];
}
