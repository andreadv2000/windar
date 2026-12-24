import { describe, expect, it } from "vitest";
import { moveInGrid, type NavDay, settle } from "./gridNav";

const week: NavDay[] = [
  {
    key: "2026-12-21",
    items: [
      { id: "a", top: -1 },
      { id: "b", top: 540 },
      { id: "c", top: 900 },
    ],
  },
  { key: "2026-12-22", items: [] },
  {
    key: "2026-12-23",
    items: [
      { id: "d", top: 480 },
      { id: "e", top: 1000 },
    ],
  },
];
const go = (day: string, item: string | null, key: string, days = week, columns = 3) =>
  moveInGrid(days, columns, { day, item }, key);

describe("a row of days", () => {
  it("goes down through a day's items and back up to the day", () => {
    expect(go("2026-12-21", null, "ArrowDown")).toEqual({ day: "2026-12-21", item: "a" });
    expect(go("2026-12-21", "b", "ArrowDown")?.item).toBe("c");
    expect(go("2026-12-21", "c", "ArrowDown")).toBeNull();
    expect(go("2026-12-21", "a", "ArrowUp")).toEqual({ day: "2026-12-21", item: null });
    expect(go("2026-12-21", null, "ArrowUp")).toBeNull();
  });

  it("keeps to the time of day when it changes the day", () => {
    const days = [week[0], week[2]].map((d, i) => ({ ...d, key: `2026-12-2${i + 1}` }));
    expect(go("2026-12-21", "c", "ArrowRight", days, 2)).toEqual({ day: "2026-12-22", item: "e" });
    expect(go("2026-12-21", "b", "ArrowRight", days, 2)?.item).toBe("d");
    expect(go("2026-12-21", null, "ArrowRight", days, 2)?.item).toBeNull();
  });

  it("lands on a day without items, and leaves the view at its ends", () => {
    expect(go("2026-12-21", "b", "ArrowRight")).toEqual({ day: "2026-12-22", item: null });
    expect(go("2026-12-21", null, "ArrowLeft")).toEqual({ day: "2026-12-20", item: null });
    expect(go("2026-12-23", "d", "ArrowRight")).toEqual({ day: "2026-12-24", item: null });
  });

  it("knows Home and End, and leaves other keys alone", () => {
    expect(go("2026-12-22", null, "Home")?.day).toBe("2026-12-21");
    expect(go("2026-12-21", "b", "End")).toEqual({ day: "2026-12-23", item: null });
    expect(go("2026-12-21", null, "x")).toBeNull();
  });
});

describe("a month", () => {
  const month: NavDay[] = Array.from({ length: 14 }, (_, i) => ({
    key: `2026-12-${String(i + 1).padStart(2, "0")}`,
    items: i === 2 ? [{ id: "x", top: 60 }] : [],
  }));
  const at = (day: string, item: string | null, key: string) => go(day, item, key, month, 7);

  it("goes by weeks, through what a day holds", () => {
    expect(at("2026-12-02", null, "ArrowDown")).toEqual({ day: "2026-12-09", item: null });
    expect(at("2026-12-03", null, "ArrowDown")?.item).toBe("x");
    expect(at("2026-12-03", "x", "ArrowDown")).toEqual({ day: "2026-12-10", item: null });
    expect(at("2026-12-10", null, "ArrowUp")).toEqual({ day: "2026-12-03", item: null });
    expect(at("2026-12-02", null, "ArrowUp")?.day).toBe("2026-11-25");
    expect(at("2026-12-10", null, "Home")?.day).toBe("2026-12-08");
    expect(at("2026-12-10", null, "End")?.day).toBe("2026-12-14");
  });
});

it("falls back to what is still there", () => {
  expect(settle(week, { day: "2026-12-21", item: "gone" })).toEqual({ day: "2026-12-21", item: null });
  expect(settle(week, { day: "2027-01-01", item: null })).toEqual({ day: "2026-12-21", item: null });
});
