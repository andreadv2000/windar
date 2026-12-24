/** Shortcuts as Python writes them: "Ctrl+Alt+N". */

/** The key itself, from its place on the keyboard; null for the ones a shortcut cannot have. */
function keyName(code: string): string | null {
  if (code === "Space") return "Space";
  const plain = /^(?:Key([A-Z])|Digit([0-9])|(F(?:[1-9]|1[0-9]|2[0-4])))$/.exec(code);
  return plain ? (plain[1] ?? plain[2] ?? plain[3]) : null;
}

type Keys = Pick<KeyboardEvent, "code" | "key" | "ctrlKey" | "altKey" | "shiftKey" | "metaKey">;

/** What is held down so far, and whether it already makes a shortcut. */
export function readKeys(e: Keys): { keys: string; complete: boolean } {
  const held = [
    e.ctrlKey ? "Ctrl" : "",
    e.altKey ? "Alt" : "",
    e.shiftKey ? "Shift" : "",
    e.metaKey ? "Win" : "",
  ].filter(Boolean);
  // A letter's own key differs between keyboards: the letter written on it counts.
  const letter = /^[a-z]$/i.test(e.key) ? e.key.toUpperCase() : keyName(e.code);
  const enough = e.ctrlKey || e.altKey || e.metaKey; // Shift alone is needed for typing
  return { keys: [...held, letter ?? ""].filter(Boolean).join("+"), complete: letter !== null && enough };
}
