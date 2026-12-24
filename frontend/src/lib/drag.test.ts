import { describe, expect, it } from "vitest";
import type { GridItem } from "./calendarView";
import { dropAt, resizeTo, spanOf } from "./drag";

const d = (day: number, h = 0, min = 0) => new Date(2026, 11, day, h, min);
const event = (start: Date, end: Date, allDay = false): GridItem => ({
  kind: "event",
  event: { id: "e", calendarId: "c", title: "x", start, end, allDay, responseStatus: "accepted" },
});

describe("dropAt", () => {
  const gym = event(d(15, 18, 10), d(15, 19));
  it("moves as far as the pointer did, to a quarter of an hour", () => {
    const from = { day: d(15), minutes: 18 * 60 + 30 };
    expect(dropAt(gym, from, { day: d(17), minutes: 19 * 60 + 33 })).toEqual({
      start: d(17, 19, 15),
      allDay: false,
    });
  });
  it("keeps the time when it only goes sideways", () => {
    const drop = dropAt(gym, { day: d(15), minutes: 1100 }, { day: d(17), minutes: 1104 });
    expect(drop.start).toEqual(d(17, 18, 10));
  });
  it("stays inside the day", () => {
    const from = { day: d(15), minutes: 18 * 60 + 10 };
    expect(dropAt(gym, from, { day: d(15), minutes: 1440 }).start).toEqual(d(15, 23, 45));
    expect(dropAt(gym, { ...from, minutes: 1140 }, { day: d(15), minutes: 0 }).start).toEqual(d(15));
  });
  it("goes into and out of the all-day row", () => {
    expect(dropAt(gym, { day: d(15), minutes: 1100 }, { day: d(16), minutes: null })).toEqual({
      start: d(16),
      allDay: true,
    });
    const trip = event(d(15), d(18), true);
    const middle = { day: d(16), minutes: null };
    expect(dropAt(trip, middle, { day: d(20), minutes: null })).toEqual({ start: d(19), allDay: true });
    expect(dropAt(trip, middle, { day: d(20), minutes: 605 })).toEqual({ start: d(20, 10), allDay: false });
  });
  it("keeps the times of a long event in the all-day row", () => {
    const long = event(d(15, 8), d(17, 18));
    const drop = dropAt(long, { day: d(16), minutes: null }, { day: d(17), minutes: null });
    expect(drop).toEqual({ start: d(16, 8), allDay: false });
  });
});

describe("resizeTo", () => {
  it("moves one edge and keeps at least a quarter of an hour", () => {
    expect(resizeTo(d(15, 9), d(15, 10), "end", { day: d(15), minutes: 11 * 60 + 5 }).end).toEqual(d(15, 11));
    expect(resizeTo(d(15, 9), d(15, 10), "end", { day: d(15), minutes: 60 }).end).toEqual(d(15, 9, 15));
    expect(resizeTo(d(15, 9), d(15, 10), "start", { day: d(15), minutes: 700 }).start).toEqual(d(15, 9, 45));
  });
});

describe("spanOf", () => {
  it("works in both directions", () => {
    expect(spanOf(605, 700)).toEqual({ from: 600, to: 705 });
    expect(spanOf(700, 605)).toEqual({ from: 600, to: 705 });
    expect(spanOf(605, 606)).toEqual({ from: 600, to: 615 });
  });
});
