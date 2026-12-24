import { describe, expect, it } from "vitest";
import { itemAt } from "./carry";
import type { CalendarEvent, Task } from "./types";

const d = (day: number, h = 0, min = 0) => new Date(2026, 11, day, h, min);
const event: CalendarEvent = {
  id: "a",
  calendarId: "work",
  title: "Gym",
  start: d(22, 18),
  end: d(22, 19, 30),
  allDay: false,
  responseStatus: "accepted",
  location: "Hall",
};
const allDay: CalendarEvent = { ...event, start: d(22), end: d(24), allDay: true };
const task = {
  id: "t",
  content: "Call",
  due: d(22),
  dueTime: d(22, 9),
  priority: 1,
  completed: false,
} as Task;

describe("itemAt", () => {
  it("keeps an event's length and all else it says", () => {
    const moved = itemAt({ kind: "event", event }, { start: d(23, 10, 15), allDay: false });
    expect(moved).toEqual({ kind: "event", event: { ...event, start: d(23, 10, 15), end: d(23, 11, 45) } });
  });
  it("gives an event a whole day in the all-day row", () => {
    const moved = itemAt({ kind: "event", event }, { start: d(23), allDay: true });
    expect(moved).toMatchObject({ event: { start: d(23), end: d(24), allDay: true } });
  });
  it("gives an all-day event an hour among the hours", () => {
    const moved = itemAt({ kind: "event", event: allDay }, { start: d(23, 14), allDay: false });
    expect(moved).toMatchObject({ event: { start: d(23, 14), end: d(23, 15), allDay: false } });
  });
  it("moves a task to another time, and takes its time away in the all-day row", () => {
    expect(itemAt({ kind: "task", task }, { start: d(23, 11), allDay: false })).toMatchObject({
      task: { due: d(23), dueTime: d(23, 11) },
    });
    const untimed = itemAt({ kind: "task", task }, { start: d(23), allDay: true });
    expect(untimed.kind === "task" && untimed.task.dueTime).toBeUndefined();
  });
  it("leaves the item itself as it was", () => {
    itemAt({ kind: "event", event }, { start: d(25, 8), allDay: false });
    expect(event.start).toEqual(d(22, 18));
  });
});
