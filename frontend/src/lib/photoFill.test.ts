import { describe, expect, it } from "vitest";
import {
  defaultDraft,
  defaultTaskDraft,
  draftToEvent,
  draftToTask,
  type EventDraft,
  type TaskDraft,
} from "./eventDraft";
import { fillSteps, typed } from "./photoFill";
import type { PhotoReading } from "./types";

const day = new Date(2026, 11, 22);
const event = defaultDraft(day, new Date(2026, 11, 20), "cal", "Europe/Vienna");
const task = defaultTaskDraft(day, null);

const reading = (changes: Partial<PhotoReading>): PhotoReading => ({
  kind: "event",
  title: "Concert",
  location: null,
  allDay: false,
  startDate: null,
  startTime: null,
  endDate: null,
  endTime: null,
  recurrence: null,
  notes: null,
  moreItems: false,
  ...changes,
});

function filled(changes: Partial<PhotoReading>, from: EventDraft = event) {
  const steps = fillSteps(from, task, reading(changes));
  return {
    event: Object.assign({}, from, ...steps.map((step) => step.event)) as EventDraft,
    task: Object.assign({}, task, ...steps.map((step) => step.task)) as TaskDraft,
    fields: steps.map((step) => step.field),
  };
}

const when = ({ allDay, startDate, startTime, endDate, endTime }: EventDraft) =>
  allDay ? `${startDate}..${endDate}` : `${startDate} ${startTime}..${endDate} ${endTime}`;

describe("fillSteps", () => {
  it("changes only what the photo shows", () => {
    const result = filled({});
    expect(result.fields).toEqual(["title"]);
    expect(result.event).toEqual({ ...event, title: "Concert" });
    expect(result.task).toEqual({ ...task, title: "Concert" });
  });

  it.each<[string, Partial<PhotoReading>, string]>([
    [
      "no end: an hour",
      { startDate: "2027-01-15", startTime: "20:00" },
      "2027-01-15 20:00..2027-01-15 21:00",
    ],
    [
      "an end past midnight",
      { startDate: "2027-01-15", startTime: "22:00", endTime: "02:00" },
      "2027-01-15 22:00..2027-01-16 02:00",
    ],
    [
      "no end, close to midnight",
      { startDate: "2027-01-31", startTime: "23:30" },
      "2027-01-31 23:30..2027-02-01 00:30",
    ],
    [
      "several days with times",
      { startDate: "2027-01-15", startTime: "09:00", endDate: "2027-01-17", endTime: "18:00" },
      "2027-01-15 09:00..2027-01-17 18:00",
    ],
    [
      "an end date without a time",
      { startDate: "2027-01-15", startTime: "09:00", endDate: "2027-01-17" },
      "2027-01-15 09:00..2027-01-17 10:00",
    ],
    [
      "an end date before the start",
      { startDate: "2027-01-15", startTime: "09:00", endDate: "2027-01-10", endTime: "11:00" },
      "2027-01-15 09:00..2027-01-16 11:00",
    ],
    ["a date without a time", { startDate: "2027-01-15" }, "2027-01-15..2027-01-15"],
    [
      "all day for some days",
      { allDay: true, startDate: "2027-01-15", endDate: "2027-01-17" },
      "2027-01-15..2027-01-17",
    ],
    ["a time without a date", { startTime: "18:00" }, "2026-12-22 18:00..2026-12-22 19:00"],
  ])("%s", (_name, changes, expected) => {
    const result = filled(changes).event;
    expect(when(result)).toBe(expected);
    expect(draftToEvent(result).ok).toBe(true);
  });

  it("puts a task's place in its notes", () => {
    const result = filled({
      kind: "task",
      startDate: "2027-01-15",
      startTime: "18:00",
      location: "Library",
      notes: "Three books",
    });
    expect(result.task).toMatchObject({ date: "2027-01-15", time: "18:00" });
    expect(result.task.notes).toBe("Location: Library\nThree books");
    expect(result.event.notes).toBe("Three books");
    expect(draftToTask(result.task).ok).toBe(true);
  });

  it("keeps the notes already written", () => {
    expect(filled({ notes: "Bring ID" }, { ...event, notes: "Mine" }).event.notes).toBe("Mine\nBring ID");
  });
});

describe("typed", () => {
  it("ends with the whole text, in few pieces", () => {
    const pieces = typed("A fairly long title for a poster", 10);
    expect(pieces.length).toBeLessThanOrEqual(10);
    expect(pieces.at(-1)).toBe("A fairly long title for a poster");
  });
  it("never splits an emoji", () => {
    expect(typed("🎷🎺", 9)).toEqual(["🎷", "🎷🎺"]);
  });
});
