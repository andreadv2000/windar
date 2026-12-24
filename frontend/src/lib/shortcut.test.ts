import { afterEach, describe, expect, it } from "vitest";
import { ITALIAN } from "./i18n/it";
import { DEFAULT_SETTINGS, prefs } from "./prefs.svelte";
import {
  GLOBAL_SHORTCUTS,
  keysProblem,
  readKeys,
  type ShortcutId,
  shortcutChange,
  WINDOW_SHORTCUTS,
  windowShortcut,
  withKeys,
} from "./shortcut";

type Held = "ctrlKey" | "altKey" | "shiftKey" | "metaKey";
const event = (code: string, key: string, ...held: Held[]) => ({
  code,
  key,
  ctrlKey: held.includes("ctrlKey"),
  altKey: held.includes("altKey"),
  shiftKey: held.includes("shiftKey"),
  metaKey: held.includes("metaKey"),
});
const press = (code: string, key: string, ...held: Held[]) => readKeys(event(code, key, ...held));

afterEach(() => {
  Object.assign(prefs, structuredClone(DEFAULT_SETTINGS));
});

describe("readKeys", () => {
  it("writes shortcuts as Python reads them", () => {
    expect(press("KeyN", "n", "ctrlKey", "altKey")).toEqual({ keys: "Ctrl+Alt+N", complete: true });
    expect(press("Space", " ", "metaKey", "shiftKey")).toEqual({ keys: "Shift+Win+Space", complete: true });
    expect(press("Digit5", "%", "ctrlKey", "shiftKey")).toEqual({ keys: "Ctrl+Shift+5", complete: true });
    expect(press("F12", "F12", "altKey")).toEqual({ keys: "Alt+F12", complete: true });
  });

  it("takes the letter written on the key", () => {
    expect(press("KeyY", "z", "ctrlKey").keys).toBe("Ctrl+Z"); // German keyboard
    expect(press("KeyE", "€", "ctrlKey", "altKey").keys).toBe("Ctrl+Alt+E"); // AltGr
  });

  it("waits for a key and for Ctrl, Alt or Win", () => {
    expect(press("ControlLeft", "Control", "ctrlKey")).toEqual({ keys: "Ctrl", complete: false });
    expect(press("KeyN", "N", "shiftKey").complete).toBe(false);
    expect(press("ArrowUp", "ArrowUp", "ctrlKey").complete).toBe(false);
  });
});

describe("the shortcuts of the window", () => {
  const set = (id: ShortcutId, keys: string, on = true) => Object.assign(prefs, shortcutChange(id, keys, on));

  it("are found by their keys", () => {
    expect(windowShortcut(event("KeyW", "w"))).toBe("app-week");
    expect(windowShortcut(event("KeyN", "N", "shiftKey"))).toBe("app-new-task");
    expect(windowShortcut(event("KeyF", "f", "ctrlKey"))).toBe("app-search");
    expect(windowShortcut(event("Numpad3", "3"))).toBe("app-three");
    expect(windowShortcut(event("Numpad3", "PageDown"))).toBeNull();
    expect(windowShortcut(event("KeyW", "w", "ctrlKey"))).toBeNull();
    expect(readKeys(event("Space", " "), true).complete).toBe(false);
  });

  it("follow the settings, and keep their keys while off", () => {
    set("app-week", "K");
    expect(windowShortcut(event("KeyK", "k"))).toBe("app-week");
    expect(windowShortcut(event("KeyW", "w"))).toBeNull();
    expect(withKeys("Week", "app-week")).toBe("Week (K)");
    set("app-week", "K", false);
    expect(windowShortcut(event("KeyK", "k"))).toBeNull();
    expect(withKeys("Week", "app-week")).toBe("Week");
    expect(prefs.shortcuts).toEqual({ "app-week": "K" });
    set("app-week", "W");
    expect(prefs.shortcuts).toEqual({}); // the usual keys are not written down
    expect(prefs.shortcutsOff).toEqual(DEFAULT_SETTINGS.shortcutsOff);
  });

  it("cannot share their keys, unless the other one is off", () => {
    expect(keysProblem("app-week", "W")).toBeNull();
    expect(keysProblem("app-week", "M")).toBe("M is already used for “Month”");
    expect(keysProblem("app-week", "Ctrl+Alt+N")).toBe("Ctrl+Alt+N is already used for “New event”");
    expect(keysProblem("app-week", "Ctrl+Alt+T")).toBeNull();
    expect(keysProblem("new-event", "Ctrl+C")).toMatch(/every program/);
    set("app-month", "M", false);
    expect(keysProblem("app-week", "M")).toBeNull();
  });

  it("start without conflicts, and have Italian names", () => {
    const all = [...GLOBAL_SHORTCUTS, ...WINDOW_SHORTCUTS];
    expect(new Set(all.map((s) => s.keys)).size).toBe(all.length);
    expect(all.filter((s) => !(s.label in ITALIAN))).toEqual([]);
    expect(["From any program", "In the Windar window"].every((title) => title in ITALIAN)).toBe(true);
  });
});
