// The renderer of the layer's session entries (lib/menu.ts MenuEntry), on the public Pi extension API
// only. The lines it draws are lib/menu.ts entryLines.
import type { EntryRenderer } from "@earendil-works/pi-coding-agent";
import { Box, Text } from "@earendil-works/pi-tui";
import { entryLines, type MenuEntry } from "../lib/menu.ts";

/** The results of the action panel (removed in v0.38.0) in earlier sessions: still drawn, never written. */
export const MENU_ENTRY = "oasis-menu-result";
const PREVIEW_LINES = 20;

/** An entry: title, command and output; the last lines until the user expands tool output. */
export const renderMenuEntry: EntryRenderer<MenuEntry> = (entry, options, theme) => {
  const data = entry.data;
  if (!data) return undefined;
  const lines = entryLines(data, options.expanded, PREVIEW_LINES);
  const failed = data.exit !== undefined && data.exit !== 0;
  // entryLines: title, command, the native line of a start / restart run when it has one, output.
  const [title, command, ...rest] = lines;
  const native = data.native ? rest.shift() : undefined;
  const output = rest;
  // entryLines put the "… N earlier lines" marker first.
  const hidden = !options.expanded && data.output.split("\n").length > PREVIEW_LINES;
  if (hidden) output[0] = `${output[0]} (${options.keyHint("app.tools.expand", "to expand")})`;
  const box = new Box(1, 1, (text) => theme.bg("customMessageBg", text));
  box.addChild(new Text(theme.fg(failed ? "error" : "accent", theme.bold(title)), 0, 0));
  box.addChild(new Text(theme.fg("dim", command), 0, 0));
  if (native) box.addChild(new Text(theme.fg("dim", native), 0, 0));
  if (output.length > 0) box.addChild(new Text(output.join("\n"), 0, 0));
  return box;
};
