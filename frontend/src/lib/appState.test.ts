import { describe, expect, it } from "vitest";
import { AppState } from "./appState.svelte";
import { eventInput, every, movedEvent, taskInput } from "./eventDraft";
import { MockSource } from "./mockSource";
import type { CalendarEvent, DateRange } from "./types";

const d = (y: number, m: number, day: number) => new Date(y, m - 1, day);

function app(today = d(2026, 12, 15)) {
  const source = new MockSource(today);
  const calls: { range: DateRange; force: boolean }[] = [];
  const load = source.load.bind(source);
  source.load = (range, force = false) => {
    calls.push({ range, force });
    return load(range);
  };
  const state = new AppState(source);
  state.today = today;
  state.show(today, "week");
  return { state, calls };
}

describe("AppState", () => {
  it("loads the view, the small calendar and the agenda together, once", async () => {
    const { state, calls } = app();
    await state.load();
    expect(calls).toHaveLength(1);
    expect(calls[0].range).toEqual({ start: d(2026, 9, 1), end: d(2028, 1, 1) });
    await state.load();
    expect(calls).toHaveLength(1); // already loaded
    await state.load(true);
    expect(calls).toHaveLength(2);
  });

  it("loads again when the view moves out of the loaded days", async () => {
    const { state, calls } = app();
    await state.load();
    state.setMode("year");
    await state.load();
    expect(calls).toHaveLength(2);
    expect(calls.at(-1)?.range.start).toEqual(d(2026, 1, 1));
    expect(state.events.length).toBeGreaterThan(0);
  });

  it("loads only the view and the small calendar years away", () => {
    const { state } = app();
    state.show(d(2031, 6, 1), "year");
    expect(state.needed.start).toEqual(d(2031, 1, 1)); // not today, Dec 2026
    expect(state.needed.end).toEqual(d(2032, 1, 1));
  });

  it("moves the small calendar with the shown day", () => {
    const { state } = app();
    state.show(d(2027, 3, 9), "day");
    expect(state.mode).toBe("day");
    expect(state.miniMonth).toEqual(d(2027, 3, 1));
    state.goToday();
    expect(state.cursor).toEqual(d(2026, 12, 15));
  });

  it("keeps the small calendar and the agenda together", () => {
    const { state } = app();
    const before = state.scrollRequest?.n ?? 0;
    state.focusFromScroll(d(2027, 2, 3)); // the agenda scrolled into February
    expect(state.miniMonth).toEqual(d(2027, 2, 1));
    expect(state.focus).toEqual(d(2027, 2, 3));
    expect(state.scrollRequest?.n).toBe(before); // scrolling does not ask to scroll again

    state.stepMiniMonth(-2); // arrows: the agenda jumps to today in today's month
    expect(state.miniMonth).toEqual(d(2026, 12, 1));
    expect(state.scrollRequest?.day).toEqual(d(2026, 12, 15));
    state.stepMiniMonth(1);
    expect(state.scrollRequest?.day).toEqual(d(2027, 1, 1));
    state.stepMiniWeek(1); // the arrows of the folded calendar
    expect(state.scrollRequest?.day).toEqual(d(2027, 1, 8));
    expect(state.agendaDays[0]).toEqual(d(2026, 9, 1));
    expect(state.agendaDays.at(-1)).toEqual(d(2027, 12, 31));

    state.showMiniMonth(d(2026, 12, 1)); // picked among the twelve months
    expect(state.focus).toEqual(d(2026, 12, 15));
    state.showMiniMonth(d(2027, 3, 1));
    expect(state.focus).toEqual(d(2027, 3, 1));
  });

  it("loads the year whose months are offered, unless it is far away", () => {
    const { state } = app();
    const usual = state.needed;
    state.pickerYear = 2026;
    expect(state.needed.start).toEqual(d(2026, 1, 1));
    expect(state.needed.end).toEqual(usual.end);
    state.pickerYear = 2035;
    expect(state.needed).toEqual(usual);
    state.pickerYear = null;
    expect(state.needed).toEqual(usual);
  });
});

describe("showing and hiding", () => {
  it("leaves a calendar out at once, and loads once for changes in a row", async () => {
    const { state, calls } = app();
    await state.load();
    const of = (id: string) => state.events.filter((e) => e.calendarId === id).length;
    const [a, b] = [...new Set(state.events.map((e) => e.calendarId))];
    expect(of(a)).toBeGreaterThan(0);
    const changes = [state.setShown([`google:${a}`], false), state.setShown([`google:${b}`], false)];
    expect(of(a) + of(b)).toBe(0); // before anything was saved
    await Promise.all(changes);
    expect(of(a) + of(b)).toBe(0);
    expect(calls).toHaveLength(2);
    await state.setShown([`google:${a}`], true);
    expect(of(a)).toBeGreaterThan(0);
    expect(of(b)).toBe(0);
  });

  it("brings a calendar back when hiding it fails", async () => {
    const source = new MockSource(d(2026, 12, 15));
    source.setAllShown = () => Promise.reject(new Error("No connection"));
    const state = new AppState(source);
    await state.load();
    const before = state.events.length;
    await expect(state.setShown([`google:${state.events[0].calendarId}`], false)).rejects.toThrow(
      "No connection",
    );
    expect(state.events).toHaveLength(before);
  });
});

