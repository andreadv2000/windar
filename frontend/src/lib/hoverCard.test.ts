import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { growBox, wholeDue, wholeTime } from "./hoverCard";
import { DEFAULT_SETTINGS, prefs } from "./prefs.svelte";
import type { CalendarEvent, Task } from "./types";

const VIEW = { width: 1000, height: 700 };
const d = (day: number, h = 0, min = 0) => new Date(2026, 11, day, h, min);
const ev = (start: Date, end: Date, allDay = false): CalendarEvent => ({
  id: "a",
  calendarId: "work",
  title: "a",
  start,
  end,
  allDay,
  responseStatus: "accepted",
});

beforeEach(() => {
  prefs.timeFormat = "24h";
});
afterEach(() => {
  Object.assign(prefs, structuredClone(DEFAULT_SETTINGS));
});

describe("growBox", () => {
  it("grows down and to the right from the card", () => {
    const box = growBox({ left: 100, top: 100, width: 120, height: 24 }, { width: 260, height: 90 }, VIEW);
    expect(box).toEqual({ left: 100, top: 100, width: 260, height: 90 });
  });
  it("is never smaller than the card", () => {
    const box = growBox({ left: 100, top: 100, width: 300, height: 200 }, { width: 260, height: 90 }, VIEW);
    expect(box).toEqual({ left: 100, top: 100, width: 300, height: 200 });
  });
  it("keeps the card's right edge at the right of the window", () => {
    const box = growBox({ left: 870, top: 100, width: 120, height: 24 }, { width: 260, height: 90 }, VIEW);
    expect(box.left + box.width).toBe(990);
  });
  it("keeps the card's lower edge at the bottom of the window", () => {
    const box = growBox({ left: 100, top: 660, width: 120, height: 24 }, { width: 260, height: 90 }, VIEW);
    expect(box.top + box.height).toBe(684);
  });
  it("stays in a window with little room", () => {
    const box = growBox(
      { left: 150, top: 40, width: 100, height: 24 },
      { width: 280, height: 900 },
      { width: 300, height: 200 },
    );
    expect(box).toEqual({ left: 8, top: 8, width: 280, height: 184 });
  });
});

describe("wholeTime", () => {
  it("has the start and the end", () => {
    expect(wholeTime(ev(d(22, 9), d(22, 10, 30)))).toMatch(/09:00.*10:30/);
  });
  it("has no date for an event that ends at midnight", () => {
    expect(wholeTime(ev(d(22, 22), d(23)))).not.toContain("Dec");
  });
  it("has both dates when it lasts days", () => {
    expect(wholeTime(ev(d(22, 14), d(24, 10)))).toBe("Dec 22, 14:00 – Dec 24, 10:00");
  });
  it("ends an all-day event on its last day", () => {
    expect(wholeTime(ev(d(22), d(25), true))).toBe("Dec 22 – Dec 24");
    expect(wholeTime(ev(d(22), d(23), true))).toBe("All day");
  });
});

describe("wholeDue", () => {
  const task = (over: Partial<Task>): Task => ({
    id: "t",
    content: "t",
    completed: false,
    priority: 1,
    ...over,
  });
  it("has the day, and the time when there is one", () => {
    expect(wholeDue(task({ due: d(22) }))).toBe("Due Tuesday, Dec 22");
    expect(wholeDue(task({ due: d(22), dueTime: d(22, 18) }))).toBe("Due Tuesday, Dec 22 · 18:00");
  });
  it("is empty without a date", () => {
    expect(wholeDue(task({}))).toBe("");
  });
});
