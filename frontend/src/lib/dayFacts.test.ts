import { describe, expect, it } from "vitest";
import { dayFacts } from "./dayFacts";
import type { CalendarEvent } from "./types";

const d = (day: number, hour = 0) => new Date(2026, 11, day, hour);
const today = d(23);

function event(start: Date, end: Date, more: Partial<CalendarEvent> = {}): CalendarEvent {
  return {
    id: "e",
    calendarId: "c",
    title: "Trip",
    start,
    end,
    allDay: false,
    responseStatus: "accepted",
    ...more,
  };
}
const none = { events: [], tasks: [] };
const facts = (day: Date, items: Parameters<typeof dayFacts>[0] = none, known = true) =>
  dayFacts(items, day, today, known);

describe("dayFacts", () => {
  it("says how far away the day is", () => {
    const when = [21, 22, 23, 24, 26].map((day) => facts(d(day)).when);
    expect(when).toEqual(["2 days ago", "Yesterday", "Today", "Tomorrow", "In 3 days"]);
  });

  it("sums up the hours and the open tasks", () => {
    const task = { id: "t", content: "x", due: d(23), priority: 1 as const };
    const tasks = [
      { task: { ...task, completed: false }, overdue: false },
      { task: { ...task, completed: true }, overdue: false },
    ];
    const events = [event(d(23, 9), d(23, 11)), event(d(23, 10), d(23, 12))];
    expect(facts(d(23), { events, tasks })).toEqual({ when: "Today", planned: "3 h planned", due: 1 });
  });

  it("names an event of the whole day, unless there are hours", () => {
    const trip = event(d(23), d(24), { allDay: true });
    expect(facts(d(23), { events: [trip], tasks: [] }).planned).toBe("Trip");
    const events = [trip, event(d(23, 9), d(23, 10))];
    expect(facts(d(23), { events, tasks: [] }).planned).toBe("1 h planned");
  });

  it("leaves out what was declined, and does not call an unknown day free", () => {
    const declined = event(d(23), d(24), { allDay: true, responseStatus: "declined" });
    expect(facts(d(23), { events: [declined], tasks: [] }).planned).toBe("Nothing planned");
    expect(facts(d(23), none, false).planned).toBe("Not loaded yet");
  });
});
