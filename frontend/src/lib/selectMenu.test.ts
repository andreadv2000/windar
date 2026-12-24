import { describe, expect, it } from "vitest";
import { findTyped, placeMenu } from "./selectMenu";

const VIEW = { width: 1000, height: 700 };
const button = (top: number, right = 800) => ({ top, bottom: top + 40, right });

describe("placeMenu", () => {
  it("opens under the button, right edges aligned", () => {
    expect(placeMenu(button(100), { width: 240, height: 300 }, VIEW)).toEqual({
      left: 560,
      top: 146,
      maxHeight: 544,
      above: false,
    });
  });

  it("opens above when it only fits there", () => {
    expect(placeMenu(button(600), { width: 240, height: 300 }, VIEW)).toMatchObject({
      top: 294,
      above: true,
    });
  });

  it("scrolls when it fits nowhere, on the roomier side", () => {
    expect(placeMenu(button(300), { width: 240, height: 900 }, VIEW)).toMatchObject({
      above: false,
      maxHeight: 344,
    });
    expect(placeMenu(button(580), { width: 240, height: 900 }, VIEW)).toMatchObject({
      above: true,
      top: 10,
      maxHeight: 564,
    });
  });

  it("stays in the window", () => {
    expect(placeMenu(button(100, 150), { width: 240, height: 300 }, VIEW).left).toBe(10);
  });
});

describe("findTyped", () => {
  const names = ["Work", "Sport", "Family", "School", "Side projects"];
  it("goes to the next name with the letter, around the end", () => {
    expect(findTyped(names, "s", 0)).toBe(1);
    expect(findTyped(names, "s", 1)).toBe(3);
    expect(findTyped(names, "ss", 3)).toBe(4);
    expect(findTyped(names, "s", 4)).toBe(1);
  });
  it("narrows down with more letters", () => {
    expect(findTyped(names, "si", 1)).toBe(4);
    expect(findTyped(names, "x", 1)).toBe(-1);
  });
});
