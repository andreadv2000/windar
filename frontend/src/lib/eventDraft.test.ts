import { describe, expect, it } from "vitest";
import {
  alertLabel,
  defaultDraft,
  defaultTaskDraft,
  draftToEvent,
  draftToTask,
  type EventDraft,
  eventToDraft,
  every,
  movedEvent,
  repeatLabel,
  taskInput,
  taskToDraft,
  withStart,
  zoneLabel,
} from "./eventDraft";

const d = (y: number, m: number, day: number, h = 0, min = 0) => new Date(y, m - 1, day, h, min);

const draft = (over: Partial<EventDraft> = {}): EventDraft => ({
  title: "Study group",
  location: "",
  allDay: false,
  startDate: "2026-12-17",
  startTime: "14:00",
  endDate: "2026-12-17",
  endTime: "15:30",
  timeZone: "Europe/Vienna",
  colorId: "",
  calendarId: "uni",
  recurrence: null,
  guests: [],
  meet: false,
  alert: "default",
  notes: "",
  attachments: [],
  ...over,
});

describe("defaultDraft", () => {
  it("starts at the next full hour today", () => {
    const now = d(2026, 12, 15, 13, 20);
    expect(defaultDraft(d(2026, 12, 15), now, "uni", "Europe/Vienna")).toMatchObject({
      startDate: "2026-12-15",
      startTime: "14:00",
      endDate: "2026-12-15",
      endTime: "15:00",
      timeZone: "Europe/Vienna",
    });
  });
  it("starts at 9:00 on other days", () => {
    expect(defaultDraft(d(2026, 12, 20), d(2026, 12, 15, 13), "uni", "UTC")).toMatchObject({
      startTime: "09:00",
      endTime: "10:00",
    });
  });
  it("never runs past midnight late in the evening", () => {
    const late = defaultDraft(d(2026, 12, 15), d(2026, 12, 15, 23, 30), "uni", "UTC");
    expect(late.startTime).toBe("23:00");
    expect(late.endTime).toBe("23:59");
  });
});

describe("withStart", () => {
  it("moves the end with the start", () => {
    const moved = withStart(draft(), "2026-12-18", "23:00");
    expect(moved).toMatchObject({ endDate: "2026-12-19", endTime: "00:30" });
  });
});

describe("draftToEvent", () => {
  it("builds a timed event with its extras", () => {
    const r = draftToEvent(
      draft({
        title: "  Study group  ",
        location: " Library ",
        recurrence: every("weekly"),
        guests: ["ann@example.com"],
        meet: true,
        alert: 10,
        notes: " bring notes ",
        attachments: [{ id: "a1", name: "x.pdf", size: 3 }],
      }),
    );
    expect(r).toEqual({
      ok: true,
      value: {
        calendarId: "uni",
        title: "Study group",
        location: "Library",
        start: d(2026, 12, 17, 14),
        end: d(2026, 12, 17, 15, 30),
        allDay: false,
        timeZone: "Europe/Vienna",
        recurrence: every("weekly"),
        guests: ["ann@example.com"],
        meet: true,
        alert: 10,
        notes: "bring notes",
        attachmentIds: ["a1"],
      },
    });
  });
  it("spans several days", () => {
    const r = draftToEvent(draft({ endDate: "2026-12-19", endTime: "10:00" }));
    expect(r.ok && r.value.end).toEqual(d(2026, 12, 19, 10));
  });
  it("builds an all-day event ending the midnight after its last day", () => {
    const r = draftToEvent(draft({ allDay: true, endDate: "2026-12-18" }));
    expect(r.ok && r.value).toMatchObject({ start: d(2026, 12, 17), end: d(2026, 12, 19), allDay: true });
  });
  it.each([
    [{ title: "   " }, "Add a title"],
    [{ calendarId: "" }, "Pick a calendar"],
    [{ endTime: "" }, "Pick a start and end time"],
    [{ endTime: "14:00" }, "End must be after start"],
    [{ allDay: true, endDate: "2026-12-16" }, "End must be after start"],
    [{ allDay: true, startDate: "" }, "Pick valid dates"],
  ])("rejects %o", (over, error) => {
    expect(draftToEvent(draft(over))).toEqual({ ok: false, error });
  });
});

