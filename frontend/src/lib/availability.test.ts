import { describe, expect, it } from "vitest";
import { busyTimes, draftSpan, freeTimes, overlaps, overlapText } from "./availability";
import { defaultDraft, localTimeZone } from "./eventDraft";
import type { CalendarEvent } from "./types";
import { fromZone } from "./zones";

/** Thursday December 24, 2026. */
const at = (h: number, min = 0, day = 24) => new Date(2026, 11, day, h, min);
const event = (id: string, start: Date, end: Date, more: Partial<CalendarEvent> = {}): CalendarEvent => ({
  id,
  calendarId: "c",
  title: id,
  start,
  end,
  allDay: false,
  responseStatus: "accepted",
  ...more,
});
const draft = (from: number, to: number) =>
  defaultDraft(at(0), at(0), "c", localTimeZone(), from * 60, to * 60);

describe("overlaps", () => {
  const gym = event("Gym", at(9), at(10));
  const events = [
    event("Lunch", at(12), at(13)),
    gym,
    event("Holiday", at(0), at(0, 0, 25), { allDay: true }),
    event("No", at(9), at(10), { responseStatus: "declined" }),
  ];

  it("finds what is at the same time, not what only touches", () => {
    const found = (from: number, to: number) =>
      overlaps(draftSpan(draft(from, to)), events).map((e) => e.title);
    expect(found(9, 13)).toEqual(["Gym", "Lunch"]);
    expect(found(10, 12)).toEqual([]);
    expect(overlaps(draftSpan(draft(9, 10)), events, gym)).toEqual([]);
    expect(overlaps(draftSpan({ ...draft(9, 10), allDay: true }), events)).toEqual([]);
  });

  it("are said in a line", () => {
    expect(overlapText(events.slice(0, 1))).toBe("At the same time as “Lunch”");
    expect(overlapText(events.slice(0, 3))).toBe("At the same time as “Lunch” and 2 events more");
  });

  it("compares moments, not clocks", () => {
    const tokyo = { ...draft(9, 10), timeZone: "Asia/Tokyo" };
    expect(draftSpan(tokyo)?.start.toISOString()).toBe("2026-12-24T00:00:00.000Z");
    expect(fromZone(at(9), "America/New_York").toISOString()).toBe("2026-12-24T14:00:00.000Z");
  });
});

describe("freeTimes", () => {
  it("offers the gaps of working days", () => {
    const busy = busyTimes([event("a", at(9), at(12)), event("b", at(13, 15), at(17))]);
    const days = freeTimes(busy, 60, at(10, 20), 5, false);
    expect(days.map((d) => d.day.getDate())).toEqual([24, 25, 28]);
    expect(days[0].starts).toEqual([at(12), at(17)]);
    expect(days[1].starts).toHaveLength(9);
  });

  it("can go into the evening and the weekend", () => {
    const days = freeTimes([], 90, at(19), 3, true);
    expect(days.map((d) => d.day.getDate())).toEqual([24, 25, 26]);
    expect(days[0].starts).toEqual([at(19), at(20, 30)]);
  });
});
