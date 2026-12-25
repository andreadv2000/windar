import { describe, expect, it } from "vitest";
import { MockSource } from "./mockSource";
import { DEFAULT_SETTINGS } from "./prefs.svelte";
import { WidgetState } from "./state.svelte";
import type { DataSource, DateRange, Task, WidgetData } from "./types";

const d = (y: number, m: number, day: number) => new Date(y, m - 1, day);

function stateAt(today: Date, source: DataSource = new MockSource(today)): WidgetState {
  const s = new WidgetState(source);
  s.today = today;
  s.selected = today;
  s.month = d(today.getFullYear(), today.getMonth() + 1, 1);
  return s;
}

describe("WidgetState", () => {
  it("follows the selected day into another month", () => {
    const s = stateAt(d(2026, 12, 15));
    s.select(d(2027, 1, 4));
    expect(s.selected).toEqual(d(2027, 1, 4));
    expect(s.month).toEqual(d(2027, 1, 1));
  });

  it("steps to today in the current month, else to day 1", () => {
    const s = stateAt(d(2026, 12, 15));
    s.stepMonth(1);
    expect(s.selected).toEqual(d(2027, 1, 1));
    s.stepMonth(-1);
    expect(s.selected).toEqual(d(2026, 12, 15));
    s.stepWeek(1);
    expect(s.selected).toEqual(d(2026, 12, 22));
  });

  it("asks the agenda to scroll each time a day is chosen, not when it was scrolled there", () => {
    const s = stateAt(d(2026, 12, 15));
    s.focusOn(d(2026, 12, 20));
    const first = s.scrollRequest;
    s.focusOn(d(2026, 12, 20));
    expect(s.scrollRequest?.day).toEqual(d(2026, 12, 20));
    expect(s.scrollRequest?.n).toBe((first?.n ?? 0) + 1);
    s.select(d(2026, 12, 21));
    expect(s.scrollRequest?.day).toEqual(d(2026, 12, 20));
  });

  it("widens the agenda range when the overview moves past it", () => {
    const s = stateAt(d(2026, 12, 15));
    expect(s.days[0]).toEqual(d(2026, 9, 1));
    s.select(d(2026, 3, 10));
    expect(s.days[0]).toEqual(d(2026, 3, 1));
  });

  it("lists only the days around a month years away, and today's again on return", () => {
    const s = stateAt(d(2026, 12, 15));
    s.focusOn(d(2032, 5, 1));
    expect(s.days[0]).toEqual(d(2032, 2, 1));
    expect(s.days.length).toBeLessThan(250);
    s.focusOn(d(2026, 12, 15));
    expect(s.days[0]).toEqual(d(2026, 9, 1));
  });

  it("rolls back an optimistic task toggle when the source fails", async () => {
    const failing: DataSource = {
      load: async () => ({
        calendars: [],
        events: [],
        undated: [],
        tasks: [{ id: "t", content: "x", due: d(2026, 12, 15), completed: false, priority: 1 }],
      }),
      setTaskCompleted: async () => {
        throw new Error("offline");
      },
      createEvent: async () => {
        throw new Error("offline");
      },
      createTask: async () => {
        throw new Error("offline");
      },
      updateEvent: async () => {
        throw new Error("offline");
      },
      deleteEvent: async () => {},
      readCalendarFile: async () => null,
      importEvents: async () => ({ added: [], problem: null }),
      answerEvent: async () => {},
      settings: async () => DEFAULT_SETTINGS,
      changeSettings: async () => DEFAULT_SETTINGS,
      openFolder: async () => {},
      eventSeries: async () => ({ repeat: null, custom: false }),
      updateTask: async () => {
        throw new Error("offline");
      },
      undo: async () => null,
      redo: async () => null,
      clearProblems: async () => {},
      search: async () => ({ events: [], tasks: [], unavailable: [] }),
      connectGitHub: async () => {},
      disconnectGitHub: async () => {},
      startGitHubSignIn: async () => "",
      finishGitHubSignIn: async () => {},
      chooseGitHubRepositories: async () => {},
      githubRepositories: async () => [],
      forgetShown: async () => {},
      todoistLabels: async () => [],
      deleteTask: async () => {},
      todoistProjects: async () => [],
      searchPlaces: async () => [],
      weather: async () => ({ city: null, forecast: null, offline: false }),
      searchCities: async () => [],
      setWeatherCity: async () => {},
      busyTimes: async () => ({}),
      templates: async () => [],
      saveTemplate: async () => [],
      deleteTemplate: async () => [],
      exportEvents: async () => null,
      exportEvent: async () => false,
      pickAttachments: async () => [],
      connectionStatus: async () => ({
        google: { configured: false, connected: false, oneClick: false },
        microsoft: { oneClick: false },
        todoist: { connected: false, oneClick: false },
        github: { connected: false, oneClick: false, signedIn: false },
        links: [],
        accounts: [],
      }),
      showOptions: async () => ({
        google: null,
        todoist: null,
        links: [],
        accounts: [],
        github: null,
        githubKinds: null,
      }),
      setShown: async () => {},
      setAllShown: async () => {},
      chooseGoogleClientFile: async () => false,
      connectGoogle: async () => {},
      connectMicrosoft: async () => {},
      connectICloud: async () => {},
      signInAgain: async () => {},
      disconnectAccount: async () => {},
      connectTodoist: async () => {},
      disconnectTodoist: async () => {},
      addCalendarLink: async () => ({ id: "l", name: "l", color: "#000000", service: "link" }),
      removeCalendarLink: async () => {},
      openHelp: async () => {},
      photos: new MockSource().photos,
    };
    const s = stateAt(d(2026, 12, 15), failing);
    await s.load();
    await s.toggleTask("t");
    expect(s.tasks[0].completed).toBe(false);
    expect(s.error).toContain("offline");
  });

  it("loads the year whose months are on offer, but never more than fits", () => {
    const s = stateAt(d(2026, 12, 15));
    s.pickerYear = 2027;
    expect(s.needed.end >= d(2028, 1, 1)).toBe(true);
    const days = () => (s.needed.end.getTime() - s.needed.start.getTime()) / 86_400_000;
    s.pickerYear = 2035;
    expect(days()).toBeLessThanOrEqual(801);
    s.pickerYear = null;
    s.select(d(2032, 5, 1));
    expect(days()).toBeLessThanOrEqual(801);
    expect(s.needed.start <= d(2032, 5, 1) && s.needed.end >= d(2032, 6, 1)).toBe(true);
    s.select(d(2026, 12, 15));
    expect(s.needed.start <= d(2026, 12, 15) && s.needed.end > d(2026, 12, 15)).toBe(true);
  });

  it("loads only what is missing, and one range after the other", async () => {
    const source = new MockSource(d(2026, 12, 15));
    const asked: DateRange[] = [];
    let release = () => {};
    const slow = new Promise<void>((done) => (release = done));
    const empty: WidgetData = { calendars: [], events: [], tasks: [], undated: [] };
    source.load = async (range: DateRange) => {
      asked.push(range);
      if (asked.length === 1) await slow;
      return { ...empty, calendars: [{ id: String(asked.length), name: "", color: "#000000" }] } as never;
    };
    const s = stateAt(d(2026, 12, 15), source);
    const first = s.ensureLoaded();
    await Promise.resolve(); // the first one is on its way
    s.select(d(2032, 5, 1));
    const second = s.ensureLoaded();
    release();
    await Promise.all([first, second]);
    expect(s.calendars[0].id).toBe("2");
    expect(s.loaded).toEqual(s.needed);
    await s.ensureLoaded();
    expect(asked).toHaveLength(2);
  });

  it("gives a task a date, and takes it back when that cannot be saved", async () => {
    const source = new MockSource(d(2026, 12, 15));
    const s = stateAt(d(2026, 12, 15), source);
    await s.load();
    const task = s.undated[0];
    await s.scheduleTask(task, d(2026, 12, 18));
    expect(s.undated.some((t) => t.id === task.id)).toBe(false);
    expect(s.tasks.find((t) => t.id === task.id)?.due).toEqual(d(2026, 12, 18));

    const other = s.undated[0];
    source.updateTask = async (): Promise<Task> => {
      throw new Error("offline");
    };
    const saving = s.scheduleTask(other, d(2026, 12, 19));
    expect(s.tasks.some((t) => t.id === other.id)).toBe(true);
    await saving;
    expect(s.tasks.some((t) => t.id === other.id)).toBe(false);
    expect(s.undated.some((t) => t.id === other.id)).toBe(true);
    expect(s.error).toContain("offline");
  });

  it("completes a task without a date", async () => {
    const s = stateAt(d(2026, 12, 15));
    await s.load();
    const { id } = s.undated[0];
    await s.toggleTask(id);
    expect(s.undated.find((t) => t.id === id)?.completed).toBe(true);
  });

  it("keeps a successful toggle", async () => {
    const s = stateAt(d(2026, 12, 15));
    await s.load();
    const openId = s.tasks.find((t) => !t.completed)?.id ?? "";
    expect(openId).not.toBe("");
    await s.toggleTask(openId);
    expect(s.tasks.find((t) => t.id === openId)?.completed).toBe(true);
  });
});
