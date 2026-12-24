import { afterEach, describe, expect, it } from "vitest";
import { hourLabel, viewHeading, viewRange } from "./calendarView";
import { eventTimeLabel, formatTimeRange, monthGrid, timeText, weekdayColumn, weekdayLabels } from "./dates";
import { MockSource } from "./mockSource";
import { changeSettings, DEFAULT_SETTINGS, newEventCalendar, prefs, receiveSettings } from "./prefs.svelte";
import type { Calendar, Settings } from "./types";

const d = (y: number, m: number, day: number, h = 0, min = 0) => new Date(y, m - 1, day, h, min);

afterEach(() => {
  Object.assign(prefs, DEFAULT_SETTINGS);
});

describe("first day of the week", () => {
  it.each([
    ["monday", d(2026, 12, 21), "MTWTFSS"],
    ["sunday", d(2026, 12, 20), "SMTWTFS"],
    ["saturday", d(2026, 12, 19), "SSMTWTF"],
  ] as const)("%s", (weekStart, first, letters) => {
    prefs.weekStart = weekStart;
    const tuesday = d(2026, 12, 22);
    expect(viewRange("week", tuesday).start).toEqual(first);
    expect(weekdayLabels().join("")).toBe(letters);
    expect(monthGrid(tuesday).every((day, i) => weekdayColumn(day) === i % 7)).toBe(true);
    expect(monthGrid(tuesday)[0] <= d(2026, 12, 1)).toBe(true);
    // The number is that of the ISO week most of these days are in.
    expect(viewHeading("week", tuesday, tuesday)).toMatchObject({
      badge: "This week",
      sub: "Week 52 · 2026",
    });
  });
});

describe("time format", () => {
  it("is used by every time shown", () => {
    const start = d(2026, 12, 22, 15, 15);
    const end = d(2026, 12, 22, 17, 45);
    expect(timeText(start)).toBe("3:15 PM");
    expect(formatTimeRange(start, end)).toBe("3:15 – 5:45 PM");
    prefs.timeFormat = "24h";
    expect(timeText(start)).toBe("15:15");
    expect(formatTimeRange(start, end)).toBe("15:15 – 17:45");
    expect(hourLabel(9)).toBe("09:00");
    const long = { id: "e", calendarId: "c", title: "Trip", start, end: d(2026, 12, 23, 9), allDay: false };
    expect(eventTimeLabel({ ...long, responseStatus: "accepted" }, d(2026, 12, 22))).toBe("From 15:15");
  });
});

describe("changing settings", () => {
  it("keeps what was saved, and goes back when it was not", async () => {
    const source = new MockSource();
    await changeSettings(source, { weekStart: "sunday" });
    expect(prefs.weekStart).toBe("sunday");
    source.changeSettings = () => Promise.reject(new Error("no"));
    const failed = changeSettings(source, { weekStart: "saturday" });
    expect(prefs.weekStart).toBe("saturday"); // at once
    await expect(failed).rejects.toThrow("no");
    expect(prefs.weekStart).toBe("sunday");
  });

  it("is not set back by an older state arriving meanwhile", async () => {
    const source = new MockSource();
    let finish: (saved: Settings) => void = () => {};
    source.changeSettings = () => new Promise((resolve) => (finish = resolve));
    const change = changeSettings(source, { zoom: 1.5 });
    receiveSettings({ ...DEFAULT_SETTINGS });
    expect(prefs.zoom).toBe(1.5);
    finish({ ...DEFAULT_SETTINGS, zoom: 1.5 });
    await change;
    receiveSettings({ ...DEFAULT_SETTINGS, zoom: 0.8 }); // from the tray icon
    expect(prefs.zoom).toBe(0.8);
  });
});

it("new events go to the chosen calendar, or the first while it is missing", () => {
  const calendars = [{ id: "a" }, { id: "b" }] as Calendar[];
  prefs.defaultCalendar = "b";
  expect(newEventCalendar(calendars)?.id).toBe("b");
  expect(newEventCalendar(calendars.slice(0, 1))?.id).toBe("a");
  expect(newEventCalendar([])).toBeUndefined();
});
