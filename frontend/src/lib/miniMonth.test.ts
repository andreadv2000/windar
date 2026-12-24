import { describe, expect, it } from "vitest";
import { barWidth, dayLoad, hoursText, monthBars, weekText } from "./miniMonth";
import type { CalendarEvent, Task } from "./types";

const DAY = new Date(2026, 11, 23);
const at = (hour: number, day = 23) => new Date(2026, 11, day, 0, hour * 60);
const event = (start: Date, end: Date, more: Partial<CalendarEvent> = {}): CalendarEvent => ({
  id: `${+start}-${+end}`,
  calendarId: "uni",
  title: "x",
  start,
  end,
  allDay: false,
  responseStatus: "accepted",
  ...more,
});
const task = (completed = false) => ({
  task: { id: "t", content: "x", completed, priority: 1 } as Task,
  overdue: false,
});
const load = (events: CalendarEvent[], tasks = [] as ReturnType<typeof task>[]) =>
  dayLoad({ events, tasks }, DAY, (e) => e.calendarId);

describe("dayLoad", () => {
  it("counts overlapping events once, and each calendar's own hours", () => {
    const day = load([event(at(9), at(11)), event(at(10), at(12), { calendarId: "work" })]);
    expect(day.hours).toBe(3);
    expect(day.parts).toEqual([
      { color: "uni", hours: 2 },
      { color: "work", hours: 2 },
    ]);
  });

  it("counts only the part of an event that is on the day", () => {
    expect(load([event(at(22), at(3, 24))]).hours).toBe(2);
  });

  it("takes a trip of several days as all-day", () => {
    expect(load([event(at(9, 22), at(18, 26))])).toMatchObject({ hours: 0, allDay: "uni", free: false });
  });

  it("leaves out declined events", () => {
    expect(load([event(at(9), at(11), { responseStatus: "declined" })])).toMatchObject({
      hours: 0,
      free: true,
    });
  });

  it("keeps all-day events and tasks apart from the hours", () => {
    const day = load([event(at(0), at(24), { allDay: true })], [task(), task(true)]);
    expect(day).toMatchObject({ hours: 0, parts: [], allDay: "uni", due: 1, free: false });
    expect(load([], [task(true)]).free).toBe(true);
  });
});

it("has a longer bar for a fuller day, up to a limit", () => {
  expect([0.25, 2.5, 5, 12].map(barWidth)).toEqual([5, 14, 24, 28]);
});

it("writes hours", () => {
  expect([0.5, 1, 2.5, 6.6667].map(hoursText)).toEqual(["30 min", "1 h", "2.5 h", "6.7 h"]);
});

it("sums up a week", () => {
  const busy = load([event(at(9), at(11.5))], [task()]);
  expect(weekText([busy, busy, load([])])).toBe("5 h · 2 tasks · 1 day free");
  expect(weekText([load([event(at(0), at(24), { allDay: true })])])).toBe("");
});

it("shows how busy each month of a year is", () => {
  const bars = monthBars([event(at(9), at(19))], 2026);
  expect(bars[11]).toBe(11);
  expect(bars.slice(0, 11).every((b) => b === 0)).toBe(true);
  expect(monthBars([event(at(9), at(19))], 2027)[11]).toBe(0);
});
