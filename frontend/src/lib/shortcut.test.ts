import { describe, expect, it } from "vitest";
import { readKeys } from "./shortcut";

const press = (code: string, key: string, ...held: ("ctrlKey" | "altKey" | "shiftKey" | "metaKey")[]) =>
  readKeys({
    code,
    key,
    ctrlKey: held.includes("ctrlKey"),
    altKey: held.includes("altKey"),
    shiftKey: held.includes("shiftKey"),
    metaKey: held.includes("metaKey"),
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
