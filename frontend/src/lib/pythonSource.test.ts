import { describe, expect, it } from "vitest";
import { eventPayload, originalEvent, originalTask, parseWhen } from "./pythonSource";

describe("parseWhen", () => {
  it("reads a plain day as local midnight (no timezone shift)", () => {
    const d = parseWhen("2026-12-25");
    expect([d.getFullYear(), d.getMonth(), d.getDate(), d.getHours()]).toEqual([2026, 11, 25, 0]);
  });
  it("reads an ISO instant with offset", () => {
    expect(parseWhen("2026-12-09T20:00:00+01:00").toISOString()).toBe("2026-12-09T19:00:00.000Z");
  });
});

describe("eventPayload", () => {
  it("tells no repetition (null) from one left as it is (left out)", () => {
    const input = {
      calendarId: "c",
      title: "Gym",
      start: new Date(2026, 11, 9, 19),
      end: new Date(2026, 11, 9, 20),
      allDay: false,
      timeZone: "Europe/Vienna",
      alert: "default" as const,
      attachmentIds: [],
    };
    const sent = (recurrence?: null) => JSON.parse(JSON.stringify(eventPayload({ ...input, recurrence })));
    expect(sent(null)).toHaveProperty("recurrence", null);
    expect(sent()).not.toHaveProperty("recurrence");
  });
});

describe("the item as it was opened", () => {
  const event = {
    id: "c:e1",
    calendarId: "c",
    title: "Gym",
    responseStatus: "accepted" as const,
    reminders: [10, 60],
    ownReminders: true,
  };
  it("sends timed events as instants and all-day ones as plain days", () => {
    const start = new Date("2026-12-09T19:00:00Z");
    const end = new Date("2026-12-09T20:00:00Z");
    expect(originalEvent({ ...event, start, end, allDay: false })).toMatchObject({
      start: "2026-12-09T19:00:00.000Z",
      end: "2026-12-09T20:00:00.000Z",
      reminders: [10, 60],
    });
    const days = { start: new Date(2026, 11, 24), end: new Date(2026, 11, 25), allDay: true };
    expect(originalEvent({ ...event, ...days })).toMatchObject({ start: "2026-12-24", end: "2026-12-25" });
  });
  it("sends a task's day and time", () => {
    const task = {
      id: "t",
      content: "Call",
      due: new Date(2026, 11, 23),
      completed: false,
      priority: 1 as const,
    };
    expect(originalTask(task)).toMatchObject({ due: "2026-12-23", dueTime: null });
    const dueTime = new Date("2026-12-23T14:00:00Z");
    expect(originalTask({ ...task, dueTime })).toMatchObject({ dueTime: "2026-12-23T14:00:00.000Z" });
  });
});