describe("draftToTask", () => {
  it("builds a task", () => {
    const task = { ...defaultTaskDraft(d(2026, 12, 15), "p1"), title: " Read ", priority: 3 as const };
    expect(draftToTask(task)).toEqual({
      ok: true,
      value: {
        content: "Read",
        due: d(2026, 12, 15),
        priority: 3,
        projectId: "p1",
        notes: undefined,
        dueTime: null,
        durationMinutes: null,
        repeat: null,
        labels: [],
      },
    });
  });
  it("gives a time and a repetition only to a task with a date", () => {
    const task = { ...defaultTaskDraft(d(2026, 12, 15), null, 9 * 60), title: "x", repeat: " every day " };
    expect(draftToTask(task)).toMatchObject({ value: { dueTime: "09:00", repeat: "every day" } });
    expect(draftToTask({ ...task, date: "" })).toMatchObject({
      ok: true,
      value: { due: undefined, dueTime: null, repeat: null },
    });
  });
  it("puts a task without project in the Inbox and needs a title", () => {
    const task = defaultTaskDraft(d(2026, 12, 15), null);
    expect(draftToTask({ ...task, title: "x" })).toMatchObject({ ok: true, value: { projectId: undefined } });
    expect(draftToTask(task)).toEqual({ ok: false, error: "Add a title" });
  });
});

describe("zoneLabel", () => {
  it("shows the city", () => {
    expect(zoneLabel("Europe/Vienna")).toBe("Vienna");
    expect(zoneLabel("America/Argentina/Buenos_Aires")).toBe("Buenos Aires");
    expect(zoneLabel("UTC")).toBe("UTC");
  });
});

describe("alertLabel", () => {
  it("reads like a sentence", () => {
    expect(alertLabel("default")).toBe("Calendar default");
    expect(alertLabel(0)).toBe("At time of event");
    expect(alertLabel(10)).toBe("10 minutes before");
    expect(alertLabel(60)).toBe("1 hour before");
    expect(alertLabel(2880)).toBe("2 days before");
    expect(alertLabel(10080)).toBe("1 week before");
  });
});

describe("defaultDraft at a chosen time", () => {
  it("starts where the grid was clicked, never past the last start", () => {
    expect(
      defaultDraft(d(2026, 12, 17), d(2026, 12, 15), "uni", "Europe/Vienna", 14 * 60 + 30),
    ).toMatchObject({
      startTime: "14:30",
      endTime: "15:30",
    });
    expect(defaultDraft(d(2026, 12, 17), d(2026, 12, 15), "uni", "Europe/Vienna", 24 * 60).startTime).toBe(
      "23:00",
    );
  });
});

describe("editing", () => {
  it("fills the form from a timed event and gives the same event back", () => {
    const event = {
      id: "uni:e1",
      calendarId: "uni",
      title: "Lecture",
      location: "Room 12",
      start: d(2026, 12, 17, 9),
      end: d(2026, 12, 17, 11, 30),
      allDay: false,
      responseStatus: "accepted" as const,
      reminders: [10, 60],
      ownReminders: true,
      description: "Chapter 7",
    };
    const form = eventToDraft(event, "Europe/Vienna");
    expect(form).toMatchObject({ startTime: "09:00", endTime: "11:30", alert: 10, notes: "Chapter 7" });
    const back = draftToEvent(form);
    expect(back.ok && back.value).toMatchObject({ start: event.start, end: event.end, location: "Room 12" });
  });

  it("shows an all-day event's last day and keeps the calendar default alert", () => {
    const event = {
      id: "x",
      calendarId: "c",
      title: "Trip",
      start: d(2026, 12, 27),
      end: d(2026, 12, 30),
      allDay: true,
      responseStatus: "accepted" as const,
      reminders: [30],
    };
    const form = eventToDraft(event, "Europe/Vienna");
    expect(form).toMatchObject({ startDate: "2026-12-27", endDate: "2026-12-29", alert: "default" });
    const back = draftToEvent(form);
    expect(back.ok && back.value.end).toEqual(d(2026, 12, 30));
  });

  it("fills the task form", () => {
    const task = {
      id: "t",
      content: "Read",
      due: d(2026, 12, 15),
      completed: false,
      priority: 3 as const,
      projectId: "uni",
      description: "ch. 4",
    };
    expect(taskToDraft(task)).toEqual({
      title: "Read",
      date: "2026-12-15",
      time: "",
      minutes: null,
      repeat: "",
      labels: [],
      priority: 3,
      projectId: "uni",
      notes: "ch. 4",
    });
  });
});

