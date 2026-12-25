import { describe, expect, it } from "vitest";
import { fitting } from "./fitting";

describe("the names that fit on a line", () => {
  it("are all of them when there is room", () => {
    expect(fitting([50, 50, 50], 170, 10, 30)).toBe(3);
    expect(fitting([], 100, 10, 30)).toBe(0);
  });

  it("leave room for how many are left out", () => {
    expect(fitting([50, 50, 50], 169, 10, 30)).toBe(2);
    expect(fitting([50, 50, 50], 149, 10, 30)).toBe(1);
  });

  it("are never none: a long one is cut short", () => {
    expect(fitting([300, 50], 100, 10, 30)).toBe(1);
  });
});
