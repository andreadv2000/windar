/** The keyboard shortcuts, and their keys as Python writes them: "Ctrl+Alt+N". */
import { t } from "./i18n";
import { prefs } from "./prefs.svelte";

/** Work in any program. Their usual keys are also in src/wincal/config.py, which has Windows watch for them. */
export const GLOBAL_SHORTCUTS = [
  { id: "new-event", label: "New event", keys: "Ctrl+Alt+N" },
  { id: "new-task", label: "New task", keys: "Ctrl+Alt+T" },
  { id: "open", label: "Open Windar", keys: "Ctrl+Alt+W" },
  { id: "today", label: "Go to today", keys: "Ctrl+Alt+G" },
  { id: "search", label: "Search", keys: "Ctrl+Alt+F" },
] as const;

/** Work in the main window. */
export const WINDOW_SHORTCUTS = [
  { id: "app-new", label: "New event or task", keys: "N" },
  { id: "app-new-task", label: "New task", keys: "Shift+N" },
  { id: "app-today", label: "Go to today", keys: "T" },
  { id: "app-search", label: "Search", keys: "Ctrl+F" },
  { id: "app-day", label: "Day", keys: "D" },
  { id: "app-three", label: "3 days", keys: "3" },
  { id: "app-workweek", label: "Work week", keys: "5" },
  { id: "app-week", label: "Week", keys: "W" },
  { id: "app-month", label: "Month", keys: "M" },
  { id: "app-year", label: "Year", keys: "Y" },
  { id: "app-agenda", label: "Agenda", keys: "A" },
  { id: "app-duplicate", label: "Duplicate", keys: "Ctrl+D" },
  { id: "app-print", label: "Print", keys: "Ctrl+P" },
  { id: "app-refresh", label: "Refresh now", keys: "R" },
  { id: "app-settings", label: "Open Settings", keys: "S" },
] as const;

const ALL = [...GLOBAL_SHORTCUTS, ...WINDOW_SHORTCUTS];
export type WindowShortcut = (typeof WINDOW_SHORTCUTS)[number]["id"];
export type ShortcutId = (typeof ALL)[number]["id"];

/** Always do what they do in every program. */
const STANDARD = new Set(["Ctrl+A", "Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+Y", "Ctrl+Z", "Ctrl+Shift+Z"]);

export const isOn = (id: ShortcutId): boolean => !prefs.shortcutsOff.includes(id);
export const isGlobal = (id: ShortcutId): boolean => GLOBAL_SHORTCUTS.some((s) => s.id === id);

/** Its keys, also while it is off. */
export function keysOf(id: ShortcutId): string {
  return prefs.shortcuts[id] ?? ALL.find((s) => s.id === id)?.keys ?? "";
}

/** "Maiusc+N": the keys as they are called in the user's language; empty while it is off. */
export function keysText(id: ShortcutId): string {
  return isOn(id)
    ? keysOf(id)
        .split("+")
        .map((key) => t(key))
        .join("+")
    : "";
}

/** "Search (Ctrl+F)", for a tooltip. */
export function withKeys(text: string, id: ShortcutId): string {
  const keys = keysText(id);
  return keys ? `${text} (${keys})` : text;
}

/** Why the shortcut cannot have these keys; null when it can. */
export function keysProblem(id: ShortcutId, keys: string): string | null {
  if (STANDARD.has(keys)) return t`${keys} already has a use in every program`;
  const other = ALL.find((s) => s.id !== id && isOn(s.id) && keysOf(s.id) === keys);
  return other ? t`${keys} is already used for “${t(other.label)}”` : null;
}

/** The settings that give a shortcut these keys, and turn it on or off. */
export function shortcutChange(id: ShortcutId, keys: string, on: boolean) {
  const { [id]: _, ...shortcuts } = prefs.shortcuts;
  if (keys !== ALL.find((s) => s.id === id)?.keys) shortcuts[id] = keys;
  const shortcutsOff = prefs.shortcutsOff.filter((other) => other !== id);
  if (!on) shortcutsOff.push(id);
  return { shortcuts, shortcutsOff };
}

/** What the pressed keys do in the main window. */
export function windowShortcut(e: Keys): WindowShortcut | null {
  const { keys, complete } = readKeys(e, true);
  return (complete && WINDOW_SHORTCUTS.find((s) => isOn(s.id) && keysOf(s.id) === keys)?.id) || null;
}

/** The field waiting for keys, if any. Windows keeps those of a global shortcut from the page: they come here. */
export const recorder: { take: ((keys: string) => void) | null } = { take: null };

/** The key itself, from its place on the keyboard; null for the ones a shortcut cannot have. */
function keyName(code: string): string | null {
  if (code === "Space") return "Space";
  const plain = /^(?:Key([A-Z])|Digit([0-9])|(F(?:[1-9]|1[0-9]|2[0-4])))$/.exec(code);
  return plain ? (plain[1] ?? plain[2] ?? plain[3]) : null;
}

type Keys = Pick<KeyboardEvent, "code" | "key" | "ctrlKey" | "altKey" | "shiftKey" | "metaKey">;

/**
 * What is held down so far, and whether it already makes a shortcut. `inWindow`: one for Windar's window only,
 * where a letter is enough; Space alone is not, because it completes tasks and presses buttons.
 */
export function readKeys(e: Keys, inWindow = false): { keys: string; complete: boolean } {
  const held = [
    e.ctrlKey ? "Ctrl" : "",
    e.altKey ? "Alt" : "",
    e.shiftKey ? "Shift" : "",
    e.metaKey ? "Win" : "",
  ].filter(Boolean);
  // A letter's own key differs between keyboards: the letter written on it counts.
  const onPad = inWindow && e.code.startsWith("Numpad") && /^[0-9]$/.test(e.key);
  const letter = /^[a-z]$/i.test(e.key) ? e.key.toUpperCase() : onPad ? e.key : keyName(e.code);
  // Shift alone is needed for typing in other programs.
  const enough = e.ctrlKey || e.altKey || e.metaKey || (inWindow && letter !== "Space");
  return { keys: [...held, letter ?? ""].filter(Boolean).join("+"), complete: letter !== null && enough };
}
