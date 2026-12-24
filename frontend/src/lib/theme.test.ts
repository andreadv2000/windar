import { afterEach, describe, expect, it, vi } from "vitest";
import { contrast, readable, showTheme } from "./theme.svelte";

afterEach(() => vi.unstubAllGlobals());

describe("showTheme", () => {
  it("fades to a new theme, but not with animations off or in a hidden window", () => {
    const { dataset } = { dataset: {} as Record<string, string> };
    const startViewTransition = vi.fn((change: () => void) => {
      change();
      return { ready: Promise.reject(new Error("skipped")) };
    });
    const page = { documentElement: { dataset }, hidden: false, startViewTransition };
    let still = false;
    vi.stubGlobal("document", page);
    vi.stubGlobal("matchMedia", () => ({ matches: still }));

    showTheme("light");
    showTheme("light"); // nothing to change
    expect(dataset.theme).toBe("light");
    expect(startViewTransition).toHaveBeenCalledOnce();

    still = true;
    showTheme("dark");
    expect(dataset.theme).toBe("dark");
    still = false;
    page.hidden = true;
    showTheme("system");
    expect(dataset.theme).toBe("system");
    expect(startViewTransition).toHaveBeenCalledOnce();
  });
});

describe("the accent color of Windows", () => {
  it("is measured as WCAG does", () => {
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21);
    expect(contrast("#777777", "#ffffff")).toBeCloseTo(4.48, 2);
  });

  it("stays as it is when it can be read, else moves just enough", () => {
    expect(readable("#004e8c", "#ffffff", "#000000")).toBe("#004e8c");
    for (const [color, ground, end] of [
      ["#ffb900", "#e6e6ea", "#000000"],
      ["#4a154b", "#2a2a2a", "#ffffff"],
    ] as const) {
      const changed = readable(color, ground, end);
      expect(changed).not.toBe(end);
      expect(contrast(changed, ground)).toBeGreaterThanOrEqual(4.5);
    }
  });
});
