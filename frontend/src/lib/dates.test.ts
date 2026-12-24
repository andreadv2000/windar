import { describe, expect, it } from "vitest";
import {
  eventsOnDay,
  eventTimeLabel,
  formatTimeRange,
  indexAtOffset,
  monthGrid,
  monthWeeks,
  priorityMark,
  tasksOnDay,
  weekdayColumn,
} from "./dates";
import type { CalendarEvent, Task } from "./types";

const d = (y: number, m: number, day: number, h = 0, min = 0) => new Date(y, m - 1, day, h, min);

function event(partial: Partial<CalendarEvent> & Pick<CalendarEvent, "start" | "end">): CalendarEvent {
  return {
    id: Math.random().toString(36),
    calendarId: "a",
    title: "E",
    allDay: false,
    responseStatus: "accepted",
    ...partial,
  };
}

function task(partial: Partial<Task> & Pick<Task, "due">): Task {
  return { id: Math.random().toString(36), content: "T", completed: false, priority: 1, ...partial };
}

describe("monthGrid", () => {
  it("returns 42 Monday-first days covering December 2026", () => {
    const grid = monthGrid(d(2026, 12, 15));
    expect(grid).toHaveLength(42);
    expect(grid[0]).toEqual(d(2026, 11, 30)); // as in the reference design
    expect(grid[41]).toEqual(d(2027, 1, 10));
    expect(grid.every((day, i) => weekdayColumn(day) === i % 7)).toBe(true);
  });
});

describe("monthWeeks", () => {
  it("keeps only the weeks the month touches", () => {
    expect(monthWeeks(d(2026, 12, 1))).toHaveLength(5);
    expect(monthWeeks(d(2027, 2, 1))).toHaveLength(4); // starts on a Monday, 28 days
    expect(monthWeeks(d(2027, 5, 1))).toHaveLength(6);
  });
});

describe("formatTimeRange", () => {
  it("omits the first meridiem when both ends share it", () => {
    expect(formatTimeRange(d(2026, 12, 9, 20), d(2026, 12, 9, 22))).toBe("8:00 – 10:00 PM");
    expect(formatTimeRange(d(2026, 12, 9, 15, 15), d(2026, 12, 9, 17, 45))).toBe("3:15 – 5:45 PM");
  });
  it("keeps both meridiems when they differ", () => {
    expect(formatTimeRange(d(2026, 12, 9, 11), d(2026, 12, 9, 13))).toBe("11:00 AM – 1:00 PM");
  });
});

describe("eventTimeLabel", () => {
  const trip = event({ start: d(2026, 12, 27, 8), end: d(2026, 12, 29, 18) });
  it("labels each day of a multi-day event", () => {
    expect(eventTimeLabel(trip, d(2026, 12, 27))).toBe("From 8:00 AM");
    expect(eventTimeLabel(trip, d(2026, 12, 28))).toBe("All day");
    expect(eventTimeLabel(trip, d(2026, 12, 29))).toBe("Until 6:00 PM");
  });
  it("calls a day covered from midnight to midnight all day", () => {
    const match = event({ start: d(2026, 12, 19), end: d(2026, 12, 21) });
    expect(eventTimeLabel(match, d(2026, 12, 19))).toBe("All day");
    expect(eventTimeLabel(match, d(2026, 12, 20))).toBe("All day");
    const evening = event({ start: d(2026, 12, 19, 21), end: d(2026, 12, 20) });
    expect(eventTimeLabel(evening, d(2026, 12, 19))).toBe("9:00 PM – 12:00 AM");
  });
  it("labels all-day events", () => {
    const e = event({ start: d(2026, 12, 25), end: d(2026, 12, 26), allDay: true });
    expect(eventTimeLabel(e, d(2026, 12, 25))).toBe("All day");
  });
});

describe("eventsOnDay", () => {
  it("keeps overlapping events, all-day first, then by start", () => {
    const late = event({ title: "late", start: d(2026, 12, 9, 21), end: d(2026, 12, 9, 23) });
    const early = event({ title: "early", start: d(2026, 12, 9, 8), end: d(2026, 12, 9, 9) });
    const allDay = event({ title: "all", start: d(2026, 12, 9), end: d(2026, 12, 10), allDay: true });
    const nextDay = event({ title: "next", start: d(2026, 12, 10), end: d(2026, 12, 11), allDay: true });
    expect(eventsOnDay([late, nextDay, early, allDay], d(2026, 12, 9)).map((e) => e.title)).toEqual([
      "all",
      "early",
      "late",
    ]);
  });
});

describe("priorityMark", () => {
  it("shows one to three marks for Todoist priorities 2 to 4", () => {
    expect(priorityMark(1)).toBeNull();
    expect(priorityMark(2)?.marks).toBe("!");
    expect(priorityMark(3)?.marks).toBe("!!");
    expect(priorityMark(4)).toEqual({ marks: "!!!", color: "var(--high)" });
  });
});

describe("tasksOnDay", () => {
  const today = d(2026, 12, 15);
  it("lists open overdue tasks under today only", () => {
    const overdue = task({ due: d(2026, 12, 13) });
    const doneOld = task({ due: d(2026, 12, 13), completed: true });
    expect(tasksOnDay([overdue, doneOld], today, today).map((t) => t.overdue)).toEqual([true]);
    expect(tasksOnDay([overdue, doneOld], d(2026, 12, 13), today).map((t) => t.overdue)).toEqual([
      true,
      false, // completed tasks are never overdue
    ]);
  });
  it("puts completed tasks last and higher priority first", () => {
    const low = task({ content: "low", due: today, priority: 1 });
    const high = task({ content: "high", due: today, priority: 4 });
    const done = task({ content: "done", due: today, priority: 4, completed: true });
    expect(tasksOnDay([done, low, high], today, today).map((t) => t.task.content)).toEqual([
      "high",
      "low",
      "done",
    ]);
  });
});

describe("indexAtOffset", () => {
  const tops = [0, 120, 200, 450];
  it("returns the section whose top is at or above the offset", () => {
    expect(indexAtOffset(tops, 0)).toBe(0);
    expect(indexAtOffset(tops, 119)).toBe(0);
    expect(indexAtOffset(tops, 120)).toBe(1);
    expect(indexAtOffset(tops, 449)).toBe(2);
    expect(indexAtOffset(tops, 9999)).toBe(3);
  });
});