describe("changes", () => {
  const today = d(2026, 12, 15);
  async function loaded() {
    const { state } = app(today);
    await state.load();
    return state;
  }
  const titled = (list: CalendarEvent[], title: string) =>
    list.filter((e) => e.title === title).sort((a, b) => a.start.getTime() - b.start.getTime());
  const at = (day: Date, hours: number) => new Date(day.getFullYear(), day.getMonth(), day.getDate(), hours);

  it("moves an event, takes it back and does it again", async () => {
    const state = await loaded();
    const event = titled(state.events, "Christmas Day")[0];
    await state.moveEvent(event, movedEvent(event, d(2026, 12, 28), true));
    expect(state.findEvent(event.id)?.start).toEqual(d(2026, 12, 28));
    expect(state.notice?.undo).toBe(true);
    await state.step("undo");
    expect(state.findEvent(event.id)?.start).toEqual(event.start);
    await state.step("redo");
    expect(state.findEvent(event.id)?.start).toEqual(d(2026, 12, 28));
  });

  it("puts an event back where it was when it cannot be moved", async () => {
    const state = await loaded();
    const event = titled(state.events, "Christmas Day")[0];
    state.accounts.updateEvent = async () => {
      throw new Error("no");
    };
    await state.moveEvent(event, movedEvent(event, d(2026, 12, 28), true));
    expect(state.findEvent(event.id)?.start).toEqual(event.start);
    expect(state.error).toContain("no");
  });

  it("keeps the reason of a failed change when the data is loaded again", async () => {
    const state = await loaded();
    state.error = "Could not move the event: it changed elsewhere";
    await state.load(true);
    expect(state.error).toContain("changed elsewhere");
    state.say("Event saved");
    expect(state.error).toBeNull();
  });

  it("says so when there is nothing to undo", async () => {
    const state = await loaded();
    await state.step("undo");
    expect(state.notice).toMatchObject({ text: "Nothing to undo", undo: false });
  });

  it("deletes this and the following events of a series", async () => {
    const state = await loaded();
    const title = "Art History — Lecture";
    const event = titled(state.events, title).find((e) => e.start > d(2026, 12, 20)) as CalendarEvent;
    await state.deleteEvent(event, "following", false);
    expect(titled(state.events, title).at(-1)?.start.getTime()).toBeLessThan(event.start.getTime());
    await state.step("undo");
    expect(titled(state.events, title).at(-1)?.start.getTime()).toBeGreaterThan(event.start.getTime());
  });

  it("creates a repeating event", async () => {
    const state = await loaded();
    const input = { ...eventInput(titled(state.events, "Christmas Day")[0]), title: "Yoga", allDay: false };
    const recurrence = { ...every("weekly"), days: ["WE" as const, "FR" as const], count: 3 };
    await state.createEvent({
      ...input,
      start: at(d(2026, 12, 16), 8),
      end: at(d(2026, 12, 16), 9),
      recurrence,
    });
    expect(titled(state.events, "Yoga").map((e) => e.start)).toEqual(
      [16, 18, 23].map((n) => at(d(2026, 12, n), 8)),
    );
  });

  it("pastes a copy that neither repeats nor invites anybody", async () => {
    const state = await loaded();
    const event = titled(state.events, "Photography class")[0];
    await state.copyTo({ kind: "event", event }, d(2026, 12, 24), 10 * 60);
    const copy = titled(state.events, "Photography class").find((e) => e.id.startsWith("new-"));
    expect(copy).toMatchObject({ start: at(d(2026, 12, 24), 10), end: at(d(2026, 12, 24), 12) });
    expect(copy?.recurring).toBeFalsy();
    expect(copy?.attendees ?? []).toEqual([]);
  });

  it("moves a task between the calendar and the list without dates", async () => {
    const state = await loaded();
    const task = state.undated.find((t) => t.content === "Find a new backpack");
    if (!task) throw new Error("missing");
    await state.moveTask(task, { ...taskInput(task), due: d(2026, 12, 18), dueTime: "09:30" });
    expect(state.undated.some((t) => t.id === task.id)).toBe(false);
    expect(state.tasks.find((t) => t.id === task.id)?.dueTime).toEqual(new Date(2026, 11, 18, 9, 30));
    await state.step("undo");
    expect(state.undated.some((t) => t.id === task.id)).toBe(true);
  });

  it("finds what is not loaded, and forgets answers to older searches", async () => {
    const state = await loaded();
    const slow = state.searchEverywhere("lecture");
    await Promise.all([slow, state.searchEverywhere("first draft")]);
    expect(state.found?.events).toEqual([]);
    expect(state.found?.tasks.map((t) => t.content)).toEqual(["Hand in first draft"]);
    expect(state.findTask("old-1")).toBeDefined();
    expect(state.searching).toBe(false);
  });
});