describe("how long a task takes", () => {
  it("counts only with a time", () => {
    const task = { ...defaultTaskDraft(d(2026, 12, 15), null, 9 * 60, 10 * 60 + 30), title: "x" };
    expect(draftToTask(task)).toMatchObject({ value: { dueTime: "09:00", durationMinutes: 90 } });
    expect(draftToTask({ ...task, time: "" })).toMatchObject({ value: { durationMinutes: null } });
  });
});

describe("the color of an event", () => {
  const gym = {
    id: "uni:g",
    calendarId: "uni",
    title: "Gym",
    start: d(2026, 12, 17, 9),
    end: d(2026, 12, 17, 10),
    allDay: false,
    responseStatus: "accepted" as const,
    colorId: "5",
  };
  it("is sent only when it changes", () => {
    const form = eventToDraft(gym, "Europe/Vienna");
    expect(form.colorId).toBe("5");
    expect(draftToEvent(form, gym)).toMatchObject({ value: { colorId: undefined } });
    expect(draftToEvent({ ...form, colorId: "" }, gym)).toMatchObject({ value: { colorId: "" } });
  });
});

describe("changing an event with guests, a meeting or a series", () => {
  const event = {
    id: "c:e1",
    calendarId: "c",
    title: "Meeting",
    start: d(2026, 12, 17, 9),
    end: d(2026, 12, 17, 10),
    allDay: false,
    responseStatus: "accepted" as const,
    recurring: true,
    meet: true,
    attendees: [
      { name: "Me", email: "me@example.com", me: true, organizer: true, responseStatus: "accepted" as const },
      { name: "Ann", email: "ann@example.com", organizer: false, responseStatus: "needsAction" as const },
    ],
  };
  it("leaves out what the form did not change", () => {
    const form = eventToDraft(event, "Europe/Vienna");
    expect(form).toMatchObject({ guests: ["ann@example.com"], meet: true, recurrence: undefined });
    const same = draftToEvent(form, event);
    expect(same.ok && same.value).toMatchObject({
      guests: undefined,
      meet: undefined,
      recurrence: undefined,
    });
  });
  it("sends what it did change, also when that is nothing at all", () => {
    const form = { ...eventToDraft(event, "Europe/Vienna"), guests: [], meet: false, recurrence: null };
    const changed = draftToEvent(form, event);
    expect(changed.ok && changed.value).toMatchObject({ guests: [], meet: false, recurrence: null });
  });
});

describe("repeatLabel", () => {
  it.each([
    [null, "Never"],
    [every("daily"), "Every day"],
    [{ ...every("weekly"), interval: 2, days: ["TH" as const, "MO" as const] }, "Every 2 weeks on Mon, Thu"],
    [{ ...every("monthly"), onWeekday: true }, "Every month on the fourth Tuesday"],
    [{ ...every("yearly"), until: "2030-01-05" }, "Every year, until Jan 5, 2030"],
    [{ ...every("daily"), count: 3 }, "Every day, 3 times"],
  ])("%o", (repeat, text) => {
    expect(repeatLabel(repeat, "2026-12-22")).toBe(text);
  });
});

describe("movedEvent", () => {
  const timed = {
    id: "e",
    calendarId: "c",
    title: "Gym",
    start: d(2026, 12, 17, 18),
    end: d(2026, 12, 17, 19, 30),
    allDay: false,
    responseStatus: "accepted" as const,
  };
  it("keeps the length, unless there is a new end", () => {
    expect(movedEvent(timed, d(2026, 12, 18, 23), false)).toMatchObject({ end: d(2026, 12, 19, 0, 30) });
    expect(movedEvent(timed, timed.start, false, d(2026, 12, 17, 21))).toMatchObject({
      end: d(2026, 12, 17, 21),
    });
  });
  it("turns into an all-day event and back into an hour", () => {
    const allDay = movedEvent(timed, d(2026, 12, 20, 9), true);
    expect(allDay).toMatchObject({ start: d(2026, 12, 20), end: d(2026, 12, 21), allDay: true });
    const back = movedEvent({ ...timed, ...allDay }, d(2026, 12, 20, 9), false);
    expect(back).toMatchObject({ start: d(2026, 12, 20, 9), end: d(2026, 12, 20, 10), allDay: false });
  });
});

describe("taskInput", () => {
  it("says everything the task already is", () => {
    const task = {
      id: "t",
      content: "Read",
      due: d(2026, 12, 15),
      dueTime: d(2026, 12, 15, 17),
      completed: false,
      priority: 2 as const,
      labels: ["uni"],
      dueString: "every day",
    };
    expect(taskInput(task)).toMatchObject({ dueTime: "17:00", repeat: "every day", labels: ["uni"] });
  });
});
